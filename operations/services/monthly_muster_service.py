import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.core.exceptions import ValidationError

from erp_core.models import BaseModel
from operations.models import (
    OperationalSite, SecurityPost, Deployment, DailyDutyPay, DutyType,
    DailyPayRateSource, DailyPayCalculationStatus, DeploymentStatus,
    DeploymentAssignmentType, AutoAttendanceConfig
)
from hrm.models import Employee, WorkforceAttendance, AttendanceStatus, Designation
from operations.services.attendance_validation_service import AttendanceValidationService, normalize_attendance_code
import openpyxl


class MonthlyMusterService:
    """
    Dedicated Service Engine for the Security Operations Monthly Muster Grid,
    Excel Import, Cross-Location Anti-Cheating Validation, and Guard History Ledger.
    """

    @staticmethod
    def normalize_designation_code(name_or_title: str, explicit_code: str = '') -> str:
        """
        Normalizes any designation title or code into standardized industry badges:
        SUP, GD, CPO, LADY, CCTV, DEO, DVR, AG.
        """
        if explicit_code:
            c = str(explicit_code).strip().upper()
            if c in ['SUP', 'GD', 'CPO', 'LADY', 'CCTV', 'DEO', 'DVR', 'AG']:
                return c
            if 'SUP' in c:
                return 'SUP'
            if 'CPO' in c:
                return 'CPO'
            if 'LADY' in c:
                return 'LADY'
            if 'CCTV' in c:
                return 'CCTV'
            if 'DEO' in c:
                return 'DEO'

        title = (name_or_title or '').strip().lower()
        if 'supervisor' in title or 'sup' in title.split():
            return 'SUP'
        elif 'close protection' in title or 'cpo' in title.split() or 'cpo' in title:
            return 'CPO'
        elif 'lady' in title or 'searcher' in title:
            return 'LADY'
        elif 'cctv' in title:
            return 'CCTV'
        elif 'data entry' in title or 'deo' in title.split() or 'deo' in title:
            return 'DEO'
        elif 'driver' in title:
            return 'DVR'
        elif 'gunman' in title or 'armed guard' in title:
            return 'AG'
        else:
            return 'GD'

    @staticmethod
    def get_site_guard_daily_rate(site, desig=None, days_in_month=30, prefetched_lines=None, prefetched_posts=None, fallback_monthly_salary=None, target_date=None, prefetched_revs=None):
        """
        Dynamically resolve base daily rate for a guard at this site & designation,
        prioritizing date-effective LocationEffectiveRevision -> CRM ProposalServiceLine (Location Guard Salary / days_in_month).
        """
        return MonthlyMusterService.get_site_overtime_rate(
            site=site,
            desig=desig,
            days_in_month=days_in_month,
            prefetched_lines=prefetched_lines,
            prefetched_posts=prefetched_posts,
            fallback_monthly_salary=fallback_monthly_salary,
            target_date=target_date,
            prefetched_revs=prefetched_revs,
        )

    @staticmethod
    def recalculate_unfrozen_duties_for_site(site, year=None, month=None):
        """
        Dynamically recalculates all un-frozen DailyDutyPay records for a site,
        updating rates, amounts, and audit notes from the latest CRM ProposalServiceLine.
        Optimized with rate caching, active-window filtering, and bulk updates to prevent timeouts.
        """
        if not site:
            return 0
        import calendar
        import datetime
        from django.utils import timezone
        from operations.models import DailyDutyPay, AttendanceStatus, DutyType, Deployment

        qs = DailyDutyPay.objects.filter(
            site=site,
            is_frozen=False,
            is_deleted=False
        ).select_related('employee', 'employee__designation')

        if year and month:
            qs = qs.filter(duty_date__year=year, duty_date__month=month)
        else:
            now_dt = timezone.now().date()
            cutoff = (now_dt.replace(day=1) - datetime.timedelta(days=1)).replace(day=1)
            qs = qs.filter(duty_date__gte=cutoff)

        deps = list(Deployment.objects.filter(site=site, is_deleted=False).select_related('designation', 'post'))
        deps_map = {str(d.employee_id): d for d in deps}

        daily_rate_cache = {}
        dozing_rate_cache = {}
        duties_to_update = []

        from security_crm.models import LocationEffectiveRevision
        site_revs = []
        if site.crm_entity_id:
            site_revs = list(
                LocationEffectiveRevision.objects.filter(
                    company=site.company,
                    customer=site.crm_entity,
                    location__name__iexact=site.name,
                    is_deleted=False,
                ).order_by('effective_from', 'revision_number', 'created_at')
            )

        for ddp in qs:
            target_date = ddp.duty_date
            emp = ddp.employee
            if not emp:
                continue
            days_in_month = calendar.monthrange(target_date.year, target_date.month)[1]
            guard_dep = deps_map.get(str(emp.id))
            effective_desig = guard_dep.designation if guard_dep and guard_dep.designation else emp.designation
            desig_id = str(effective_desig.id) if effective_desig else 'none'
            fallback_sal = (guard_dep.location_monthly_salary if guard_dep and guard_dep.location_monthly_salary else (guard_dep.post.monthly_pay_rate if guard_dep and guard_dep.post and guard_dep.post.monthly_pay_rate else None))
            fallback_key = str(fallback_sal) if fallback_sal is not None else 'none'

            rate_key = (target_date if site_revs else None, desig_id, days_in_month, fallback_key)
            if rate_key in daily_rate_cache:
                daily_rate = daily_rate_cache[rate_key]
            else:
                daily_rate = MonthlyMusterService.get_site_guard_daily_rate(
                    site=site,
                    desig=effective_desig,
                    days_in_month=days_in_month,
                    fallback_monthly_salary=fallback_sal,
                    target_date=target_date,
                    prefetched_revs=site_revs,
                )
                daily_rate_cache[rate_key] = daily_rate

            dozing_key = (target_date if site_revs else None, desig_id, days_in_month)
            if dozing_key in dozing_rate_cache:
                dozing_rate = dozing_rate_cache[dozing_key]
            else:
                dozing_rate = MonthlyMusterService.get_site_dozing_overtime_rate(
                    site=site, desig=effective_desig, days_in_month=days_in_month, target_date=target_date, prefetched_revs=site_revs
                )
                dozing_rate_cache[dozing_key] = dozing_rate

            # Update according to attendance status and duty type
            if ddp.attendance_status == AttendanceStatus.OVERTIME_DOZING:
                ddp.daily_payable_rate = dozing_rate
                ddp.payable_amount = dozing_rate
                ddp.notes = f"Muster: Overtime Dozing Shift at {site.name}"
            elif ddp.duty_type == DutyType.OVERTIME or ddp.attendance_status == AttendanceStatus.OVERTIME:
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = daily_rate
                ddp.notes = f"Muster: Active Overtime Shift at {site.name}"
            elif ddp.attendance_status in [AttendanceStatus.WORKED_WEEKLY_OFF, AttendanceStatus.DOUBLE_SHIFT]:
                wp_total = (daily_rate * Decimal('2.00')).quantize(Decimal('0.01'))
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = wp_total
                ddp.notes = f"Muster: Worked on Week Off (Double Pay: Base {daily_rate} + Base {daily_rate}) at {site.name}"
            elif ddp.attendance_status == AttendanceStatus.GAZETTED_G0:
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = daily_rate
                ddp.notes = f"Muster: Gazetted Holiday G0 (1x Day Pay: {daily_rate}) at {site.name}"
            elif ddp.attendance_status == AttendanceStatus.GAZETTED_G1:
                g1_total = (daily_rate * Decimal('2.00')).quantize(Decimal('0.01'))
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = g1_total
                ddp.notes = f"Muster: Gazetted Holiday + 1 Duty G1 (2x Pay: Holiday {daily_rate} + Duty {daily_rate}) at {site.name}"
            elif ddp.attendance_status == AttendanceStatus.GAZETTED_G2:
                g2_total = (daily_rate * Decimal('3.00')).quantize(Decimal('0.01'))
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = g2_total
                ddp.notes = f"Muster: Gazetted Holiday + 2 Duties G2 (3x Pay: Holiday {daily_rate} + 2 Duties {daily_rate * 2}) at {site.name}"
            elif ddp.attendance_status == AttendanceStatus.PRESENT:
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = daily_rate
                ddp.notes = f"Muster: Primary Shift at {site.name}"
            elif ddp.attendance_status in [AttendanceStatus.WEEKLY_OFF, AttendanceStatus.OFF_DAY, AttendanceStatus.HOLIDAY]:
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = daily_rate
                ddp.notes = f"Muster: Scheduled Weekly Off at {site.name}"
            elif ddp.attendance_status in [AttendanceStatus.ABSENT, AttendanceStatus.UNPAID_LEAVE]:
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = Decimal('0.00')
                if ddp.attendance_status == AttendanceStatus.ABSENT:
                    ddp.notes = f"Muster: Absent at {site.name}"
                else:
                    ddp.notes = f"Muster: Unpaid Leave at {site.name}"
            else:
                pct = ddp.payable_percentage or Decimal('100.00')
                ddp.daily_payable_rate = daily_rate
                ddp.payable_amount = (daily_rate * (pct / Decimal('100.00'))).quantize(Decimal('0.01'))

            duties_to_update.append(ddp)

        if duties_to_update:
            DailyDutyPay.objects.bulk_update(duties_to_update, ['daily_payable_rate', 'payable_amount', 'notes'], batch_size=250)

        return len(duties_to_update)

    @staticmethod
    def _resolve_revision_lines_for_site(site, target_date=None, prefetched_revs=None):
        if target_date is None and not prefetched_revs:
            return None
        from security_crm.models import LocationEffectiveRevision
        revs = prefetched_revs
        if revs is None and site and site.crm_entity_id:
            revs = list(
                LocationEffectiveRevision.objects.filter(
                    company=site.company,
                    customer=site.crm_entity,
                    location__name__iexact=site.name,
                    is_deleted=False,
                ).order_by('effective_from', 'revision_number', 'created_at')
            )
        if not revs:
            return None
        eff_dt = target_date or timezone.now().date()
        chosen = None
        for r in revs:
            if r.effective_from <= eff_dt:
                chosen = r
            else:
                break
        if chosen is None:
            chosen = revs[0]
        return list(chosen.service_lines_snapshot or [])

    @staticmethod
    def get_site_overtime_rate(site, desig=None, days_in_month=30, prefetched_lines=None, prefetched_posts=None, fallback_monthly_salary=None, target_date=None, prefetched_revs=None):
        """
        Active Overtime (O) rate.
        Strictly equals 1 full day's base salary for this requirement/deployment (monthly_pay_rate / days_in_month),
        identical to Present (P). Resolves date-effective revision when `target_date` is provided.
        """
        div = Decimal(str(days_in_month if days_in_month else 30))

        if isinstance(desig, (Decimal, int, float)) and not fallback_monthly_salary:
            fallback_monthly_salary = Decimal(str(desig))
            desig = None

        if not site:
            if fallback_monthly_salary:
                return (fallback_monthly_salary / div).quantize(Decimal('0.01'))
            return Decimal('0.00')
        company = site.company
        from security_crm.models import ProposalServiceLine
        from operations.models import SecurityPost

        # 0. Check date-effective revision snapshot first if target_date is provided
        rev_lines = MonthlyMusterService._resolve_revision_lines_for_site(
            site, target_date=target_date, prefetched_revs=prefetched_revs
        )
        if rev_lines:
            if desig:
                desig_name = (desig.name if hasattr(desig, 'name') else str(desig)).lower()
                for rl in rev_lines:
                    st_name = str(rl.get('service_type_name') or '').lower()
                    gs = Decimal(str(rl.get('guard_salary') or 0))
                    if (desig_name in st_name or st_name in desig_name) and gs > Decimal('0.00'):
                        return (gs / div).quantize(Decimal('0.01'))
            for rl in rev_lines:
                gs = Decimal(str(rl.get('guard_salary') or 0))
                if gs > Decimal('0.00'):
                    return (gs / div).quantize(Decimal('0.01'))

        # 1. Match lines by location to get guard_salary
        if prefetched_lines is not None:
            lines = prefetched_lines
        else:
            lines = list(ProposalServiceLine.objects.filter(
                company=company,
                location__name__iexact=site.name,
                is_deleted=False
            ).select_related('service_type'))
            if not lines and site.crm_entity:
                lines = list(ProposalServiceLine.objects.filter(
                    company=company,
                    location__customer=site.crm_entity,
                    is_deleted=False
                ).select_related('service_type'))

        if desig and lines:
            desig_name = (desig.name if hasattr(desig, 'name') else str(desig)).lower()
            for l in lines:
                st_name = (l.service_type.name if l.service_type else '').lower()
                if (desig_name in st_name or st_name in desig_name):
                    if l.guard_salary and l.guard_salary > Decimal('0.00'):
                        return (l.guard_salary / div).quantize(Decimal('0.01'))

        # Check any line's guard_salary
        for l in lines:
            if l.guard_salary and l.guard_salary > Decimal('0.00'):
                return (l.guard_salary / div).quantize(Decimal('0.01'))

        # 2. Match SecurityPost rate / days_in_month
        if prefetched_posts is not None:
            posts = prefetched_posts
        else:
            posts = list(SecurityPost.objects.filter(site=site, is_active=True, is_deleted=False))

        if desig:
            p_match = next((p for p in posts if p.required_designation_id == getattr(desig, 'id', None)), None)
            if p_match and p_match.monthly_pay_rate and p_match.monthly_pay_rate > Decimal('0.00'):
                return (p_match.monthly_pay_rate / div).quantize(Decimal('0.01'))

        p_first = posts[0] if posts else None
        if p_first and p_first.monthly_pay_rate and p_first.monthly_pay_rate > Decimal('0.00'):
            return (p_first.monthly_pay_rate / div).quantize(Decimal('0.01'))

        # 3. Fallback baseline: fallback_monthly_salary or 35,000 / days_in_month
        fallback_sal = fallback_monthly_salary or Decimal('35000.00')
        return (fallback_sal / div).quantize(Decimal('0.01'))

    @staticmethod
    def get_site_dozing_overtime_rate(site, desig=None, days_in_month=30, prefetched_lines=None, prefetched_posts=None, target_date=None, prefetched_revs=None):
        """
        Overtime Dozing (OD) daily rate.
        Reads the monthly Overtime Dozing amount configured for this site in CRM
        LocationEffectiveRevision / ProposalServiceLine and divides by days_in_month (28/29/30/31).
        """
        if not site:
            return Decimal('0.00')
        div = Decimal(str(days_in_month if days_in_month else 30))
        company = site.company
        from security_crm.models import ProposalServiceLine

        rev_lines = MonthlyMusterService._resolve_revision_lines_for_site(
            site, target_date=target_date, prefetched_revs=prefetched_revs
        )
        if rev_lines:
            if desig:
                desig_name = (desig.name if hasattr(desig, 'name') else str(desig)).lower()
                for rl in rev_lines:
                    st_name = str(rl.get('service_type_name') or '').lower()
                    ot = Decimal(str(rl.get('single_ot_rate') or rl.get('double_ot_rate') or 0))
                    if (desig_name in st_name or st_name in desig_name) and ot > Decimal('0.00'):
                        return (ot / div).quantize(Decimal('0.01'))
            for rl in rev_lines:
                ot = Decimal(str(rl.get('single_ot_rate') or rl.get('double_ot_rate') or 0))
                if ot > Decimal('0.00'):
                    return (ot / div).quantize(Decimal('0.01'))

        if prefetched_lines is not None:
            lines = prefetched_lines
        else:
            lines = list(ProposalServiceLine.objects.filter(
                company=company,
                location__name__iexact=site.name,
                is_deleted=False
            ).select_related('service_type'))
            if not lines and site.crm_entity:
                lines = list(ProposalServiceLine.objects.filter(
                    company=company,
                    location__customer=site.crm_entity,
                    is_deleted=False
                ).select_related('service_type'))

        if desig and lines:
            desig_name = (desig.name if hasattr(desig, 'name') else str(desig)).lower()
            for l in lines:
                st_name = (l.service_type.name if l.service_type else '').lower()
                if (desig_name in st_name or st_name in desig_name):
                    ot = l.single_ot_rate or l.double_ot_rate
                    if ot and ot > Decimal('0.00'):
                        return (Decimal(str(ot)) / div).quantize(Decimal('0.01'))

        for l in lines:
            ot = l.single_ot_rate or l.double_ot_rate
            if ot and ot > Decimal('0.00'):
                return (Decimal(str(ot)) / div).quantize(Decimal('0.01'))

        return Decimal('0.00')

    @staticmethod
    def get_monthly_muster_grid(company, year: int, month: int, site_id=None):
        days_in_month = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)
        today = timezone.now().date()
        is_current_month = (today.year == year and today.month == month)
        current_day = today.day if is_current_month else (32 if today > end_date else 0)

        # Self-healing daily automated attendance trigger
        try:
            MonthlyMusterService.check_and_trigger_daily_auto_attendance(company)
        except Exception:
            pass

        # 1. Fetch active operational sites (plus sites inactivated in or after this month)
        from security_crm.models import ClientLocation, ProposalServiceLine
        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations
        from operations.models import TemporaryServiceRequest, DeploymentAssignmentType

        sync_scheduled_location_inactivations(company)

        sites_qs = list(OperationalSite.objects.filter(
            company=company, is_deleted=False
        ).filter(
            Q(is_active=True) | Q(inactive_effective_date__gte=start_date)
        ).select_related('crm_entity').order_by('name'))

        # Identify pure temporary service site IDs (associated with TSR and without permanent guard deployments)
        temp_service_site_ids = set(
            TemporaryServiceRequest.objects.filter(
                company=company, is_deleted=False, operational_site__isnull=False
            ).values_list('operational_site_id', flat=True)
        )
        permanent_dep_site_ids = set(
            Deployment.objects.filter(
                company=company, is_deleted=False, assignment_type=DeploymentAssignmentType.PERMANENT
            ).values_list('site_id', flat=True)
        )
        pure_temp_site_ids = temp_service_site_ids - permanent_dep_site_ids

        # Only keep sites belonging to an active CRM customer and matching an active or this-month-inactivated ClientLocation
        eligible_locs_qs = list(ClientLocation.objects.filter(
            company=company, is_deleted=False
        ).filter(
            Q(is_active=True) | Q(inactive_effective_date__gte=start_date)
        ).values('customer_id', 'name', 'is_active', 'inactive_effective_date'))

        all_loc_customers = set(
            str(cid) for cid in ClientLocation.objects.filter(
                company=company, is_deleted=False
            ).values_list('customer_id', flat=True) if cid
        )
        loc_info_by_pair = {
            (str(l['customer_id']), l['name'].strip().lower()): l
            for l in eligible_locs_qs if l.get('customer_id') and l.get('name')
        }

        valid_sites = []
        site_eff_date_map = {}
        for s in sites_qs:
            # Exclude pure temporary service sites
            if s.id in pure_temp_site_ids:
                continue
            name_lower = (s.name or '').strip().lower()
            if any(term in name_lower for term in ('temporary service', 'temp service', '-- temporary', '(temporary venue)')):
                continue
            if s.crm_entity:
                if s.crm_entity.is_deleted or not s.crm_entity.active:
                    continue
                crm_name_lower = (s.crm_entity.name or '').strip().lower()
                if any(term in crm_name_lower for term in ('temporary service', 'temp service', '-- temporary', '(temporary venue)')):
                    continue
                c_id_str = str(s.crm_entity_id)
                loc_meta = loc_info_by_pair.get((c_id_str, name_lower))
                if c_id_str in all_loc_customers and not loc_meta:
                    continue
                site_eff_date_map[str(s.id)] = (
                    s.inactive_effective_date
                    or (loc_meta.get('inactive_effective_date') if loc_meta else None)
                )
            else:
                # Discard operational sites with no CRM entity in security operations
                continue
            valid_sites.append(s)

        sites_qs = valid_sites
        if site_id:
            sites_qs = [s for s in sites_qs if str(s.id) == str(site_id)]

        site_ids = [s.id for s in sites_qs]

        # 2. Pre-fetch company designations for quick lookup
        designation_map = {
            d.id: d.name for d in Designation.objects.filter(company=company)
        }
        sup_desig_default = Designation.objects.filter(company=company, name__icontains='supervisor', is_deleted=False).first()
        gd_desig_default = Designation.objects.filter(company=company, name__icontains='guard', is_deleted=False).first() or Designation.objects.filter(company=company, is_deleted=False).first()

        # 3. Bulk pre-fetch SecurityPosts and Deployments across all sites (avoids N+1 queries)
        all_posts = list(SecurityPost.objects.filter(
            site_id__in=site_ids, is_active=True, is_deleted=False
        ).exclude(
            service_contract__is_deleted=True
        ).exclude(
            service_contract__status='CANCELLED'
        ).select_related('required_designation'))
        posts_by_site = defaultdict(list)
        for p in all_posts:
            posts_by_site[p.site_id].append(p)

        all_deployments = list(Deployment.objects.filter(
            company=company,
            site_id__in=site_ids,
            status=DeploymentStatus.ACTIVE,
            is_deleted=False,
            start_date__lte=end_date
        ).filter(
            Q(end_date__isnull=True) | Q(end_date__gte=start_date)
        ).select_related('employee', 'employee__designation', 'designation', 'post', 'post__required_designation'))
        deployments_by_site = defaultdict(list)
        for dep in all_deployments:
            deployments_by_site[dep.site_id].append(dep)

        # Also pre-fetch relieved deployments at these sites and current active sites across the company
        # so historical-duty rows clearly display RELIEVED status & lock post-relief dates instead of looking actively deployed.
        relieved_dep_by_emp_site = {}
        for rdep in Deployment.objects.filter(
            company=company,
            site_id__in=site_ids,
            status=DeploymentStatus.RELIEVED,
            is_deleted=False,
        ).select_related('designation', 'post', 'post__required_designation').order_by('-relieved_date', '-end_date', '-updated_at'):
            key_es = (str(rdep.employee_id), str(rdep.site_id))
            if key_es not in relieved_dep_by_emp_site:
                relieved_dep_by_emp_site[key_es] = rdep

        active_site_name_by_emp = {}
        for adep in Deployment.objects.filter(
            company=company,
            status=DeploymentStatus.ACTIVE,
            is_deleted=False,
        ).select_related('site').order_by('-start_date'):
            eid = str(adep.employee_id)
            if eid not in active_site_name_by_emp and adep.site:
                active_site_name_by_emp[eid] = adep.site.name

        # 4. Bulk pre-fetch CRM ProposalServiceLines and date-effective LocationEffectiveRevisions
        from security_crm.models import LocationEffectiveRevision
        from security_crm.services.location_revisions import get_month_segments

        all_revs = list(LocationEffectiveRevision.objects.filter(
            company=company, is_deleted=False
        ).select_related('location').order_by('effective_from', 'revision_number', 'created_at'))
        revs_by_pair = defaultdict(list)
        for rev in all_revs:
            if rev.customer_id and rev.location:
                revs_by_pair[(str(rev.customer_id), (rev.location.name or '').strip().lower())].append(rev)

        client_locs_by_pair = {
            (str(cl.customer_id), (cl.name or '').strip().lower()): cl
            for cl in ClientLocation.objects.filter(company=company, is_deleted=False)
            if cl.customer_id and cl.name
        }

        all_service_lines = list(ProposalServiceLine.objects.filter(
            company=company,
            is_deleted=False,
            location__is_deleted=False,
            proposal_version__proposal__is_deleted=False
        ).select_related('service_type', 'location', 'location__customer'))
        lines_by_loc_name = defaultdict(list)
        lines_by_cust_id = defaultdict(list)
        for l in all_service_lines:
            if l.location and l.location.name:
                lines_by_loc_name[l.location.name.strip().lower()].append(l)
            if l.location and l.location.customer_id:
                lines_by_cust_id[str(l.location.customer_id)].append(l)

        # 5. Pre-fetch all attendances and daily duty pays for the whole month for this company
        attendances = WorkforceAttendance.objects.filter(
            company=company,
            date__gte=start_date,
            date__lte=end_date,
            is_deleted=False
        ).select_related('employee', 'site', 'post')

        duty_pays = DailyDutyPay.objects.filter(
            company=company,
            duty_date__gte=start_date,
            duty_date__lte=end_date,
            is_deleted=False
        ).select_related('employee', 'site')

        # Map: (employee_id, date) -> list of duties across all sites
        # Map: (employee_id, site_id, date) -> dict with 'primary', 'overtime', and 'overtime_dozing'
        global_duty_by_emp_date = defaultdict(list)
        duty_by_emp_site_date = defaultdict(lambda: {'primary': None, 'overtime': None, 'overtime_dozing': None, 'notes': ''})

        for att in attendances:
            key_global = (str(att.employee_id), att.date.day)
            global_duty_by_emp_date[key_global].append({
                'type': 'attendance',
                'status': att.status,
                'site_id': str(att.site_id) if att.site_id else None,
                'site_name': att.site.name if att.site else 'Central'
            })

            if att.site_id:
                key_site = (str(att.employee_id), str(att.site_id), att.date.day)
                entry = duty_by_emp_site_date[key_site]
                if att.status == AttendanceStatus.OVERTIME_DOZING:
                    entry['overtime_dozing'] = att
                elif att.status == AttendanceStatus.OVERTIME:
                    entry['overtime'] = att
                else:
                    if not entry['primary']:
                        entry['primary'] = att.status
                if att.notes and not entry['notes']:
                    entry['notes'] = att.notes

        for dp in duty_pays:
            key_global = (str(dp.employee_id), dp.duty_date.day)
            is_dozing = (dp.attendance_status == AttendanceStatus.OVERTIME_DOZING or 'dozing' in (dp.notes or '').lower())
            is_ot = (dp.duty_type == DutyType.OVERTIME or dp.attendance_status == AttendanceStatus.OVERTIME or dp.rate_source == 'OVERTIME' or 'overtime' in (dp.notes or '').lower())
            is_wp = (dp.attendance_status == AttendanceStatus.WORKED_WEEKLY_OFF or 'worked on week off' in (dp.notes or '').lower() or 'double shift' in (dp.notes or '').lower() or 'wo+ot' in (dp.notes or '').lower())

            global_duty_by_emp_date[key_global].append({
                'type': 'duty_pay',
                'duty_type': dp.duty_type,
                'status': dp.attendance_status,
                'is_ot': is_ot,
                'is_dozing': is_dozing,
                'is_wp': is_wp,
                'site_id': str(dp.site_id) if dp.site_id else None,
                'site_name': dp.site.name if dp.site else 'Unlinked',
                'amount': float(dp.payable_amount)
            })

            if dp.site_id:
                key_site = (str(dp.employee_id), str(dp.site_id), dp.duty_date.day)
                entry = duty_by_emp_site_date[key_site]
                if is_dozing:
                    entry['overtime_dozing'] = dp
                elif is_ot:
                    entry['overtime'] = dp
                else:
                    entry['primary'] = dp.attendance_status
                    entry['primary_dp'] = dp
                if dp.notes:
                    entry['notes'] = dp.notes

        # Pre-fetch any employees that have duty records outside an ACTIVE deployment at that site
        # (including guards transferred/relieved to another active site mid-month)
        deployed_emps_dict = {
            str(dep.employee_id): dep.employee
            for dep in all_deployments
            if dep.employee_id and dep.employee and not dep.employee.is_deleted
        }
        all_site_emp_ids_from_duties = {k[0] for k in duty_by_emp_site_date.keys()}
        extra_emp_ids_needed = all_site_emp_ids_from_duties - set(deployed_emps_dict.keys())
        extra_emps_dict = dict(deployed_emps_dict)
        if extra_emp_ids_needed:
            for emp in Employee.objects.filter(id__in=extra_emp_ids_needed, company=company, is_deleted=False).select_related('designation'):
                extra_emps_dict[str(emp.id)] = emp

        # 6. Process each site block in-memory (O(1) lookups)
        site_blocks = []

        for site in sites_qs:
            site_id_str = str(site.id)
            posts = posts_by_site.get(site.id, [])
            site_deployments = deployments_by_site.get(site.id, [])
            site_lines = lines_by_loc_name.get(site.name.strip().lower(), [])
            if not site_lines and site.crm_entity_id:
                site_lines = lines_by_cust_id.get(str(site.crm_entity_id), [])

            loc_pair = (str(site.crm_entity_id), site.name.strip().lower()) if site.crm_entity_id else None
            cloc = client_locs_by_pair.get(loc_pair) if loc_pair else None
            site_revs = revs_by_pair.get(loc_pair, []) if loc_pair else []
            eff_target_date = today if is_current_month else end_date

            site_requirements = []
            supervisors_req = 0
            supervisors_sal = Decimal('0.00')
            guards_req = 0
            guards_sal = Decimal('0.00')
            overtime_rate = MonthlyMusterService.get_site_overtime_rate(
                site, days_in_month=days_in_month, prefetched_lines=site_lines, prefetched_posts=posts
            )
            dozing_overtime_rate = MonthlyMusterService.get_site_dozing_overtime_rate(
                site, days_in_month=days_in_month, prefetched_lines=site_lines, prefetched_posts=posts,
                target_date=eff_target_date, prefetched_revs=site_revs
            )

            # Deduplicate posts by required_designation_id / normalized title to prevent duplicate rows
            deduped_posts = []
            seen_post_keys = set()
            # Prioritize posts with active deployments or clean non-parenthesized names
            sorted_posts = sorted(
                posts,
                key=lambda p: (
                    0 if '(' not in (p.post_name or '') else 1,
                    -p.required_headcount
                )
            )
            for p in sorted_posts:
                key = str(p.required_designation_id) if p.required_designation_id else (p.post_name or '').strip().lower().replace('(', '').replace(')', '').replace('-', ' ').strip()
                if key in seen_post_keys:
                    continue
                seen_post_keys.add(key)
                deduped_posts.append(p)

            for p in deduped_posts:
                desig_obj = p.required_designation
                desig_title = desig_obj.name if desig_obj else (p.post_name or 'Security Guard')
                explicit_code = getattr(desig_obj, 'code', '') or ''
                desig_code = MonthlyMusterService.normalize_designation_code(desig_title, explicit_code)

                if desig_code == 'SUP':
                    supervisors_req += p.required_headcount
                    if p.monthly_pay_rate and p.monthly_pay_rate > supervisors_sal:
                        supervisors_sal = p.monthly_pay_rate
                elif desig_code == 'GD':
                    guards_req += p.required_headcount
                    if p.monthly_pay_rate and p.monthly_pay_rate > guards_sal:
                        guards_sal = p.monthly_pay_rate
                else:
                    if p.monthly_pay_rate and p.monthly_pay_rate > guards_sal:
                        guards_sal = p.monthly_pay_rate

                p_ot = MonthlyMusterService.get_site_overtime_rate(
                    site, desig=desig_obj, days_in_month=days_in_month, prefetched_lines=site_lines, prefetched_posts=posts
                )
                p_dozing_ot = MonthlyMusterService.get_site_dozing_overtime_rate(
                    site, desig=desig_obj, days_in_month=days_in_month, prefetched_lines=site_lines, prefetched_posts=posts,
                    target_date=eff_target_date, prefetched_revs=site_revs
                )
                site_requirements.append({
                    'post_id': str(p.id),
                    'post_name': p.post_name,
                    'designation_id': str(desig_obj.id) if desig_obj else None,
                    'designation_code': desig_code,
                    'designation_name': desig_title,
                    'required_headcount': p.required_headcount,
                    'monthly_pay_rate': float(p.monthly_pay_rate or Decimal('35000.00')),
                    'overtime_rate': float(p_ot if p_ot > Decimal('0.00') else overtime_rate),
                    'dozing_overtime_rate': float(p_dozing_ot if p_dozing_ot > Decimal('0.00') else dozing_overtime_rate)
                })

            # If no posts are defined yet for this site, provide default selectable requirements:
            if not site_requirements:
                site_requirements = [
                    {
                        'post_id': None,
                        'post_name': 'General Security Guard',
                        'designation_id': str(gd_desig_default.id) if gd_desig_default else None,
                        'designation_code': 'GD',
                        'designation_name': gd_desig_default.name if gd_desig_default else 'Security Guard',
                        'required_headcount': guards_req or 0,
                        'monthly_pay_rate': float(guards_sal or Decimal('35000.00')),
                        'overtime_rate': float(overtime_rate),
                        'dozing_overtime_rate': float(dozing_overtime_rate)
                    },
                    {
                        'post_id': None,
                        'post_name': 'Site Supervisor',
                        'designation_id': str(sup_desig_default.id) if sup_desig_default else None,
                        'designation_code': 'SUP',
                        'designation_name': sup_desig_default.name if sup_desig_default else 'Security Supervisor',
                        'required_headcount': supervisors_req or 0,
                        'monthly_pay_rate': float(supervisors_sal or Decimal('45000.00')),
                        'overtime_rate': float(overtime_rate),
                        'dozing_overtime_rate': float(dozing_overtime_rate)
                    }
                ]

            # Find all employees actively deployed to this site for this month
            employee_dict = {}
            for dep in site_deployments:
                emp = dep.employee
                if emp and not emp.is_deleted:
                    is_perm = (dep.assignment_type == DeploymentAssignmentType.PERMANENT)
                    employee_dict[str(emp.id)] = {
                        'employee': emp,
                        'is_primary': is_perm,
                        'deployment': dep,
                        'is_relieved': False,
                        'relieved_date': None,
                    }

            # Plus any employees who have earned attendance/duty pay recorded at this site in this month (e.g. relieved mid-month)
            site_emp_ids_from_duties = {
                k[0] for k in duty_by_emp_site_date.keys() if k[1] == site_id_str
            }
            extra_emp_ids = site_emp_ids_from_duties - set(employee_dict.keys())
            for extra_id in extra_emp_ids:
                emp = extra_emps_dict.get(extra_id)
                if emp:
                    rel_dep = relieved_dep_by_emp_site.get((extra_id, site_id_str))
                    rel_dt = (rel_dep.relieved_date or rel_dep.end_date) if rel_dep else None
                    employee_dict[extra_id] = {
                        'employee': emp,
                        'is_primary': False,
                        'deployment': rel_dep,
                        'is_relieved': bool(rel_dep is not None),
                        'relieved_date': rel_dt.isoformat() if rel_dt else None,
                    }

            # Build guard rows
            guards_data = []
            daily_totals = {d: 0 for d in range(1, days_in_month + 1)}
            daily_vacations = {d: 0 for d in range(1, days_in_month + 1)}

            # Sort employees: Supervisors first (based on site deployment role), then by code
            def get_sort_key(x):
                dep = x.get('deployment')
                role_str = ''
                if dep and dep.designation:
                    role_str = dep.designation.name.lower()
                elif dep and dep.post and dep.post.required_designation:
                    role_str = dep.post.required_designation.name.lower()
                elif x['employee'].designation:
                    role_str = x['employee'].designation.name.lower()
                is_sup = 0 if 'supervisor' in role_str else 1
                return (is_sup, x['employee'].display_code or '')

            sorted_emps = sorted(employee_dict.values(), key=get_sort_key)

            for item in sorted_emps:
                emp = item['employee']
                emp_id_str = str(emp.id)
                dep = item.get('deployment')
                
                # PREFER DEPLOYMENT DESIGNATION/ROLE AT THIS SPECIFIC SITE
                desig_code_explicit = ''
                post_title = ''
                if dep and dep.post:
                    post_title = (dep.post.required_designation.name if dep.post.required_designation else '') or dep.post.post_name or ''

                dep_desig_title = dep.designation.name if (dep and dep.designation) else ''

                p_low = post_title.lower()
                d_low = dep_desig_title.lower()
                has_specific_p = any(k in p_low for k in ['civil', 'ex-army', 'ex army', 'ssg'])
                has_specific_d = any(k in d_low for k in ['civil', 'ex-army', 'ex army', 'ssg'])

                if has_specific_p and not has_specific_d:
                    desig_title = post_title
                    if dep and dep.post and dep.post.required_designation:
                        desig_code_explicit = getattr(dep.post.required_designation, 'code', '') or ''
                elif dep_desig_title:
                    desig_title = dep_desig_title
                    desig_code_explicit = getattr(dep.designation, 'code', '') or ''
                elif post_title:
                    desig_title = post_title
                    if dep and dep.post and dep.post.required_designation:
                        desig_code_explicit = getattr(dep.post.required_designation, 'code', '') or ''
                else:
                    desig_title = emp.designation.name if emp.designation else 'Guard'
                    desig_code_explicit = getattr(emp.designation, 'code', '') or ''
                
                # Abbreviate designation for compact table badge
                desig_code = MonthlyMusterService.normalize_designation_code(desig_title, desig_code_explicit)

                days_map = {}
                count_p = 0
                count_ot = 0
                count_od = 0
                count_po = 0
                count_pod = 0
                count_wo = 0
                count_wp = 0
                count_g0 = 0
                count_g1 = 0
                count_g2 = 0
                count_a = 0
                count_l = 0

                for d in range(1, days_in_month + 1):
                    site_duty = duty_by_emp_site_date.get((emp_id_str, site_id_str, d))

                    code = ''
                    if site_duty:
                        has_prim = site_duty.get('primary') is not None
                        has_ot = site_duty.get('overtime') is not None
                        has_od = site_duty.get('overtime_dozing') is not None
                        prim_st = site_duty.get('primary')

                        if has_prim and has_od and prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                            code = 'POD'
                            count_pod += 1
                            daily_totals[d] += 2
                        elif has_prim and has_ot and prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                            code = 'PO'
                            count_po += 1
                            daily_totals[d] += 2
                        elif has_od and (not has_prim or prim_st in [AttendanceStatus.OVERTIME_DOZING, 'OVERTIME_DOZING', 'OD']):
                            code = 'OD'
                            count_od += 1
                            daily_totals[d] += 1
                        elif has_ot and (not has_prim or prim_st in [AttendanceStatus.OVERTIME, 'OVERTIME', 'O']):
                            code = 'O'
                            count_ot += 1
                            daily_totals[d] += 1
                        elif has_prim:
                            if prim_st in [AttendanceStatus.OVERTIME_DOZING, 'OVERTIME_DOZING', 'OD']:
                                code = 'OD'
                                count_od += 1
                                daily_totals[d] += 1
                            elif prim_st in [AttendanceStatus.OVERTIME, 'OVERTIME', 'O']:
                                code = 'O'
                                count_ot += 1
                                daily_totals[d] += 1
                            elif prim_st in [AttendanceStatus.WORKED_WEEKLY_OFF, 'WORKED_WEEKLY_OFF', 'WP', 'DOUBLE_SHIFT']:
                                code = 'WP'
                                count_wp += 1
                                daily_totals[d] += 2
                            elif prim_st in [AttendanceStatus.GAZETTED_G0, 'GAZETTED_G0', 'G0']:
                                code = 'G0'
                                count_g0 += 1
                                daily_totals[d] += 1
                                daily_vacations[d] += 1
                            elif prim_st in [AttendanceStatus.GAZETTED_G1, 'GAZETTED_G1', 'G1']:
                                code = 'G1'
                                count_g1 += 1
                                daily_totals[d] += 2
                            elif prim_st in [AttendanceStatus.GAZETTED_G2, 'GAZETTED_G2', 'G2']:
                                code = 'G2'
                                count_g2 += 1
                                daily_totals[d] += 3
                            elif prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                                code = 'P'
                                count_p += 1
                                daily_totals[d] += 1
                            elif prim_st in [AttendanceStatus.WEEKLY_OFF, 'WEEKLY_OFF', 'WO', 'W']:
                                code = 'W'
                                count_wo += 1
                                daily_totals[d] += 1
                                daily_vacations[d] += 1
                            elif prim_st in [AttendanceStatus.ABSENT, 'ABSENT', 'A']:
                                code = 'A'
                                count_a += 1
                            elif prim_st in ['LEAVE', 'PAID_LEAVE', 'SICK_LEAVE', 'L', 'PL', AttendanceStatus.ON_LEAVE, AttendanceStatus.PAID_LEAVE, AttendanceStatus.UNPAID_LEAVE]:
                                code = 'L'
                                count_l += 1
                                daily_vacations[d] += 1
                    else:
                        code = ''

                    days_map[str(d)] = code

                is_relieved_here = bool(item.get('is_relieved'))
                guards_data.append({
                    'employee_id': emp_id_str,
                    'employee_code': emp.display_code,
                    'system_id': emp.system_id,
                    'name': f"{emp.first_name} {emp.last_name}".strip(),
                    'is_restricted': bool(getattr(emp, 'is_restricted', False)),
                    'is_relieved': is_relieved_here,
                    'relieved_date': item.get('relieved_date'),
                    'deployment_start_date': dep.start_date.isoformat() if (dep and not is_relieved_here and dep.start_date) else None,
                    'deployment_status': 'RELIEVED' if is_relieved_here else ('ACTIVE' if dep else 'DUTY_ONLY'),
                    'current_deployed_site_name': active_site_name_by_emp.get(emp_id_str) if is_relieved_here else None,
                    'designation': desig_code,
                    'designation_full': desig_title,
                    'post_id': str(dep.post_id) if dep and dep.post_id else None,
                    'designation_id': str(dep.designation_id) if dep and dep.designation_id else None,
                    'background_type': getattr(emp, 'background_type', 'CIVILIAN'),
                    'is_primary': item['is_primary'],
                    'days': days_map,
                    'total_present': count_p + count_po + count_pod,
                    'total_ot': count_ot + count_po,
                    'total_od': count_od + count_pod,
                    'total_wo': count_wo,
                    'total_wp': count_wp,
                    'total_ds': count_wp,
                    'total_g0': count_g0,
                    'total_g1': count_g1,
                    'total_g2': count_g2,
                    'total_po': count_po,
                    'total_pod': count_pod,
                    'total_absent': count_a,
                    'total_leave': count_l,
                    'payable_days': count_p + count_po + count_pod + count_wo + (count_wp * 2) + count_g0 + (count_g1 * 2) + (count_g2 * 3),
                })

            eff_dt = site_eff_date_map.get(site_id_str) or getattr(site, 'inactive_effective_date', None)

            daily_required_shifts = {}
            requirement_periods = []
            if site_revs:
                segments = get_month_segments(cloc, year, month, live_lines=site_lines, prefetched_revs=site_revs)
                # Precompute designation/post lookup for matching requirements entries
                desig_by_name = {d_title.lower(): (d_id, d_title) for d_id, d_title in designation_map.items() if d_title}
                post_by_desig_title = {}
                for p in deduped_posts:
                    pt = (p.required_designation.name if p.required_designation else p.post_name or '').strip().lower()
                    post_by_desig_title[pt] = p

                for seg in segments:
                    seg_start = seg['start_date']
                    seg_end = seg['end_date']
                    seg_lines = seg['snapshot'].get('service_lines') or []
                    seg_reqs = []
                    seg_sup_req = 0
                    seg_sup_sal = Decimal('0.00')
                    seg_gd_req = 0
                    seg_gd_sal = Decimal('0.00')
                    seg_total_req = 0

                    for rl in seg_lines:
                        qty = int(rl.get('quantity') or 0)
                        if qty <= 0:
                            continue
                        seg_total_req += qty
                        st_name = str(rl.get('service_type_name') or 'Security Guard').strip()
                        st_code = str(rl.get('service_type_code') or '').strip()
                        d_code = MonthlyMusterService.normalize_designation_code(st_name, st_code)
                        sal = Decimal(str(rl.get('guard_salary') or 0))
                        ot_manual_monthly = Decimal(str(rl.get('single_ot_rate') or rl.get('double_ot_rate') or 0))
                        ot_manual = (
                            (ot_manual_monthly / Decimal(str(days_in_month))).quantize(Decimal('0.01'))
                            if (ot_manual_monthly > Decimal('0.00') and days_in_month > 0)
                            else Decimal('0.00')
                        )
                        daily_sal = (sal / Decimal(str(days_in_month))).quantize(Decimal('0.01')) if (sal > 0 and days_in_month > 0) else overtime_rate

                        if d_code == 'SUP':
                            seg_sup_req += qty
                            if sal > seg_sup_sal:
                                seg_sup_sal = sal
                        elif d_code == 'GD':
                            seg_gd_req += qty
                            if sal > seg_gd_sal:
                                seg_gd_sal = sal
                        else:
                            if sal > seg_gd_sal:
                                seg_gd_sal = sal

                        matched_post = post_by_desig_title.get(st_name.lower())
                        matched_desig_id = str(matched_post.required_designation_id) if (matched_post and matched_post.required_designation_id) else None
                        if not matched_desig_id:
                            for d_id, d_t in designation_map.items():
                                if d_t and (st_name.lower() in d_t.lower() or d_t.lower() in st_name.lower()):
                                    matched_desig_id = str(d_id)
                                    break
                        seg_reqs.append({
                            'post_id': str(matched_post.id) if matched_post else None,
                            'post_name': matched_post.post_name if matched_post else st_name,
                            'designation_id': matched_desig_id,
                            'designation_code': d_code,
                            'designation_name': st_name,
                            'required_headcount': qty,
                            'monthly_pay_rate': float(sal if sal > 0 else Decimal('35000.00')),
                            'overtime_rate': float(daily_sal),
                            'dozing_overtime_rate': float(ot_manual if ot_manual > 0 else dozing_overtime_rate),
                        })

                    for d_num in range(seg_start.day, seg_end.day + 1):
                        cur_dt = date(year, month, d_num)
                        if eff_dt and cur_dt >= eff_dt:
                            daily_required_shifts[str(d_num)] = 0
                        else:
                            daily_required_shifts[str(d_num)] = seg_total_req

                    code_counts = defaultdict(int)
                    for sr in seg_reqs:
                        code_counts[sr['designation_code']] += sr['required_headcount']
                    summary_parts = [f"{cnt} {cd}" for cd, cnt in code_counts.items() if cnt > 0]
                    requirement_periods.append({
                        'start_day': seg_start.day,
                        'end_day': seg_end.day,
                        'effective_from': seg['snapshot'].get('effective_from').isoformat() if seg['snapshot'].get('effective_from') else seg_start.isoformat(),
                        'total_required': seg_total_req,
                        'summary': ' '.join(summary_parts) if summary_parts else '0 GD',
                        'requirements': seg_reqs,
                    })

                if requirement_periods:
                    # Pick today's period if viewing current month, else latest active period in month
                    chosen_period = requirement_periods[-1]
                    if is_current_month:
                        for rp in requirement_periods:
                            if rp['start_day'] <= today.day <= rp['end_day']:
                                chosen_period = rp
                                break
                    if chosen_period['requirements']:
                        site_requirements = chosen_period['requirements']
                    supervisors_req = sum(r['required_headcount'] for r in site_requirements if r['designation_code'] == 'SUP')
                    guards_req = sum(r['required_headcount'] for r in site_requirements if r['designation_code'] == 'GD')
            else:
                base_daily_req = sum(int(r.get('required_headcount') or 0) for r in site_requirements)
                for d_num in range(1, days_in_month + 1):
                    cur_dt = date(year, month, d_num)
                    daily_required_shifts[str(d_num)] = 0 if (eff_dt and cur_dt >= eff_dt) else base_daily_req
                code_counts = defaultdict(int)
                for sr in site_requirements:
                    code_counts[sr['designation_code']] += int(sr.get('required_headcount') or 0)
                summary_parts = [f"{cnt} {cd}" for cd, cnt in code_counts.items() if cnt > 0]
                requirement_periods.append({
                    'start_day': 1,
                    'end_day': days_in_month,
                    'effective_from': start_date.isoformat(),
                    'total_required': base_daily_req,
                    'summary': ' '.join(summary_parts) if summary_parts else '0 GD',
                    'requirements': site_requirements,
                })

            site_blocks.append({
                'site_id': site_id_str,
                'site_name': site.name,
                'customer_name': site.crm_entity.name if site.crm_entity else 'Direct Client',
                'is_active': bool(site.is_active),
                'inactive_effective_date': eff_dt.isoformat() if eff_dt else None,
                'supervisors_req': supervisors_req,
                'supervisors_sal': float(supervisors_sal),
                'guards_req': guards_req,
                'guards_sal': float(guards_sal),
                'overtime_rate': float(overtime_rate),
                'dozing_overtime_rate': float(dozing_overtime_rate),
                'requirements': site_requirements,
                'daily_required_shifts': daily_required_shifts,
                'requirement_periods': requirement_periods,
                'guards': guards_data,
                'daily_totals': {str(k): v for k, v in daily_totals.items()},
                'daily_vacations': {str(k): v for k, v in daily_vacations.items()},
            })

        is_frozen = DailyDutyPay.objects.filter(
            company=company,
            duty_date__gte=start_date,
            duty_date__lte=end_date,
            is_frozen=True,
            is_deleted=False
        ).exists()

        config = AutoAttendanceConfig.get_for_company(company)
        return {
            'year': year,
            'month': month,
            'days_in_month': days_in_month,
            'today_day': current_day if is_current_month else (days_in_month if today > end_date else 1),
            'is_frozen': is_frozen,
            'auto_attendance_config': {
                'is_enabled': config.is_enabled,
                'delay_days': config.delay_days,
                'last_run_at': config.last_run_at.isoformat() if config.last_run_at else None,
                'last_run_date': config.last_run_date.isoformat() if config.last_run_date else None,
                'notes': config.notes
            },
            'sites': site_blocks
        }

    @staticmethod
    def save_monthly_muster_updates(company, user, year: int, month: int, updates: list, added_guards: list = None, removed_guards: list = None):
        """
        Atomically saves cell updates into WorkforceAttendance and DailyDutyPay.
        Enforces strict cross-location validation (AttendanceValidationService).
        Handles newly added guards and removed guards.
        """
        days_in_month = calendar.monthrange(year, month)[1]
        updates = updates or []
        added_guards = added_guards or []
        removed_guards = removed_guards or []

        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations
        from security_crm.models import ClientLocation
        sync_scheduled_location_inactivations(company)

        # Enforce location inactivation effective date rules before mutating any data
        referenced_site_ids = (
            {str(u.get('site_id')) for u in updates if u.get('site_id')}
            | {str(a.get('site_id')) for a in added_guards if a.get('site_id')}
            | {str(r.get('site_id')) for r in removed_guards if r.get('site_id')}
        )
        if referenced_site_ids:
            ref_sites = {
                str(s.id): s
                for s in OperationalSite.objects.filter(id__in=referenced_site_ids, company=company).select_related('crm_entity')
            }
            loc_eff_lookup = {
                (str(l['customer_id']), (l['name'] or '').strip().lower()): (l['is_active'], l['inactive_effective_date'])
                for l in ClientLocation.objects.filter(company=company, is_deleted=False).values(
                    'customer_id', 'name', 'is_active', 'inactive_effective_date'
                )
            }

            def _site_eff_meta(site_obj):
                loc_pair = (str(site_obj.crm_entity_id), (site_obj.name or '').strip().lower()) if site_obj.crm_entity_id else None
                loc_info = loc_eff_lookup.get(loc_pair) if loc_pair else None
                eff_active = bool(site_obj.is_active) and (bool(loc_info[0]) if loc_info else True)
                eff_date = site_obj.inactive_effective_date or (loc_info[1] if loc_info else None)
                return eff_active, eff_date

            for up in updates:
                sid = str(up.get('site_id') or '')
                site_obj = ref_sites.get(sid)
                if not site_obj:
                    continue
                eff_active, eff_date = _site_eff_meta(site_obj)
                if not eff_active and eff_date is None:
                    raise ValidationError({
                        'detail': f"Location '{site_obj.name}' is inactive. Attendance cannot be added, updated, or deleted."
                    })
                if eff_date is not None:
                    day_num = int(up.get('day') or 0)
                    target_dt = date(year, month, day_num)
                    if (target_dt.year, target_dt.month) > (eff_date.year, eff_date.month):
                        raise ValidationError({
                            'detail': f"Location '{site_obj.name}' became inactive on {eff_date.strftime('%Y-%m-%d')}. Attendance cannot be modified after that month."
                        })
                    if target_dt >= eff_date:
                        raise ValidationError({
                            'detail': f"Location '{site_obj.name}' is inactive effective {eff_date.strftime('%Y-%m-%d')}. Attendance can only be added, updated, or deleted before {eff_date.strftime('%Y-%m-%d')}."
                        })

                # Block adding attendance on a site after a guard has been RELIEVED from it (unless they have an ACTIVE deployment there)
                up_emp_id = up.get('employee_id')
                up_code = str(up.get('code') or '').strip()
                if up_emp_id and up_code:
                    day_num = int(up.get('day') or 0)
                    target_dt = date(year, month, day_num)
                    has_active_here = Deployment.objects.filter(
                        company=company,
                        site_id=sid,
                        employee_id=up_emp_id,
                        status=DeploymentStatus.ACTIVE,
                        is_deleted=False,
                    ).exists()
                    if not has_active_here:
                        latest_rel = Deployment.objects.filter(
                            company=company,
                            site_id=sid,
                            employee_id=up_emp_id,
                            status=DeploymentStatus.RELIEVED,
                            is_deleted=False,
                        ).order_by('-relieved_date', '-end_date', '-updated_at').first()
                        if latest_rel:
                            rel_dt = latest_rel.relieved_date or latest_rel.end_date
                            if rel_dt and target_dt > rel_dt:
                                emp_rel = Employee.objects.filter(id=up_emp_id, company=company).first()
                                emp_lbl = f"{emp_rel.first_name} {emp_rel.last_name}".strip() if emp_rel else str(up_emp_id)
                                raise ValidationError({
                                    'detail': f"Guard '{emp_lbl}' was relieved from '{site_obj.name}' on {rel_dt.strftime('%Y-%m-%d')}. Attendance cannot be added after the relief date."
                                })

            for item in added_guards + removed_guards:
                sid = str(item.get('site_id') or '')
                site_obj = ref_sites.get(sid)
                if not site_obj:
                    continue
                eff_active, eff_date = _site_eff_meta(site_obj)
                if not eff_active and (eff_date is None or (year, month) > (eff_date.year, eff_date.month)):
                    raise ValidationError({
                        'detail': f"Location '{site_obj.name}' is inactive for {year}-{month:02d}. Roster changes are not allowed."
                    })

        # 1. Authoritative cross-location validation
        val_res = AttendanceValidationService.validate_monthly_muster_batch(
            company=company,
            year=year,
            month=month,
            updates=updates
        )
        normalized_updates = val_res.get('normalized_updates', [])

        with transaction.atomic():
            start_date = date(year, month, 1)
            end_date = date(year, month, days_in_month)

            is_frozen = DailyDutyPay.objects.filter(
                company=company,
                duty_date__gte=start_date,
                duty_date__lte=end_date,
                is_frozen=True,
                is_deleted=False
            ).exists()
            if is_frozen:
                raise ValidationError({'detail': 'This month is permanently frozen and locked for payroll. Changes cannot be saved.'})

            # 2. Process Removed Guards
            is_hr_or_admin = bool(user and (user.is_superuser or getattr(user, 'role', '') in ('super_admin', 'admin', 'hr') or getattr(user, 'department', '') == 'HR'))
            for rm in removed_guards:
                rm_site_id = rm.get('site_id')
                rm_emp_id = rm.get('employee_id')
                if rm_site_id and rm_emp_id:
                    emp_to_rm = Employee.objects.filter(id=rm_emp_id, company=company).first()
                    if emp_to_rm and emp_to_rm.is_restricted and not is_hr_or_admin:
                        raise ValidationError({
                            'detail': f"Cannot remove guard '{emp_to_rm.first_name} {emp_to_rm.last_name}' ({emp_to_rm.employee_code}). This employee is a Restricted Guard locked by HR. Operations cannot remove this guard from this location."
                        })

                    today_val = timezone.now().date()
                    # Past earned attendance (duty_date <= today_val) is historical and MUST NEVER be deleted!
                    # Only unworked future dates (duty_date > today_val) within the period can be cleaned up if any exist.
                    DailyDutyPay.objects.filter(
                        company=company,
                        site_id=rm_site_id,
                        employee_id=rm_emp_id,
                        duty_date__gt=today_val,
                        duty_date__lte=end_date
                    ).delete()

                    WorkforceAttendance.objects.filter(
                        company=company,
                        site_id=rm_site_id,
                        employee_id=rm_emp_id,
                        date__gt=today_val,
                        date__lte=end_date
                    ).delete()

                    # End/relieve the deployment safely without deleting past deployment history
                    Deployment.objects.filter(
                        company=company,
                        site_id=rm_site_id,
                        employee_id=rm_emp_id,
                        is_deleted=False
                    ).update(
                        status=DeploymentStatus.RELIEVED,
                        end_date=today_val
                    )

            # 3. Process Added Guards
            for add_item in added_guards:
                add_site_id = add_item.get('site_id')
                add_emp_id = add_item.get('employee_id')
                add_post_id = add_item.get('post_id')
                add_desig_id = add_item.get('designation_id')
                add_pay_rate = add_item.get('monthly_pay_rate')

                if add_site_id and add_emp_id:
                    site_obj = OperationalSite.objects.filter(id=add_site_id, company=company).first()
                    emp_obj = Employee.objects.filter(id=add_emp_id, company=company).first()
                    if site_obj and emp_obj:
                        if emp_obj.is_restricted and not is_hr_or_admin:
                            raise ValidationError({
                                'detail': f"Cannot assign guard '{emp_obj.first_name} {emp_obj.last_name}' ({emp_obj.employee_code}). This employee is a Restricted Guard locked by HR. Operations cannot deploy this guard to other locations."
                            })
                        post_obj = None
                        if add_post_id:
                            post_obj = SecurityPost.objects.filter(id=add_post_id, site=site_obj, is_deleted=False).first()
                        if not post_obj:
                            post_obj = SecurityPost.objects.filter(site=site_obj, is_active=True, is_deleted=False).first()

                        contract_obj = post_obj.service_contract if post_obj else None

                        desig_obj = None
                        if add_desig_id:
                            desig_obj = Designation.objects.filter(id=add_desig_id, company=company, is_deleted=False).first()
                        if not desig_obj and post_obj and post_obj.required_designation:
                            desig_obj = post_obj.required_designation
                        if not desig_obj:
                            desig_obj = emp_obj.designation or Designation.objects.filter(company=company, is_deleted=False).first()

                        monthly_sal = Decimal(str(add_pay_rate)) if add_pay_rate else (
                            post_obj.monthly_pay_rate if (post_obj and post_obj.monthly_pay_rate) else None
                        )

                        emp_days = [
                            int(up['day']) for up in normalized_updates
                            if str(up.get('employee_id')) == str(add_emp_id)
                            and str(up.get('site_id')) == str(add_site_id)
                            and str(up.get('code', '')).strip()
                        ]
                        earliest_day = min(emp_days) if emp_days else 1
                        guard_start_date = date(year, month, earliest_day)

                        dep, created = Deployment.objects.get_or_create(
                            company=company,
                            site=site_obj,
                            employee=emp_obj,
                            is_deleted=False,
                            defaults={
                                'start_date': guard_start_date,
                                'assignment_type': DeploymentAssignmentType.TEMPORARY,
                                'status': DeploymentStatus.ACTIVE,
                                'post': post_obj,
                                'service_contract': contract_obj,
                                'designation': desig_obj,
                                'location_monthly_salary': monthly_sal,
                                'assigned_by': user if (user and user.is_authenticated) else None
                            }
                        )
                        if not created:
                            dep.status = DeploymentStatus.ACTIVE
                            update_cols = ['status']
                            if post_obj:
                                dep.post = post_obj
                                update_cols.append('post')
                            if desig_obj:
                                dep.designation = desig_obj
                                update_cols.append('designation')
                            if monthly_sal:
                                dep.location_monthly_salary = monthly_sal
                                update_cols.append('location_monthly_salary')
                            dep.save(update_fields=update_cols)

            # 4. Pre-fetch sites, employees, deployments to optimize processing
            site_ids = list({up['site_id'] for up in normalized_updates if up.get('site_id')})
            emp_ids = list({up['employee_id'] for up in normalized_updates if up.get('employee_id')})

            sites_map = {str(s.id): s for s in OperationalSite.objects.filter(id__in=site_ids, company=company).select_related('crm_entity')}
            emps_map = {str(e.id): e for e in Employee.objects.filter(id__in=emp_ids, company=company).select_related('designation')}
            deployments_qs = Deployment.objects.filter(
                company=company, site_id__in=site_ids, employee_id__in=emp_ids, is_deleted=False
            ).select_related('post', 'designation')
            deployments_map = {(str(d.site_id), str(d.employee_id)): d for d in deployments_qs}

            # 5. Process Normalized Cell Updates
            for up in normalized_updates:
                site_id = up.get('site_id')
                emp_id = up.get('employee_id')
                day = int(up.get('day'))
                code = up.get('code', '')
                target_date = date(year, month, day)

                site = sites_map.get(str(site_id))
                emp = emps_map.get(str(emp_id))
                if not site or not emp:
                    continue

                guard_dep = deployments_map.get((str(site.id), str(emp.id)))
                effective_post = guard_dep.post if guard_dep and guard_dep.post else None
                effective_desig = guard_dep.designation if guard_dep and guard_dep.designation else emp.designation

                # Dynamically resolve daily rate prioritizing CRM LocationEffectiveRevision / ProposalServiceLine (Location Guard Salary)
                daily_rate = MonthlyMusterService.get_site_guard_daily_rate(
                    site,
                    desig=effective_desig,
                    fallback_monthly_salary=(guard_dep.location_monthly_salary if guard_dep and guard_dep.location_monthly_salary else (effective_post.monthly_pay_rate if effective_post and effective_post.monthly_pay_rate else None)),
                    days_in_month=days_in_month,
                    target_date=target_date,
                )
                # Active Overtime (O) rate strictly equals 1 full day base salary, identical to Present (P)
                ot_rate = daily_rate
                # Overtime Dozing (OD) daily rate = monthly OD amount / days_in_month (28/29/30/31)
                dozing_ot_rate = MonthlyMusterService.get_site_dozing_overtime_rate(
                    site, desig=effective_desig, days_in_month=days_in_month, target_date=target_date
                )

                if code == 'P':
                    # 1. Primary WorkforceAttendance
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.PRESENT,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Present at {site.name}'
                        }
                    )
                    # 2. Primary DailyDutyPay
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.PRESENT,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Primary Duty at {site.name}'
                        }
                    )
                    # Clean up overtime records at THIS site
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code == 'O':
                    # Standalone Active Overtime duty at this site (primary shift is at another location)
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.OVERTIME,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Active Overtime Shift at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.OVERTIME,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.OVERTIME,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Active Overtime Shift at {site.name}'
                        }
                    )
                    # Delete any primary duty pay at THIS site
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.PRIMARY
                    ).delete()
                    # Delete any primary attendance or other OT attendance at THIS site
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site
                    ).exclude(status=AttendanceStatus.OVERTIME).delete()

                elif code == 'OD':
                    # Standalone Overtime Dozing duty at this site
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.OVERTIME_DOZING,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Overtime Dozing Shift at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.OVERTIME,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.OVERTIME_DOZING,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': dozing_ot_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': dozing_ot_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Overtime Dozing Shift at {site.name}'
                        }
                    )
                    # Delete any primary duty pay at THIS site
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.PRIMARY
                    ).delete()
                    # Delete any primary attendance or other OT attendance at THIS site
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site
                    ).exclude(status=AttendanceStatus.OVERTIME_DOZING).delete()

                elif code == 'PO':
                    # Present + Active Overtime at the SAME site
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.PRESENT,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Present Shift at {site.name}'
                        }
                    )
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.OVERTIME,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Active Overtime Shift at {site.name}'
                        }
                    )
                    # Delete any leftover OVERTIME_DOZING attendance at this site
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status=AttendanceStatus.OVERTIME_DOZING
                    ).delete()
                    # 3. Primary DailyDutyPay
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.PRESENT,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Primary Shift at {site.name}'
                        }
                    )
                    # 4. Overtime DailyDutyPay (Active OT = daily_rate)
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.OVERTIME,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.OVERTIME,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Active Overtime Shift at {site.name}'
                        }
                    )

                elif code == 'POD':
                    # Present + Overtime Dozing at the SAME site
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.PRESENT,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Present Shift at {site.name}'
                        }
                    )
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.OVERTIME_DOZING,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Overtime Dozing Shift at {site.name}'
                        }
                    )
                    # Delete any leftover active OVERTIME attendance at this site
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status=AttendanceStatus.OVERTIME
                    ).delete()
                    # 3. Primary DailyDutyPay
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.PRESENT,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Primary Shift at {site.name}'
                        }
                    )
                    # 4. Overtime DailyDutyPay (Dozing OT = dozing_ot_rate)
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.OVERTIME,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.OVERTIME_DOZING,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': dozing_ot_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': dozing_ot_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Overtime Dozing Shift at {site.name}'
                        }
                    )

                elif code == 'WP':
                    # Worked on Week Off (Policy A: Double Pay = Base + Base = 2x daily rate)
                    wp_total_pay = (daily_rate * Decimal('2.00')).quantize(Decimal('0.01'))
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.WORKED_WEEKLY_OFF,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Worked on Week Off at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.WORKED_WEEKLY_OFF,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('200.00'),
                            'payable_amount': wp_total_pay,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Worked on Week Off (Double Pay: Base {daily_rate} + Base {daily_rate}) at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code == 'W':
                    # Scheduled Weekly Off (Base salary covers this day; 100% daily rate)
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.WEEKLY_OFF,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Scheduled Weekly Off at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.WEEKLY_OFF,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('100.00'),
                            'payable_amount': daily_rate,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Scheduled Weekly Off at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code == 'A':
                    # Genuine Absence (0% payable)
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.ABSENT,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Absent at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.ABSENT,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('0.00'),
                            'payable_amount': Decimal('0.00'),
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Absent at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code == 'L':
                    # Unpaid Leave (0% payable)
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=AttendanceStatus.UNPAID_LEAVE,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': f'Muster: Unpaid Leave at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': AttendanceStatus.UNPAID_LEAVE,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': Decimal('0.00'),
                            'payable_amount': Decimal('0.00'),
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': f'Muster: Unpaid Leave at {site.name}'
                        }
                    )
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code in ('G0', 'G1', 'G2'):
                    if code == 'G0':
                        g_status = AttendanceStatus.GAZETTED_G0
                        g_mult = Decimal('1.00')
                        g_pct = Decimal('100.00')
                        g_note = f'Muster: Gazetted Holiday G0 (1x Day Pay: {daily_rate}) at {site.name}'
                    elif code == 'G1':
                        g_status = AttendanceStatus.GAZETTED_G1
                        g_mult = Decimal('2.00')
                        g_pct = Decimal('200.00')
                        g_note = f'Muster: Gazetted Holiday + 1 Duty G1 (2x Pay: Holiday {daily_rate} + Duty {daily_rate}) at {site.name}'
                    else:
                        g_status = AttendanceStatus.GAZETTED_G2
                        g_mult = Decimal('3.00')
                        g_pct = Decimal('300.00')
                        g_note = f'Muster: Gazetted Holiday + 2 Duties G2 (3x Pay: Holiday {daily_rate} + 2 Duties {daily_rate * 2}) at {site.name}'

                    g_total_pay = (daily_rate * g_mult).quantize(Decimal('0.01'))
                    WorkforceAttendance.objects.update_or_create(
                        company=company,
                        employee=emp,
                        date=target_date,
                        status=g_status,
                        defaults={
                            'site': site,
                            'is_finalized': True,
                            'recorded_by': user if (user and user.is_authenticated) else None,
                            'notes': g_note
                        }
                    )
                    DailyDutyPay.objects.update_or_create(
                        company=company,
                        employee=emp,
                        duty_date=target_date,
                        duty_type=DutyType.PRIMARY,
                        roster=None,
                        defaults={
                            'site': site,
                            'attendance_status': g_status,
                            'rate_source': DailyPayRateSource.POST_RATE,
                            'client': site.crm_entity,
                            'daily_payable_rate': daily_rate,
                            'payable_percentage': g_pct,
                            'payable_amount': g_total_pay,
                            'calculation_status': DailyPayCalculationStatus.CALCULATED,
                            'notes': g_note
                        }
                    )
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site, duty_type=DutyType.OVERTIME
                    ).delete()
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site, status__in=[AttendanceStatus.OVERTIME, AttendanceStatus.OVERTIME_DOZING]
                    ).delete()

                elif code == '':
                    # Cleared cell: remove duty pay ONLY for THIS site!
                    DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, site=site
                    ).delete()

                    # Remove attendance records recorded for this site
                    WorkforceAttendance.objects.filter(
                        company=company, employee=emp, date=target_date, site=site
                    ).delete()

                    # If guard has remaining duty at another site on this date, ensure primary attendance is synced
                    other_site_duty = DailyDutyPay.objects.filter(
                        company=company, employee=emp, duty_date=target_date, duty_type=DutyType.PRIMARY
                    ).exclude(site=site).first()

                    if other_site_duty:
                        WorkforceAttendance.objects.update_or_create(
                            company=company,
                            employee=emp,
                            date=target_date,
                            status=other_site_duty.attendance_status,
                            defaults={
                                'site': other_site_duty.site,
                                'is_finalized': True,
                                'recorded_by': user if (user and user.is_authenticated) else None,
                                'notes': f'Muster: Synchronized from primary duty at {other_site_duty.site.name if other_site_duty.site else "Other Site"}'
                            }
                        )

        return {'status': 'success', 'saved_updates': len(normalized_updates), 'added_guards': len(added_guards), 'removed_guards': len(removed_guards)}

    @staticmethod
    def import_monthly_muster_excel(company, user, file_obj, year: int, month: int):
        """
        Reads legacy Excel workbook matching the screenshot.
        Detects Location Green Headers, matches sites, reads guard codes,
        and translates cells 1..31.
        """
        wb = openpyxl.load_workbook(file_obj, data_only=True)
        sheet = wb.active
        days_in_month = calendar.monthrange(year, month)[1]
        today = timezone.now().date()
        is_current_month = (today.year == year and today.month == month)
        current_day = today.day if is_current_month else (32 if today > date(year, month, days_in_month) else 0)

        all_sites = list(OperationalSite.objects.filter(company=company, is_deleted=False))
        all_emps = {}
        for e in Employee.objects.filter(company=company, is_deleted=False):
            if e.previous_employee_code:
                c_str = str(e.previous_employee_code).strip()
                all_emps[c_str] = e
                if c_str.isdigit():
                    all_emps[c_str.zfill(6)] = e
                    all_emps[c_str.lstrip('0')] = e
            if e.employee_code:
                all_emps[str(e.employee_code).strip()] = e

        updates_to_save = []
        current_site = None
        imported_sites = set()
        imported_guards = set()

        for row in sheet.iter_rows(values_only=True):
            if not row or not any(row):
                continue

            first_cell = str(row[0] or '').strip()
            # Check if this row is a site header banner
            # In Excel, site header usually appears in Col 0, 1 or 2 with green bar or text
            row_str = " ".join([str(c or '').strip() for c in row[:5]]).strip()

            matched_site = None
            for s in all_sites:
                if s.name.lower() in row_str.lower():
                    matched_site = s
                    break

            if matched_site:
                current_site = matched_site
                imported_sites.add(matched_site.name)
                continue

            if not current_site:
                continue

            # Check if this is a guard row:
            # Typically Col 1 = Code, Col 2 = Desig, Col 3 = Name, or Col 0 = Code
            emp_code = ''
            for cell_val in row[:4]:
                c_str = str(cell_val or '').strip()
                if c_str in all_emps:
                    emp_code = c_str
                    break

            if not emp_code:
                continue

            emp = all_emps.get(emp_code)
            if not emp:
                continue

            imported_guards.add(emp_code)

            # Determine where day 1 starts:
            # In sheet screenshot: Col A (#), Col B (Code), Col C (Desig), Col D (Name), Col E (CNIC/Remarks), Col F or G starts Day 1
            # Let's find day 1 column dynamically:
            day_start_col = 5  # default
            for col_idx in range(4, min(10, len(row))):
                val = row[col_idx]
                if str(val).strip() in ['1', 'P', 'p', '0', 'A', 'WO', 'None', '']:
                    day_start_col = col_idx
                    break

            # Read days 1 to days_in_month
            for d in range(1, days_in_month + 1):
                col_idx = day_start_col + (d - 1)
                if col_idx >= len(row):
                    break
                cell_val = str(row[col_idx] or '').strip().upper()

                code = normalize_attendance_code(cell_val)

                if code:
                    updates_to_save.append({
                        'site_id': str(current_site.id),
                        'employee_id': str(emp.id),
                        'day': d,
                        'code': code
                    })

        # Save all updates
        result = MonthlyMusterService.save_monthly_muster_updates(
            company=company,
            user=user,
            year=year,
            month=month,
            updates=updates_to_save
        )

        return {
            'status': 'success',
            'sites_imported': len(imported_sites),
            'guards_imported': len(imported_guards),
            'duties_imported': len(updates_to_save),
            'sites_list': list(imported_sites)
        }

    @staticmethod
    def get_guard_attendance_ledger(company, employee_id: str, year: int = None, month: int = None, date_from=None, date_to=None):
        """
        Provides detailed historical duty & overtime ledger for an individual guard.
        Shows which locations they worked at across dates, with daily wage amounts.
        """
        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).select_related('designation').first()
        if not emp:
            raise ValidationError("Employee not found.")

        if year and month:
            days_in_month = calendar.monthrange(year, month)[1]
            start_date = date(year, month, 1)
            end_date = date(year, month, days_in_month)
        elif date_from and date_to:
            start_date = date_from
            end_date = date_to
        else:
            now = timezone.now().date()
            start_date = date(now.year, now.month, 1)
            end_date = date(now.year, now.month, calendar.monthrange(now.year, now.month)[1])

        duty_pays = DailyDutyPay.objects.filter(
            company=company,
            employee=emp,
            duty_date__gte=start_date,
            duty_date__lte=end_date,
            is_deleted=False
        ).select_related('site', 'client').order_by('duty_date')

        attendances = WorkforceAttendance.objects.filter(
            company=company,
            employee=emp,
            date__gte=start_date,
            date__lte=end_date,
            is_deleted=False
        ).select_related('site').order_by('date')

        ledger_records = []
        total_days_worked = 0
        total_ot_shifts = 0
        total_ot_dozing_shifts = 0
        total_double_shifts = 0
        total_earned = Decimal('0.00')

        # Map by date
        date_records = {}
        for dp in duty_pays:
            d_str = str(dp.duty_date)
            if d_str not in date_records:
                date_records[d_str] = []
            
            is_ot_dozing = (dp.attendance_status == AttendanceStatus.OVERTIME_DOZING)
            is_ot = (dp.attendance_status == AttendanceStatus.OVERTIME or dp.rate_source == 'OVERTIME' or dp.duty_type == DutyType.OVERTIME)
            is_ds = (dp.attendance_status in [AttendanceStatus.DOUBLE_SHIFT, AttendanceStatus.WORKED_WEEKLY_OFF, 'DOUBLE_SHIFT', 'WORKED_WEEKLY_OFF', 'WP'])
            is_leave = (dp.attendance_status in [AttendanceStatus.UNPAID_LEAVE, AttendanceStatus.PAID_LEAVE, AttendanceStatus.ON_LEAVE, 'UNPAID_LEAVE', 'PAID_LEAVE', 'LEAVE'])
            is_absent = (dp.attendance_status in [AttendanceStatus.ABSENT, 'ABSENT'])
            is_wo = (dp.attendance_status in [AttendanceStatus.WEEKLY_OFF, 'WEEKLY_OFF', 'W'])
            
            if is_ot_dozing:
                total_ot_dozing_shifts += 1
                record_duty_type = 'OVERTIME_DOZING'
            elif is_ot:
                total_ot_shifts += 1
                record_duty_type = 'OVERTIME'
            elif is_ds:
                total_double_shifts += 1
                total_days_worked += 2
                record_duty_type = 'WORKED_WEEKLY_OFF'
            elif is_leave:
                record_duty_type = 'UNPAID_LEAVE'
            elif is_absent:
                record_duty_type = 'ABSENT'
            elif is_wo:
                total_days_worked += 1
                record_duty_type = 'WEEKLY_OFF'
            else:
                total_days_worked += 1
                record_duty_type = 'PRESENT'

            total_earned += dp.payable_amount

            date_records[d_str].append({
                'date': d_str,
                'site_name': dp.site.name if dp.site else 'Central',
                'customer_name': dp.client.name if dp.client else '',
                'duty_type': record_duty_type,
                'amount': float(dp.payable_amount),
                'notes': dp.notes or ''
            })

        for att in attendances:
            d_str = str(att.date)
            if att.status in [AttendanceStatus.WEEKLY_OFF, AttendanceStatus.ABSENT, AttendanceStatus.PAID_LEAVE, AttendanceStatus.ON_LEAVE, AttendanceStatus.UNPAID_LEAVE]:
                if d_str not in date_records:
                    date_records[d_str] = []
                    cust_name = ''
                    if att.site and getattr(att.site, 'crm_entity', None):
                        cust_name = att.site.crm_entity.name
                    date_records[d_str].append({
                        'date': d_str,
                        'site_name': att.site.name if att.site else 'Central',
                        'customer_name': cust_name,
                        'duty_type': att.status,
                        'amount': 0.00,
                        'notes': att.notes or ''
                    })

        sorted_days = sorted(date_records.keys())
        for d in sorted_days:
            ledger_records.extend(date_records[d])

        return {
            'employee_id': str(emp.id),
            'employee_code': emp.display_code,
            'system_id': emp.system_id,
            'name': f"{emp.first_name} {emp.last_name}".strip(),
            'designation': emp.designation.name if emp.designation else 'Guard',
            'period_start': str(start_date),
            'period_end': str(end_date),
            'total_days_worked': total_days_worked,
            'total_ot_shifts': total_ot_shifts,
            'total_ot_dozing_shifts': total_ot_dozing_shifts,
            'total_double_shifts': total_double_shifts,
            'total_earned_pkr': float(total_earned),
            'records': ledger_records
        }

    @staticmethod
    def cleanup_orphaned_attendance(company, year: int = None, month: int = None):
        """
        Scans and cleans up all orphaned / dangling DailyDutyPay and WorkforceAttendance records
        associated with deleted, inactive, or unlinked OperationalSites.
        Returns a dict with statistics on purged records.
        """
        from django.db.models import F
        invalid_ddp_filter = (
            Q(site__isnull=True) |
            Q(site__is_deleted=True) |
            Q(site__is_active=False, site__inactive_effective_date__isnull=True) |
            Q(site__is_active=False, site__inactive_effective_date__isnull=False, duty_date__gte=F('site__inactive_effective_date')) |
            Q(site__crm_entity__is_deleted=True) |
            Q(site__crm_entity__active=False)
        )
        invalid_att_filter = (
            Q(site__isnull=True) |
            Q(site__is_deleted=True) |
            Q(site__is_active=False, site__inactive_effective_date__isnull=True) |
            Q(site__is_active=False, site__inactive_effective_date__isnull=False, date__gte=F('site__inactive_effective_date')) |
            Q(site__crm_entity__is_deleted=True) |
            Q(site__crm_entity__active=False)
        )

        ddp_qs = DailyDutyPay.objects.filter(company=company).filter(invalid_ddp_filter).exclude(notes__startswith='Temporary Service:')
        att_qs = WorkforceAttendance.objects.filter(company=company).filter(invalid_att_filter).exclude(notes__startswith='Temporary Service:')

        if year and month:
            days_in_month = calendar.monthrange(year, month)[1]
            start_date = date(year, month, 1)
            end_date = date(year, month, days_in_month)
            ddp_qs = ddp_qs.filter(duty_date__gte=start_date, duty_date__lte=end_date)
            att_qs = att_qs.filter(date__gte=start_date, date__lte=end_date)

        ddp_count = ddp_qs.count()
        att_count = att_qs.count()

        with transaction.atomic():
            ddp_qs.delete()
            att_qs.delete()

        return {
            'status': 'success',
            'cleaned_duty_pays': ddp_count,
            'cleaned_attendances': att_count,
            'message': f"Cleaned up {ddp_count} duty records and {att_count} attendance records from deleted/inactive sites."
        }

    @staticmethod
    def freeze_month(company, year: int, month: int, user=None):
        """
        Permanently freezes all DailyDutyPay and WorkforceAttendance records for the given month.
        Once frozen, records cannot be modified or overwritten by CRM rate updates or muster edits.
        """
        days_in_month = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)

        with transaction.atomic():
            count = DailyDutyPay.objects.filter(
                company=company,
                duty_date__gte=start_date,
                duty_date__lte=end_date,
                is_deleted=False
            ).update(is_frozen=True)

            WorkforceAttendance.objects.filter(
                company=company,
                date__gte=start_date,
                date__lte=end_date,
                is_deleted=False
            ).update(is_finalized=True)

        return {
            'status': 'success',
            'year': year,
            'month': month,
            'frozen_records_count': count,
            'message': f"Monthly Duty Muster records for {month}/{year} are permanently frozen and closed."
        }

    @staticmethod
    def unfreeze_month(company, year: int, month: int, user=None):
        """
        Temporarily unfreezes DailyDutyPay and WorkforceAttendance records for the given month
        so authorized admins/managers can correct accidental freezes or attendance entries.
        """
        days_in_month = calendar.monthrange(year, month)[1]
        start_date = date(year, month, 1)
        end_date = date(year, month, days_in_month)

        with transaction.atomic():
            pay_count = DailyDutyPay.objects.filter(
                company=company,
                duty_date__gte=start_date,
                duty_date__lte=end_date,
                is_deleted=False,
                is_frozen=True
            ).update(is_frozen=False)

            att_count = WorkforceAttendance.objects.filter(
                company=company,
                date__gte=start_date,
                date__lte=end_date,
                is_deleted=False,
                is_finalized=True
            ).update(is_finalized=False)

        return {
            'status': 'success',
            'year': year,
            'month': month,
            'unfrozen_records_count': pay_count,
            'unfrozen_attendance_count': att_count,
            'message': f"Monthly Duty Muster records for {month}/{year} have been temporarily unfrozen and are now editable."
        }

    @staticmethod
    def resolve_auto_attendance_code(prev_code: str) -> str:
        """
        Evaluates attendance code on day (D - 1) and determines auto-attendance code for day D.
        Exact mapping rules:
        - P / 1 -> 'P' (Present)
        - PO / POD -> 'P' (Present + OT resolves to primary Present)
        - WP / D / DS / WO+OT -> 'P' (Worked Weekly Off resolves to Present)
        - W / WO -> 'P' (Weekly Off resolves to Present on next duty)
        - A / ABSENT -> 'A' (Absent)
        - L / PL / SL / LEAVE -> 'L' (Leave)
        - O / OT -> '' (Blank, no duty created)
        - OD / OVERTIME_DOZING -> '' (Blank, no duty created)
        - Blank / None -> '' (Blank, no duty created)
        """
        if not prev_code:
            return ''
        c = str(prev_code).strip().upper()
        if c in ['P', '1', 'PO', 'POD', 'WP', 'D', 'DS', 'WO+OT', 'W', 'WO']:
            return 'P'
        elif c in ['A', 'ABSENT']:
            return 'A'
        elif c in ['L', 'PL', 'SL', 'LEAVE']:
            return 'L'
        elif c in ['O', 'OT', 'OD', 'OVERTIME', 'OVERTIME_DOZING']:
            return ''
        return ''

    @staticmethod
    def get_guard_previous_day_code(company, site, employee, prev_date) -> str:
        """
        Queries and returns the unified attendance code for an employee at a site on prev_date.
        Inspects DailyDutyPay (Primary, Overtime, Overtime Dozing) and falls back to WorkforceAttendance.
        """
        from operations.models import DailyDutyPay, DutyType, AttendanceStatus
        from hrm.models import WorkforceAttendance

        duties = list(DailyDutyPay.objects.filter(
            company=company,
            site=site,
            employee=employee,
            duty_date=prev_date,
            is_deleted=False
        ))

        if duties:
            has_prim = any(d.duty_type == DutyType.PRIMARY for d in duties)
            has_ot = any(d.duty_type == DutyType.OVERTIME for d in duties)
            has_od = any(d.attendance_status == AttendanceStatus.OVERTIME_DOZING for d in duties)
            prim_duty = next((d for d in duties if d.duty_type == DutyType.PRIMARY), None)
            prim_st = prim_duty.attendance_status if prim_duty else None

            if has_prim and has_od and prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                return 'POD'
            elif has_prim and has_ot and prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                return 'PO'
            elif has_od and (not has_prim or prim_st in [AttendanceStatus.OVERTIME_DOZING, 'OVERTIME_DOZING', 'OD']):
                return 'OD'
            elif has_ot and (not has_prim or prim_st in [AttendanceStatus.OVERTIME, 'OVERTIME', 'O']):
                return 'O'
            elif has_prim:
                if prim_st in [AttendanceStatus.OVERTIME_DOZING, 'OVERTIME_DOZING', 'OD']:
                    return 'OD'
                elif prim_st in [AttendanceStatus.OVERTIME, 'OVERTIME', 'O']:
                    return 'O'
                elif prim_st in [AttendanceStatus.WORKED_WEEKLY_OFF, 'WORKED_WEEKLY_OFF', 'WP', AttendanceStatus.DOUBLE_SHIFT, 'DOUBLE_SHIFT']:
                    return 'WP'
                elif prim_st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                    return 'P'
                elif prim_st in [AttendanceStatus.WEEKLY_OFF, 'WEEKLY_OFF', 'WO', AttendanceStatus.OFF_DAY, 'OFF_DAY']:
                    return 'W'
                elif prim_st in [AttendanceStatus.ABSENT, 'ABSENT', 'A']:
                    return 'A'
                elif prim_st in ['LEAVE', 'PAID_LEAVE', 'SICK_LEAVE', 'L', 'PL', AttendanceStatus.ON_LEAVE, AttendanceStatus.PAID_LEAVE, AttendanceStatus.UNPAID_LEAVE]:
                    return 'L'

        # Fallback to WorkforceAttendance
        att = WorkforceAttendance.objects.filter(
            company=company,
            site=site,
            employee=employee,
            date=prev_date,
            is_deleted=False
        ).first()

        if att:
            st = att.status
            if st in [AttendanceStatus.PRESENT, 'PRESENT', 'P']:
                return 'P'
            elif st in [AttendanceStatus.ABSENT, 'ABSENT', 'A']:
                return 'A'
            elif st in [AttendanceStatus.WORKED_WEEKLY_OFF, 'WORKED_WEEKLY_OFF', 'WP', AttendanceStatus.DOUBLE_SHIFT, 'DOUBLE_SHIFT']:
                return 'WP'
            elif st in [AttendanceStatus.WEEKLY_OFF, 'WEEKLY_OFF', 'WO', AttendanceStatus.OFF_DAY, 'OFF_DAY']:
                return 'W'
            elif st in [AttendanceStatus.OVERTIME, 'OVERTIME', 'O']:
                return 'O'
            elif st in [AttendanceStatus.OVERTIME_DOZING, 'OVERTIME_DOZING', 'OD']:
                return 'OD'
            elif st in ['LEAVE', 'PAID_LEAVE', 'SICK_LEAVE', 'L', 'PL', AttendanceStatus.ON_LEAVE, AttendanceStatus.PAID_LEAVE, AttendanceStatus.UNPAID_LEAVE]:
                return 'L'

        return ''

    @staticmethod
    def check_and_trigger_daily_auto_attendance(company, from_scheduler=False):
        """
        Lightweight, self-healing check to run automatic daily attendance for a company
        if today's target date (or any missed days since last_run_date) has not been processed yet.
        Safe to call frequently (e.g. on muster view requests, Celery beat, or startup).
        """
        from django.core.cache import cache
        from operations.models import AutoAttendanceConfig
        from django.utils import timezone
        from datetime import timedelta

        if not company:
            return False

        today = timezone.localdate()
        comp_id = getattr(company, 'id', company)
        cache_key = f"auto_att_checked_{comp_id}_{today.isoformat()}"
        if not from_scheduler:
            try:
                if cache.get(cache_key):
                    return False
            except Exception:
                pass

        config = AutoAttendanceConfig.get_for_company(company)
        if not config or not config.is_enabled:
            if not from_scheduler:
                try:
                    cache.set(cache_key, 1, 120)
                except Exception:
                    pass
            return False

        delay = config.delay_days if config.delay_days is not None else 2
        target_date = today - timedelta(days=delay)

        # Check if already completed today using local timezone date (e.g. Asia/Karachi, not UTC)
        last_run_local_date = (
            timezone.localtime(config.last_run_at).date()
            if config.last_run_at else None
        )
        if config.last_run_date and config.last_run_date >= target_date:
            if last_run_local_date == today:
                if not from_scheduler:
                    try:
                        cache.set(cache_key, 1, 300)
                    except Exception:
                        pass
                return False

        # Execute auto attendance with chronological missed-day catch-up (strict INSERT-ONLY)
        try:
            res = MonthlyMusterService.run_auto_attendance_for_company(
                company=company,
                target_date=target_date,
                fill_month_up_to_target=False,
                overwrite_existing=False,
                catch_up_missed_days=True
            )
            succeeded = res.get('status') == 'success'
            if succeeded and not from_scheduler:
                try:
                    cache.set(cache_key, 1, 300)
                except Exception:
                    pass
            return succeeded
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning('Failed auto attendance self-healing run for company %s: %s', company, e)
            return False

    @staticmethod
    def cleanup_erroneous_auto_backfilled_attendance(company, year=None, month=None):
        """
        No-op self-healing cleanup. User attendance records across past days are immutable
        and are never automatically pruned.
        """
        return {'cleaned_duty_pays': 0, 'cleaned_attendances': 0}

    @staticmethod
    def run_auto_attendance_for_company(
        company,
        user=None,
        target_date=None,
        start_date=None,
        fill_month_up_to_target=False,
        overwrite_existing=False,
        catch_up_missed_days=False,
        max_catch_up_days=14
    ):
        """
        Executes automatic attendance generation for a tenant company based on AutoAttendanceConfig.
        Applies attendance strictly to the target_date (e.g. 2-day lag). When catch_up_missed_days=True
        (used by the scheduled background task / --catch-up CLI flag), any missed days strictly after
        config.last_run_date up to target_date (capped at max_catch_up_days) are processed in
        chronological order so days missed while the app/server was closed are never lost.
        Strict INSERT-ONLY:
          - Automatically creates missing attendance based on (day - 1 day).
          - NEVER overwrites, modifies, or deletes any existing records.
          - Frozen months and inactive sites are always skipped.
        """
        from operations.models import AutoAttendanceConfig, OperationalSite, Deployment, DeploymentStatus, DailyDutyPay
        from hrm.models import WorkforceAttendance
        import calendar
        from datetime import date, timedelta
        from django.utils import timezone

        if not company:
            return {'status': 'error', 'message': 'Company context required.', 'records_created': 0, 'new_records_created': 0, 'existing_records_skipped': 0}

        config = AutoAttendanceConfig.get_for_company(company)
        if not config.is_enabled and target_date is None:
            return {'status': 'disabled', 'message': 'Auto-attendance is disabled for this company.', 'records_created': 0, 'new_records_created': 0, 'existing_records_skipped': 0}

        today = timezone.localdate()
        if target_date is None:
            delay = config.delay_days if config.delay_days is not None else 2
            target_date = today - timedelta(days=delay)
        elif isinstance(target_date, str):
            from datetime import datetime
            target_date = datetime.strptime(target_date.strip(), '%Y-%m-%d').date()

        # Process strictly target_date for manual single-date runs.
        # When catch_up_missed_days or fill_month_up_to_target is enabled and prior days were missed,
        # process chronologically from (last_run_date + 1) through target_date (capped to max_catch_up_days)
        # using strict INSERT-ONLY semantics so no day is permanently skipped or overwritten.
        dates_to_process = [target_date]
        if (catch_up_missed_days or fill_month_up_to_target) and config.last_run_date and config.last_run_date < target_date:
            safe_cap = max(1, int(max_catch_up_days or 14))
            catch_up_start = max(
                config.last_run_date + timedelta(days=1),
                target_date - timedelta(days=safe_cap - 1),
            )
            if catch_up_start <= target_date:
                dates_to_process = []
                curr_d = catch_up_start
                while curr_d <= target_date:
                    dates_to_process.append(curr_d)
                    curr_d += timedelta(days=1)

        total_created = 0
        total_skipped = 0
        days_processed = []

        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations
        sync_scheduled_location_inactivations(company)

        sites = list(OperationalSite.objects.filter(company=company, is_active=True, is_deleted=False))
        if not sites:
            return {'status': 'success', 'message': 'No active operational sites found for this company.', 'records_created': 0, 'new_records_created': 0, 'existing_records_skipped': 0}

        for d in dates_to_process:
            eligible_sites_for_day = [
                s for s in sites
                if not s.inactive_effective_date or d < s.inactive_effective_date
            ]
            if not eligible_sites_for_day:
                continue
            days_in_m = calendar.monthrange(d.year, d.month)[1]
            m_start = date(d.year, d.month, 1)
            m_end = date(d.year, d.month, days_in_m)
            is_frozen = DailyDutyPay.objects.filter(
                company=company,
                duty_date__gte=m_start,
                duty_date__lte=m_end,
                is_frozen=True,
                is_deleted=False
            ).exists()
            if is_frozen:
                continue

            prev_d = d - timedelta(days=1)
            active_deps = list(Deployment.objects.filter(
                company=company,
                site__in=eligible_sites_for_day,
                is_deleted=False,
                status=DeploymentStatus.ACTIVE,
                start_date__lte=d
            ).filter(
                Q(end_date__isnull=True) | Q(end_date__gte=d)
            ).select_related('site', 'employee'))

            # Pre-fetch existing duties and attendance for date d to guarantee strict INSERT-ONLY behavior
            existing_duties = list(DailyDutyPay.objects.filter(
                company=company,
                duty_date=d,
                is_deleted=False
            ).values('employee_id', 'site_id', 'attendance_status', 'duty_type'))

            existing_attendances = list(WorkforceAttendance.objects.filter(
                company=company,
                date=d,
                is_deleted=False
            ).values('employee_id', 'site_id', 'status'))

            # Map existing duties by (employee_id, site_id) and overall employee status
            existing_emp_site_pairs = set()
            emp_day_status = defaultdict(dict)

            for ed in existing_duties:
                e_id = str(ed['employee_id'])
                s_id = str(ed['site_id']) if ed.get('site_id') else ''
                if s_id:
                    existing_emp_site_pairs.add((e_id, s_id))
                st = str(ed.get('attendance_status') or '').strip().upper()
                dt = str(ed.get('duty_type') or '').strip().upper()

                prev_c = emp_day_status[e_id].get(s_id)
                if prev_c:
                    if (prev_c == 'P' and st in ['OVERTIME_DOZING', 'OD']) or (prev_c == 'OD' and dt == 'PRIMARY'):
                        code = 'POD'
                    elif (prev_c == 'P' and (dt == 'OVERTIME' or st in ['OVERTIME', 'O'])) or (prev_c == 'O' and dt == 'PRIMARY'):
                        code = 'PO'
                    else:
                        code = prev_c
                else:
                    if st in ['OVERTIME_DOZING', 'OD']:
                        code = 'OD'
                    elif dt == 'OVERTIME' or st in ['OVERTIME', 'O']:
                        code = 'O'
                    elif st in ['WORKED_WEEKLY_OFF', 'WP']:
                        code = 'WP'
                    elif st in ['WEEKLY_OFF', 'W', 'OFF_DAY']:
                        code = 'W'
                    elif st in ['ABSENT', 'A']:
                        code = 'A'
                    elif st in ['LEAVE', 'L', 'PL', 'PAID_LEAVE', 'UNPAID_LEAVE']:
                        code = 'L'
                    else:
                        code = 'P'
                if s_id:
                    emp_day_status[e_id][s_id] = code

            for ea in existing_attendances:
                e_id = str(ea['employee_id'])
                s_id = str(ea['site_id']) if ea.get('site_id') else ''
                if s_id:
                    existing_emp_site_pairs.add((e_id, s_id))

            day_updates = []
            for dep in active_deps:
                emp_id_str = str(dep.employee.id)
                site_id_str = str(dep.site.id)

                # STRICT INSERT-ONLY CHECK:
                # If guard already has ANY record at this site on date d, SKIP!
                # Auto attendance NEVER overwrites or updates existing records.
                if (emp_id_str, site_id_str) in existing_emp_site_pairs or site_id_str in emp_day_status[emp_id_str]:
                    total_skipped += 1
                    continue

                prev_code = MonthlyMusterService.get_guard_previous_day_code(company, dep.site, dep.employee, prev_d)
                target_code = MonthlyMusterService.resolve_auto_attendance_code(prev_code)

                if not target_code or target_code not in ['P', 'A', 'L']:
                    continue

                # Anti-collision and capacity adjustment
                assigned_duties = emp_day_status[emp_id_str]
                assigned_codes = [c for s, c in assigned_duties.items() if s != site_id_str]

                # Rule A: PO, POD, WP consume full 2-shift daily capacity; no other site duty can be added
                if any(c in ['PO', 'POD', 'WP'] for c in assigned_codes):
                    continue

                # Rule B: Leave, Absent, or Scheduled Week Off at another location precludes active duties
                if any(c in ['L', 'A', 'W'] for c in assigned_codes):
                    continue

                if target_code == 'P':
                    # If already marked P elsewhere, can only be Overtime (O) here
                    if any(c in ['P'] for c in assigned_codes):
                        # Can take overtime only if not already having an overtime shift
                        if not any(c in ['O', 'OD'] for c in assigned_codes):
                            target_code = 'O'
                        else:
                            # Already has primary + overtime (2 shifts max), cannot assign 3rd shift
                            continue
                elif target_code in ['O', 'OD']:
                    # Overtime requires a P elsewhere, and max 1 overtime total
                    if any(c in ['O', 'OD'] for c in assigned_codes) or not any(c in ['P'] for c in assigned_codes):
                        continue
                elif target_code in ['A', 'L']:
                    # Absent or Leave can only be recorded at one location
                    if any(c in ['A', 'L', 'W', 'P', 'O', 'OD'] for c in assigned_codes):
                        continue

                day_updates.append({
                    'site_id': site_id_str,
                    'employee_id': emp_id_str,
                    'day': d.day,
                    'code': target_code
                })
                # Register in local tracking map for subsequent sites in this date's loop
                emp_day_status[emp_id_str][site_id_str] = target_code
                existing_emp_site_pairs.add((emp_id_str, site_id_str))

            if day_updates:
                MonthlyMusterService.save_monthly_muster_updates(
                    company=company,
                    user=user,
                    year=d.year,
                    month=d.month,
                    updates=day_updates
                )
                total_created += len(day_updates)
                days_processed.append(d.isoformat())

        config.last_run_at = timezone.now()
        if not config.last_run_date or target_date >= config.last_run_date:
            config.last_run_date = target_date
        if len(dates_to_process) > 1:
            config.notes = (
                f"Auto attendance executed (Insert-Only, catch-up {len(dates_to_process)} days: "
                f"{dates_to_process[0]} to {dates_to_process[-1]}). Target Date: {target_date}, "
                f"created {total_created} new duties ({total_skipped} existing preserved)."
            )
        else:
            config.notes = f"Auto attendance executed (Insert-Only). Target Date: {target_date}, created {total_created} new duties ({total_skipped} existing preserved)."
        config.save(update_fields=['last_run_at', 'last_run_date', 'notes', 'updated_at'])

        return {
            'status': 'success',
            'target_date': target_date.isoformat(),
            'records_created': total_created,
            'new_records_created': total_created,
            'existing_records_skipped': total_skipped,
            'total_records_processed': total_created + total_skipped,
            'days_processed': days_processed,
            'message': config.notes
        }



