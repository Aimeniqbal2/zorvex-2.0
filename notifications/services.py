import logging
from typing import Optional, List
from django.db import transaction
from django.contrib.auth import get_user_model
from django.db.models import Q
from .models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()

# Mapping between high-level notification modules and underlying engine/permission codes
MODULE_CODE_MAP = {
    'OPERATIONS': ['operations', 'security_ops', 'guards_staff'],
    'HR': ['hr', 'payroll', 'guards_staff'],
    'FINANCE': ['finance', 'billing', 'accounting', 'security_finance'],
    'INVENTORY': ['inventory', 'purchasing', 'store_equipment', 'vendors_purchasing'],
    'CRM': ['crm', 'sales', 'clients_contracts', 'fast_costing'],
    'SYSTEM': ['core', 'settings', 'platform'],
}

ROLE_MODULE_RESTRICTIONS = {
    'operations': ['OPERATIONS'],
    'security_ops': ['OPERATIONS'],
    'finance': ['FINANCE'],
    'accounting': ['FINANCE'],
    'cashier': ['FINANCE'],
    'hr': ['HR'],
    'hrm': ['HR'],
    'payroll': ['HR'],
    'sales': ['CRM'],
    'crm': ['CRM'],
    'inventory': ['INVENTORY'],
    'stores': ['INVENTORY'],
    'purchasing': ['INVENTORY'],
}


def user_has_module_access(user, module: str) -> bool:
    """
    Determines whether a user has permission/access to view notifications for a specific ERP module.
    Enforces strict role-based and module-based access control.
    """
    if not user or not user.is_active:
        return False

    # Superusers and company admins have full executive access across all modules
    if getattr(user, 'is_superuser', False) or (getattr(user, 'role', '') or '').lower() in ('super_admin', 'admin'):
        return True

    mod_key = (module or '').upper()
    target_codes = MODULE_CODE_MAP.get(mod_key, [mod_key.lower()])
    user_role = (getattr(user, 'role', '') or '').lower()

    # 1. Custom Access Mode: Explicitly check UserModuleAccess
    if getattr(user, 'access_mode', 'FULL_COMPANY') == 'CUSTOM':
        if hasattr(user, 'custom_module_access'):
            return user.custom_module_access.filter(
                module__code__in=target_codes,
                enabled=True
            ).exists()
        return False

    # 2. Specific Functional Role check (e.g. role='OPERATIONS', 'finance', 'hr', 'sales')
    if user_role in ROLE_MODULE_RESTRICTIONS:
        allowed = ROLE_MODULE_RESTRICTIONS[user_role]
        return mod_key in allowed

    # 3. CompanyRole check
    company_role = getattr(user, 'company_role', None)
    if company_role and company_role.permissions:
        perms = [str(p).lower() for p in company_role.permissions]
        return any(any(code in p for code in target_codes) for p in perms)

    # 4. Manager role: broad access to enabled company modules
    if user_role == 'manager':
        company_id = getattr(user, 'company_id', None)
        if company_id:
            try:
                from platform_core.models import CompanyModule
                return CompanyModule.objects.filter(
                    company_id=company_id,
                    module__code__in=target_codes,
                    enabled=True
                ).exists()
            except Exception:
                return True
        return True

    return False


def get_users_for_module(company, module: str):
    """
    Returns a queryset or list of active users in the company who have access to this module.
    """
    if not company:
        return User.objects.none()

    active_users = User.objects.filter(company=company, is_active=True)
    matching_ids = [u.id for u in active_users if user_has_module_access(u, module)]
    return User.objects.filter(id__in=matching_ids)


def create_notification(
    company,
    user,
    title: str,
    message: str,
    module: str = 'SYSTEM',
    severity: str = 'INFO',
    action_url: str = '',
    metadata: Optional[dict] = None,
    source_id: str = '',
) -> Optional[Notification]:
    """
    Creates and delivers a notification to a specific user, strictly verifying module access.
    Idempotent when source_id is provided.
    """
    if not user:
        return None

    # Resolve company
    comp = company or getattr(user, 'company', None)
    if not comp:
        return None

    # Strict Module Access Barrier: Do not deliver if user lacks module access
    if not user_has_module_access(user, module):
        return None

    module_norm = module.upper() if module else 'SYSTEM'
    severity_norm = severity.upper() if severity else 'INFO'
    meta = metadata or {}

    # Idempotency check
    if source_id:
        existing = Notification.objects.filter(
            company=comp,
            user=user,
            source_id=source_id,
            is_deleted=False
        ).first()
        if existing:
            return existing

    try:
        notif = Notification.objects.create(
            company=comp,
            user=user,
            title=title.strip(),
            message=message.strip(),
            module=module_norm,
            severity=severity_norm,
            action_url=action_url.strip(),
            metadata=meta,
            source_id=source_id.strip() if source_id else '',
            is_read=False
        )
        return notif
    except Exception as e:
        logger.error("Failed to create notification for user %s: %s", user.id, e)
        return None


def notify_module(
    company,
    module: str,
    title: str,
    message: str,
    severity: str = 'INFO',
    action_url: str = '',
    metadata: Optional[dict] = None,
    source_id: str = '',
    exclude_user=None,
) -> List[Notification]:
    """
    Dispatches a notification to all authorized users in the company for this module.
    Also ensures company administrators and superusers are kept informed.
    """
    if not company:
        return []

    target_users = get_users_for_module(company, module)
    created_notifs = []

    for usr in target_users:
        if exclude_user and usr.id == getattr(exclude_user, 'id', exclude_user):
            continue

        # Build unique per-user source_id for idempotency
        user_source_id = f"{source_id}_u{usr.id}" if source_id else ""
        notif = create_notification(
            company=company,
            user=usr,
            title=title,
            message=message,
            module=module,
            severity=severity,
            action_url=action_url,
            metadata=metadata,
            source_id=user_source_id,
        )
        if notif:
            created_notifs.append(notif)

    return created_notifs


def sync_operational_alerts(company, user=None):
    """
    Smart Operational Alerts Engine.
    Scans real company data across Operations, HR, Finance, Inventory, and CRM,
    generating high-value, actionable notifications for authorized users.
    Idempotent: uses deterministic source_ids so duplicates are never created.
    """
    if not company:
        return

    logger.info("Syncing operational alerts for company: %s", company.name)

    # 1. ── OPERATIONS ALERTS ────────────────────────────────────────────────
    try:
        from operations.models import TemporaryServiceRequest, OperationalSite
        # Active or pending Temporary Service Requests
        tsrs = TemporaryServiceRequest.objects.filter(company=company, is_deleted=False)
        for tsr in tsrs:
            client_name = tsr.crm_entity.name if tsr.crm_entity else (tsr.site_name or "Client")
            ref = tsr.reference_number or f"TSR-{str(tsr.id)[:6]}"
            start_str = tsr.start_datetime.strftime('%Y-%m-%d') if tsr.start_datetime else ""
            end_str = tsr.end_datetime.strftime('%Y-%m-%d') if tsr.end_datetime else ""
            date_range = f" ({start_str} to {end_str})" if start_str and end_str else ""

            status_label = dict(TemporaryServiceRequest.STATUS_CHOICES).get(tsr.status, tsr.status) if hasattr(TemporaryServiceRequest, 'STATUS_CHOICES') else tsr.status
            severity = 'WARNING' if tsr.status in ('PENDING', 'APPROVED') else 'INFO'

            notify_module(
                company=company,
                module='OPERATIONS',
                title=f"Temporary Service: {client_name}",
                message=f"TSR [{ref}] for {client_name} - {tsr.site_name}{date_range} is {status_label}. Verify shift attendance in Temporary Services Muster.",
                severity=severity,
                action_url='/monthly-muster',
                metadata={'tsr_id': str(tsr.id), 'site_name': tsr.site_name},
                source_id=f"op_tsr_{tsr.id}_{tsr.status}"
            )

        # Operational sites count & readiness
        sites_count = OperationalSite.objects.filter(company=company, is_deleted=False).count()
        if sites_count > 0:
            notify_module(
                company=company,
                module='OPERATIONS',
                title="Operational Duty Muster Active",
                message=f"Monthly Duty Muster Register is live with {sites_count} active operational deployment sites.",
                severity='INFO',
                action_url='/monthly-muster',
                metadata={'sites_count': sites_count},
                source_id=f"op_muster_live_{company.id}"
            )
    except Exception as e:
        logger.error("Error generating Operations alerts: %s", e)

    # 2. ── HR & WORKFORCE ALERTS ───────────────────────────────────────────
    try:
        from hrm.models import Employee
        # Restricted workforce deployments (Exclusive HR Control)
        restr_guards = Employee.objects.filter(company=company, is_restricted=True, is_deleted=False)
        for emp in restr_guards:
            full_name = f"{emp.first_name} {emp.last_name}".strip()
            code = emp.employee_code or "EMP"
            notify_module(
                company=company,
                module='HR',
                title=f"Restricted Workforce: {full_name} ({code})",
                message=f"Employee {full_name} ({code}) is placed under Exclusive HR Control with restricted location deployment rules.",
                severity='WARNING',
                action_url='/team',
                metadata={'employee_id': str(emp.id), 'code': code},
                source_id=f"hr_restricted_{emp.id}"
            )

        # Active guards strength
        active_emp_count = Employee.objects.filter(company=company, is_active=True, is_deleted=False).count()
        if active_emp_count > 0:
            notify_module(
                company=company,
                module='HR',
                title="Workforce Strength Summary",
                message=f"Total active registered personnel: {active_emp_count} security guards & staff.",
                severity='INFO',
                action_url='/team',
                metadata={'active_count': active_emp_count},
                source_id=f"hr_workforce_summary_{company.id}"
            )
    except Exception as e:
        logger.error("Error generating HR alerts: %s", e)

    # 3. ── FINANCE & BILLING ALERTS ────────────────────────────────────────
    try:
        from billing.models import ClientInvoice
        invoices = ClientInvoice.objects.filter(company=company, is_deleted=False).order_by('-invoice_date')[:5]
        for inv in invoices:
            client_name = inv.client.name if inv.client else "Client"
            inv_num = inv.invoice_number or f"INV-{str(inv.id)[:6]}"
            amount_formatted = f"PKR {inv.grand_total:,.2f}" if inv.grand_total is not None else "PKR 0.00"
            status_text = inv.status or "ISSUED"
            severity = 'WARNING' if status_text in ('OVERDUE', 'PENDING') else 'SUCCESS'

            notify_module(
                company=company,
                module='FINANCE',
                title=f"Sales Tax Invoice: {inv_num}",
                message=f"Invoice {inv_num} for {client_name} ({amount_formatted}) is {status_text}. Review or print sales tax document.",
                severity=severity,
                action_url='/accounting',
                metadata={'invoice_id': str(inv.id), 'amount': float(inv.grand_total or 0)},
                source_id=f"fin_inv_{inv.id}_{inv.status}"
            )
    except Exception as e:
        logger.error("Error generating Finance alerts: %s", e)

    # 4. ── STORES & INVENTORY ALERTS ───────────────────────────────────────
    try:
        from inventory.models import Item
        items = Item.objects.filter(company=company, is_deleted=False, is_active=True)
        for itm in items[:8]:
            # Check minimum stock
            min_stock = itm.minimum_stock_level or 0
            reorder = itm.reorder_level or 0
            code = itm.item_code or itm.sku or "ITM"
            
            # Low stock notice
            if min_stock > 0 or itm.track_inventory:
                notify_module(
                    company=company,
                    module='INVENTORY',
                    title=f"Store Stock: {itm.name}",
                    message=f"Store item [{code}] {itm.name} is tracked with minimum stock threshold {min_stock} units.",
                    severity='INFO',
                    action_url='/inventory',
                    metadata={'item_id': str(itm.id), 'item_code': code},
                    source_id=f"inv_item_{itm.id}"
                )
    except Exception as e:
        logger.error("Error generating Inventory alerts: %s", e)

    # 5. ── CLIENTS & CRM ALERTS ────────────────────────────────────────────
    try:
        from crm.models import CRMEntity
        clients_count = CRMEntity.objects.filter(company=company, is_deleted=False).count()
        if clients_count > 0:
            notify_module(
                company=company,
                module='CRM',
                title="Client & Contracts Portfolio",
                message=f"{clients_count} enterprise clients registered. Fast Costing and site deployment contracts active.",
                severity='INFO',
                action_url='/crm',
                metadata={'clients_count': clients_count},
                source_id=f"crm_portfolio_{company.id}"
            )
    except Exception as e:
        logger.error("Error generating CRM alerts: %s", e)
