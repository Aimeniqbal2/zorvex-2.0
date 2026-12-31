import logging
from django.db import transaction
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver

logger = logging.getLogger(__name__)


def _dispatch_after_commit(fn):
    """Runs notification dispatch strictly after the enclosing DB transaction commits."""
    try:
        transaction.on_commit(fn)
    except Exception:
        try:
            fn()
        except Exception as e:
            logger.debug("Notification dispatch error: %s", e)


def _snapshot_fields(sender, instance, fields):
    """Stores a lightweight dict snapshot of tracked fields before save for change/delete detection."""
    if getattr(instance, '_state', None) and instance._state.adding:
        instance._notif_prev = None
        return
    if not getattr(instance, 'pk', None):
        instance._notif_prev = None
        return
    try:
        prev = sender._base_manager.filter(pk=instance.pk).values(*fields).first()
        instance._notif_prev = prev
    except Exception:
        instance._notif_prev = None


def _changed_labels(prev, instance, field_labels):
    """Returns human-readable list of changed field labels."""
    if not prev:
        return []
    changed = []
    for field, label in field_labels.items():
        old_val = prev.get(field)
        new_val = getattr(instance, field, None)
        if str(old_val if old_val is not None else '') != str(new_val if new_val is not None else ''):
            changed.append(label)
    return changed


def _was_soft_deleted(prev, instance):
    return bool(prev and not prev.get('is_deleted', False) and getattr(instance, 'is_deleted', False))


def _emp_code(emp):
    return getattr(emp, 'display_code', None) or getattr(emp, 'employee_code', None) or 'EMP'


def _emp_name(emp):
    if not emp:
        return 'Employee'
    full = f"{getattr(emp, 'first_name', '') or ''} {getattr(emp, 'last_name', '') or ''}".strip()
    return full or str(emp)


def register_notification_signals():
    """Connects lifecycle signals across Security Industry modules for real-time notifications."""
    try:
        from .services import notify_module

        def _safe_notify(**kwargs):
            def _run():
                try:
                    notify_module(**kwargs)
                except Exception as exc:
                    logger.debug("notify_module error (%s): %s", kwargs.get('title'), exc)
            _dispatch_after_commit(_run)

        def _register_model_tracker(model, tracked_fields, dispatch_uid_prefix):
            @receiver(pre_save, sender=model, dispatch_uid=f"{dispatch_uid_prefix}_presave")
            def _pre(sender, instance, **kwargs):
                update_fields = kwargs.get('update_fields')
                if update_fields is not None:
                    uf_set = set(update_fields)
                    if not (uf_set & set(tracked_fields)):
                        instance._notif_skip = True
                        return
                instance._notif_skip = False
                _snapshot_fields(sender, instance, tracked_fields)

        # =====================================================================
        # 1. HR & WORKFORCE (Employee, Jump/OSL, F&F, Salary, Docs, Leave, Blacklist)
        # =====================================================================
        try:
            from hrm.models import (
                Employee, JumpRecord, FullAndFinalSettlement,
                EmployeeSalaryAssignment, EmployeeDocument, LeaveRequest,
                BlacklistedIndividual, Department, Designation,
            )

            EMP_TRACK = {
                'is_deleted': 'Deleted',
                'employment_status': 'Status',
                'is_active': 'Active Flag',
                'first_name': 'Name',
                'last_name': 'Last Name',
                'designation_id': 'Designation',
                'department_id': 'Department',
                'classification': 'Classification',
                'city': 'City',
                'phone': 'Phone',
                'cnic_number': 'CNIC',
                'is_restricted': 'Restricted Flag',
                'doc_charges_enabled': 'Doc Charges Flag',
                'doc_charges_amount': 'Doc Charges Amount',
                'doc_charges_month': 'Doc Charges Month',
                'previous_employee_code': 'Employee Code',
            }
            _register_model_tracker(Employee, list(EMP_TRACK.keys()), "notif_emp")

            @receiver(post_save, sender=Employee, dispatch_uid="notify_employee_saved")
            def on_employee_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                if getattr(instance, '_skip_osl_notif', False):
                    return
                name = _emp_name(instance)
                code = _emp_code(instance)
                emp_id = str(instance.id)
                comp = instance.company

                if created:
                    _safe_notify(
                        company=comp,
                        module='HR',
                        title=f"New Employee Enrolled: {name} ({code})",
                        message=f"Employee {name} ({code}) has been registered in the HR workforce directory.",
                        severity='SUCCESS',
                        action_url=f"/team?tab=EMPLOYEES&search={code}",
                        metadata={'employee_id': emp_id, 'code': code, 'event': 'CREATED'},
                        source_id=f"hr_emp_{emp_id}_created",
                    )
                    return

                prev = getattr(instance, '_notif_prev', None)
                if not prev:
                    return

                if _was_soft_deleted(prev, instance):
                    _safe_notify(
                        company=comp,
                        module='HR',
                        title=f"Employee Deleted: {name} ({code})",
                        message=f"Employee record for {name} ({code}) was removed from the active directory.",
                        severity='WARNING',
                        action_url='/team?tab=EMPLOYEES',
                        metadata={'employee_id': emp_id, 'code': code, 'event': 'DELETED'},
                    )
                    return

                old_status = prev.get('employment_status')
                new_status = instance.employment_status
                if old_status != new_status:
                    if new_status == 'OSL':
                        _safe_notify(
                            company=comp,
                            module='HR',
                            title=f"OSL Request: {name} ({code})",
                            message=f"Guard {name} ({code}) was marked OSL (previous status: {old_status}). Please review and confirm or cancel.",
                            severity='WARNING',
                            action_url=f"/team?tab=EMPLOYEES&filter=OSL&search={code}",
                            metadata={'employee_id': emp_id, 'code': code, 'event': 'OSL_REPORTED'},
                        )
                        _safe_notify(
                            company=comp,
                            module='OPERATIONS',
                            title=f"OSL Reported: {name} ({code})",
                            message=f"Guard {name} ({code}) moved to OSL review queue ({old_status} → OSL).",
                            severity='WARNING',
                            action_url=f"/employee-info?filter=OSL&search={code}",
                            metadata={'employee_id': emp_id, 'code': code, 'event': 'OSL_REPORTED'},
                        )
                    elif new_status == 'OSL_CONFIRMED':
                        _safe_notify(
                            company=comp,
                            module='HR',
                            title=f"OSL Confirmed: {name} ({code})",
                            message=f"Guard {name} ({code}) OSL was confirmed and marked Inactive.",
                            severity='CRITICAL',
                            action_url=f"/team?tab=EMPLOYEES&search={code}",
                            metadata={'employee_id': emp_id, 'code': code, 'event': 'OSL_CONFIRMED'},
                        )
                        _safe_notify(
                            company=comp,
                            module='OPERATIONS',
                            title=f"OSL Confirmed: {name} ({code})",
                            message=f"Guard {name} ({code}) is now OSL Confirmed (Inactive). Site deployments relieved.",
                            severity='CRITICAL',
                            action_url=f"/employee-info?search={code}",
                            metadata={'employee_id': emp_id, 'code': code, 'event': 'OSL_CONFIRMED'},
                        )
                        _safe_notify(
                            company=comp,
                            module='FINANCE',
                            title=f"Guard OSL Confirmed (Check Holds): {name} ({code})",
                            message=f"Guard {name} ({code}) OSL confirmed. Remaining unpaid salaries placed on Hold.",
                            severity='WARNING',
                            action_url='/accounting?tab=payroll',
                            metadata={'employee_id': emp_id, 'code': code, 'event': 'OSL_CONFIRMED'},
                        )
                    elif new_status in ('TERMINATED', 'RESIGNED', 'SUSPENDED', 'DISCHARGED', 'INACTIVE', 'JUMP'):
                        sev = 'CRITICAL' if new_status in ('TERMINATED', 'SUSPENDED') else 'WARNING'
                        for mod, url in (
                            ('HR', f"/team?tab=EMPLOYEES&search={code}"),
                            ('OPERATIONS', f"/employee-info?search={code}"),
                            ('FINANCE', '/accounting?tab=payroll'),
                        ):
                            _safe_notify(
                                company=comp,
                                module=mod,
                                title=f"Employee Status → {new_status}: {name} ({code})",
                                message=f"{name} ({code}) status changed from {old_status} to {new_status}.",
                                severity=sev,
                                action_url=url,
                                metadata={'employee_id': emp_id, 'code': code, 'old_status': old_status, 'new_status': new_status},
                            )
                    elif new_status == 'ACTIVE' and old_status in ('OSL', 'JUMP', 'INACTIVE', 'SUSPENDED', 'RESIGNED', 'TERMINATED', 'DISCHARGED', 'OSL_CONFIRMED'):
                        for mod, url in (
                            ('HR', f"/team?tab=EMPLOYEES&search={code}"),
                            ('OPERATIONS', f"/employee-info?search={code}"),
                        ):
                            _safe_notify(
                                company=comp,
                                module=mod,
                                title=f"Employee Restored ACTIVE: {name} ({code})",
                                message=f"{name} ({code}) status changed from {old_status} back to ACTIVE.",
                                severity='SUCCESS',
                                action_url=url,
                                metadata={'employee_id': emp_id, 'code': code, 'old_status': old_status, 'new_status': new_status},
                            )
                    return

                changed = _changed_labels(prev, instance, EMP_TRACK)
                if changed:
                    _safe_notify(
                        company=comp,
                        module='HR',
                        title=f"Employee Updated: {name} ({code})",
                        message=f"Updated {', '.join(changed[:6])} for {name} ({code}).",
                        severity='INFO',
                        action_url=f"/team?tab=EMPLOYEES&search={code}",
                        metadata={'employee_id': emp_id, 'code': code, 'changed_fields': changed},
                    )

            @receiver(post_delete, sender=Employee, dispatch_uid="notify_employee_deleted")
            def on_employee_deleted(sender, instance, **kwargs):
                if instance.company_id:
                    name = _emp_name(instance)
                    code = _emp_code(instance)
                    _safe_notify(
                        company=instance.company,
                        module='HR',
                        title=f"Employee Deleted: {name} ({code})",
                        message=f"Employee {name} ({code}) was permanently deleted.",
                        severity='WARNING',
                        action_url='/team?tab=EMPLOYEES',
                        metadata={'code': code, 'event': 'DELETED'},
                    )

            # Full & Final Settlement
            FNF_TRACK = ['is_deleted', 'status', 'net_salary']
            _register_model_tracker(FullAndFinalSettlement, FNF_TRACK, "notif_fnf")

            @receiver(post_save, sender=FullAndFinalSettlement, dispatch_uid="notify_fnf_saved")
            def on_fnf_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                num = instance.settlement_number or 'F&F'
                name = instance.employee_name or _emp_name(instance.employee)
                code = instance.employee_code or ''
                amt = f"PKR {instance.net_salary:,.0f}" if instance.net_salary is not None else "PKR 0"
                if created:
                    action_lbl = "Completed"
                    sev = 'SUCCESS'
                elif _was_soft_deleted(prev, instance):
                    action_lbl = "Deleted"
                    sev = 'WARNING'
                else:
                    action_lbl = f"Updated ({instance.status})"
                    sev = 'INFO'
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=f"Full & Final {action_lbl}: {name} ({code})",
                    message=f"F&F Settlement {num} for {name} (Net: {amt}) — {action_lbl}.",
                    severity=sev,
                    action_url='/team?tab=FULL_AND_FINAL',
                    metadata={'fnf_id': str(instance.id)},
                )
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Full & Final {action_lbl}: {name} ({code})",
                    message=f"F&F Settlement {num} for {name} (Net: {amt}) — {action_lbl}. Review payout records.",
                    severity=sev,
                    action_url='/accounting?tab=payroll',
                    metadata={'fnf_id': str(instance.id)},
                )

            # Salary Assignment
            SA_TRACK = ['is_deleted', 'base_salary', 'daily_rate', 'effective_from', 'status']
            _register_model_tracker(EmployeeSalaryAssignment, SA_TRACK, "notif_sa")

            @receiver(post_save, sender=EmployeeSalaryAssignment, dispatch_uid="notify_salary_assignment_saved")
            def on_salary_assignment_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                code = _emp_code(instance.employee)
                verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                for mod, url in (('HR', f"/team?tab=EMPLOYEES&search={code}"), ('FINANCE', '/accounting?tab=payroll')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Salary Package {verb}: {name} ({code})",
                        message=f"Compensation for {name} ({code}) {verb.lower()} — Base: PKR {instance.base_salary:,.0f} (Effective: {instance.effective_from or 'N/A'}).",
                        severity='WARNING' if verb == 'Deleted' else 'INFO',
                        action_url=url,
                        metadata={'employee_id': str(instance.employee_id)},
                    )

            # Employee Document
            ED_TRACK = ['is_deleted', 'verification_status', 'document_type', 'document_number']
            _register_model_tracker(EmployeeDocument, ED_TRACK, "notif_empdoc")

            @receiver(post_save, sender=EmployeeDocument, dispatch_uid="notify_emp_doc_saved")
            def on_emp_doc_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                code = _emp_code(instance.employee)
                verb = 'Uploaded' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=f"Document {verb}: {instance.document_type} — {name}",
                    message=f"{instance.document_type} for {name} ({code}) was {verb.lower()}.",
                    severity='WARNING' if verb == 'Deleted' else 'INFO',
                    action_url=f"/team?tab=EMPLOYEES&search={code}",
                    metadata={'employee_id': str(instance.employee_id), 'document_id': str(instance.id)},
                )

            # Leave Request
            LR_TRACK = ['is_deleted', 'status', 'start_date', 'end_date']
            _register_model_tracker(LeaveRequest, LR_TRACK, "notif_leave")

            @receiver(post_save, sender=LeaveRequest, dispatch_uid="notify_leave_saved")
            def on_leave_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                st = instance.status or 'PENDING'
                if created:
                    title = f"New Leave Request: {name}"
                    msg = f"Leave request for {name} ({instance.start_date} to {instance.end_date}) submitted [{st}]."
                    sev = 'WARNING'
                elif _was_soft_deleted(prev, instance):
                    title = f"Leave Request Deleted: {name}"
                    msg = f"Leave request for {name} ({instance.start_date} to {instance.end_date}) was deleted."
                    sev = 'WARNING'
                else:
                    title = f"Leave Request {st}: {name}"
                    msg = f"Leave request for {name} ({instance.start_date} to {instance.end_date}) updated to {st}."
                    sev = 'SUCCESS' if st == 'APPROVED' else ('CRITICAL' if st == 'REJECTED' else 'INFO')
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/team?tab=LEAVE',
                    metadata={'leave_request_id': str(instance.id)},
                )

            # Blacklist
            BL_TRACK = ['is_deleted', 'is_active_blacklist', 'reason']
            _register_model_tracker(BlacklistedIndividual, BL_TRACK, "notif_blacklist")

            @receiver(post_save, sender=BlacklistedIndividual, dispatch_uid="notify_blacklist_saved")
            def on_blacklist_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                if created:
                    title = f"Individual Blacklisted: {instance.full_name}"
                    msg = f"{instance.full_name} (CNIC: {instance.cnic_number or 'N/A'}) added to Enterprise Blacklist. Reason: {instance.reason or 'Policy'}"
                    sev = 'CRITICAL'
                elif _was_soft_deleted(prev, instance) or (prev and prev.get('is_active_blacklist') and not instance.is_active_blacklist):
                    title = f"Removed from Blacklist: {instance.full_name}"
                    msg = f"{instance.full_name} (CNIC: {instance.cnic_number or 'N/A'}) has been delisted."
                    sev = 'WARNING'
                else:
                    return
                for mod, url in (('HR', '/team?tab=EMPLOYEES'), ('OPERATIONS', '/employee-info')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=title,
                        message=msg,
                        severity=sev,
                        action_url=url,
                        metadata={'blacklist_id': str(instance.id)},
                    )

            # Departments & Designations
            for model_cls, label, tab in ((Department, 'Department', 'DEPARTMENTS'), (Designation, 'Designation', 'DESIGNATIONS')):
                _register_model_tracker(model_cls, ['is_deleted', 'name'], f"notif_{tab.lower()}")

                def _make_org_handler(lbl, t):
                    def _handler(sender, instance, created, **kwargs):
                        if not instance.company_id or getattr(instance, '_notif_skip', False):
                            return
                        prev = getattr(instance, '_notif_prev', None)
                        verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                        _safe_notify(
                            company=instance.company,
                            module='HR',
                            title=f"{lbl} {verb}: {instance.name}",
                            message=f"{lbl} '{instance.name}' was {verb.lower()} in HR setup.",
                            severity='WARNING' if verb == 'Deleted' else 'INFO',
                            action_url=f"/team?tab={t}",
                        )
                    return _handler

                post_save.connect(_make_org_handler(label, tab), sender=model_cls, weak=False, dispatch_uid=f"notify_{tab.lower()}_saved")

            # JumpRecord safety net (when created/updated outside LifecycleService)
            JR_TRACK = ['is_deleted', 'status', 'resolution_type']
            _register_model_tracker(JumpRecord, JR_TRACK, "notif_jumprec")

            @receiver(post_save, sender=JumpRecord, dispatch_uid="notify_jump_record_saved")
            def on_jump_record_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                if getattr(instance, '_skip_osl_notif', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                if not created and prev and prev.get('status') == instance.status and not _was_soft_deleted(prev, instance):
                    return
                name = _emp_name(instance.employee)
                code = _emp_code(instance.employee)
                dept = getattr(instance, 'reported_by_department', '') or 'Operations'
                if created:
                    title = f"OSL / Absentee Case: {name} ({code})"
                    msg = f"{dept} logged an OSL/Jump record for {name} ({code}). Reason: {instance.reason or 'Unexcused absence'}."
                    sev = 'WARNING'
                elif _was_soft_deleted(prev, instance):
                    title = f"OSL Record Deleted: {name} ({code})"
                    msg = f"OSL/Jump record for {name} ({code}) was deleted."
                    sev = 'INFO'
                else:
                    res = instance.resolution_type or instance.status
                    title = f"OSL Case Updated ({res}): {name} ({code})"
                    msg = f"OSL/Jump case for {name} ({code}) resolved/updated as {res}."
                    sev = 'SUCCESS' if res in ('CANCELLED', 'RESTORED', 'REINSTATED') else 'WARNING'
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url=f"/team?tab=EMPLOYEES&filter=OSL&search={code}",
                    metadata={'employee_id': str(instance.employee_id), 'jump_record_id': str(instance.id)},
                    source_id=f"hr_jr_{instance.id}_{instance.status}_{instance.resolution_type or ''}" if not created else '',
                )
        except Exception as e:
            logger.error("Failed to register HR notification signals: %s", e)

        # =====================================================================
        # 2. OPERATIONS (Sites, Contracts, Deployments, TSR, Incidents, Equip, Add/Ded)
        # =====================================================================
        try:
            from operations.models import (
                OperationalSite, ServiceContract, Deployment,
                TemporaryServiceRequest, IncidentReport,
                EquipmentIssue, EquipmentIncident,
                PayrollAddition, PayrollDeduction,
            )

            _register_model_tracker(OperationalSite, ['is_deleted', 'name', 'is_active'], "notif_site")

            @receiver(post_save, sender=OperationalSite, dispatch_uid="notify_site_saved")
            def on_site_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else ('Deactivated' if (prev and prev.get('is_active') and not instance.is_active) else 'Updated'))
                for mod, url in (('OPERATIONS', '/security-ops?tab=sites'), ('CRM', '/crm?tab=customers')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Site {verb}: {instance.name}",
                        message=f"Operational site '{instance.name}' was {verb.lower()}.",
                        severity='WARNING' if verb in ('Deleted', 'Deactivated') else 'INFO',
                        action_url=url,
                        metadata={'site_id': str(instance.id)},
                    )

            _register_model_tracker(ServiceContract, ['is_deleted', 'status', 'contract_code', 'end_date'], "notif_sc")

            @receiver(post_save, sender=ServiceContract, dispatch_uid="notify_service_contract_saved")
            def on_service_contract_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                for mod, url in (('OPERATIONS', '/security-ops?tab=sites'), ('CRM', '/crm?tab=requirements')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Contract {verb}: {instance.contract_code}",
                        message=f"Service contract {instance.contract_code} was {verb.lower()}.",
                        severity='WARNING' if verb in ('Deleted', 'Updated (TERMINATED)', 'Updated (SUSPENDED)') else 'INFO',
                        action_url=url,
                        metadata={'contract_id': str(instance.id)},
                    )

            _register_model_tracker(Deployment, ['is_deleted', 'status', 'site_id', 'post_id', 'location_monthly_salary'], "notif_dep")

            @receiver(post_save, sender=Deployment, dispatch_uid="notify_deployment_saved")
            def on_deployment_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                code = _emp_code(instance.employee)
                site_name = instance.site.name if instance.site else 'Site'
                if created:
                    title = f"Guard Deployed: {name} → {site_name}"
                    msg = f"{name} ({code}) deployed to {site_name} effective {instance.start_date}."
                    sev = 'SUCCESS'
                elif _was_soft_deleted(prev, instance):
                    title = f"Deployment Deleted: {name} @ {site_name}"
                    msg = f"Deployment record for {name} ({code}) at {site_name} was deleted."
                    sev = 'WARNING'
                elif prev and prev.get('status') != instance.status:
                    title = f"Deployment {instance.status}: {name} @ {site_name}"
                    msg = f"{name} ({code}) deployment at {site_name} changed to {instance.status}."
                    sev = 'WARNING' if instance.status in ('RELIEVED', 'SUSPENDED') else 'INFO'
                else:
                    title = f"Deployment Updated: {name} @ {site_name}"
                    msg = f"Deployment details updated for {name} ({code}) at {site_name}."
                    sev = 'INFO'
                _safe_notify(
                    company=instance.company,
                    module='OPERATIONS',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/security-ops?tab=deployments',
                    metadata={'deployment_id': str(instance.id), 'employee_id': str(instance.employee_id)},
                )
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url=f"/team?tab=EMPLOYEES&search={code}",
                    metadata={'deployment_id': str(instance.id), 'employee_id': str(instance.employee_id)},
                )

            TSR_TRACK = ['is_deleted', 'status', 'site_name', 'start_datetime', 'end_datetime', 'grand_total']
            _register_model_tracker(TemporaryServiceRequest, TSR_TRACK, "notif_tsr")

            @receiver(post_save, sender=TemporaryServiceRequest, dispatch_uid="notify_tsr_saved")
            def on_tsr_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                client_name = instance.crm_entity.name if instance.crm_entity else (instance.site_name or "Client")
                ref = instance.reference_number or f"TSR-{str(instance.id)[:6]}"
                if created:
                    title = f"New Temporary Service: {client_name}"
                    msg = f"TSR [{ref}] created for {client_name} — {instance.site_name}."
                    sev = 'INFO'
                elif _was_soft_deleted(prev, instance):
                    title = f"Temporary Service Deleted: {client_name}"
                    msg = f"TSR [{ref}] for {client_name} — {instance.site_name} was deleted."
                    sev = 'WARNING'
                elif prev and prev.get('status') != instance.status:
                    title = f"TSR {instance.status}: {client_name}"
                    msg = f"TSR [{ref}] for {client_name} changed from {prev.get('status')} to {instance.status}."
                    sev = 'SUCCESS' if instance.status in ('COMPLETED', 'APPROVED', 'CONFIRMED') else ('WARNING' if instance.status == 'CANCELLED' else 'INFO')
                    if instance.status == 'COMPLETED':
                        _safe_notify(
                            company=instance.company,
                            module='FINANCE',
                            title=f"Temp Service Completed (Invoice): {client_name}",
                            message=f"TSR [{ref}] completed for {client_name}. Check auto-generated invoice in Finance.",
                            severity='SUCCESS',
                            action_url='/accounting?tab=invoicing&sub=INVOICES',
                            metadata={'tsr_id': str(instance.id)},
                        )
                else:
                    title = f"Temporary Service Updated: {client_name}"
                    msg = f"TSR [{ref}] for {client_name} — {instance.site_name} was updated."
                    sev = 'INFO'
                _safe_notify(
                    company=instance.company,
                    module='OPERATIONS',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/monthly-muster',
                    metadata={'tsr_id': str(instance.id)},
                )
                _safe_notify(
                    company=instance.company,
                    module='CRM',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/crm?tab=temp_services',
                    metadata={'tsr_id': str(instance.id)},
                )

            _register_model_tracker(IncidentReport, ['is_deleted', 'status', 'severity', 'title'], "notif_inc")

            @receiver(post_save, sender=IncidentReport, dispatch_uid="notify_incident_saved")
            def on_incident_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Reported' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                sev = 'CRITICAL' if instance.severity == 'CRITICAL' else ('WARNING' if instance.severity == 'HIGH' else 'INFO')
                _safe_notify(
                    company=instance.company,
                    module='OPERATIONS',
                    title=f"Incident {verb}: {instance.incident_number or ''} — {instance.title}",
                    message=f"Site: {instance.site.name if instance.site else 'N/A'} | Severity: {instance.severity} | Status: {instance.status}.",
                    severity=sev,
                    action_url='/security-ops?tab=incidents',
                    metadata={'incident_id': str(instance.id)},
                )

            # Equipment Issue / Return (Store + Operations)
            _register_model_tracker(EquipmentIssue, ['is_deleted', 'status', 'quantity', 'return_condition'], "notif_eqissue")

            @receiver(post_save, sender=EquipmentIssue, dispatch_uid="notify_equipment_issue_saved")
            def on_equipment_issue_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                item_name = instance.item.name if instance.item else 'Equipment'
                target = _emp_name(instance.employee) if instance.employee_id else (instance.site.name if instance.site_id else 'Custody')
                if created:
                    title = f"Equipment Issued: {item_name} → {target}"
                    msg = f"Qty {instance.quantity} of '{item_name}' issued to {target}."
                    sev = 'INFO'
                elif _was_soft_deleted(prev, instance):
                    title = f"Equipment Issue Deleted: {item_name}"
                    msg = f"Issue record for '{item_name}' ({target}) was deleted."
                    sev = 'WARNING'
                elif prev and prev.get('status') != instance.status:
                    title = f"Equipment {instance.status}: {item_name} ({target})"
                    msg = f"'{item_name}' custody for {target} changed to {instance.status}."
                    sev = 'SUCCESS' if instance.status == 'RETURNED' else 'WARNING'
                else:
                    title = f"Equipment Custody Updated: {item_name}"
                    msg = f"Issue record for '{item_name}' ({target}) was updated."
                    sev = 'INFO'
                for mod, url in (('INVENTORY', '/inventory?tab=custody'), ('OPERATIONS', '/inventory?tab=custody')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=title,
                        message=msg,
                        severity=sev,
                        action_url=url,
                        metadata={'equipment_issue_id': str(instance.id)},
                    )

            _register_model_tracker(EquipmentIncident, ['is_deleted', 'status', 'incident_type'], "notif_eqinc")

            @receiver(post_save, sender=EquipmentIncident, dispatch_uid="notify_equipment_incident_saved")
            def on_equipment_incident_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                item_name = instance.item.name if instance.item else 'Item'
                verb = 'Reported' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                for mod in ('INVENTORY', 'OPERATIONS'):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Store Incident {verb}: {item_name}",
                        message=f"{instance.incident_type} incident for '{item_name}' (Qty: {instance.quantity}) — {instance.status}.",
                        severity='WARNING',
                        action_url='/inventory?tab=transfers_incidents',
                        metadata={'equipment_incident_id': str(instance.id)},
                    )

            # Payroll Additions & Deductions
            for model_cls, lbl, uid in ((PayrollAddition, 'Payroll Addition', 'padd'), (PayrollDeduction, 'Payroll Deduction', 'pded')):
                _register_model_tracker(model_cls, ['is_deleted', 'amount', 'is_approved', 'is_active'], f"notif_{uid}")

                def _make_pad_handler(label):
                    def _h(sender, instance, created, **kwargs):
                        if not instance.company_id or getattr(instance, '_notif_skip', False):
                            return
                        prev = getattr(instance, '_notif_prev', None)
                        name = _emp_name(instance.employee)
                        verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                        for mod, url in (('FINANCE', '/accounting?tab=payroll'), ('OPERATIONS', '/monthly-muster')):
                            _safe_notify(
                                company=instance.company,
                                module=mod,
                                title=f"{label} {verb}: {name}",
                                message=f"{label} '{instance.name}' (PKR {instance.amount:,.0f}) for {name} was {verb.lower()}.",
                                severity='WARNING' if verb == 'Deleted' else 'INFO',
                                action_url=url,
                            )
                    return _h

                post_save.connect(_make_pad_handler(lbl), sender=model_cls, weak=False, dispatch_uid=f"notify_{uid}_saved")
        except Exception as e:
            logger.error("Failed to register Operations notification signals: %s", e)

        # =====================================================================
        # 3. CLIENTS & SECURITY CRM
        # =====================================================================
        try:
            from crm.models import CRMEntity
            from security_crm.models import SecurityProposal, ClientLocation, ProposalVersion

            _register_model_tracker(CRMEntity, ['is_deleted', 'name', 'entity_type'], "notif_crm")

            @receiver(post_save, sender=CRMEntity, dispatch_uid="notify_crm_entity_saved")
            def on_crm_entity_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                _safe_notify(
                    company=instance.company,
                    module='CRM',
                    title=f"Client {verb}: {instance.name}",
                    message=f"Client account '{instance.name}' was {verb.lower()} in CRM.",
                    severity='SUCCESS' if created else ('WARNING' if verb == 'Deleted' else 'INFO'),
                    action_url='/crm?tab=customers',
                    metadata={'client_id': str(instance.id)},
                )

            _register_model_tracker(SecurityProposal, ['is_deleted', 'status', 'title'], "notif_secprop")

            @receiver(post_save, sender=SecurityProposal, dispatch_uid="notify_sec_proposal_saved")
            def on_sec_proposal_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                _safe_notify(
                    company=instance.company,
                    module='CRM',
                    title=f"Proposal {verb}: {instance.proposal_number or instance.title}",
                    message=f"Proposal '{instance.title}' for {instance.customer.name if instance.customer else 'Client'} — {verb}.",
                    severity='SUCCESS' if instance.status in ('APPROVED', 'SIGNED', 'ACTIVE') else ('WARNING' if verb == 'Deleted' else 'INFO'),
                    action_url='/crm?tab=requirements',
                    metadata={'proposal_id': str(instance.id)},
                )

            CL_TRACK = ['is_deleted', 'name', 'is_active', 'food_allowance', 'eobi_enabled', 'sessi_enabled', 'admin_charges_enabled', 'insurance_enabled']
            _register_model_tracker(ClientLocation, CL_TRACK, "notif_cliloc")

            @receiver(post_save, sender=ClientLocation, dispatch_uid="notify_client_location_saved")
            def on_client_location_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                cust = instance.customer.name if instance.customer else 'Client'
                for mod, url in (('CRM', '/fast-costing'), ('FINANCE', '/accounting?tab=invoicing&sub=CONFIG')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Client Location {verb}: {instance.name}",
                        message=f"Location '{instance.name}' ({cust}) was {verb.lower()}. Costing/billing rules synced.",
                        severity='WARNING' if verb == 'Deleted' else 'INFO',
                        action_url=url,
                        metadata={'location_id': str(instance.id)},
                    )

            _register_model_tracker(ProposalVersion, ['is_deleted', 'status', 'overhead_per_guard', 'service_charges_per_guard', 'sales_tax_basis', 'withholding_tax_rate'], "notif_propver")

            @receiver(post_save, sender=ProposalVersion, dispatch_uid="notify_proposal_version_saved")
            def on_proposal_version_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                if not created and not _was_soft_deleted(prev, instance) and prev and not _changed_labels(prev, instance, {'status': 'Status', 'overhead_per_guard': 'Overhead', 'service_charges_per_guard': 'Service Charges', 'sales_tax_basis': 'Tax Basis', 'withholding_tax_rate': 'WHT Rate'}):
                    return
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Costing Updated')
                prop_num = instance.proposal.proposal_number if instance.proposal else 'Proposal'
                _safe_notify(
                    company=instance.company,
                    module='CRM',
                    title=f"Costing {verb}: {prop_num} v{instance.version_number}",
                    message=f"Proposal {prop_num} version {instance.version_number} — {verb}.",
                    severity='INFO',
                    action_url='/fast-costing',
                    metadata={'proposal_version_id': str(instance.id)},
                )
        except Exception as e:
            logger.error("Failed to register CRM notification signals: %s", e)

        # =====================================================================
        # 4. FINANCE & BILLING
        # =====================================================================
        try:
            from billing.models import ClientInvoice, ClientReceipt, ClientBillingConfiguration
            from finance.models import (
                SalarySheet, StaffSalarySheet, SalaryHold,
                AdvanceSheet, EmployeeAdvance, Expense,
            )

            _register_model_tracker(ClientInvoice, ['is_deleted', 'status', 'grand_total', 'paid_amount'], "notif_cinv")

            @receiver(post_save, sender=ClientInvoice, dispatch_uid="notify_client_invoice_created")
            def on_client_invoice_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                client_name = instance.client.name if instance.client else "Client"
                inv_num = instance.invoice_number or f"INV-{str(instance.id)[:6]}"
                amount = f"PKR {instance.grand_total:,.0f}" if instance.grand_total is not None else "PKR 0"
                if created:
                    title = f"New Invoice Generated: {inv_num}"
                    msg = f"Invoice {inv_num} for {client_name} ({amount}) has been generated."
                    sev = 'SUCCESS'
                elif _was_soft_deleted(prev, instance):
                    title = f"Invoice Deleted: {inv_num}"
                    msg = f"Invoice {inv_num} for {client_name} ({amount}) was deleted."
                    sev = 'WARNING'
                elif prev and prev.get('status') != instance.status:
                    title = f"Invoice {instance.status}: {inv_num}"
                    msg = f"Invoice {inv_num} for {client_name} ({amount}) changed from {prev.get('status')} to {instance.status}."
                    sev = 'SUCCESS' if instance.status in ('APPROVED', 'PAID', 'ISSUED', 'POSTED') else 'WARNING'
                else:
                    title = f"Invoice Updated: {inv_num}"
                    msg = f"Invoice {inv_num} for {client_name} ({amount}) was updated."
                    sev = 'INFO'
                url = '/accounting?tab=recovery' if instance.status in ('APPROVED', 'ISSUED', 'POSTED', 'PARTIALLY_PAID', 'OVERDUE') else '/accounting?tab=invoicing&sub=INVOICES'
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url=url,
                    metadata={'invoice_id': str(instance.id), 'amount': float(instance.grand_total or 0)},
                )

            _register_model_tracker(ClientReceipt, ['is_deleted', 'status', 'amount'], "notif_crec")

            @receiver(post_save, sender=ClientReceipt, dispatch_uid="notify_client_receipt_saved")
            def on_client_receipt_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                client_name = instance.client.name if instance.client else 'Client'
                rec_num = instance.receipt_number or 'Receipt'
                verb = 'Recorded' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Payment Receipt {verb}: {rec_num}",
                    message=f"{client_name} — PKR {instance.amount:,.0f} [{instance.status}].",
                    severity='SUCCESS' if instance.status == 'POSTED' else ('WARNING' if verb == 'Deleted' or instance.status == 'REVERSED' else 'INFO'),
                    action_url='/accounting?tab=recovery',
                    metadata={'receipt_id': str(instance.id)},
                )

            _register_model_tracker(ClientBillingConfiguration, ['is_deleted', 'billing_method', 'invoice_mode', 'grouping_mode'], "notif_cbc")

            @receiver(post_save, sender=ClientBillingConfiguration, dispatch_uid="notify_billing_config_saved")
            def on_billing_config_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                client_name = instance.client.name if instance.client else 'Client'
                verb = 'Configured' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Billing Config {verb}: {client_name}",
                    message=f"{client_name} billing set to {instance.billing_method} / {instance.invoice_mode} / {instance.grouping_mode}.",
                    severity='INFO',
                    action_url='/accounting?tab=invoicing&sub=CONFIG',
                )

            _register_model_tracker(SalarySheet, ['is_deleted', 'status', 'total_net_payable', 'total_paid'], "notif_ss")

            @receiver(post_save, sender=SalarySheet, dispatch_uid="notify_salary_sheet_saved")
            def on_salary_sheet_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Generated' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Salary Sheet {verb}: {instance.sheet_number or instance.month}",
                    message=f"Month {instance.month} • {instance.total_employees} employees • Net PKR {instance.total_net_payable:,.0f}.",
                    severity='SUCCESS' if verb in ('Generated', 'Updated (PAID)') else ('WARNING' if verb == 'Deleted' else 'INFO'),
                    action_url='/accounting?tab=payroll',
                    metadata={'salary_sheet_id': str(instance.id)},
                )

            _register_model_tracker(StaffSalarySheet, ['is_deleted', 'status', 'sent_to_finance', 'total_net_payable'], "notif_sss")

            @receiver(post_save, sender=StaffSalarySheet, dispatch_uid="notify_staff_salary_sheet_saved")
            def on_staff_salary_sheet_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                for mod, url in (('HR', '/team?tab=STAFF_SALARY_SHEET'), ('FINANCE', '/accounting?tab=payroll')):
                    _safe_notify(
                        company=instance.company,
                        module=mod,
                        title=f"Indirect Staff Salary Sheet {verb}: {instance.month}",
                        message=f"{instance.sheet_number or instance.month} ({instance.total_employees} staff, Net PKR {instance.total_net_payable:,.0f}) — {verb}.",
                        severity='SUCCESS' if instance.status in ('FINALIZED', 'PAID') else ('WARNING' if verb == 'Deleted' else 'INFO'),
                        action_url=url,
                        metadata={'staff_salary_sheet_id': str(instance.id)},
                    )

            _register_model_tracker(SalaryHold, ['is_deleted', 'status', 'held_amount'], "notif_shold")

            @receiver(post_save, sender=SalaryHold, dispatch_uid="notify_salary_hold_saved")
            def on_salary_hold_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                code = _emp_code(instance.employee)
                if created or (prev and prev.get('status') != 'HELD' and instance.status == 'HELD'):
                    title = f"Salary Placed ON HOLD: {name} ({code})"
                    msg = f"{instance.billing_month} salary for {name} ({code}) placed on HOLD. Reason: {instance.reason or 'Finance Hold'}."
                    sev = 'WARNING'
                elif _was_soft_deleted(prev, instance) or (prev and prev.get('status') == 'HELD' and instance.status == 'RELEASED'):
                    title = f"Salary Hold Released: {name} ({code})"
                    msg = f"{instance.billing_month} salary for {name} ({code}) has been UNHELD."
                    sev = 'SUCCESS'
                else:
                    return
                _safe_notify(
                    company=instance.company,
                    module='HR',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/team?tab=HOLD_SALARIES',
                    metadata={'employee_id': str(instance.employee_id), 'hold_id': str(instance.id)},
                )
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=title,
                    message=msg,
                    severity=sev,
                    action_url='/accounting?tab=payroll',
                    metadata={'employee_id': str(instance.employee_id), 'hold_id': str(instance.id)},
                )

            _register_model_tracker(AdvanceSheet, ['is_deleted', 'status', 'total_requested_amount', 'total_paid_amount'], "notif_advs")

            @receiver(post_save, sender=AdvanceSheet, dispatch_uid="notify_advance_sheet_saved")
            def on_advance_sheet_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                is_indirect = instance.sheet_scope == 'INDIRECT'
                scope_lbl = 'Indirect Staff (HR)' if is_indirect else 'Direct Staff (Ops)'
                verb = 'Submitted' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                sev = 'WARNING' if (created or verb == 'Deleted') else ('SUCCESS' if instance.status == 'PROCESSED' else 'INFO')
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Advance Sheet {verb}: {instance.sheet_number or instance.month}",
                    message=f"{scope_lbl} • {instance.total_employees} emp • PKR {instance.total_requested_amount:,.0f}.",
                    severity=sev,
                    action_url='/accounting?tab=advance_sheets',
                    metadata={'advance_sheet_id': str(instance.id)},
                )
                src_mod = 'HR' if is_indirect else 'OPERATIONS'
                src_url = '/team?tab=ADVANCE_SHEETS' if is_indirect else '/security-ops?tab=advance_sheets'
                _safe_notify(
                    company=instance.company,
                    module=src_mod,
                    title=f"Advance Sheet {verb}: {instance.sheet_number or instance.month}",
                    message=f"{scope_lbl} • {instance.total_employees} emp • PKR {instance.total_requested_amount:,.0f}.",
                    severity=sev,
                    action_url=src_url,
                    metadata={'advance_sheet_id': str(instance.id)},
                )

            _register_model_tracker(EmployeeAdvance, ['is_deleted', 'status', 'amount'], "notif_eadv")

            @receiver(post_save, sender=EmployeeAdvance, dispatch_uid="notify_emp_advance_saved")
            def on_emp_advance_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                name = _emp_name(instance.employee)
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Employee Advance {verb}: {name}",
                    message=f"{instance.advance_number or 'ADV'} — PKR {instance.amount:,.0f} [{instance.status}].",
                    severity='SUCCESS' if instance.status == 'PAID' else ('WARNING' if verb == 'Deleted' or instance.status == 'REJECTED' else 'INFO'),
                    action_url='/accounting?tab=advance_sheets',
                )

            _register_model_tracker(Expense, ['is_deleted', 'status', 'payment_status', 'total_amount'], "notif_exp")

            @receiver(post_save, sender=Expense, dispatch_uid="notify_expense_saved")
            def on_expense_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Recorded' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                _safe_notify(
                    company=instance.company,
                    module='FINANCE',
                    title=f"Expense {verb}: {instance.expense_number or instance.title}",
                    message=f"'{instance.title}' — PKR {instance.total_amount:,.0f} [{instance.status}].",
                    severity='WARNING' if verb == 'Deleted' or instance.status in ('REJECTED', 'REVERSED') else ('SUCCESS' if instance.status == 'PAID' else 'INFO'),
                    action_url='/accounting?tab=profitability&sub=EXPENSES',
                )

            try:
                from finance.models import FinancialVoucher, BankAccount
                _register_model_tracker(FinancialVoucher, ['is_deleted', 'status', 'total_amount'], "notif_fv")

                @receiver(post_save, sender=FinancialVoucher, dispatch_uid="notify_voucher_saved")
                def on_voucher_saved(sender, instance, created, **kwargs):
                    if not instance.company_id or getattr(instance, '_notif_skip', False):
                        return
                    prev = getattr(instance, '_notif_prev', None)
                    verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                    _safe_notify(
                        company=instance.company,
                        module='FINANCE',
                        title=f"Voucher {verb}: {instance.voucher_number or ''}",
                        message=f"Voucher {instance.voucher_number or ''} (PKR {getattr(instance, 'total_amount', 0) or 0:,.0f}) — {verb}.",
                        severity='WARNING' if verb == 'Deleted' else 'INFO',
                        action_url='/accounting?tab=vouchers_treasury&sub=VOUCHERS',
                    )

                _register_model_tracker(BankAccount, ['is_deleted', 'account_title', 'is_active'], "notif_bank")

                @receiver(post_save, sender=BankAccount, dispatch_uid="notify_bank_account_saved")
                def on_bank_account_saved(sender, instance, created, **kwargs):
                    if not instance.company_id or getattr(instance, '_notif_skip', False):
                        return
                    prev = getattr(instance, '_notif_prev', None)
                    verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                    _safe_notify(
                        company=instance.company,
                        module='FINANCE',
                        title=f"Treasury Account {verb}: {instance.account_title}",
                        message=f"Bank/Treasury account '{instance.account_title}' was {verb.lower()}.",
                        severity='WARNING' if verb == 'Deleted' else 'INFO',
                        action_url='/accounting?tab=vouchers_treasury&sub=TREASURY',
                    )
            except Exception as inner_e:
                logger.debug("Optional finance voucher/bank signal skip: %s", inner_e)
        except Exception as e:
            logger.error("Failed to register Finance/Billing notification signals: %s", e)

        # =====================================================================
        # 5. STORES, INVENTORY & PURCHASING / VENDORS
        # =====================================================================
        try:
            from inventory.models import Item, StockMovement
            from purchasing.models import Vendor, ProcurementDocument

            _register_model_tracker(Item, ['is_deleted', 'name', 'is_active'], "notif_item")

            @receiver(post_save, sender=Item, dispatch_uid="notify_inventory_item_saved")
            def on_item_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                _safe_notify(
                    company=instance.company,
                    module='INVENTORY',
                    title=f"Store Item {verb}: {instance.name}",
                    message=f"Inventory item '{instance.name}' was {verb.lower()} in Store.",
                    severity='WARNING' if verb == 'Deleted' else 'INFO',
                    action_url='/inventory?tab=stock',
                    metadata={'item_id': str(instance.id)},
                )

            @receiver(post_save, sender=StockMovement, dispatch_uid="notify_stock_movement_created")
            def on_stock_movement_created(sender, instance, created, **kwargs):
                if not created or not instance.company_id:
                    return
                # Skip EMPLOYEE/SITE issue/return here because EquipmentIssue sends richer custody notifications
                if instance.movement_type in ('EMPLOYEE_ISSUE', 'EMPLOYEE_RETURN', 'SITE_ISSUE', 'SITE_RETURN'):
                    return
                item_name = instance.item.name if instance.item else (instance.product.model_name if instance.product else 'Item')
                _safe_notify(
                    company=instance.company,
                    module='INVENTORY',
                    title=f"Stock {instance.movement_type.replace('_', ' ').title()}: {item_name}",
                    message=f"Qty {instance.quantity} ({instance.movement_type}) — Ref: {instance.reference or 'Store Entry'}.",
                    severity='WARNING' if instance.movement_type in ('DAMAGE', 'LOSS', 'ADJUSTMENT_OUT') else 'INFO',
                    action_url='/inventory?tab=stock',
                )

            _register_model_tracker(Vendor, ['is_deleted', 'name'], "notif_vendor")

            @receiver(post_save, sender=Vendor, dispatch_uid="notify_vendor_saved")
            def on_vendor_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                verb = 'Added' if created else ('Deleted' if _was_soft_deleted(prev, instance) else 'Updated')
                _safe_notify(
                    company=instance.company,
                    module='INVENTORY',
                    title=f"Vendor {verb}: {instance.name}",
                    message=f"Supplier/Vendor '{instance.name}' was {verb.lower()}.",
                    severity='WARNING' if verb == 'Deleted' else 'INFO',
                    action_url='/purchasing?tab=vendors',
                    metadata={'vendor_id': str(instance.id)},
                )

            _register_model_tracker(ProcurementDocument, ['is_deleted', 'status', 'total_amount', 'payment_status'], "notif_pdoc")

            @receiver(post_save, sender=ProcurementDocument, dispatch_uid="notify_procurement_doc_saved")
            def on_procurement_doc_saved(sender, instance, created, **kwargs):
                if not instance.company_id or getattr(instance, '_notif_skip', False):
                    return
                prev = getattr(instance, '_notif_prev', None)
                doc_type = instance.get_document_type_display() if hasattr(instance, 'get_document_type_display') else instance.document_type
                verb = 'Created' if created else ('Deleted' if _was_soft_deleted(prev, instance) else f"Updated ({instance.status})")
                tab_map = {
                    'GOODS_RECEIPT': 'receipts',
                    'VENDOR_INVOICE': 'bills',
                    'PURCHASE_RETURN': 'receipts',
                }
                tab = tab_map.get(instance.document_type, 'orders')
                _safe_notify(
                    company=instance.company,
                    module='INVENTORY',
                    title=f"{doc_type} {verb}: {instance.number}",
                    message=f"{doc_type} #{instance.number} (PKR {instance.total_amount:,.0f}) — {verb}.",
                    severity='SUCCESS' if instance.status in ('APPROVED', 'RECEIVED', 'POSTED') else ('WARNING' if verb == 'Deleted' or instance.status == 'REJECTED' else 'INFO'),
                    action_url=f"/purchasing?tab={tab}",
                    metadata={'document_id': str(instance.id), 'document_type': instance.document_type},
                )
                if instance.document_type == 'VENDOR_INVOICE' or instance.status in ('APPROVED', 'POSTED'):
                    _safe_notify(
                        company=instance.company,
                        module='FINANCE',
                        title=f"{doc_type} {verb}: {instance.number}",
                        message=f"{doc_type} #{instance.number} (PKR {instance.total_amount:,.0f}) ready for Finance review.",
                        severity='INFO',
                        action_url='/accounting?tab=vendor_payments',
                        metadata={'document_id': str(instance.id)},
                    )
        except Exception as e:
            logger.error("Failed to register Inventory/Purchasing notification signals: %s", e)

        logger.info("Complete Security Industry notification signals registered successfully.")
    except Exception as e:
        logger.error("Failed to register notification signals: %s", e)
