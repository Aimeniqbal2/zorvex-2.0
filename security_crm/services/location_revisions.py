import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

logger = logging.getLogger(__name__)


def parse_effective_date(raw_val, required: bool = True) -> date:
    """Parse YYYY-MM-DD effective date or raise DRF ValidationError if invalid/missing."""
    if raw_val is None or str(raw_val).strip() == '':
        if required:
            raise DRFValidationError({
                'effective_from': 'Effective From Date is compulsory for all CRM requirement, pricing, allowance, and tax changes.'
            })
        return None
    if isinstance(raw_val, date):
        return raw_val
    try:
        return date.fromisoformat(str(raw_val).strip()[:10])
    except ValueError:
        raise DRFValidationError({
            'effective_from': f"Invalid Effective From Date '{raw_val}'. Expected YYYY-MM-DD format."
        })


def _get_location_proposal_and_version(location):
    """Return active (proposal, version) pair for a ClientLocation."""
    from security_crm.models import SecurityProposal, SecurityProposalStatus
    proposal = SecurityProposal.objects.filter(
        company=location.company,
        customer=location.customer,
        location=location,
        is_deleted=False,
    ).exclude(
        status__in=[SecurityProposalStatus.CANCELLED, SecurityProposalStatus.REJECTED]
    ).order_by('-created_at').first()

    if not proposal:
        proposal = SecurityProposal.objects.filter(
            company=location.company,
            customer=location.customer,
            is_deleted=False,
        ).exclude(
            status__in=[SecurityProposalStatus.CANCELLED, SecurityProposalStatus.REJECTED]
        ).order_by('-created_at').first()

    version = None
    if proposal:
        version = proposal.approved_version or proposal.versions.filter(
            is_deleted=False
        ).order_by('-version_number').first()
    return proposal, version


def validate_effective_date_not_locked(company, location, eff_date: date):
    """
    Blocks backdating changes into months whose Monthly Duty Muster is permanently frozen
    for payroll OR whose Finance ClientInvoice is already ISSUED / PARTIALLY_PAID / PAID / OVERDUE.
    Draft/unbilled months remain editable.
    """
    from operations.models import DailyDutyPay, OperationalSite
    from billing.models import ClientInvoice, ClientInvoiceStatus

    eff_month_start = date(eff_date.year, eff_date.month, 1)
    eff_ym = f"{eff_date.year}-{eff_date.month:02d}"

    site = None
    if location is not None:
        site = OperationalSite.objects.filter(
            company=company,
            crm_entity=location.customer,
            name__iexact=location.name,
            is_deleted=False,
        ).first()

    # 1. Payroll freeze lock check: company-wide muster freeze affects duty_date >= eff_month_start
    frozen_ddp = DailyDutyPay.objects.filter(
        company=company,
        is_frozen=True,
        is_deleted=False,
        duty_date__gte=eff_month_start,
    )
    if site is not None:
        site_frozen = frozen_ddp.filter(site=site).order_by('duty_date').first()
        any_frozen = site_frozen or frozen_ddp.order_by('duty_date').first()
    else:
        any_frozen = frozen_ddp.order_by('duty_date').first()

    if any_frozen:
        frozen_ym = any_frozen.duty_date.strftime('%Y-%m')
        raise DRFValidationError({
            'effective_from': (
                f"Cannot apply change effective {eff_date.isoformat()}: Monthly Muster for {frozen_ym} is already frozen for payroll. "
                f"Choose an effective date in an unfrozen month."
            )
        })

    # 2. Issued / Paid Finance Invoice lock check for this site
    if site is not None:
        locked_statuses = [
            ClientInvoiceStatus.ISSUED,
            ClientInvoiceStatus.SENT,
            ClientInvoiceStatus.PARTIALLY_PAID,
            ClientInvoiceStatus.PAID,
        ]
        locked_inv = ClientInvoice.objects.filter(
            company=company,
            is_deleted=False,
            status__in=locked_statuses,
            billing_month__gte=eff_ym,
        ).filter(
            Q(lines__site=site, lines__is_deleted=False)
            | Q(notes__icontains=f"[SITE:{site.id}]")
        ).distinct().order_by('billing_month').first()

        if locked_inv:
            raise DRFValidationError({
                'effective_from': (
                    f"Cannot apply change effective {eff_date.isoformat()}: Finance invoice {locked_inv.invoice_number} "
                    f"for {locked_inv.billing_month} is already {locked_inv.status}. Only Draft/unbilled months can be modified."
                )
            })


def _serialize_service_lines(lines_qs) -> list:
    """Serialize ProposalServiceLine iterable into canonical JSON snapshot dicts."""
    snap = []
    for sl in lines_qs:
        st = getattr(sl, 'service_type', None)
        snap.append({
            'service_type_id': str(sl.service_type_id) if sl.service_type_id else None,
            'service_type_code': (st.code if st else '') or '',
            'service_type_name': (st.name if st else '') or 'Security Personnel',
            'quantity': int(sl.quantity or 0),
            'client_rate': str(Decimal(str(sl.client_rate or 0)).quantize(Decimal('0.01'))),
            'guard_salary': str(Decimal(str(sl.guard_salary or 0)).quantize(Decimal('0.01'))),
            'weapon_type': sl.weapon_type or 'UNARMED',
            'shift_hours': sl.shift_hours or '12_HOURS',
            'single_ot_rate': str(Decimal(str(sl.single_ot_rate or 0)).quantize(Decimal('0.01'))),
            'double_ot_rate': str(Decimal(str(sl.double_ot_rate or 0)).quantize(Decimal('0.01'))),
            'billing_unit': sl.billing_unit or 'MONTHLY',
        })
    return snap


def snapshot_from_live_state(location, proposal=None, version=None) -> dict:
    """Build a complete revision snapshot dict from the current DB state of location + version + lines."""
    from security_crm.models import ProposalServiceLine
    if proposal is None or version is None:
        prop2, ver2 = _get_location_proposal_and_version(location)
        proposal = proposal or prop2
        version = version or ver2

    lines = []
    if version:
        loc_q = Q(location=location) | Q(location__name__iexact=location.name)
        if proposal and getattr(proposal, 'location_id', None) == location.id:
            loc_q |= Q(location__isnull=True)
        lines = list(
            ProposalServiceLine.objects.filter(
                loc_q,
                company=location.company,
                proposal_version=version,
                is_deleted=False,
            ).select_related('service_type')
        )

    def _d(v, default='0'):
        if v is None:
            return Decimal(default)
        return Decimal(str(v))

    return {
        'food_allowance': _d(getattr(location, 'food_allowance', 0)),
        'service_charges_per_guard': _d(getattr(version, 'service_charges_per_guard', 3000) if version else 3000),
        'overhead_per_guard': _d(getattr(version, 'overhead_per_guard', 6000) if version else 6000),
        'tax_rate': _d(getattr(version, 'tax_rate', 8) if version else 8),
        'sales_tax_basis': (getattr(version, 'sales_tax_basis', 'TOTAL_SALE') or 'TOTAL_SALE') if version else 'TOTAL_SALE',
        'sales_tax_override': _d(version.sales_tax_override) if (version and version.sales_tax_override is not None) else None,
        'withholding_tax_rate': _d(getattr(version, 'withholding_tax_rate', 7) if version else 7),
        'withholding_tax_basis': (getattr(version, 'withholding_tax_basis', 'INVOICE_AMOUNT') or 'INVOICE_AMOUNT') if version else 'INVOICE_AMOUNT',
        'withholding_tax_override': _d(version.withholding_tax_override) if (version and version.withholding_tax_override is not None) else None,
        'eobi_enabled': bool(getattr(location, 'eobi_enabled', False) or (version and getattr(version, 'eobi_enabled', False))),
        'eobi_rate': _d(getattr(location, 'eobi_rate', None) if getattr(location, 'eobi_rate', None) is not None else (getattr(version, 'eobi_rate', 1500) if version else 1500)),
        'sessi_enabled': bool(getattr(location, 'sessi_enabled', False) or (version and getattr(version, 'sessi_enabled', False))),
        'sessi_minimum_wage': _d(getattr(location, 'sessi_minimum_wage', None) if getattr(location, 'sessi_minimum_wage', None) is not None else (getattr(version, 'sessi_minimum_wage', 37000) if version else 37000)),
        'sessi_percentage': _d(getattr(location, 'sessi_percentage', None) if getattr(location, 'sessi_percentage', None) is not None else (getattr(version, 'sessi_percentage', 6) if version else 6)),
        'admin_charges_enabled': bool(getattr(location, 'admin_charges_enabled', False) or (version and getattr(version, 'admin_charges_enabled', False))),
        'admin_charges_percentage': _d(getattr(location, 'admin_charges_percentage', None) if getattr(location, 'admin_charges_percentage', None) is not None else (getattr(version, 'admin_charges_percentage', 5) if version else 5)),
        'insurance_enabled': bool(getattr(location, 'insurance_enabled', False) or (version and getattr(version, 'insurance_enabled', False))),
        'insurance_percentage': _d(getattr(location, 'insurance_percentage', None) if getattr(location, 'insurance_percentage', None) is not None else (getattr(version, 'insurance_percentage', 2) if version else 2)),
        'total_sessi': _d(getattr(version, 'total_sessi', 0) if version else 0),
        'total_eobi': _d(getattr(version, 'total_eobi', 0) if version else 0),
        'payment_terms': (getattr(version, 'payment_terms', 'NET_30') or 'NET_30') if version else 'NET_30',
        'service_lines_snapshot': _serialize_service_lines(lines),
    }


def ensure_baseline_revision(location, before_date: date = None, user=None):
    """
    If this ClientLocation has no LocationEffectiveRevision history yet,
    captures its current pre-change state as Baseline Revision #1 dated strictly prior to `before_date`
    (and covering the start of `before_date`'s month if mid-month).
    """
    from security_crm.models import LocationEffectiveRevision
    if LocationEffectiveRevision.objects.filter(company=location.company, location=location, is_deleted=False).exists():
        return None

    prop, ver = _get_location_proposal_and_version(location)
    snap = snapshot_from_live_state(location, proposal=prop, version=ver)
    created_dt = location.created_at.date() if location.created_at else timezone.now().date()
    if before_date:
        month_start = date(before_date.year, before_date.month, 1)
        prev_day = before_date - timedelta(days=1)
        baseline_date = min(created_dt, month_start, prev_day)
    else:
        baseline_date = created_dt

    return LocationEffectiveRevision.objects.create(
        company=location.company,
        customer=location.customer,
        location=location,
        proposal=prop,
        effective_from=baseline_date,
        revision_number=1,
        is_applied_to_live=True,
        change_summary='Initial baseline requirements & commercial terms',
        recorded_by=user if (user and getattr(user, 'is_authenticated', False)) else None,
        **snap,
    )


def apply_revision_to_live_state(location, revision, sync_operations: bool = True):
    """
    Synchronizes ClientLocation, active ProposalVersion, ProposalServiceLines, and Operations SecurityPosts
    to match the given `LocationEffectiveRevision`.
    """
    from security_crm.models import ProposalServiceLine, SecurityServiceType, SecurityProposal, ProposalVersion, SecurityProposalStatus

    prop, ver = _get_location_proposal_and_version(location)
    if not prop:
        prop = SecurityProposal.objects.create(
            company=location.company,
            customer=location.customer,
            location=location,
            title=f"{location.customer.name} - {location.name} Requirements",
            status=SecurityProposalStatus.ACTIVE,
            is_handoff_ready=True,
        )
    if not ver:
        ver = ProposalVersion.objects.create(
            company=location.company,
            proposal=prop,
            version_number=1,
            version_type='Final Requirement',
            status='ACTIVE',
        )

    # 1. Update ClientLocation location-level fields
    location.food_allowance = revision.food_allowance
    location.eobi_enabled = revision.eobi_enabled
    location.eobi_rate = revision.eobi_rate
    location.sessi_enabled = revision.sessi_enabled
    location.sessi_minimum_wage = revision.sessi_minimum_wage
    location.sessi_percentage = revision.sessi_percentage
    location.admin_charges_enabled = revision.admin_charges_enabled
    location.admin_charges_percentage = revision.admin_charges_percentage
    location.insurance_enabled = revision.insurance_enabled
    location.insurance_percentage = revision.insurance_percentage
    location.save(update_fields=[
        'food_allowance', 'eobi_enabled', 'eobi_rate', 'sessi_enabled',
        'sessi_minimum_wage', 'sessi_percentage', 'admin_charges_enabled',
        'admin_charges_percentage', 'insurance_enabled', 'insurance_percentage', 'updated_at',
    ])

    # 2. Update ProposalVersion commercial/tax fields (only unlock if needed; skip if frozen)
    if not ver.is_frozen:
        ver.service_charges_per_guard = revision.service_charges_per_guard
        ver.overhead_per_guard = revision.overhead_per_guard
        ver.tax_rate = revision.tax_rate
        ver.sales_tax_basis = revision.sales_tax_basis or 'TOTAL_SALE'
        ver.sales_tax_override = revision.sales_tax_override
        ver.withholding_tax_rate = revision.withholding_tax_rate
        ver.withholding_tax_basis = revision.withholding_tax_basis or 'INVOICE_AMOUNT'
        ver.withholding_tax_override = revision.withholding_tax_override
        ver.eobi_enabled = revision.eobi_enabled
        ver.eobi_rate = revision.eobi_rate
        ver.sessi_enabled = revision.sessi_enabled
        ver.sessi_minimum_wage = revision.sessi_minimum_wage
        ver.sessi_percentage = revision.sessi_percentage
        ver.admin_charges_enabled = revision.admin_charges_enabled
        ver.admin_charges_percentage = revision.admin_charges_percentage
        ver.insurance_enabled = revision.insurance_enabled
        ver.insurance_percentage = revision.insurance_percentage
        ver.total_sessi = revision.total_sessi
        ver.total_eobi = revision.total_eobi
        ver.payment_terms = revision.payment_terms or 'NET_30'
        ver.save()

    # 3. Reconcile ProposalServiceLines for this location
    loc_q = Q(location=location) | Q(location__name__iexact=location.name)
    if getattr(prop, 'location_id', None) == location.id:
        loc_q |= Q(location__isnull=True)
    ProposalServiceLine.objects.filter(
        loc_q, company=location.company, proposal_version=ver, is_deleted=False
    ).delete()

    st_cache = {
        str(st.id): st
        for st in SecurityServiceType.objects.filter(company=location.company, is_deleted=False)
    }
    st_by_code = {st.code.upper(): st for st in st_cache.values() if st.code}
    st_by_name = {st.name.strip().lower(): st for st in st_cache.values() if st.name}

    for item in (revision.service_lines_snapshot or []):
        qty = int(item.get('quantity') or 0)
        if qty <= 0:
            continue
        st = st_cache.get(str(item.get('service_type_id') or ''))
        if not st and item.get('service_type_code'):
            st = st_by_code.get(str(item['service_type_code']).upper())
        if not st and item.get('service_type_name'):
            st = st_by_name.get(str(item['service_type_name']).strip().lower())
        if not st:
            continue
        ProposalServiceLine.objects.create(
            company=location.company,
            proposal_version=ver,
            location=location,
            service_type=st,
            quantity=qty,
            client_rate=Decimal(str(item.get('client_rate') or 0)),
            guard_salary=Decimal(str(item.get('guard_salary') or 0)),
            weapon_type=item.get('weapon_type') or 'UNARMED',
            shift_hours=item.get('shift_hours') or '12_HOURS',
            single_ot_rate=Decimal(str(item.get('single_ot_rate') or 0)),
            double_ot_rate=Decimal(str(item.get('double_ot_rate') or 0)),
            billing_unit=item.get('billing_unit') or 'MONTHLY',
        )

    if sync_operations:
        try:
            from security_crm.services.workflow import SecurityProposalWorkflowService
            SecurityProposalWorkflowService.sync_proposal_and_locations_to_operations(prop)
        except Exception as exc:
            logger.warning("Failed syncing proposal %s after applying revision: %s", prop.id, exc)


def _summarize_diff(prev_rev, new_snap: dict) -> str:
    if not prev_rev:
        return 'Initial requirements & terms configured'
    parts = []
    if Decimal(str(prev_rev.food_allowance or 0)) != Decimal(str(new_snap.get('food_allowance') or 0)):
        parts.append(f"Food Allowance: {prev_rev.food_allowance} -> {new_snap['food_allowance']}")
    if Decimal(str(prev_rev.service_charges_per_guard or 0)) != Decimal(str(new_snap.get('service_charges_per_guard') or 0)):
        parts.append(f"Service Charges: {prev_rev.service_charges_per_guard} -> {new_snap['service_charges_per_guard']}")
    if Decimal(str(prev_rev.tax_rate or 0)) != Decimal(str(new_snap.get('tax_rate') or 0)):
        parts.append(f"Sales Tax %: {prev_rev.tax_rate}% -> {new_snap['tax_rate']}%")
    if Decimal(str(prev_rev.withholding_tax_rate or 0)) != Decimal(str(new_snap.get('withholding_tax_rate') or 0)):
        parts.append(f"WHT %: {prev_rev.withholding_tax_rate}% -> {new_snap['withholding_tax_rate']}%")

    old_total_qty = sum(int(x.get('quantity') or 0) for x in (prev_rev.service_lines_snapshot or []))
    new_total_qty = sum(int(x.get('quantity') or 0) for x in (new_snap.get('service_lines_snapshot') or []))
    if old_total_qty != new_total_qty:
        parts.append(f"Strength: {old_total_qty} -> {new_total_qty} guards")
    elif prev_rev.service_lines_snapshot != new_snap.get('service_lines_snapshot'):
        parts.append("Service lines / rates updated")

    return "; ".join(parts) if parts else "Requirements / terms updated"


@transaction.atomic
def record_location_revision(
    company,
    customer,
    location,
    effective_from: date,
    snapshot_data: dict,
    user=None,
    change_summary: str = '',
    skip_lock_check: bool = False,
    sync_operations: bool = True,
    skip_baseline: bool = False,
):
    """
    Records a dated LocationEffectiveRevision for `(location, effective_from)`.
    Automatically creates a pre-change baseline if none exists, validates lock rules,
    and updates live tables only if `effective_from <= today` (preserving old active values before then).
    """
    from security_crm.models import LocationEffectiveRevision

    if not skip_lock_check:
        validate_effective_date_not_locked(company, location, effective_from)

    today = timezone.now().date()
    prop, _ = _get_location_proposal_and_version(location)

    baseline = None if skip_baseline else ensure_baseline_revision(location, before_date=effective_from, user=user)
    prev_rev = (
        LocationEffectiveRevision.objects.filter(
            company=company, location=location, is_deleted=False, effective_from__lt=effective_from
        ).order_by('-effective_from', '-revision_number').first()
        or baseline
    )

    summary = (change_summary or '').strip() or _summarize_diff(prev_rev, snapshot_data)
    recorded_by = user if (user and getattr(user, 'is_authenticated', False)) else None

    existing = LocationEffectiveRevision.objects.filter(
        company=company, location=location, effective_from=effective_from, is_deleted=False
    ).first()

    if existing:
        for k, v in snapshot_data.items():
            setattr(existing, k, v)
        existing.proposal = prop
        existing.change_summary = summary
        existing.recorded_by = recorded_by or existing.recorded_by
        existing.is_applied_to_live = (effective_from <= today)
        existing.save()
        rev = existing
    else:
        last_rev = LocationEffectiveRevision.objects.filter(
            company=company, location=location, is_deleted=False
        ).order_by('-revision_number').first()
        next_num = (last_rev.revision_number + 1) if last_rev else 1
        rev = LocationEffectiveRevision.objects.create(
            company=company,
            customer=customer,
            location=location,
            proposal=prop,
            effective_from=effective_from,
            revision_number=next_num,
            is_applied_to_live=(effective_from <= today),
            change_summary=summary,
            recorded_by=recorded_by,
            **snapshot_data,
        )

    # Apply the latest revision active as of today (if rev is future, keep today's older revision live!)
    active_today_rev = LocationEffectiveRevision.objects.filter(
        company=company, location=location, is_deleted=False, effective_from__lte=today
    ).order_by('-effective_from', '-revision_number', '-created_at').first()

    if active_today_rev and (effective_from <= today or rev.id == active_today_rev.id):
        apply_revision_to_live_state(location, active_today_rev, sync_operations=sync_operations)
        active_today_rev.is_applied_to_live = True
        active_today_rev.save(update_fields=['is_applied_to_live', 'updated_at'])

        # Recalculate unfrozen DailyDutyPay if any duty dates >= effective_from already exist
        if effective_from <= today:
            try:
                from operations.models import OperationalSite
                from operations.services.monthly_muster_service import MonthlyMusterService
                site = OperationalSite.objects.filter(
                    company=company, crm_entity=location.customer, name__iexact=location.name, is_deleted=False
                ).first()
                if site:
                    MonthlyMusterService.recalculate_unfrozen_duties_for_site(
                        site, year=effective_from.year, month=effective_from.month
                    )
            except Exception as rec_err:
                logger.warning("Could not recalculate unfrozen duties for %s: %s", location.name, rec_err)

    return rev


def sync_due_location_revisions(company=None):
    """
    Applies any scheduled future LocationEffectiveRevisions whose effective_from <= today.
    Ultra-fast no-op when nothing is due.
    """
    from security_crm.models import LocationEffectiveRevision

    today = timezone.now().date()
    qs = LocationEffectiveRevision.objects.filter(
        is_deleted=False,
        is_applied_to_live=False,
        effective_from__lte=today,
    )
    if company is not None:
        qs = qs.filter(company=company)

    due_loc_ids = list(qs.values_list('location_id', flat=True).distinct())
    if not due_loc_ids:
        return 0

    applied_count = 0
    from security_crm.models import ClientLocation
    for loc in ClientLocation.objects.filter(id__in=due_loc_ids, is_deleted=False).select_related('customer', 'company'):
        latest_due = LocationEffectiveRevision.objects.filter(
            company=loc.company, location=loc, is_deleted=False, effective_from__lte=today
        ).order_by('-effective_from', '-revision_number', '-created_at').first()
        if latest_due:
            apply_revision_to_live_state(loc, latest_due, sync_operations=True)
            LocationEffectiveRevision.objects.filter(
                company=loc.company, location=loc, is_deleted=False, effective_from__lte=today, is_applied_to_live=False
            ).update(is_applied_to_live=True)
            applied_count += 1
    return applied_count


def _build_line_from_live(sl) -> dict:
    st = getattr(sl, 'service_type', None)
    return {
        'service_type_id': str(sl.service_type_id) if sl.service_type_id else None,
        'service_type_code': (st.code if st else '') or '',
        'service_type_name': (st.name if st else '') or 'Security Personnel',
        'quantity': int(sl.quantity or 0),
        'client_rate': str(Decimal(str(sl.client_rate or 0)).quantize(Decimal('0.01'))),
        'guard_salary': str(Decimal(str(sl.guard_salary or 0)).quantize(Decimal('0.01'))),
        'weapon_type': sl.weapon_type or 'UNARMED',
        'shift_hours': sl.shift_hours or '12_HOURS',
        'single_ot_rate': str(Decimal(str(sl.single_ot_rate or 0)).quantize(Decimal('0.01'))),
        'double_ot_rate': str(Decimal(str(sl.double_ot_rate or 0)).quantize(Decimal('0.01'))),
        'billing_unit': sl.billing_unit or 'MONTHLY',
    }


def _revision_to_snapshot_dict(rev) -> dict:
    return {
        'effective_from': rev.effective_from,
        'food_allowance': Decimal(str(rev.food_allowance or 0)),
        'service_charges_per_guard': Decimal(str(rev.service_charges_per_guard or 0)),
        'overhead_per_guard': Decimal(str(rev.overhead_per_guard or 0)),
        'tax_rate': Decimal(str(rev.tax_rate or 0)),
        'sales_tax_basis': rev.sales_tax_basis or 'TOTAL_SALE',
        'sales_tax_override': Decimal(str(rev.sales_tax_override)) if rev.sales_tax_override is not None else None,
        'withholding_tax_rate': Decimal(str(rev.withholding_tax_rate or 0)),
        'withholding_tax_basis': rev.withholding_tax_basis or 'INVOICE_AMOUNT',
        'withholding_tax_override': Decimal(str(rev.withholding_tax_override)) if rev.withholding_tax_override is not None else None,
        'eobi_enabled': bool(rev.eobi_enabled),
        'eobi_rate': Decimal(str(rev.eobi_rate or 0)),
        'sessi_enabled': bool(rev.sessi_enabled),
        'sessi_minimum_wage': Decimal(str(rev.sessi_minimum_wage or 0)),
        'sessi_percentage': Decimal(str(rev.sessi_percentage or 0)),
        'admin_charges_enabled': bool(rev.admin_charges_enabled),
        'admin_charges_percentage': Decimal(str(rev.admin_charges_percentage or 0)),
        'insurance_enabled': bool(rev.insurance_enabled),
        'insurance_percentage': Decimal(str(rev.insurance_percentage or 0)),
        'total_sessi': Decimal(str(rev.total_sessi or 0)),
        'total_eobi': Decimal(str(rev.total_eobi or 0)),
        'payment_terms': rev.payment_terms or 'NET_30',
        'service_lines': list(rev.service_lines_snapshot or []),
    }


def get_snapshot_for_date(location, target_date: date, prop_ver=None, live_lines=None, prefetched_revs=None) -> dict:
    """
    Resolve active commercial/requirement snapshot for `location` on `target_date`.
    Falls back cleanly to live state if no revisions exist.
    """
    revs = prefetched_revs
    if revs is None and location is not None:
        from security_crm.models import LocationEffectiveRevision
        revs = list(
            LocationEffectiveRevision.objects.filter(
                company=location.company, location=location, is_deleted=False
            ).order_by('effective_from', 'revision_number', 'created_at')
        )

    if revs:
        chosen = None
        for r in revs:
            if r.effective_from <= target_date:
                chosen = r
            else:
                break
        if chosen is not None:
            return _revision_to_snapshot_dict(chosen)
        # If target_date is earlier than the first recorded revision, fall back to earliest baseline
        return _revision_to_snapshot_dict(revs[0])

    # Fallback to live state
    snap = snapshot_from_live_state(location, version=prop_ver) if location is not None else {
        'food_allowance': Decimal('0.00'),
        'service_charges_per_guard': Decimal(str(getattr(prop_ver, 'service_charges_per_guard', 0) or 0)) if prop_ver else Decimal('0.00'),
        'overhead_per_guard': Decimal(str(getattr(prop_ver, 'overhead_per_guard', 6000) or 6000)) if prop_ver else Decimal('6000.00'),
        'tax_rate': Decimal(str(getattr(prop_ver, 'tax_rate', 0) or 0)) if prop_ver else Decimal('0.00'),
        'sales_tax_basis': getattr(prop_ver, 'sales_tax_basis', 'MANUAL') if prop_ver else 'MANUAL',
        'sales_tax_override': getattr(prop_ver, 'sales_tax_override', None) if prop_ver else None,
        'withholding_tax_rate': Decimal(str(getattr(prop_ver, 'withholding_tax_rate', 0) or 0)) if prop_ver else Decimal('0.00'),
        'withholding_tax_basis': getattr(prop_ver, 'withholding_tax_basis', 'INVOICE_AMOUNT') if prop_ver else 'INVOICE_AMOUNT',
        'withholding_tax_override': getattr(prop_ver, 'withholding_tax_override', None) if prop_ver else None,
        'eobi_enabled': False, 'eobi_rate': Decimal('1500.00'),
        'sessi_enabled': False, 'sessi_minimum_wage': Decimal('37000.00'), 'sessi_percentage': Decimal('6.00'),
        'admin_charges_enabled': False, 'admin_charges_percentage': Decimal('5.00'),
        'insurance_enabled': False, 'insurance_percentage': Decimal('2.00'),
        'total_sessi': Decimal('0.00'), 'total_eobi': Decimal('0.00'),
        'payment_terms': getattr(prop_ver, 'payment_terms', 'NET_30') if prop_ver else 'NET_30',
        'service_lines_snapshot': [_build_line_from_live(sl) for sl in (live_lines or [])],
    }
    snap['service_lines'] = snap.pop('service_lines_snapshot', [])
    if live_lines and not snap['service_lines']:
        snap['service_lines'] = [_build_line_from_live(sl) for sl in live_lines]
    snap['effective_from'] = None
    return snap


def get_month_segments(location, year: int, month: int, prop_ver=None, live_lines=None, prefetched_revs=None) -> list:
    """
    Partition [month_start, month_end] into contiguous segments based on `LocationEffectiveRevision`s
    inside the month.
    Returns list of dicts: {'start_date', 'end_date', 'days', 'days_in_month', 'prorate_fraction', 'snapshot'}.
    """
    days_in_month = calendar.monthrange(year, month)[1]
    period_start = date(year, month, 1)
    period_end = date(year, month, days_in_month)

    revs = prefetched_revs
    if revs is None and location is not None:
        from security_crm.models import LocationEffectiveRevision
        revs = list(
            LocationEffectiveRevision.objects.filter(
                company=location.company, location=location, is_deleted=False
            ).order_by('effective_from', 'revision_number', 'created_at')
        )

    revs = revs or []
    # Deduplicate same effective_from dates keeping the latest revision_number
    by_date = {}
    for r in revs:
        by_date[r.effective_from] = r
    sorted_revs = sorted(by_date.values(), key=lambda r: r.effective_from)

    split_dates = sorted({
        r.effective_from for r in sorted_revs
        if period_start < r.effective_from <= period_end
    })

    boundaries = [period_start] + split_dates
    segments = []
    for idx, seg_start in enumerate(boundaries):
        if idx + 1 < len(boundaries):
            seg_end = boundaries[idx + 1] - timedelta(days=1)
        else:
            seg_end = period_end
        seg_days = (seg_end - seg_start).days + 1
        snap = get_snapshot_for_date(
            location, seg_start, prop_ver=prop_ver, live_lines=live_lines, prefetched_revs=sorted_revs
        )
        segments.append({
            'start_date': seg_start,
            'end_date': seg_end,
            'days': seg_days,
            'days_in_month': days_in_month,
            'prorate_fraction': Decimal(str(seg_days)) / Decimal(str(days_in_month)),
            'snapshot': snap,
        })

    return segments


def get_date_range_segments(location, start_date: date, end_date: date, prop_ver=None, live_lines=None, prefetched_revs=None) -> list:
    """
    Partition arbitrary [start_date, end_date] across both calendar-month boundaries
    and `LocationEffectiveRevision.effective_from` dates so each segment's
    `days_in_month` matches the duty's own calendar month (Option A).
    """
    if end_date < start_date:
        return []

    revs = prefetched_revs
    if revs is None and location is not None:
        from security_crm.models import LocationEffectiveRevision
        revs = list(
            LocationEffectiveRevision.objects.filter(
                company=location.company, location=location, is_deleted=False
            ).order_by('effective_from', 'revision_number', 'created_at')
        )

    revs = revs or []
    by_date = {}
    for r in revs:
        by_date[r.effective_from] = r
    sorted_revs = sorted(by_date.values(), key=lambda r: r.effective_from)

    split_dates = {
        r.effective_from for r in sorted_revs
        if start_date < r.effective_from <= end_date
    }

    # Add calendar month starts inside (start_date, end_date]
    cur_yr, cur_mo = start_date.year, start_date.month
    while True:
        if cur_mo == 12:
            cur_yr += 1
            cur_mo = 1
        else:
            cur_mo += 1
        m_start = date(cur_yr, cur_mo, 1)
        if m_start > end_date:
            break
        if m_start > start_date:
            split_dates.add(m_start)

    boundaries = [start_date] + sorted(split_dates)
    segments = []
    for idx, seg_start in enumerate(boundaries):
        seg_end = (boundaries[idx + 1] - timedelta(days=1)) if (idx + 1 < len(boundaries)) else end_date
        seg_days = (seg_end - seg_start).days + 1
        seg_month_days = calendar.monthrange(seg_start.year, seg_start.month)[1]
        snap = get_snapshot_for_date(
            location, seg_start, prop_ver=prop_ver, live_lines=live_lines, prefetched_revs=sorted_revs
        )
        segments.append({
            'start_date': seg_start,
            'end_date': seg_end,
            'days': seg_days,
            'days_in_month': seg_month_days,
            'prorate_fraction': Decimal(str(seg_days)) / Decimal(str(seg_month_days)),
            'snapshot': snap,
        })

    return segments
