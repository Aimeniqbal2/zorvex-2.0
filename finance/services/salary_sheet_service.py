"""
finance/services/salary_sheet_service.py

Multi-tenant Monthly Salary Sheet builder, immutable persistence engine,
payment/hold processor, and sticky payroll preference manager.
"""
import calendar
import uuid
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from finance.models import SalarySheet, SalarySheetLine, FinancePaymentMode


def _round_pkr(val: Any) -> Decimal:
    """Round currency amounts to nearest whole PKR (matching Salary Sheet precision)."""
    if val is None:
        return Decimal('0')
    d = Decimal(str(val)) if not isinstance(val, Decimal) else val
    return d.quantize(Decimal('1'), rounding=ROUND_HALF_UP)


def _q2(val: Any) -> Decimal:
    if val is None:
        return Decimal('0.00')
    d = Decimal(str(val)) if not isinstance(val, Decimal) else val
    return d.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


_schema_synced = False


def ensure_payroll_schema_synced():
    """
    Self-healing schema synchronization: dynamically ensures all required
    PostgreSQL columns exist for Salary Sheets, CRM allowances, and HR doc charges.
    Prevents 'column total_food_allowance does not exist' and related runtime crashes.
    """
    global _schema_synced
    if _schema_synced:
        return
    try:
        from django.db import connection
        sql_statements = [
            # 1. Finance SalarySheet columns
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_food_allowance numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_basic_salary numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_four_hrs_ot numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_site_allowance numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_salary numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_overtime_payable numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_gross_payable numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_doc_charges numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_eobi numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_admin_charges numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_fine numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_insurance numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_advance numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_other_deductions numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_deductions numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_net_payable numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS total_paid numeric(15, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS crm_rules_snapshot jsonb DEFAULT '{}'::jsonb;",
            "ALTER TABLE IF EXISTS finance_salarysheet ADD COLUMN IF NOT EXISTS notes text DEFAULT '';",

            # 2. Finance SalarySheetLine columns
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS food_allowance numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS basic_salary numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS four_hrs_ot_amount numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS four_hrs_ot_enabled boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS site_allowance_amount numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS site_allowance_enabled boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS total_salary numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS doc_charges numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS eobi_amount numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS admin_charges numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS fine_amount numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS insurance_amount numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS advance_amount numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS other_deductions numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS total_deduction numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS net_salary_payable numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS is_stop_payment boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS stop_payment_reason text DEFAULT '';",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS eobi_deduction_enabled boolean DEFAULT true;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS admin_charges_deduction_enabled boolean DEFAULT true;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS insurance_deduction_enabled boolean DEFAULT true;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS partial_paid_days numeric(6, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS partial_paid_amount numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS is_fnf_settled boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS fnf_settlement_number varchar(60) DEFAULT '';",
            "ALTER TABLE IF EXISTS finance_salarysheetline ADD COLUMN IF NOT EXISTS fnf_paid_amount numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_salarysheetline ALTER COLUMN locations_text TYPE text;",
            "ALTER TABLE IF EXISTS finance_advancesheetline ALTER COLUMN location_deployed TYPE text;",
            "ALTER TABLE IF EXISTS finance_advancesheet ADD COLUMN IF NOT EXISTS sheet_scope varchar(20) DEFAULT 'DIRECT';",

            # 3. MonthlyPayrollDraftInput & SalaryHold & Snapshot columns
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS food_allowance_override numeric(12, 2);",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS eobi_deduction_enabled boolean;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS admin_charges_deduction_enabled boolean;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS insurance_deduction_enabled boolean;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS live_paid_days numeric(6, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS live_paid_amount numeric(12, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS live_paid_at timestamp with time zone;",
            "ALTER TABLE IF EXISTS finance_monthlypayrolldraftinput ADD COLUMN IF NOT EXISTS live_payment_reference varchar(100) DEFAULT '';",
            "ALTER TABLE IF EXISTS finance_salaryhold ADD COLUMN IF NOT EXISTS held_days numeric(6, 2);",
            "ALTER TABLE IF EXISTS finance_payrollemployeefinancesnapshot ADD COLUMN IF NOT EXISTS partial_paid_days numeric(6, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS finance_payrollemployeefinancesnapshot ADD COLUMN IF NOT EXISTS partial_paid_amount numeric(15, 4) DEFAULT 0;",

            # 4. Security CRM ClientLocation columns
            "ALTER TABLE IF EXISTS security_crm_clientlocation ADD COLUMN IF NOT EXISTS food_allowance numeric(12, 2) DEFAULT 0;",

            # 5. HRM Employee Doc Charges columns
            "ALTER TABLE IF EXISTS hrm_employee ADD COLUMN IF NOT EXISTS doc_charges_amount numeric(10, 2) DEFAULT 0;",
            "ALTER TABLE IF EXISTS hrm_employee ADD COLUMN IF NOT EXISTS doc_charges_enabled boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS hrm_employee ADD COLUMN IF NOT EXISTS doc_charges_month varchar(7) DEFAULT '';",
            "ALTER TABLE IF EXISTS hrm_employee ADD COLUMN IF NOT EXISTS doc_charges_paid boolean DEFAULT false;",
            "ALTER TABLE IF EXISTS hrm_employee ADD COLUMN IF NOT EXISTS doc_charges_paid_at timestamp with time zone;",
        ]
        for sql in sql_statements:
            try:
                with connection.cursor() as cursor:
                    cursor.execute(sql)
            except Exception:
                try:
                    if hasattr(connection, 'connection') and connection.connection:
                        connection.connection.rollback()
                except Exception:
                    pass
        _schema_synced = True
    except Exception:
        pass


class SalarySheetService:
    """
    Computes live monthly Salary Sheet data (matching Finance Sample Sheet) from
    Operations DailyDutyPay, CRM Costing Rules & ClientLocation settings,
    HR Employee Doc Charges, Payroll Deductions, Approved Overtime, and Advances.
    """

    OT_STATUSES = {'OVERTIME', 'O', 'OVERTIME_DOZING', 'OD'}
    PRESENT_PLUS_OT_STATUSES = {'PO', 'POD'}
    HALF_DAY_STATUSES = {'HALF_DAY', 'HD'}
    WORKED_WEEK_OFF_STATUSES = {'WP', 'WORKED_WEEKLY_OFF', 'WORKED_OFF'}
    GAZETTED_G0_STATUSES = {'GAZETTED_G0', 'G0'}
    GAZETTED_G1_STATUSES = {'GAZETTED_G1', 'G1'}
    GAZETTED_G2_STATUSES = {'GAZETTED_G2', 'G2'}
    WEEKLY_OFF_STATUSES = {'WEEK_OFF', 'W', 'WEEKLY_OFF'}
    ABSENT_STATUSES = {'ABSENT', 'A', 'UNPAID_LEAVE', 'L', 'LEAVE'}
    PAID_REGULAR_STATUSES = {'PRESENT', 'P', 'PO', 'POD', 'HALF_DAY', 'HD', 'WP', 'GAZETTED_G0', 'G0', 'GAZETTED_G1', 'G1', 'GAZETTED_G2', 'G2', 'LATE', 'WEEK_OFF', 'W', 'WEEKLY_OFF'}

    @classmethod
    def resolve_month_context(cls, company, month_param: Optional[str] = None) -> Tuple[str, str, str, List[str], date, date, int]:
        ensure_payroll_schema_synced()
        from operations.models import DailyDutyPay
        from finance.models import SalarySheet

        today = timezone.localdate()
        current_month = f"{today.year:04d}-{today.month:02d}"
        if today.month == 1:
            previous_month = f"{today.year - 1:04d}-12"
        else:
            previous_month = f"{today.year:04d}-{today.month - 1:02d}"

        duty_dates = list(
            DailyDutyPay.objects.filter(company=company, is_deleted=False)
            .dates('duty_date', 'month', order='DESC')[:36]
        )
        sheet_months = list(
            SalarySheet.objects.filter(company=company, is_deleted=False)
            .values_list('month', flat=True)
        )

        avail_set = {current_month, previous_month}
        for d in duty_dates:
            avail_set.add(f"{d.year:04d}-{d.month:02d}")
        for m in sheet_months:
            if m and len(str(m)) == 7:
                avail_set.add(str(m))

        available_months = sorted(avail_set, reverse=True)

        selected_month = (month_param or '').strip()
        if not selected_month or selected_month.upper() == 'AUTO':
            latest_duty_month = f"{duty_dates[0].year:04d}-{duty_dates[0].month:02d}" if duty_dates else ''
            has_prev = any(f"{d.year:04d}-{d.month:02d}" == previous_month for d in duty_dates)
            selected_month = previous_month if has_prev else (latest_duty_month or previous_month)

        try:
            year_val, month_val = map(int, selected_month.split('-'))
            if month_val < 1 or month_val > 12:
                raise ValueError
        except Exception:
            year_val, month_val = int(previous_month[:4]), int(previous_month[5:7])
            selected_month = previous_month

        days_in_month = calendar.monthrange(year_val, month_val)[1]
        period_start = date(year_val, month_val, 1)
        period_end = date(year_val, month_val, days_in_month)
        if selected_month not in available_months:
            available_months = sorted(set(available_months) | {selected_month}, reverse=True)

        return selected_month, current_month, previous_month, available_months, period_start, period_end, days_in_month

    @classmethod
    def get_crm_costing_rules(cls, company) -> Dict[str, Any]:
        from security_crm.models import SecurityCostingSetting
        setting = SecurityCostingSetting.objects.filter(company=company, is_deleted=False).first()
        if not setting:
            setting, _ = SecurityCostingSetting.objects.get_or_create(
                company=company,
                defaults={
                    'eobi_rate': Decimal('1500.00'),
                    'sessi_minimum_wage': Decimal('37000.00'),
                    'sessi_percentage': Decimal('6.00'),
                    'admin_charges_percentage': Decimal('5.00'),
                    'insurance_percentage': Decimal('2.00'),
                    'eobi_default_enabled': False,
                    'sessi_default_enabled': False,
                    'admin_charges_default_enabled': False,
                    'insurance_default_enabled': False,
                }
            )
        return {
            'eobi_rate': _q2(setting.eobi_rate),
            'sessi_minimum_wage': _q2(setting.sessi_minimum_wage),
            'sessi_percentage': _q2(setting.sessi_percentage),
            'admin_charges_percentage': _q2(setting.admin_charges_percentage),
            'insurance_percentage': _q2(setting.insurance_percentage),
            'eobi_default_enabled': bool(setting.eobi_default_enabled),
            'sessi_default_enabled': bool(setting.sessi_default_enabled),
            'admin_charges_default_enabled': bool(setting.admin_charges_default_enabled),
            'insurance_default_enabled': bool(setting.insurance_default_enabled),
        }

    @classmethod
    def get_company_branding(cls, company) -> Dict[str, Any]:
        try:
            from billing.services.invoice_template_service import get_company_branding_defaults
            return get_company_branding_defaults(company)
        except Exception:
            logo_url = ''
            try:
                if getattr(company, 'logo', None) and getattr(company.logo, 'name', ''):
                    logo_url = company.logo.url
            except Exception:
                logo_url = ''
            return {
                'company_id': str(company.id) if company else '',
                'company_name': company.name if company else '',
                'logo_url': logo_url,
                'address': getattr(company, 'address', '') or '',
                'phone': getattr(company, 'phone', '') or '',
                'email': getattr(company, 'email', '') or '',
                'website': '',
                'ntn': '',
                'strn': '',
            }

    @classmethod
    def _build_location_lookup(cls, company):
        from security_crm.models import ClientLocation
        loc_by_key = {}
        loc_by_name = {}
        for loc in ClientLocation.objects.filter(company=company, is_deleted=False):
            nm = (loc.name or '').strip().lower()
            if not nm:
                continue
            loc_by_key[(str(loc.customer_id), nm)] = loc
            if nm not in loc_by_name:
                loc_by_name[nm] = loc
        return loc_by_key, loc_by_name

    @classmethod
    def _resolve_client_location(cls, loc_by_key, loc_by_name, crm_entity_id, site_name: str):
        nm = (site_name or '').strip().lower()
        if not nm:
            return None
        if crm_entity_id:
            hit = loc_by_key.get((str(crm_entity_id), nm))
            if hit:
                return hit
        return loc_by_name.get(nm)

    @classmethod
    def _parse_draft_date_range(cls, notes: Optional[str]) -> Optional[Tuple[date, date]]:
        import re
        if not notes:
            return None
        m = re.search(r'\[DATE_RANGE:(\d{4}-\d{2}-\d{2}):(\d{4}-\d{2}-\d{2})\]', str(notes))
        if not m:
            return None
        try:
            s_dt = date.fromisoformat(m.group(1))
            e_dt = date.fromisoformat(m.group(2))
            if e_dt < s_dt:
                return None
            return (s_dt, e_dt)
        except Exception:
            return None

    @classmethod
    def _apply_draft_date_range_tag(
        cls,
        notes: Optional[str],
        start_dt: Optional[date],
        end_dt: Optional[date],
    ) -> str:
        import re
        cleaned = re.sub(r'\s*\[DATE_RANGE:\d{4}-\d{2}-\d{2}:\d{4}-\d{2}-\d{2}\]', '', str(notes or '')).strip()
        if start_dt and end_dt:
            tag = f"[DATE_RANGE:{start_dt.isoformat()}:{end_dt.isoformat()}]"
            return f"{cleaned} {tag}".strip()
        return cleaned

    @classmethod
    def _extract_guard_background(cls, text: str) -> Optional[str]:
        """Detect explicit EX_ARMY vs CIVILIAN qualifier in a designation/service-line/post label."""
        s = (text or '').lower().replace('_', ' ').replace('-', ' ')
        tokens = set(s.split())
        if (
            'ex army' in s
            or 'exarmy' in s
            or 'retired' in tokens
            or 'retd' in tokens
            or 'ssg' in tokens
            or 'military' in tokens
            or 'army' in tokens
        ):
            return 'EX_ARMY'
        if 'civil' in tokens or 'civilian' in tokens or 'civ' in tokens:
            return 'CIVILIAN'
        return None

    @classmethod
    def _extract_guard_role(cls, text: str) -> Optional[str]:
        """Normalize primary security role family so Guard never matches Supervisor/CPO/etc."""
        s = (text or '').lower().replace('_', ' ').replace('-', ' ').replace('.', ' ')
        s = ' '.join(s.split())
        if 'sr supervisor' in s or 'senior supervisor' in s:
            return 'SR_SUPERVISOR'
        if 'supervisor' in s or 'sup' in s.split():
            return 'SUPERVISOR'
        if 'head guard' in s or 'hd gd' in s:
            return 'HEAD_GUARD'
        if 'lady' in s or 'searcher' in s:
            return 'LADY_SEARCHER'
        if 'cctv' in s:
            return 'CCTV'
        if 'cpo' in s or 'close protection' in s:
            return 'CPO'
        if 'driver' in s or 'dvr' in s.split():
            return 'DRIVER'
        if 'gunman' in s or 'armed guard' in s:
            return 'ARMED_GUARD'
        if 'guard' in s or 'gd' in s.split():
            return 'GUARD'
        return None

    @classmethod
    def _pick_best_matching_salary_line(
        cls,
        candidates: List[Tuple[str, Decimal]],
        desig_name: str = '',
        background_type: Optional[str] = None,
        post_name: str = '',
    ) -> Optional[Decimal]:
        """
        Select the single best-matching monthly guard salary from (label, salary) pairs.
        Enforces worked position/role AND Civil vs Ex-Army distinction.
        Never blindly grabs row[0] when multiple distinct salary rates exist.
        """
        valid = [(str(lbl or '').strip(), _q2(sal)) for lbl, sal in candidates if sal and _q2(sal) > Decimal('0')]
        if not valid:
            return None

        # If every configured line has the exact same positive salary, no ambiguity exists.
        unique_salaries = {sal for _, sal in valid}
        if len(unique_salaries) == 1:
            return next(iter(unique_salaries))

        # Worked designation/post qualifier takes precedence over employee's default background_type
        target_bg = (
            cls._extract_guard_background(desig_name)
            or cls._extract_guard_background(post_name)
            or (str(background_type).upper().strip() if background_type else None)
        )
        if target_bg not in ('CIVILIAN', 'EX_ARMY'):
            target_bg = None

        target_role = cls._extract_guard_role(desig_name) or cls._extract_guard_role(post_name)
        dn_norm = ' '.join((desig_name or '').lower().replace('-', ' ').replace('_', ' ').split())
        pn_norm = ' '.join((post_name or '').lower().replace('-', ' ').replace('_', ' ').split())
        dn_tokens = {t for t in dn_norm.replace('(', ' ').replace(')', ' ').split() if len(t) > 1}
        pn_tokens = {t for t in pn_norm.replace('(', ' ').replace(')', ' ').split() if len(t) > 1}

        best_score = 0
        best_sal: Optional[Decimal] = None
        tied = False

        for lbl, sal in valid:
            lbl_norm = ' '.join(lbl.lower().replace('-', ' ').replace('_', ' ').split())
            lbl_bg = cls._extract_guard_background(lbl)
            lbl_role = cls._extract_guard_role(lbl)

            # Hard reject conflicting Civil vs Ex-Army
            if target_bg and lbl_bg and target_bg != lbl_bg:
                continue
            # Hard reject conflicting role family (e.g. Guard must not match Supervisor)
            if target_role and lbl_role and target_role != lbl_role:
                continue

            score = 0
            if dn_norm and lbl_norm == dn_norm:
                score += 100
            if target_bg and lbl_bg == target_bg:
                score += 50
            if target_role and lbl_role == target_role:
                score += 30
            if pn_norm and lbl_norm == pn_norm:
                score += 40
            elif dn_norm and (dn_norm in lbl_norm or lbl_norm in dn_norm):
                score += 10

            lbl_tokens = {t for t in lbl_norm.replace('(', ' ').replace(')', ' ').split() if len(t) > 1}
            if dn_tokens:
                score += len(dn_tokens & lbl_tokens) * 5
            if pn_tokens:
                score += len(pn_tokens & lbl_tokens) * 4

            if score > best_score:
                best_score = score
                best_sal = sal
                tied = False
            elif score == best_score and score > 0 and best_sal != sal:
                tied = True

        if best_score > 0 and not tied:
            return best_sal
        return None

    @classmethod
    def _resolve_site_monthly_salary(
        cls,
        company,
        site_id: Optional[str],
        crm_entity_id: Optional[str],
        site_name: str,
        desig=None,
        post_id: Optional[str] = None,
        post_name: str = '',
        background_type: Optional[str] = None,
        target_date: Optional[date] = None,
        dep_monthly_salary: Optional[Decimal] = None,
        cache: Optional[Dict[Any, Optional[Decimal]]] = None,
    ) -> Optional[Decimal]:
        """
        Resolve the true monthly guard salary (e.g. PKR 43,000 for Civil vs PKR 48,000 for Ex-Army)
        strictly matching the guard's worked position/post and Civil/Ex-Army category.
        Returns None when ambiguous rather than guessing row[0].
        """
        from security_crm.models import LocationEffectiveRevision, ProposalServiceLine
        from operations.models import SecurityPost

        desig_id = str(getattr(desig, 'id', '') or '') if desig else ''
        desig_name = (getattr(desig, 'name', '') or str(desig or '')).strip() if desig else ''
        bg_norm = (
            cls._extract_guard_background(desig_name)
            or cls._extract_guard_background(post_name)
            or (str(background_type).upper().strip() if background_type else '')
        )
        nm_clean = (site_name or '').strip()
        cache_key = (
            site_id or '',
            crm_entity_id or '',
            nm_clean.lower(),
            desig_id,
            desig_name.lower(),
            post_id or '',
            (post_name or '').strip().lower(),
            bg_norm,
            target_date.isoformat() if target_date else '',
            str(dep_monthly_salary or ''),
        )
        if cache is not None and cache_key in cache:
            return cache[cache_key]

        resolved: Optional[Decimal] = None

        # 0. Exact worked SecurityPost monthly_pay_rate (highest fidelity for position worked)
        if post_id:
            worked_post = SecurityPost.objects.filter(
                id=post_id, company=company, is_deleted=False
            ).select_related('required_designation').first()
            if worked_post:
                if not post_name:
                    post_name = worked_post.post_name or ''
                if not desig_name and worked_post.required_designation:
                    desig_name = worked_post.required_designation.name or ''
                if worked_post.monthly_pay_rate and worked_post.monthly_pay_rate > Decimal('0'):
                    resolved = Decimal(str(worked_post.monthly_pay_rate))

        # 1. Explicit Deployment location_monthly_salary (for the worked deployment)
        if resolved is None and dep_monthly_salary and Decimal(str(dep_monthly_salary)) > Decimal('0'):
            resolved = Decimal(str(dep_monthly_salary))

        # 2. Date-effective CRM LocationEffectiveRevision snapshot (strict role + Civil/Ex-Army match)
        if resolved is None and nm_clean and crm_entity_id:
            revs = list(
                LocationEffectiveRevision.objects.filter(
                    company=company,
                    customer_id=crm_entity_id,
                    location__name__iexact=nm_clean,
                    is_deleted=False,
                ).order_by('effective_from', 'revision_number', 'created_at')
            )
            if revs:
                eff_dt = target_date or timezone.localdate()
                chosen = None
                for r in revs:
                    if r.effective_from <= eff_dt:
                        chosen = r
                    else:
                        break
                if chosen is None:
                    chosen = revs[0]
                rev_candidates = [
                    (str(rl.get('service_type_name') or ''), Decimal(str(rl.get('guard_salary') or 0)))
                    for rl in (chosen.service_lines_snapshot or [])
                    if Decimal(str(rl.get('guard_salary') or 0)) > Decimal('0')
                ]
                resolved = cls._pick_best_matching_salary_line(
                    rev_candidates,
                    desig_name=desig_name,
                    background_type=bg_norm,
                    post_name=post_name,
                )

        # 3. CRM ProposalServiceLine (strict role + Civil/Ex-Army match)
        if resolved is None and nm_clean:
            lines = list(
                ProposalServiceLine.objects.filter(
                    company=company, location__name__iexact=nm_clean, is_deleted=False
                ).select_related('service_type')
            )
            if not lines and crm_entity_id:
                lines = list(
                    ProposalServiceLine.objects.filter(
                        company=company, location__customer_id=crm_entity_id, is_deleted=False
                    ).select_related('service_type')
                )
            line_candidates = [
                (
                    f"{l.service_type.name if l.service_type else ''} {getattr(l, 'weapon_type', '') or ''}".strip(),
                    Decimal(str(l.guard_salary or 0)),
                )
                for l in lines
                if l.guard_salary and l.guard_salary > Decimal('0')
            ]
            resolved = cls._pick_best_matching_salary_line(
                line_candidates,
                desig_name=desig_name,
                background_type=bg_norm,
                post_name=post_name,
            )

        # 4. Operations SecurityPost monthly_pay_rate (exact designation/post/background match only)
        if resolved is None and site_id:
            posts = list(
                SecurityPost.objects.filter(
                    site_id=site_id, is_active=True, is_deleted=False
                ).select_related('required_designation')
            )
            post_candidates = [
                (
                    f"{p.post_name or ''} {p.required_designation.name if p.required_designation else ''}".strip(),
                    Decimal(str(p.monthly_pay_rate or 0)),
                )
                for p in posts
                if p.monthly_pay_rate and p.monthly_pay_rate > Decimal('0')
            ]
            resolved = cls._pick_best_matching_salary_line(
                post_candidates,
                desig_name=desig_name,
                background_type=bg_norm,
                post_name=post_name,
            )

        if cache is not None:
            cache[cache_key] = resolved
        return resolved

    @classmethod
    def get_employee_sheet_covered_ranges(
        cls,
        company,
        employee_ids: List[str],
        exclude_sheet_id: Optional[str] = None,
        exclude_month: Optional[str] = None,
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        Return every SalarySheetLine effective date range across ALL months for the given
        employees. Uses crm_rules_snapshot['custom_date_ranges'][emp_id] when present,
        otherwise falls back to the parent sheet's (period_start, period_end).
        """
        from finance.models import SalarySheetLine

        out: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        if not employee_ids:
            return out

        qs = SalarySheetLine.objects.filter(
            company=company,
            employee_id__in=[str(x) for x in employee_ids],
            is_deleted=False,
            salary_sheet__is_deleted=False,
        ).select_related('salary_sheet')
        if exclude_sheet_id:
            qs = qs.exclude(salary_sheet_id=exclude_sheet_id)
        if exclude_month:
            qs = qs.exclude(salary_sheet__month=exclude_month)

        for ln in qs:
            sh = ln.salary_sheet
            if not sh:
                continue
            eid_str = str(ln.employee_id)
            snap = sh.crm_rules_snapshot if isinstance(sh.crm_rules_snapshot, dict) else {}
            c_map = snap.get('custom_date_ranges') if isinstance(snap.get('custom_date_ranges'), dict) else {}
            c_meta = c_map.get(eid_str) if isinstance(c_map.get(eid_str), dict) else None
            is_custom = False
            r_start = sh.period_start
            r_end = sh.period_end
            if c_meta and c_meta.get('start') and c_meta.get('end'):
                try:
                    r_start = date.fromisoformat(str(c_meta['start'])[:10])
                    r_end = date.fromisoformat(str(c_meta['end'])[:10])
                    is_custom = True
                except Exception:
                    pass
            if not r_start or not r_end:
                continue
            part_amt = Decimal(str(getattr(ln, 'partial_paid_amount', 0) or 0))
            is_fnf = bool(getattr(ln, 'is_fnf_settled', False))
            is_paid = (ln.payment_status == 'PAID') or is_fnf
            is_partial = (not is_paid) and (part_amt > Decimal('0'))
            out[eid_str].append({
                'sheet_id': str(sh.id),
                'sheet_number': sh.sheet_number,
                'month': sh.month,
                'start': r_start,
                'end': r_end,
                'is_custom_range': is_custom,
                'payment_status': ln.payment_status,
                'is_fnf_settled': is_fnf,
                'partial_paid_amount': float(part_amt),
                'is_paid_like': is_paid or is_partial,
                'status_label': (
                    'PAID (F&F)' if is_fnf
                    else ('PAID' if is_paid else ('PARTIALLY PAID' if is_partial else 'GENERATED (UNPAID)'))
                ),
                'employee_name': ln.employee_name or '',
                'oss_code': ln.oss_code or '',
            })
        return out

    @classmethod
    def assert_no_date_range_overlap(
        cls,
        company,
        employee_ranges: Dict[str, Tuple[date, date]],
        exclude_sheet_id: Optional[str] = None,
        current_month: Optional[str] = None,
        only_paid: bool = False,
        emp_labels: Optional[Dict[str, str]] = None,
    ) -> None:
        """
        Validate that none of the requested per-employee date ranges overlap an already
        PAID, partially paid, F&F-settled, or (when only_paid=False) previously generated
        SalarySheetLine in another month.
        """
        if not employee_ranges:
            return

        covered_map = cls.get_employee_sheet_covered_ranges(
            company=company,
            employee_ids=list(employee_ranges.keys()),
            exclude_sheet_id=exclude_sheet_id,
        )
        conflicts: List[str] = []
        for eid_str, (req_start, req_end) in employee_ranges.items():
            for cov in covered_map.get(eid_str, []):
                # Inside the same month, allow re-adjusting an UNPAID line's own date range
                if current_month and cov['month'] == current_month and not cov['is_paid_like']:
                    continue
                if only_paid and not cov['is_paid_like']:
                    continue
                if cov['start'] <= req_end and req_start <= cov['end']:
                    ov_start = max(cov['start'], req_start)
                    ov_end = min(cov['end'], req_end)
                    lbl = (emp_labels or {}).get(eid_str) or (
                        f"{cov['employee_name']} ({cov['oss_code']})" if cov['oss_code'] else cov['employee_name'] or eid_str[:8]
                    )
                    conflicts.append(
                        f"{lbl}: {ov_start.isoformat()} to {ov_end.isoformat()} is already {cov['status_label']} "
                        f"on Sheet {cov['sheet_number']} ({cov['month']}, range {cov['start'].isoformat()} to {cov['end'].isoformat()})"
                    )
                    break  # One clear conflict per guard is enough

        if conflicts:
            sample = "; ".join(conflicts[:5])
            more = f" (+{len(conflicts) - 5} more)" if len(conflicts) > 5 else ""
            raise ValidationError(
                f"Cannot use overlapping salary dates — {sample}{more}. "
                f"Please select dates that do not overlap already generated or paid salary sheets."
            )

    @classmethod
    def _accumulate_duty_pay_rows(cls, dp_rows, emp_stats: Dict[str, Dict[str, Any]], emp_site_shifts: Dict[str, Dict[str, Dict[str, Any]]]) -> None:
        import re
        from operations.models import DutyType
        for dp in dp_rows:
            eid = str(dp['employee_id'])
            st = emp_stats.get(eid)
            if st is None:
                st = {
                    'paid_shifts': Decimal('0'),
                    'ot_shifts': Decimal('0'),
                    'raw_ot_earnings': Decimal('0.00'),
                    'raw_duty_earnings': Decimal('0.00'),
                    'daily_rates': [],
                    'monthly_rate_estimates': [],
                    'post_shifts': {},
                    'dep_monthly_salaries': [],
                    'ref_monthly_salaries': [],
                    'worked_locations': [],
                }
                emp_stats[eid] = st

            att = str(dp['attendance_status'] or '').upper().strip()
            duty_type = str(dp['duty_type'] or '').upper().strip()
            amt = _q2(dp['payable_amount'])
            rate = _q2(dp['daily_payable_rate'])
            dd = dp.get('duty_date')
            if isinstance(dd, str) and len(dd) >= 10:
                try:
                    dd = date.fromisoformat(dd[:10])
                except Exception:
                    dd = None
            dd_month_days = Decimal(calendar.monthrange(dd.year, dd.month)[1]) if dd else None

            def _record_rate():
                if rate > 0:
                    st['daily_rates'].append(rate)
                    if dd_month_days:
                        st['monthly_rate_estimates'].append(rate * dd_month_days)
                post_msal = dp.get('post__monthly_pay_rate')
                if post_msal and _q2(post_msal) > Decimal('0'):
                    st['dep_monthly_salaries'].append(_q2(post_msal))
                dep_msal_val = dp.get('home_deployment__location_monthly_salary')
                if dep_msal_val and _q2(dep_msal_val) > Decimal('0'):
                    st['dep_monthly_salaries'].append(_q2(dep_msal_val))
                ref_str = str(dp.get('rate_source_reference') or '')
                if ref_str:
                    m_ref = re.search(r'PKR\s+([\d,]+(?:\.\d+)?)\s*/\s*mo', ref_str, re.IGNORECASE)
                    if m_ref:
                        try:
                            ref_val = _q2(m_ref.group(1).replace(',', ''))
                            if ref_val > Decimal('0'):
                                st['ref_monthly_salaries'].append(ref_val)
                        except Exception:
                            pass

            site_id_str = str(dp['site_id']) if dp['site_id'] else ''
            site_name = (dp['site__name'] or '').strip()
            crm_eid = str(dp['site__crm_entity_id'] or dp['client_id'] or '')
            post_id_str = str(dp.get('post_id') or '')
            post_name = (dp.get('post__post_name') or '').strip()
            post_msal_dec = _q2(dp.get('post__monthly_pay_rate')) if dp.get('post__monthly_pay_rate') else Decimal('0')
            worked_desig_name = (
                (dp.get('post__required_designation__name') or '')
                or (dp.get('home_deployment__designation__name') or '')
            ).strip()
            worked_desig_id = str(
                dp.get('post__required_designation_id')
                or dp.get('home_deployment__designation_id')
                or ''
            )

            reg_inc = Decimal('0')
            ot_inc = Decimal('0')
            reg_amt_inc = Decimal('0.00')
            ot_amt_inc = Decimal('0.00')

            if duty_type == DutyType.OVERTIME or att in cls.OT_STATUSES:
                ot_inc = Decimal('1')
                ot_amt_inc = amt
                st['ot_shifts'] += Decimal('1')
                st['raw_ot_earnings'] += amt
            elif att in cls.PRESENT_PLUS_OT_STATUSES:
                reg_inc = Decimal('1')
                ot_inc = Decimal('1')
                reg_amt_inc = rate if rate > 0 else amt
                ot_amt_inc = (amt - rate) if (rate > 0 and amt > rate) else Decimal('0.00')
                st['paid_shifts'] += Decimal('1')
                st['ot_shifts'] += Decimal('1')
                st['raw_duty_earnings'] += reg_amt_inc
                if ot_amt_inc > 0:
                    st['raw_ot_earnings'] += ot_amt_inc
                _record_rate()
            elif att in cls.WORKED_WEEK_OFF_STATUSES:
                reg_inc = Decimal('1')
                ot_inc = Decimal('1')
                st['paid_shifts'] += Decimal('1')
                st['ot_shifts'] += Decimal('1')
                if rate > 0 and amt > rate:
                    reg_amt_inc = rate
                    ot_amt_inc = amt - rate
                    st['raw_duty_earnings'] += reg_amt_inc
                    st['raw_ot_earnings'] += ot_amt_inc
                else:
                    reg_amt_inc = amt if amt > Decimal('0') else (rate * Decimal('2.00'))
                    st['raw_duty_earnings'] += reg_amt_inc
                _record_rate()
            elif att in cls.GAZETTED_G0_STATUSES:
                reg_inc = Decimal('1')
                reg_amt_inc = amt if amt > Decimal('0') else rate
                st['paid_shifts'] += Decimal('1')
                st['raw_duty_earnings'] += reg_amt_inc
                _record_rate()
            elif att in cls.GAZETTED_G1_STATUSES:
                reg_inc = Decimal('1')
                ot_inc = Decimal('1')
                st['paid_shifts'] += Decimal('1')
                st['ot_shifts'] += Decimal('1')
                if rate > 0 and amt > rate:
                    reg_amt_inc = rate
                    ot_amt_inc = amt - rate
                else:
                    reg_amt_inc = rate
                    ot_amt_inc = rate
                st['raw_duty_earnings'] += reg_amt_inc
                st['raw_ot_earnings'] += ot_amt_inc
                _record_rate()
            elif att in cls.GAZETTED_G2_STATUSES:
                reg_inc = Decimal('1')
                ot_inc = Decimal('2')
                st['paid_shifts'] += Decimal('1')
                st['ot_shifts'] += Decimal('2')
                if rate > 0 and amt > rate:
                    reg_amt_inc = rate
                    ot_amt_inc = amt - rate
                else:
                    reg_amt_inc = rate
                    ot_amt_inc = rate * Decimal('2.00')
                st['raw_duty_earnings'] += reg_amt_inc
                st['raw_ot_earnings'] += ot_amt_inc
                _record_rate()
            elif att in cls.WEEKLY_OFF_STATUSES:
                reg_inc = Decimal('1')
                reg_amt_inc = amt if amt > Decimal('0') else rate
                st['paid_shifts'] += Decimal('1')
                st['raw_duty_earnings'] += reg_amt_inc
                _record_rate()
            elif att in cls.HALF_DAY_STATUSES:
                reg_inc = Decimal('0.5')
                reg_amt_inc = amt
                st['paid_shifts'] += Decimal('0.5')
                st['raw_duty_earnings'] += reg_amt_inc
                _record_rate()
            elif att in cls.ABSENT_STATUSES:
                # Absent / Unpaid leave: 0 paid shifts
                pass
            else:
                reg_inc = Decimal('1')
                reg_amt_inc = amt
                st['paid_shifts'] += Decimal('1')
                st['raw_duty_earnings'] += reg_amt_inc
                _record_rate()

            if site_name and (reg_inc > 0 or ot_inc > 0):
                s_key = site_id_str or site_name.lower()
                s_entry = emp_site_shifts[eid].get(s_key)
                if s_entry is None:
                    s_entry = {
                        'site_id': site_id_str,
                        'site_name': site_name,
                        'crm_entity_id': crm_eid,
                        'regular_shifts': Decimal('0'),
                        'ot_shifts': Decimal('0'),
                        'raw_reg_amount': Decimal('0.00'),
                        'raw_ot_amount': Decimal('0.00'),
                    }
                    emp_site_shifts[eid][s_key] = s_entry
                s_entry['regular_shifts'] += reg_inc
                s_entry['ot_shifts'] += ot_inc
                s_entry['raw_reg_amount'] += reg_amt_inc
                s_entry['raw_ot_amount'] += ot_amt_inc

            if reg_inc > 0 and (post_id_str or worked_desig_id or worked_desig_name or post_msal_dec > 0):
                p_key = (site_id_str, post_id_str, worked_desig_id, worked_desig_name)
                p_entry = st['post_shifts'].get(p_key)
                if p_entry is None:
                    p_entry = {
                        'site_id': site_id_str,
                        'site_name': site_name,
                        'crm_entity_id': crm_eid,
                        'post_id': post_id_str,
                        'post_name': post_name,
                        'desig_id': worked_desig_id,
                        'desig_name': worked_desig_name,
                        'post_monthly_salary': post_msal_dec,
                        'shifts': Decimal('0'),
                    }
                    st['post_shifts'][p_key] = p_entry
                p_entry['shifts'] += reg_inc
                if post_msal_dec > 0 and p_entry['post_monthly_salary'] <= 0:
                    p_entry['post_monthly_salary'] = post_msal_dec

    @classmethod
    def build_live_salary_sheet_preview(cls, company, month_param: Optional[str] = None) -> Dict[str, Any]:
        from hrm.models import (
            Employee, EmployeeSalaryAssignment, CompanyPayrollPolicy,
            OvertimeRecord, OvertimeStatus, OvertimeType
        )
        from operations.models import (
            DailyDutyPay, DutyType, Deployment,
            PayrollAddition, PayrollAdditionFrequency,
            PayrollDeduction, PayrollDeductionType, PayrollDeductionFrequency
        )
        from finance.models import (
            FinancePaymentMode, EmployeePayrollPreference,
            MonthlyPayrollDraftInput, SalarySheet,
            EmployeeAdvance, AdvanceStatus, AdvanceRecoveryMethod
        )

        (
            selected_month, current_month, previous_month, available_months,
            period_start, period_end, days_in_month
        ) = cls.resolve_month_context(company, month_param)

        crm_rules = cls.get_crm_costing_rules(company)
        branding = cls.get_company_branding(company)
        loc_by_key, loc_by_name = cls._build_location_lookup(company)
        payment_modes = list(

            FinancePaymentMode.objects.filter(company=company, is_active=True, is_deleted=False)
            .order_by('-is_default', 'name')
        )
        default_mode_obj = next((m for m in payment_modes if m.is_default), payment_modes[0] if payment_modes else None)
        default_mode_name = default_mode_obj.name if default_mode_obj else 'Cash'

        existing_sheet = SalarySheet.objects.filter(
            company=company, month=selected_month, is_deleted=False
        ).first()
        existing_sheet_lines_by_emp = {}
        if existing_sheet:
            for sln in SalarySheetLine.objects.filter(
                salary_sheet=existing_sheet, is_deleted=False
            ).values('employee_id', 'payment_status', 'is_stop_payment', 'partial_paid_days', 'partial_paid_amount', 'is_fnf_settled', 'fnf_settlement_number', 'fnf_paid_amount'):
                existing_sheet_lines_by_emp[str(sln['employee_id'])] = sln

        # Check completed Full & Final Settlements covering selected_month
        from hrm.models import FullAndFinalSettlement
        fnf_by_emp = {}
        for fnf in FullAndFinalSettlement.objects.filter(
            company=company, status='COMPLETED', is_deleted=False
        ).order_by('-processed_at', '-created_at'):
            feid = str(fnf.employee_id)
            if feid in fnf_by_emp:
                continue
            bj = fnf.breakdown_json or {}
            settled_months = set(bj.get('settled_months') or [])
            if not settled_months:
                settled_months = {
                    m.get('month') for m in (bj.get('unpaid_months') or [])
                    if isinstance(m, dict) and m.get('month')
                }
            if fnf.date_of_discharge and fnf.date_of_discharge.strftime('%Y-%m') == selected_month:
                if selected_month in settled_months or (
                    Decimal(str(fnf.net_salary or 0)) != Decimal('0') or Decimal(str(fnf.present_days or 0)) > 0
                ):
                    settled_months.add(selected_month)
            if selected_month in settled_months:
                fnf_by_emp[feid] = {
                    'fnf': fnf,
                    'settled_months': sorted(settled_months),
                }

        # Pre-load any per-employee custom attendance date ranges stored on MonthlyPayrollDraftInput.notes
        custom_ranges_by_emp: Dict[str, Tuple[date, date]] = {}
        custom_range_groups: Dict[Tuple[date, date], List[str]] = defaultdict(list)
        for d_eid, d_notes in MonthlyPayrollDraftInput.objects.filter(
            company=company, month=selected_month, is_deleted=False, notes__contains='[DATE_RANGE:'
        ).values_list('employee_id', 'notes'):
            parsed_rng = cls._parse_draft_date_range(d_notes)
            if parsed_rng:
                deid_str = str(d_eid)
                custom_ranges_by_emp[deid_str] = parsed_rng
                custom_range_groups[parsed_rng].append(deid_str)

        # 1. Gather all DailyDutyPay rows for default month (excluding employees with custom date ranges)
        dp_qs = DailyDutyPay.objects.filter(
            company=company, duty_date__gte=period_start, duty_date__lte=period_end, is_deleted=False
        )
        if custom_ranges_by_emp:
            dp_qs = dp_qs.exclude(employee_id__in=list(custom_ranges_by_emp.keys()))
        dp_rows = list(
            dp_qs.values(
                'employee_id', 'site_id', 'site__name', 'site__crm_entity_id',
                'post_id', 'post__post_name', 'post__monthly_pay_rate',
                'post__required_designation_id', 'post__required_designation__name',
                'home_deployment__designation_id', 'home_deployment__designation__name',
                'home_deployment__location_monthly_salary', 'rate_source_reference',
                'client_id', 'duty_type', 'attendance_status',
                'payable_amount', 'daily_payable_rate', 'duty_date'
            )
        )

        emp_stats: Dict[str, Dict[str, Any]] = {}
        # emp_id -> site_key -> {'site_id', 'site_name', 'crm_entity_id', 'regular': Decimal, 'ot': Decimal}
        emp_site_shifts: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)
        cls._accumulate_duty_pay_rows(dp_rows, emp_stats, emp_site_shifts)

        # 1B. Gather DailyDutyPay strictly within each custom date range group (batched per unique range)
        for (c_start, c_end), c_eids in custom_range_groups.items():
            c_dp_rows = list(
                DailyDutyPay.objects.filter(
                    company=company, employee_id__in=c_eids,
                    duty_date__gte=c_start, duty_date__lte=c_end, is_deleted=False
                ).values(
                    'employee_id', 'site_id', 'site__name', 'site__crm_entity_id',
                    'post_id', 'post__post_name', 'post__monthly_pay_rate',
                    'post__required_designation_id', 'post__required_designation__name',
                    'home_deployment__designation_id', 'home_deployment__designation__name',
                    'home_deployment__location_monthly_salary', 'rate_source_reference',
                    'client_id', 'duty_type', 'attendance_status',
                    'payable_amount', 'daily_payable_rate', 'duty_date'
                )
            )
            cls._accumulate_duty_pay_rows(c_dp_rows, emp_stats, emp_site_shifts)

        # Also check employees who have HR doc charges explicitly scheduled for this month or approved deductions/additions
        doc_charge_emp_ids = set(
            str(eid) for eid in Employee.objects.filter(
                company=company, is_deleted=False,
                doc_charges_enabled=True, doc_charges_month=selected_month
            ).values_list('id', flat=True)
        )

        # Fallback site assignments for employees without attendance sites (+ site-matched metadata)
        deploy_site_by_emp = {}
        deploy_by_emp_site = {}
        for d_eid, d_sid, d_sname, d_cid, d_msal, d_pid, d_pname, d_dname in Deployment.objects.filter(
            company=company, is_deleted=False, status='ACTIVE', site__isnull=False
        ).values_list(
            'employee_id', 'site_id', 'site__name', 'site__crm_entity_id',
            'location_monthly_salary', 'post_id', 'post__post_name', 'designation__name'
        ):
            k = str(d_eid)
            sid_k = str(d_sid)
            d_info = {
                'site_id': sid_k,
                'site_name': d_sname,
                'crm_entity_id': str(d_cid or ''),
                'location_monthly_salary': d_msal,
                'post_id': str(d_pid or ''),
                'post_name': (d_pname or '').strip(),
                'designation_name': (d_dname or '').strip(),
            }
            if k not in deploy_site_by_emp and d_sname:
                deploy_site_by_emp[k] = d_info
            deploy_by_emp_site[(k, sid_k)] = d_info
        site_monthly_salary_cache: Dict[Any, Optional[Decimal]] = {}

        all_emp_ids = list(set(emp_stats.keys()) | doc_charge_emp_ids | set(custom_ranges_by_emp.keys()))
        # Monthly Salary Sheet in Finance is strictly for Direct staff (Guards).
        # Indirect staff salary sheets come exclusively from HR -> Staff Salary Sheet (Indirect).
        employees_map = {
            str(e.id): e for e in Employee.objects.filter(
                company=company, id__in=all_emp_ids, is_deleted=False
            ).exclude(classification='INDIRECT').select_related('designation', 'department')
        }

        # Sticky Preferences & Draft Inputs
        prefs_by_emp = {
            str(p.employee_id): p for p in EmployeePayrollPreference.objects.filter(
                company=company, employee_id__in=all_emp_ids, is_deleted=False
            ).select_related('payment_mode')
        }
        drafts_by_emp = {
            str(d.employee_id): d for d in MonthlyPayrollDraftInput.objects.filter(
                company=company, month=selected_month, employee_id__in=all_emp_ids, is_deleted=False
            ).select_related('payment_mode')
        }

        # Active Salary Assignments (respect per-employee effective period_end for custom date range guards)
        sa_by_emp = {}
        sa_fallback = {}
        for sa in EmployeeSalaryAssignment.objects.filter(
            company=company, employee_id__in=all_emp_ids, status='ACTIVE', is_deleted=False
        ).order_by('-effective_from'):
            seid = str(sa.employee_id)
            if seid not in sa_fallback:
                sa_fallback[seid] = sa
            eff_end = custom_ranges_by_emp[seid][1] if seid in custom_ranges_by_emp else period_end
            if sa.effective_from <= eff_end and (sa.effective_to is None or sa.effective_to >= eff_end):
                if seid not in sa_by_emp:
                    sa_by_emp[seid] = sa
        for seid, sa in sa_fallback.items():
            if seid not in sa_by_emp:
                sa_by_emp[seid] = sa

        # Approved OvertimeRecord + PayrollAddition (batched separately for custom date ranges)
        policy = CompanyPayrollPolicy.objects.filter(company=company, is_active=True).first()
        default_emp_ids = [eid for eid in all_emp_ids if eid not in custom_ranges_by_emp]
        overtimes_by_emp = defaultdict(list)
        if default_emp_ids:
            for ot in OvertimeRecord.objects.filter(
                company=company, employee_id__in=default_emp_ids,
                date__gte=period_start, date__lte=period_end,
                status=OvertimeStatus.APPROVED, is_deleted=False
            ):
                overtimes_by_emp[str(ot.employee_id)].append(ot)
        for (c_start, c_end), c_eids in custom_range_groups.items():
            for ot in OvertimeRecord.objects.filter(
                company=company, employee_id__in=c_eids,
                date__gte=c_start, date__lte=c_end,
                status=OvertimeStatus.APPROVED, is_deleted=False
            ):
                overtimes_by_emp[str(ot.employee_id)].append(ot)

        additions_by_emp = defaultdict(Decimal)
        if default_emp_ids:
            for add in PayrollAddition.objects.filter(
                company=company, employee_id__in=default_emp_ids,
                is_active=True, is_approved=True, is_deleted=False
            ).filter(
                (Q(frequency=PayrollAdditionFrequency.ONE_TIME) & Q(effective_date__gte=period_start) & Q(effective_date__lte=period_end)) |
                (Q(frequency=PayrollAdditionFrequency.RECURRING) & Q(effective_from__lte=period_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)))
            ).values('employee_id', 'amount'):
                additions_by_emp[str(add['employee_id'])] += _q2(add['amount'])
        for (c_start, c_end), c_eids in custom_range_groups.items():
            for add in PayrollAddition.objects.filter(
                company=company, employee_id__in=c_eids,
                is_active=True, is_approved=True, is_deleted=False
            ).filter(
                (Q(frequency=PayrollAdditionFrequency.ONE_TIME) & Q(effective_date__gte=c_start) & Q(effective_date__lte=c_end)) |
                (Q(frequency=PayrollAdditionFrequency.RECURRING) & Q(effective_from__lte=c_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=c_start)))
            ).values('employee_id', 'amount'):
                additions_by_emp[str(add['employee_id'])] += _q2(add['amount'])

        # Fine & Other Deductions
        fine_ded_by_emp = defaultdict(Decimal)
        other_ded_by_emp = defaultdict(Decimal)
        adv_explicit_by_emp = defaultdict(Decimal)
        if default_emp_ids:
            for ded in PayrollDeduction.objects.filter(
                company=company, employee_id__in=default_emp_ids,
                is_active=True, is_approved=True, is_deleted=False
            ).filter(
                (Q(frequency=PayrollDeductionFrequency.ONE_TIME) & Q(effective_date__gte=period_start) & Q(effective_date__lte=period_end)) |
                (Q(frequency=PayrollDeductionFrequency.RECURRING) & Q(effective_from__lte=period_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=period_start)))
            ).values('employee_id', 'deduction_type', 'amount'):
                deid = str(ded['employee_id'])
                dtype = ded['deduction_type']
                damt = _q2(ded['amount'])
                if dtype == PayrollDeductionType.ADVANCE_RECOVERY:
                    adv_explicit_by_emp[deid] += damt
                elif dtype == 'FINE':
                    fine_ded_by_emp[deid] += damt
                else:
                    other_ded_by_emp[deid] += damt
        for (c_start, c_end), c_eids in custom_range_groups.items():
            for ded in PayrollDeduction.objects.filter(
                company=company, employee_id__in=c_eids,
                is_active=True, is_approved=True, is_deleted=False
            ).filter(
                (Q(frequency=PayrollDeductionFrequency.ONE_TIME) & Q(effective_date__gte=c_start) & Q(effective_date__lte=c_end)) |
                (Q(frequency=PayrollDeductionFrequency.RECURRING) & Q(effective_from__lte=c_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=c_start)))
            ).values('employee_id', 'deduction_type', 'amount'):
                deid = str(ded['employee_id'])
                dtype = ded['deduction_type']
                damt = _q2(ded['amount'])
                if dtype == PayrollDeductionType.ADVANCE_RECOVERY:
                    adv_explicit_by_emp[deid] += damt
                elif dtype == 'FINE':
                    fine_ded_by_emp[deid] += damt
                else:
                    other_ded_by_emp[deid] += damt

        # Advances (Paid and due on or before employee's effective period_end)
        auto_adv_by_emp = defaultdict(Decimal)
        outstanding_adv_by_emp = defaultdict(Decimal)
        for adv in EmployeeAdvance.objects.filter(
            company=company, employee_id__in=all_emp_ids,
            status=AdvanceStatus.PAID, outstanding_balance__gt=0, is_deleted=False
        ).values(
            'employee_id', 'outstanding_balance', 'recovery_method',
            'payroll_deduction_ready', 'advance_date', 'expected_settlement_date'
        ):
            aeid = str(adv['employee_id'])
            bal = _q2(adv['outstanding_balance'])
            outstanding_adv_by_emp[aeid] += bal
            due_date = adv['expected_settlement_date'] or adv['advance_date']
            eff_end = custom_ranges_by_emp[aeid][1] if aeid in custom_ranges_by_emp else period_end
            if (
                adv['payroll_deduction_ready']
                and adv['recovery_method'] in (AdvanceRecoveryMethod.PAYROLL_DEDUCTION, AdvanceRecoveryMethod.MIXED)
                and (due_date is None or due_date <= eff_end)
            ):
                auto_adv_by_emp[aeid] += bal

        def _code_sort_key(eid_val: str):
            emp_obj = employees_map.get(eid_val)
            raw_code = (getattr(emp_obj, 'display_code', None) or getattr(emp_obj, 'employee_code', None) or '') if emp_obj else ''
            digits = ''.join(ch for ch in str(raw_code) if ch.isdigit())
            return (0, int(digits), str(raw_code)) if digits else (1, 0, (emp_obj.first_name if emp_obj else '').lower())

        sorted_eids = sorted([eid for eid in all_emp_ids if eid in employees_map], key=_code_sort_key)

        rows: List[Dict[str, Any]] = []
        totals = defaultdict(Decimal)

        for idx, eid in enumerate(sorted_eids, start=1):
            emp = employees_map[eid]
            st = emp_stats.get(eid, {
                'paid_shifts': Decimal('0'),
                'ot_shifts': Decimal('0'),
                'raw_ot_earnings': Decimal('0.00'),
                'raw_duty_earnings': Decimal('0.00'),
                'daily_rates': [],
                'monthly_rate_estimates': [],
            })

            paid_shifts = st['paid_shifts']
            ot_shifts = st['ot_shifts']

            custom_rng = custom_ranges_by_emp.get(eid)
            has_custom_range = custom_rng is not None
            emp_period_start = custom_rng[0] if custom_rng else period_start
            emp_period_end = custom_rng[1] if custom_rng else period_end
            emp_total_days = max(1, (emp_period_end - emp_period_start).days + 1) if custom_rng else days_in_month

            # Locations Worked & Location-Wise Costing Rules (EOBI / Admin / Insurance / Food Allowance)
            worked_sites = list(emp_site_shifts.get(eid, {}).values())
            if not worked_sites and eid in deploy_site_by_emp:
                ds = deploy_site_by_emp[eid]
                worked_sites = [{
                    'site_id': ds['site_id'],
                    'site_name': ds['site_name'],
                    'crm_entity_id': ds['crm_entity_id'],
                    'regular_shifts': Decimal('0'),
                    'ot_shifts': Decimal('0'),
                    'raw_reg_amount': Decimal('0.00'),
                    'raw_ot_amount': Decimal('0.00'),
                }]

            sorted_worked_sites = sorted(worked_sites, key=lambda x: x['regular_shifts'] + x['ot_shifts'], reverse=True)

            # Basic Salary resolution
            sa = sa_by_emp.get(eid)
            basic_salary = _round_pkr(sa.base_salary) if (sa and sa.base_salary and sa.base_salary > 0) else Decimal('0')
            if has_custom_range and basic_salary <= 0:
                # For custom date range guards, resolve the guard's TRUE monthly salary for the
                # exact worked position/post and Civil/Ex-Army category (never multiply a 31-day
                # month's daily rate by a 30-day custom range, and never pick another position's rate!)
                prim_ws = sorted_worked_sites[0] if sorted_worked_sites else None
                prim_site_id = prim_ws.get('site_id') if prim_ws else ''
                dep_meta = (
                    deploy_by_emp_site.get((eid, prim_site_id))
                    or deploy_site_by_emp.get(eid)
                    or {}
                )
                post_shifts_list = sorted(
                    (st.get('post_shifts') or {}).values(),
                    key=lambda x: x['shifts'],
                    reverse=True,
                )
                prim_post = post_shifts_list[0] if post_shifts_list else None

                # 1. Exact worked SecurityPost monthly_pay_rate (from DailyDutyPay)
                if prim_post and prim_post.get('post_monthly_salary', Decimal('0')) > 0:
                    basic_salary = _round_pkr(prim_post['post_monthly_salary'])
                # 2. Exact worked Deployment location_monthly_salary (from DailyDutyPay or worked-site deployment)
                elif st.get('dep_monthly_salaries'):
                    basic_salary = _round_pkr(sum(st['dep_monthly_salaries']) / Decimal(len(st['dep_monthly_salaries'])))
                elif dep_meta.get('location_monthly_salary') and Decimal(str(dep_meta['location_monthly_salary'])) > 0:
                    basic_salary = _round_pkr(dep_meta['location_monthly_salary'])
                # 3. Explicit monthly salary recorded in DailyDutyPay.rate_source_reference
                elif st.get('ref_monthly_salaries'):
                    basic_salary = _round_pkr(sum(st['ref_monthly_salaries']) / Decimal(len(st['ref_monthly_salaries'])))

                # 4. Strict position/post + Civil/Ex-Army CRM lookup (never guesses row[0])
                if basic_salary <= 0 and prim_ws:
                    eff_desig_name = (
                        (prim_post.get('desig_name') if prim_post else '')
                        or dep_meta.get('designation_name')
                        or (emp.designation.name if emp.designation else '')
                    )
                    eff_post_id = (
                        (prim_post.get('post_id') if prim_post else '')
                        or dep_meta.get('post_id')
                        or None
                    )
                    eff_post_name = (
                        (prim_post.get('post_name') if prim_post else '')
                        or dep_meta.get('post_name')
                        or ''
                    )
                    site_msal = cls._resolve_site_monthly_salary(
                        company=company,
                        site_id=prim_ws.get('site_id'),
                        crm_entity_id=prim_ws.get('crm_entity_id'),
                        site_name=prim_ws.get('site_name', ''),
                        desig=eff_desig_name or emp.designation,
                        post_id=eff_post_id,
                        post_name=eff_post_name,
                        background_type=getattr(emp, 'background_type', None),
                        target_date=emp_period_end,
                        dep_monthly_salary=dep_meta.get('location_monthly_salary'),
                        cache=site_monthly_salary_cache,
                    )
                    if site_msal and site_msal > 0:
                        basic_salary = _round_pkr(site_msal)

                # 5. Reconstruct true monthly rate from each worked day's DailyDutyPay rate x its own month's days
                if basic_salary <= 0 and st.get('monthly_rate_estimates'):
                    avg_monthly = sum(st['monthly_rate_estimates']) / Decimal(len(st['monthly_rate_estimates']))
                    basic_salary = _round_pkr(avg_monthly)
            if basic_salary <= 0 and st['daily_rates']:
                avg_daily = sum(st['daily_rates']) / Decimal(len(st['daily_rates']))
                basic_salary = _round_pkr(avg_daily * Decimal(emp_total_days))

            eobi_enabled = False
            eobi_rate_val = crm_rules['eobi_rate']
            admin_enabled = False
            admin_pct_val = crm_rules['admin_charges_percentage']
            insurance_enabled = False
            insurance_pct_val = crm_rules['insurance_percentage']

            locations_summary = []
            loc_text_parts = []
            primary_site_id = None
            loc_food_allowance = Decimal('0')
            for s_idx, ws in enumerate(sorted_worked_sites):
                if s_idx == 0 and ws['site_id']:
                    primary_site_id = ws['site_id']
                reg_s = ws['regular_shifts']
                ot_s = ws['ot_shifts']
                reg_fmt = int(reg_s) if reg_s == int(reg_s) else float(reg_s)
                ot_fmt = int(ot_s) if ot_s == int(ot_s) else float(ot_s)
                shift_bits = []
                if reg_s > 0:
                    shift_bits.append(f"{reg_fmt}D")
                if ot_s > 0:
                    shift_bits.append(f"{ot_fmt}OT")
                badge = f"{ws['site_name']} ({', '.join(shift_bits)})" if shift_bits else ws['site_name']
                loc_text_parts.append(badge)
                locations_summary.append({
                    'site_id': ws['site_id'],
                    'site_name': ws['site_name'],
                    'regular_shifts': float(reg_s),
                    'ot_shifts': float(ot_s),
                    'label': badge,
                })

                cl = cls._resolve_client_location(loc_by_key, loc_by_name, ws['crm_entity_id'], ws['site_name'])
                if cl:
                    # Capture food allowance from worked location
                    if loc_food_allowance <= 0 and cl.food_allowance and cl.food_allowance > 0:
                        loc_food_allowance = _q2(cl.food_allowance)
                    if cl.eobi_enabled:
                        eobi_enabled = True
                        if cl.eobi_rate is not None and cl.eobi_rate > 0:
                            eobi_rate_val = _q2(cl.eobi_rate)
                    if cl.admin_charges_enabled:
                        admin_enabled = True
                        if cl.admin_charges_percentage is not None:
                            admin_pct_val = _q2(cl.admin_charges_percentage)
                    if cl.insurance_enabled:
                        insurance_enabled = True
                        if cl.insurance_percentage is not None:
                            insurance_pct_val = _q2(cl.insurance_percentage)

            # Food Allowance Resolution:
            # If guard worked shifts on a location with food allowance, guard receives that amount.
            draft = drafts_by_emp.get(eid)
            pref = prefs_by_emp.get(eid)

            if draft and draft.food_allowance_override is not None:
                food_allowance = _q2(draft.food_allowance_override)
            elif paid_shifts > 0:
                food_allowance = loc_food_allowance
            else:
                food_allowance = Decimal('0')

            # Total Salary = Basic Salary + Food Allowance
            total_salary = basic_salary + food_allowance

            # Prorated Salary = Total Salary if paid_shifts == total_shifts, else round((Total Salary / total_shifts) * paid_shifts)
            if paid_shifts <= 0:
                prorated_salary = Decimal('0')
            elif paid_shifts == Decimal(emp_total_days):
                prorated_salary = total_salary
            else:
                prorated_salary = _round_pkr((total_salary / Decimal(emp_total_days)) * paid_shifts)

            # Overtime Payable (Muster OT + Approved OvertimeRecord + PayrollAddition)
            ot_record_amt = Decimal('0.00')
            for ot in overtimes_by_emp.get(eid, ()):
                hrs = _q2(ot.hours)
                is_dbl = (ot.ot_type == OvertimeType.DOUBLE_OT)
                if ot.rate_override and ot.rate_override > 0:
                    ot_rate = _q2(ot.rate_override)
                elif sa and is_dbl and sa.double_ot_rate and sa.double_ot_rate > 0:
                    ot_rate = _q2(sa.double_ot_rate)
                elif sa and (not is_dbl) and sa.single_ot_rate and sa.single_ot_rate > 0:
                    ot_rate = _q2(sa.single_ot_rate)
                elif policy and is_dbl and getattr(policy, 'default_double_ot_rate', None):
                    ot_rate = _q2(policy.default_double_ot_rate)
                elif policy and (not is_dbl) and getattr(policy, 'default_single_ot_rate', None):
                    ot_rate = _q2(policy.default_single_ot_rate)
                elif total_salary > 0:
                    std_h = Decimal(str(getattr(policy, 'standard_monthly_hours', 240) or 240))
                    ot_rate = _q2((total_salary / std_h) * (Decimal('2') if is_dbl else Decimal('1')))
                else:
                    ot_rate = Decimal('0.00')
                ot_record_amt += (hrs * ot_rate)

            overtime_payable = _round_pkr(st['raw_ot_earnings'] + ot_record_amt + additions_by_emp.get(eid, Decimal('0')))
            gross_salary_payable = prorated_salary + overtime_payable

            # Informational Location-Wise Salary Breakdown (does NOT alter any salary calculation)
            if locations_summary:
                reg_weights = [ws.get('raw_reg_amount', Decimal('0')) for ws in sorted_worked_sites]
                if sum(reg_weights, Decimal('0')) <= Decimal('0'):
                    reg_weights = [ws['regular_shifts'] for ws in sorted_worked_sites]
                reg_total_w = sum(reg_weights, Decimal('0'))

                ot_weights = [ws.get('raw_ot_amount', Decimal('0')) for ws in sorted_worked_sites]
                if sum(ot_weights, Decimal('0')) <= Decimal('0'):
                    ot_weights = [ws['ot_shifts'] for ws in sorted_worked_sites]
                ot_total_w = sum(ot_weights, Decimal('0'))

                def _allocate_pkr(target_val: Decimal, weights: List[Decimal], total_w: Decimal) -> List[Decimal]:
                    n = len(weights)
                    out = [Decimal('0') for _ in range(n)]
                    target_int = _round_pkr(target_val)
                    if n == 0 or target_int <= Decimal('0') or total_w <= Decimal('0'):
                        return out
                    max_idx = max(range(n), key=lambda i: weights[i])
                    running = Decimal('0')
                    for i, w in enumerate(weights):
                        if w > Decimal('0'):
                            share = _round_pkr((target_int * w) / total_w)
                            out[i] = share
                            running += share
                    diff = target_int - running
                    if diff != Decimal('0'):
                        out[max_idx] = max(Decimal('0'), out[max_idx] + diff)
                    return out

                duty_ot_target = _round_pkr(st['raw_ot_earnings'])
                reg_allocs = _allocate_pkr(prorated_salary, reg_weights, reg_total_w)
                ot_allocs = _allocate_pkr(duty_ot_target, ot_weights, ot_total_w)
                for s_idx, loc_entry in enumerate(locations_summary):
                    r_amt = reg_allocs[s_idx]
                    o_amt = ot_allocs[s_idx]
                    loc_entry['regular_amount'] = float(r_amt)
                    loc_entry['ot_amount'] = float(o_amt)
                    loc_entry['total_amount'] = float(r_amt + o_amt)

            # Doc Charges (only deducted in employee.doc_charges_month == selected_month)
            if (
                emp.doc_charges_enabled
                and (emp.doc_charges_month or '').strip() == selected_month
                and Decimal(str(emp.doc_charges_amount or 0)) > 0
            ):
                doc_charges = _round_pkr(emp.doc_charges_amount)
            else:
                doc_charges = Decimal('0')

            loc_eobi_default = eobi_enabled
            loc_admin_default = admin_enabled
            loc_insurance_default = insurance_enabled

            # Per-employee switchable deduction overrides (Finance can remove EOBI / Admin / Insurance)
            if draft and draft.eobi_deduction_enabled is not None:
                eobi_enabled = bool(draft.eobi_deduction_enabled)
            if draft and draft.admin_charges_deduction_enabled is not None:
                admin_enabled = bool(draft.admin_charges_deduction_enabled)
            if draft and draft.insurance_deduction_enabled is not None:
                insurance_enabled = bool(draft.insurance_deduction_enabled)

            potential_eobi = _round_pkr(eobi_rate_val) if (loc_eobi_default and paid_shifts > 0) else Decimal('0')
            potential_admin = _round_pkr(total_salary * admin_pct_val / Decimal('100')) if (loc_admin_default and paid_shifts > 0 and total_salary > 0) else Decimal('0')
            potential_insurance = _round_pkr(total_salary * insurance_pct_val / Decimal('100')) if (loc_insurance_default and paid_shifts > 0 and total_salary > 0) else Decimal('0')

            eobi_amount = _round_pkr(eobi_rate_val) if (eobi_enabled and paid_shifts > 0) else Decimal('0')
            admin_charges = _round_pkr(total_salary * admin_pct_val / Decimal('100')) if (admin_enabled and paid_shifts > 0 and total_salary > 0) else Decimal('0')
            insurance_amount = _round_pkr(total_salary * insurance_pct_val / Decimal('100')) if (insurance_enabled and paid_shifts > 0 and total_salary > 0) else Decimal('0')

            # Manual Fine + recorded FINE deductions
            manual_fine = _round_pkr(draft.fine_amount) if draft else Decimal('0')
            fine_amount = manual_fine + _round_pkr(fine_ded_by_emp.get(eid, Decimal('0')))
            other_deductions = _round_pkr(other_ded_by_emp.get(eid, Decimal('0')))

            # Advance recovery (explicit deduction or auto advance)
            explicit_adv = _round_pkr(adv_explicit_by_emp.get(eid, Decimal('0')))
            auto_adv = _round_pkr(auto_adv_by_emp.get(eid, Decimal('0')))
            advance_amount = explicit_adv if explicit_adv > 0 else auto_adv

            total_deduction = (
                doc_charges + eobi_amount + admin_charges + fine_amount
                + insurance_amount + advance_amount + other_deductions
            )
            net_salary_payable = gross_salary_payable - total_deduction

            # Sticky Mode of Payment resolution
            if draft and (draft.payment_mode_id or draft.payment_mode_name):
                mode_id = str(draft.payment_mode_id) if draft.payment_mode_id else None
                mode_name = draft.payment_mode.name if draft.payment_mode else draft.payment_mode_name
            elif pref and (pref.payment_mode_id or pref.payment_mode_name):
                mode_id = str(pref.payment_mode_id) if pref.payment_mode_id else None
                mode_name = pref.payment_mode.name if pref.payment_mode else pref.payment_mode_name
            else:
                mode_id = str(default_mode_obj.id) if default_mode_obj else None
                mode_name = default_mode_name

            oss_code = getattr(emp, 'display_code', None) or emp.employee_code or eid[:6]
            emp_name = f"{emp.first_name} {emp.last_name}".strip()
            contact = (emp.phone or emp.telephone_number or '').strip()

            existing_ln_meta = existing_sheet_lines_by_emp.get(eid)
            sheet_line_payment_status = existing_ln_meta['payment_status'] if existing_ln_meta else None
            is_paid_in_sheet = bool(existing_ln_meta and existing_ln_meta['payment_status'] == 'PAID')
            fnf_info = fnf_by_emp.get(eid)
            fnf_obj = fnf_info['fnf'] if fnf_info else None
            post_disch_days = 0
            if fnf_obj and fnf_obj.date_of_discharge:
                post_disch_days = DailyDutyPay.objects.filter(
                    company=company, employee_id=eid, is_deleted=False,
                    duty_date__gte=emp_period_start, duty_date__lte=emp_period_end,
                    duty_date__gt=fnf_obj.date_of_discharge,
                ).exclude(attendance_status__in=list(cls.ABSENT_STATUSES)).count()

            row = {
                'serial_no': idx,
                'employee_id': eid,
                'oss_code': oss_code,
                'employee_name': emp_name,
                'father_name': emp.father_name or '',
                'designation_name': emp.designation.name if emp.designation else 'Security Guard',
                'department_name': emp.department.name if emp.department else 'Security Operations',
                'basic_salary': float(basic_salary),
                'food_allowance': float(food_allowance),
                'total_salary': float(total_salary),
                'total_shifts': emp_total_days,
                'has_custom_date_range': has_custom_range,
                'custom_period_start': emp_period_start.isoformat() if has_custom_range else None,
                'custom_period_end': emp_period_end.isoformat() if has_custom_range else None,
                'paid_shifts': float(paid_shifts),
                'overtime_shifts': float(ot_shifts),
                'prorated_salary': float(prorated_salary),
                'overtime_payable': float(overtime_payable),
                'gross_salary_payable': float(gross_salary_payable),
                'doc_charges': float(doc_charges),
                'doc_charges_enabled': bool(emp.doc_charges_enabled and (emp.doc_charges_month or '').strip() == selected_month),
                'doc_charges_paid': bool(emp.doc_charges_paid),
                'eobi_amount': float(eobi_amount),
                'eobi_enabled': eobi_enabled,
                'eobi_default_enabled': loc_eobi_default,
                'eobi_removed': bool(loc_eobi_default and not eobi_enabled),
                'eobi_potential_amount': float(potential_eobi),
                'admin_charges': float(admin_charges),
                'admin_charges_enabled': admin_enabled,
                'admin_default_enabled': loc_admin_default,
                'admin_removed': bool(loc_admin_default and not admin_enabled),
                'admin_potential_amount': float(potential_admin),
                'fine_amount': float(fine_amount),
                'manual_fine_amount': float(manual_fine),
                'insurance_amount': float(insurance_amount),
                'insurance_enabled': insurance_enabled,
                'insurance_default_enabled': loc_insurance_default,
                'insurance_removed': bool(loc_insurance_default and not insurance_enabled),
                'insurance_potential_amount': float(potential_insurance),
                'advance_amount': float(advance_amount),
                'outstanding_advance': float(outstanding_adv_by_emp.get(eid, Decimal('0'))),
                'other_deductions': float(other_deductions),
                'total_deduction': float(total_deduction),
                'net_salary_payable': float(net_salary_payable),
                'payment_mode_id': mode_id,
                'mode_of_payment': mode_name,
                'locations_summary': locations_summary,
                'locations_text': ', '.join(loc_text_parts),
                'primary_site_id': primary_site_id,
                'contact_number': contact,
                'cnic_number': emp.cnic_number or '',
                'cnic_issue_date': emp.cnic_issue_date.isoformat() if emp.cnic_issue_date else None,
                'sheet_line_payment_status': sheet_line_payment_status,
                'is_paid_in_sheet': is_paid_in_sheet,
                'partial_paid_days': float(existing_ln_meta.get('partial_paid_days') or 0) if existing_ln_meta else float(getattr(draft, 'live_paid_days', 0) or 0),
                'partial_paid_amount': float(existing_ln_meta.get('partial_paid_amount') or 0) if existing_ln_meta else float(getattr(draft, 'live_paid_amount', 0) or 0),
                'live_paid_at': draft.live_paid_at.isoformat() if (draft and getattr(draft, 'live_paid_at', None)) else None,
                'live_payment_reference': (getattr(draft, 'live_payment_reference', '') or '') if draft else '',
                'is_fnf_settled': bool(fnf_obj) or bool(existing_ln_meta and existing_ln_meta.get('is_fnf_settled')),
                'fnf_settlement_number': (fnf_obj.settlement_number if fnf_obj else (existing_ln_meta.get('fnf_settlement_number') if existing_ln_meta else '')) or '',
                'fnf_paid_amount': float(fnf_obj.net_salary) if fnf_obj else float(existing_ln_meta.get('fnf_paid_amount') or 0 if existing_ln_meta else 0),
                'post_discharge_days': post_disch_days,
            }
            rows.append(row)

            totals['basic_salary'] += basic_salary
            totals['food_allowance'] += food_allowance
            totals['total_salary'] += total_salary
            totals['prorated_salary'] += prorated_salary
            totals['overtime_payable'] += overtime_payable
            totals['gross_salary_payable'] += gross_salary_payable
            totals['doc_charges'] += doc_charges
            totals['eobi_amount'] += eobi_amount
            totals['admin_charges'] += admin_charges
            totals['fine_amount'] += fine_amount
            totals['insurance_amount'] += insurance_amount
            totals['advance_amount'] += advance_amount
            totals['other_deductions'] += other_deductions
            totals['total_deduction'] += total_deduction
            totals['net_salary_payable'] += net_salary_payable

        return {
            'month': selected_month,
            'current_month': current_month,
            'previous_month': previous_month,
            'available_months': available_months,
            'period_start': period_start.isoformat(),
            'period_end': period_end.isoformat(),
            'days_in_month': days_in_month,
            'has_generated_sheet': existing_sheet is not None,
            'existing_sheet_id': str(existing_sheet.id) if existing_sheet else None,
            'existing_sheet_number': existing_sheet.sheet_number if existing_sheet else None,
            'existing_sheet_status': existing_sheet.status if existing_sheet else None,
            'existing_sheet_total_paid': float(existing_sheet.total_paid or 0) if existing_sheet else 0.0,
            'crm_rules': {k: (float(v) if isinstance(v, Decimal) else v) for k, v in crm_rules.items()},
            'branding': branding,
            'payment_modes': [
                {'id': str(m.id), 'name': m.name, 'code': m.code, 'is_default': m.is_default}
                for m in payment_modes
            ],
            'totals': {k: float(v) for k, v in totals.items()},
            'employee_count': len(rows),
            'custom_date_range_count': len(custom_ranges_by_emp),
            'rows': rows,
        }

    @classmethod
    @transaction.atomic
    def set_custom_date_range_for_employees(
        cls,
        company,
        user,
        month_param: str,
        employee_ids: List[str],
        period_start_str: str,
        period_end_str: str,
    ) -> Dict[str, Any]:
        """
        Applies a custom attendance/payroll calculation date range ONLY to the selected
        employees for a given payroll month (stored in MonthlyPayrollDraftInput.notes with
        zero schema migrations). Already-PAID lines in an existing sheet are skipped.
        """
        from hrm.models import Employee
        from finance.models import MonthlyPayrollDraftInput, SalarySheet, SalarySheetLine

        month = (month_param or '').strip()
        if not month or len(month) != 7:
            raise ValidationError("Valid payroll month (YYYY-MM) is required.")
        if not employee_ids or not isinstance(employee_ids, list):
            raise ValidationError("Please select at least one employee.")
        try:
            start_dt = date.fromisoformat(str(period_start_str).strip()[:10])
            end_dt = date.fromisoformat(str(period_end_str).strip()[:10])
        except Exception:
            raise ValidationError("Invalid start or end date. Expected YYYY-MM-DD.")
        if end_dt < start_dt:
            raise ValidationError("End Date cannot be earlier than Start Date.")

        valid_emps = list(Employee.objects.filter(
            company=company, id__in=[str(x) for x in employee_ids], is_deleted=False
        ))
        if not valid_emps:
            raise ValidationError("No matching employees found for this company.")

        existing_sheet = SalarySheet.objects.filter(company=company, month=month, is_deleted=False).first()
        paid_eids = set()
        if existing_sheet:
            paid_eids = {
                str(eid) for eid in SalarySheetLine.objects.filter(
                    salary_sheet=existing_sheet, payment_status='PAID', is_deleted=False
                ).values_list('employee_id', flat=True)
            }

        eligible_emps = [emp for emp in valid_emps if str(emp.id) not in paid_eids]
        skipped_paid_count = len(valid_emps) - len(eligible_emps)

        if not eligible_emps:
            paid_names = ", ".join(
                f"{f'{e.first_name} {e.last_name}'.strip()} ({getattr(e, 'display_code', None) or e.employee_code or str(e.id)[:6]})"
                for e in valid_emps[:5]
            )
            sh_lbl = existing_sheet.sheet_number if existing_sheet else month
            raise ValidationError(
                f"Cannot change date range — salary is already PAID on Sheet {sh_lbl} ({month}) for: {paid_names}."
            )

        # Block setting a custom date range that overlaps ANY already PAID / partially paid /
        # F&F settled salary sheet OR any previously generated salary sheet in another month.
        emp_rng_map = {str(emp.id): (start_dt, end_dt) for emp in eligible_emps}
        emp_lbl_map = {
            str(emp.id): f"{f'{emp.first_name} {emp.last_name}'.strip()} ({getattr(emp, 'display_code', None) or emp.employee_code or str(emp.id)[:6]})"
            for emp in eligible_emps
        }
        cls.assert_no_date_range_overlap(
            company=company,
            employee_ranges=emp_rng_map,
            exclude_sheet_id=None,
            current_month=month,
            only_paid=False,
            emp_labels=emp_lbl_map,
        )

        updated_count = 0
        for emp in eligible_emps:
            draft, _ = MonthlyPayrollDraftInput.objects.get_or_create(
                company=company, employee=emp, month=month, defaults={'is_deleted': False}
            )
            draft.notes = cls._apply_draft_date_range_tag(draft.notes, start_dt, end_dt)
            draft.save(update_fields=['notes', 'updated_at'])
            updated_count += 1

        return {
            'success': True,
            'month': month,
            'period_start': start_dt.isoformat(),
            'period_end': end_dt.isoformat(),
            'days_in_range': (end_dt - start_dt).days + 1,
            'updated_count': updated_count,
            'skipped_paid_count': skipped_paid_count,
        }

    @classmethod
    @transaction.atomic
    def clear_custom_date_range_for_employees(
        cls,
        company,
        user,
        month_param: str,
        employee_ids: List[str],
    ) -> Dict[str, Any]:
        """
        Resets selected employees back to the default full-month calculation period.
        """
        from finance.models import MonthlyPayrollDraftInput, SalarySheet, SalarySheetLine

        month = (month_param or '').strip()
        if not month or not employee_ids or not isinstance(employee_ids, list):
            raise ValidationError("month and employee_ids are required.")

        existing_sheet = SalarySheet.objects.filter(company=company, month=month, is_deleted=False).first()
        paid_eids = set()
        if existing_sheet:
            paid_eids = {
                str(eid) for eid in SalarySheetLine.objects.filter(
                    salary_sheet=existing_sheet, payment_status='PAID', is_deleted=False
                ).values_list('employee_id', flat=True)
            }

        cleared_count = 0
        skipped_paid_count = 0
        for draft in MonthlyPayrollDraftInput.objects.filter(
            company=company, month=month, employee_id__in=[str(x) for x in employee_ids], is_deleted=False
        ):
            if str(draft.employee_id) in paid_eids:
                skipped_paid_count += 1
                continue
            new_notes = cls._apply_draft_date_range_tag(draft.notes, None, None)
            if new_notes != (draft.notes or ''):
                draft.notes = new_notes
                draft.save(update_fields=['notes', 'updated_at'])
                cleared_count += 1

        return {
            'success': True,
            'month': month,
            'cleared_count': cleared_count,
            'skipped_paid_count': skipped_paid_count,
        }

    @classmethod
    @transaction.atomic
    def update_draft_line(cls, company, user, data: Dict[str, Any]) -> Dict[str, Any]:
        from hrm.models import Employee
        from finance.models import FinancePaymentMode, EmployeePayrollPreference, MonthlyPayrollDraftInput

        month = (data.get('month') or '').strip()
        employee_id = data.get('employee_id')
        if not month or not employee_id:
            raise ValidationError("month and employee_id are required.")

        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).first()
        if not emp:
            raise ValidationError("Employee not found.")

        pref, _ = EmployeePayrollPreference.objects.get_or_create(
            company=company, employee=emp, defaults={'is_deleted': False}
        )
        draft, _ = MonthlyPayrollDraftInput.objects.get_or_create(
            company=company, employee=emp, month=month, defaults={'is_deleted': False}
        )

        if 'food_allowance' in data and data['food_allowance'] is not None:
            try:
                fa_dec = max(Decimal('0.00'), _q2(data['food_allowance']))
            except Exception:
                fa_dec = Decimal('0.00')
            draft.food_allowance_override = fa_dec

        if 'four_hrs_ot_enabled' in data and data['four_hrs_ot_enabled'] is not None:
            val = bool(data['four_hrs_ot_enabled'])
            draft.four_hrs_ot_enabled = val
            pref.four_hrs_ot_enabled = val

        if 'site_allowance_enabled' in data and data['site_allowance_enabled'] is not None:
            val = bool(data['site_allowance_enabled'])
            draft.site_allowance_enabled = val
            pref.site_allowance_enabled = val

        if 'eobi_deduction_enabled' in data:
            v = data['eobi_deduction_enabled']
            draft.eobi_deduction_enabled = None if v is None else bool(v)

        if 'admin_charges_deduction_enabled' in data:
            v = data['admin_charges_deduction_enabled']
            draft.admin_charges_deduction_enabled = None if v is None else bool(v)

        if 'insurance_deduction_enabled' in data:
            v = data['insurance_deduction_enabled']
            draft.insurance_deduction_enabled = None if v is None else bool(v)

        if 'fine_amount' in data and data['fine_amount'] is not None:
            try:
                fine_dec = max(Decimal('0.00'), _q2(data['fine_amount']))
            except Exception:
                fine_dec = Decimal('0.00')
            draft.fine_amount = fine_dec

        if 'payment_mode_id' in data or 'mode_of_payment' in data:
            pm = None
            pm_id = data.get('payment_mode_id')
            pm_name = (data.get('mode_of_payment') or '').strip()
            if pm_id:
                pm = FinancePaymentMode.objects.filter(id=pm_id, company=company, is_deleted=False).first()
            elif pm_name:
                pm = FinancePaymentMode.objects.filter(name__iexact=pm_name, company=company, is_deleted=False).first()
            resolved_name = pm.name if pm else pm_name
            draft.payment_mode = pm
            draft.payment_mode_name = resolved_name
            pref.payment_mode = pm
            pref.payment_mode_name = resolved_name

        pref.save()
        draft.save()
        return {'success': True, 'employee_id': str(emp.id), 'month': month}

    @classmethod
    def _line_fields_from_preview_row(
        cls,
        row: Dict[str, Any],
        serial_no: int,
        ps_no: str,
        hold_info: Optional[Dict[str, Any]] = None,
        existing_stop_payment: bool = False,
        existing_stop_reason: str = '',
    ) -> Dict[str, Any]:
        """Map a live preview row into concrete SalarySheetLine field values."""
        cnic_issue_dt = date.fromisoformat(row['cnic_issue_date']) if row.get('cnic_issue_date') else None
        is_stop = bool(hold_info) or bool(existing_stop_payment)
        stop_reason = (
            hold_info.get('reason', '') if hold_info
            else (existing_stop_reason if existing_stop_payment else '')
        )
        is_fnf_done = bool(row.get('is_fnf_settled')) and not bool(row.get('post_discharge_days'))
        fnf_num = str(row.get('fnf_settlement_number') or '')[:60]
        fnf_paid = Decimal(str(row.get('fnf_paid_amount') or 0))
        net_pay = Decimal(str(row['net_salary_payable']))
        paid_sh = Decimal(str(row['paid_shifts']))
        pre_paid_days = Decimal(str(row.get('partial_paid_days') or 0))
        pre_paid_amt = Decimal(str(row.get('partial_paid_amount') or 0))
        is_live_full = (not is_fnf_done) and (net_pay > Decimal('0')) and (pre_paid_amt >= net_pay)
        is_line_paid = is_fnf_done or is_live_full
        return {
            'serial_no': serial_no,
            'oss_code': (row.get('oss_code') or '')[:60],
            'employee_name': (row.get('employee_name') or '')[:255],
            'father_name': (row.get('father_name') or '')[:255],
            'designation_name': (row.get('designation_name') or '')[:150],
            'department_name': (row.get('department_name') or '')[:150],
            'contact_number': (row.get('contact_number') or '')[:50],
            'cnic_number': (row.get('cnic_number') or '')[:50],
            'cnic_issue_date': cnic_issue_dt,
            'basic_salary': Decimal(str(row['basic_salary'])),
            'food_allowance': Decimal(str(row.get('food_allowance', 0) or 0)),
            'four_hrs_ot_enabled': False,
            'four_hrs_ot_amount': Decimal('0'),
            'site_allowance_enabled': False,
            'site_allowance_amount': Decimal('0'),
            'total_salary': Decimal(str(row['total_salary'])),
            'total_shifts': row['total_shifts'],
            'paid_shifts': paid_sh,
            'overtime_shifts': Decimal(str(row['overtime_shifts'])),
            'prorated_salary': Decimal(str(row['prorated_salary'])),
            'overtime_payable': Decimal(str(row['overtime_payable'])),
            'gross_salary_payable': Decimal(str(row['gross_salary_payable'])),
            'doc_charges': Decimal(str(row['doc_charges'])),
            'eobi_amount': Decimal(str(row['eobi_amount'])),
            'eobi_deduction_enabled': bool(row.get('eobi_enabled', True)),
            'admin_charges': Decimal(str(row['admin_charges'])),
            'admin_charges_deduction_enabled': bool(row.get('admin_charges_enabled', True)),
            'fine_amount': Decimal(str(row['fine_amount'])),
            'insurance_amount': Decimal(str(row['insurance_amount'])),
            'insurance_deduction_enabled': bool(row.get('insurance_enabled', True)),
            'advance_amount': Decimal(str(row['advance_amount'])),
            'other_deductions': Decimal(str(row['other_deductions'])),
            'total_deduction': Decimal(str(row['total_deduction'])),
            'net_salary_payable': net_pay,
            'mode_of_payment': (row.get('mode_of_payment') or '')[:100],
            'locations_summary': row.get('locations_summary') or [],
            'locations_text': row.get('locations_text') or '',
            'primary_site_id': row.get('primary_site_id') or None,
            'payslip_number': ps_no,
            'payment_status': 'PAID' if is_line_paid else 'UNPAID',
            'partial_paid_days': paid_sh if is_fnf_done else pre_paid_days,
            'partial_paid_amount': net_pay if is_fnf_done else pre_paid_amt,
            'payment_reference': fnf_num if is_fnf_done else (row.get('live_payment_reference') or ''),
            'is_fnf_settled': is_fnf_done,
            'fnf_settlement_number': fnf_num if is_fnf_done else '',
            'fnf_paid_amount': fnf_paid if is_fnf_done else Decimal('0'),
            'is_stop_payment': False if is_fnf_done else is_stop,
            'stop_payment_reason': '' if is_fnf_done else stop_reason,
        }

    @classmethod
    def _recalculate_sheet_totals_and_status(cls, sheet: 'SalarySheet', lines: List['SalarySheetLine']) -> None:
        """Aggregate line totals onto the parent SalarySheet and normalize payment status."""
        t_basic = Decimal('0')
        t_food = Decimal('0')
        t_sal = Decimal('0')
        t_ot = Decimal('0')
        t_gross = Decimal('0')
        t_doc = Decimal('0')
        t_eobi = Decimal('0')
        t_admin = Decimal('0')
        t_fine = Decimal('0')
        t_ins = Decimal('0')
        t_adv = Decimal('0')
        t_other = Decimal('0')
        t_ded = Decimal('0')
        t_net = Decimal('0')
        t_paid = Decimal('0')
        has_paid = False
        has_unpaid_pos = False

        for ln in lines:
            t_basic += Decimal(str(ln.basic_salary or 0))
            t_food += Decimal(str(ln.food_allowance or 0))
            t_sal += Decimal(str(ln.total_salary or 0))
            t_ot += Decimal(str(ln.overtime_payable or 0))
            t_gross += Decimal(str(ln.gross_salary_payable or 0))
            t_doc += Decimal(str(ln.doc_charges or 0))
            t_eobi += Decimal(str(ln.eobi_amount or 0))
            t_admin += Decimal(str(ln.admin_charges or 0))
            t_fine += Decimal(str(ln.fine_amount or 0))
            t_ins += Decimal(str(ln.insurance_amount or 0))
            t_adv += Decimal(str(ln.advance_amount or 0))
            t_other += Decimal(str(ln.other_deductions or 0))
            t_ded += Decimal(str(ln.total_deduction or 0))
            net_val = Decimal(str(ln.net_salary_payable or 0))
            t_net += net_val
            if ln.payment_status == 'PAID':
                has_paid = True
                t_paid += net_val
            else:
                part_amt = Decimal(str(getattr(ln, 'partial_paid_amount', 0) or 0))
                if part_amt > Decimal('0'):
                    has_paid = True
                    t_paid += min(net_val, part_amt)
                if max(Decimal('0'), net_val - part_amt) > Decimal('0'):
                    has_unpaid_pos = True

        sheet.total_employees = len(lines)
        sheet.total_basic_salary = t_basic
        sheet.total_food_allowance = t_food
        sheet.total_four_hrs_ot = Decimal('0')
        sheet.total_site_allowance = Decimal('0')
        sheet.total_salary = t_sal
        sheet.total_overtime_payable = t_ot
        sheet.total_gross_payable = t_gross
        sheet.total_doc_charges = t_doc
        sheet.total_eobi = t_eobi
        sheet.total_admin_charges = t_admin
        sheet.total_fine = t_fine
        sheet.total_insurance = t_ins
        sheet.total_advance = t_adv
        sheet.total_other_deductions = t_other
        sheet.total_deductions = t_ded
        sheet.total_net_payable = t_net
        sheet.total_paid = t_paid
        if has_paid:
            sheet.status = 'PARTIALLY_PAID' if has_unpaid_pos else 'PAID'
        else:
            sheet.status = 'FINALIZED'
        sheet.save()

    @classmethod
    @transaction.atomic
    def make_salary_sheet(cls, company, user, month_param: str, overrides: Optional[List[Dict[str, Any]]] = None, notes: str = '') -> 'SalarySheet':
        from finance.models import SalarySheet, SalarySheetLine

        preview = cls.build_live_salary_sheet_preview(company, month_param)
        selected_month = preview['month']

        if SalarySheet.objects.filter(company=company, month=selected_month, is_deleted=False).exists():
            raise ValidationError(
                f"A Salary Sheet for {selected_month} already exists. Use Update Sheet to sync changes into the existing sheet."
            )

        if not preview['rows']:
            raise ValidationError(f"No employee attendance or payroll records found for {selected_month}.")

        # Persist any unsaved inline overrides sent with Make Salary Sheet
        if overrides:
            for ov in overrides:
                if ov.get('employee_id'):
                    ov_payload = dict(ov)
                    ov_payload['month'] = selected_month
                    cls.update_draft_line(company, user, ov_payload)
            preview = cls.build_live_salary_sheet_preview(company, selected_month)

        year_val, month_val = map(int, selected_month.split('-'))
        month_label = date(year_val, month_val, 1).strftime('%B-%Y').upper()

        prepared_by_name = ''
        if user:
            prepared_by_name = (user.get_full_name() or '').strip() or getattr(user, 'username', '') or getattr(user, 'email', '')

        custom_date_ranges_snap = {
            str(r['employee_id']): {
                'start': r['custom_period_start'],
                'end': r['custom_period_end'],
                'days': int(r['total_shifts']),
            }
            for r in preview['rows']
            if r.get('has_custom_date_range') and r.get('custom_period_start') and r.get('custom_period_end')
        }
        if custom_date_ranges_snap:
            cls.assert_no_date_range_overlap(
                company=company,
                employee_ranges={
                    eid: (date.fromisoformat(meta['start']), date.fromisoformat(meta['end']))
                    for eid, meta in custom_date_ranges_snap.items()
                },
                current_month=selected_month,
                only_paid=False,
                emp_labels={
                    str(r['employee_id']): f"{r.get('employee_name', '')} ({r.get('oss_code', '')})"
                    for r in preview['rows']
                    if str(r['employee_id']) in custom_date_ranges_snap
                },
            )
        rules_snap = dict(preview['crm_rules'] or {})
        if custom_date_ranges_snap:
            rules_snap['custom_date_ranges'] = custom_date_ranges_snap

        sheet = SalarySheet.objects.create(
            company=company,
            month=selected_month,
            title=f"SALARY SHEET FOR THE MONTH OF {month_label}",
            period_start=date.fromisoformat(preview['period_start']),
            period_end=date.fromisoformat(preview['period_end']),
            days_in_month=preview['days_in_month'],
            status='FINALIZED',
            prepared_by=user,
            prepared_by_name=prepared_by_name,
            total_employees=len(preview['rows']),
            crm_rules_snapshot=rules_snap,
            notes=notes or '',
        )

        ym_clean = selected_month.replace('-', '')
        from finance.services.salary_hold_service import SalaryHoldService
        held_map = SalaryHoldService.get_held_employee_map(company, billing_month=selected_month)
        lines_to_create = []
        for row in preview['rows']:
            ps_no = f"PS-{ym_clean}-{int(row['serial_no']):04d}"
            hold_info = held_map.get(str(row['employee_id']))
            line_kwargs = cls._line_fields_from_preview_row(
                row=row,
                serial_no=int(row['serial_no']),
                ps_no=ps_no,
                hold_info=hold_info,
            )
            lines_to_create.append(SalarySheetLine(
                company=company,
                salary_sheet=sheet,
                employee_id=row['employee_id'],
                **line_kwargs,
            ))

        created_lines = SalarySheetLine.objects.bulk_create(lines_to_create, batch_size=500)
        cls._recalculate_sheet_totals_and_status(sheet, created_lines)

        # Sync AdvanceSheetLines as CLEARED where this SalarySheet deducted advances
        # (respecting each employee's custom period_end if set!)
        from finance.models import AdvanceSheetLine
        now_clear_ts = timezone.now()
        deducted_by_end: Dict[date, List[str]] = defaultdict(list)
        for row in preview['rows']:
            if Decimal(str(row['advance_amount'])) > 0:
                eff_end = (
                    date.fromisoformat(row['custom_period_end'])
                    if row.get('has_custom_date_range') and row.get('custom_period_end')
                    else sheet.period_end
                )
                deducted_by_end[eff_end].append(row['employee_id'])
        for eff_end, eids_grp in deducted_by_end.items():
            AdvanceSheetLine.objects.filter(
                company=company,
                employee_id__in=eids_grp,
                payment_status='PAID',
                deduction_status='NOT_DEDUCTED',
                advance_sheet__sheet_scope='DIRECT',
                advance_sheet__period_end__lte=eff_end,
                is_deleted=False,
            ).update(
                deduction_status='CLEARED',
                cleared_in_salary_sheet=sheet,
                cleared_at=now_clear_ts,
            )

        return sheet

    @classmethod
    @transaction.atomic
    def update_salary_sheet(
        cls,
        company,
        user,
        sheet_id: Optional[str] = None,
        month_param: Optional[str] = None,
        overrides: Optional[List[Dict[str, Any]]] = None,
        notes: Optional[str] = None,
    ) -> 'SalarySheet':
        """
        Update an existing SalarySheet in-place from current Attendance, Food Allowance,
        CRM Deductions, HR Doc Charges, Advances, and Builder Draft Inputs without deleting
        or changing its sheet number. Already PAID employee lines remain locked.
        """
        from finance.models import SalarySheet, SalarySheetLine, AdvanceSheetLine
        from finance.services.salary_hold_service import SalaryHoldService

        sheet = None
        if sheet_id:
            sheet = SalarySheet.objects.filter(id=sheet_id, company=company, is_deleted=False).first()
        elif month_param:
            sheet = SalarySheet.objects.filter(company=company, month=month_param.strip(), is_deleted=False).first()
        if not sheet:
            raise ValidationError("Salary Sheet not found.")

        existing_lines = list(
            SalarySheetLine.objects.filter(salary_sheet=sheet, is_deleted=False)
        )
        paid_lines_by_emp = {str(ln.employee_id): ln for ln in existing_lines if ln.payment_status == 'PAID'}
        unpaid_lines_by_emp = {str(ln.employee_id): ln for ln in existing_lines if ln.payment_status != 'PAID'}

        if sheet.status == 'PAID' and not unpaid_lines_by_emp:
            # Check if any newly added unpaid employees exist in live preview before blocking
            preview_check = cls.build_live_salary_sheet_preview(company, sheet.month)
            new_eids = [r['employee_id'] for r in preview_check['rows'] if str(r['employee_id']) not in paid_lines_by_emp]
            if not new_eids:
                raise ValidationError(
                    f"Salary Sheet {sheet.sheet_number} is already completely PAID and locked."
                )

        # Persist unsaved inline overrides for non-PAID employees only
        if overrides:
            for ov in overrides:
                eid = str(ov.get('employee_id') or '')
                if eid and eid not in paid_lines_by_emp:
                    ov_payload = dict(ov)
                    ov_payload['month'] = sheet.month
                    cls.update_draft_line(company, user, ov_payload)

        preview = cls.build_live_salary_sheet_preview(company, sheet.month)
        if not preview['rows'] and not paid_lines_by_emp:
            raise ValidationError(f"No employee attendance or payroll records found for {sheet.month}.")

        ym_clean = sheet.month.replace('-', '')
        held_map = SalaryHoldService.get_held_employee_map(company, billing_month=sheet.month)

        used_serials = {int(ln.serial_no) for ln in paid_lines_by_emp.values()}
        next_free_serial = 1

        def _alloc_serial(preferred: int) -> int:
            nonlocal next_free_serial
            if preferred not in used_serials:
                used_serials.add(preferred)
                return preferred
            while next_free_serial in used_serials:
                next_free_serial += 1
            used_serials.add(next_free_serial)
            return next_free_serial

        preview_eids = set()
        lines_to_update = []
        lines_to_create = []
        final_lines: List[SalarySheetLine] = list(paid_lines_by_emp.values())

        for row in preview['rows']:
            eid = str(row['employee_id'])
            preview_eids.add(eid)
            if eid in paid_lines_by_emp:
                continue

            existing_ln = unpaid_lines_by_emp.get(eid)
            s_no = _alloc_serial(int(row['serial_no']))
            ps_no = f"PS-{ym_clean}-{s_no:04d}"
            hold_info = held_map.get(eid)
            line_kwargs = cls._line_fields_from_preview_row(
                row=row,
                serial_no=s_no,
                ps_no=ps_no,
                hold_info=hold_info,
                existing_stop_payment=bool(existing_ln and existing_ln.is_stop_payment),
                existing_stop_reason=(existing_ln.stop_payment_reason if existing_ln else ''),
            )
            if existing_ln:
                for field_name, field_val in line_kwargs.items():
                    setattr(existing_ln, field_name, field_val)
                lines_to_update.append(existing_ln)
                final_lines.append(existing_ln)
            else:
                lines_to_create.append(SalarySheetLine(
                    company=company,
                    salary_sheet=sheet,
                    employee_id=eid,
                    **line_kwargs,
                ))

        # Remove unpaid lines whose employees no longer appear in this month's attendance/preview
        removed_ids = [ln.id for eid, ln in unpaid_lines_by_emp.items() if eid not in preview_eids]
        if removed_ids:
            SalarySheetLine.objects.filter(id__in=removed_ids).delete()

        if lines_to_update:
            update_fields = list(cls._line_fields_from_preview_row(
                row=preview['rows'][0], serial_no=1, ps_no='', hold_info=None
            ).keys())
            SalarySheetLine.objects.bulk_update(lines_to_update, update_fields, batch_size=500)

        if lines_to_create:
            created_new = SalarySheetLine.objects.bulk_create(lines_to_create, batch_size=500)
            final_lines.extend(created_new)

        upd_custom_ranges = {
            str(r['employee_id']): {
                'start': r['custom_period_start'],
                'end': r['custom_period_end'],
                'days': int(r['total_shifts']),
            }
            for r in preview['rows']
            if r.get('has_custom_date_range') and r.get('custom_period_start') and r.get('custom_period_end')
        }
        unpaid_custom_ranges = {
            eid: (date.fromisoformat(meta['start']), date.fromisoformat(meta['end']))
            for eid, meta in upd_custom_ranges.items()
            if eid not in paid_lines_by_emp
        }
        if unpaid_custom_ranges:
            cls.assert_no_date_range_overlap(
                company=company,
                employee_ranges=unpaid_custom_ranges,
                exclude_sheet_id=str(sheet.id),
                current_month=sheet.month,
                only_paid=False,
                emp_labels={
                    str(r['employee_id']): f"{r.get('employee_name', '')} ({r.get('oss_code', '')})"
                    for r in preview['rows']
                    if str(r['employee_id']) in unpaid_custom_ranges
                },
            )
        prev_rules_snap = sheet.crm_rules_snapshot if isinstance(sheet.crm_rules_snapshot, dict) else {}
        merged_rules_snap = dict(preview['crm_rules'] or {})
        merged_custom_ranges = {}
        if isinstance(prev_rules_snap.get('custom_date_ranges'), dict):
            for k, v in prev_rules_snap['custom_date_ranges'].items():
                if k in paid_lines_by_emp:
                    merged_custom_ranges[k] = v
        merged_custom_ranges.update(upd_custom_ranges)
        if merged_custom_ranges:
            merged_rules_snap['custom_date_ranges'] = merged_custom_ranges
        sheet.crm_rules_snapshot = merged_rules_snap
        sheet.days_in_month = preview['days_in_month']
        if notes is not None:
            sheet.notes = notes
        cls._recalculate_sheet_totals_and_status(sheet, final_lines)

        # Re-sync AdvanceSheetLine clearances for non-PAID lines
        paid_emp_uuid_set = list(paid_lines_by_emp.keys())
        revert_qs = AdvanceSheetLine.objects.filter(cleared_in_salary_sheet=sheet)
        if paid_emp_uuid_set:
            revert_qs = revert_qs.exclude(employee_id__in=paid_emp_uuid_set)
        revert_qs.update(
            deduction_status='NOT_DEDUCTED',
            cleared_in_salary_sheet=None,
            cleared_at=None,
        )

        now_clear_ts = timezone.now()
        deducted_by_end: Dict[date, List[str]] = defaultdict(list)
        for ln in final_lines:
            if ln.payment_status != 'PAID' and Decimal(str(ln.advance_amount or 0)) > 0:
                c_meta = merged_custom_ranges.get(str(ln.employee_id))
                eff_end = date.fromisoformat(c_meta['end']) if (c_meta and c_meta.get('end')) else sheet.period_end
                deducted_by_end[eff_end].append(str(ln.employee_id))
        for eff_end, eids_grp in deducted_by_end.items():
            AdvanceSheetLine.objects.filter(
                company=company,
                employee_id__in=eids_grp,
                payment_status='PAID',
                deduction_status='NOT_DEDUCTED',
                advance_sheet__sheet_scope='DIRECT',
                advance_sheet__period_end__lte=eff_end,
                is_deleted=False,
            ).update(
                deduction_status='CLEARED',
                cleared_in_salary_sheet=sheet,
                cleared_at=now_clear_ts,
            )

        return sheet

    @classmethod
    @transaction.atomic
    def delete_salary_sheet(cls, company, sheet_id) -> Dict[str, Any]:
        from finance.models import SalarySheet, AdvanceSheetLine
        sheet = SalarySheet.objects.filter(id=sheet_id, company=company, is_deleted=False).first()
        if not sheet:
            raise ValidationError("Salary Sheet not found.")
        if sheet.lines.filter(payment_status='PAID', is_deleted=False).exists() or (sheet.total_paid or 0) > 0:
            raise ValidationError("Cannot delete a Salary Sheet that already has PAID salary disbursements recorded.")
        # Revert any AdvanceSheetLines that had been marked CLEARED by this unpaid sheet
        AdvanceSheetLine.objects.filter(cleared_in_salary_sheet=sheet).update(
            deduction_status='NOT_DEDUCTED',
            cleared_in_salary_sheet=None,
            cleared_at=None,
        )
        month = sheet.month
        sheet_number = sheet.sheet_number
        # Hard-delete unpaid draft/generated sheet & its lines so month constraint stays clear
        sheet.lines.all().delete()
        sheet.delete()
        return {'success': True, 'deleted_month': month, 'deleted_sheet_number': sheet_number}

    @classmethod
    @transaction.atomic
    def toggle_line_hold(cls, company, user, line_id: str, reason: str = '') -> Dict[str, Any]:
        from finance.models import SalarySheetLine
        from finance.services.salary_hold_service import SalaryHoldService
        line = SalarySheetLine.objects.filter(id=line_id, company=company, is_deleted=False).select_related('payslip', 'salary_sheet').first()
        if not line:
            raise ValidationError("Salary sheet line not found.")
        if line.payment_status == 'PAID':
            raise ValidationError("Cannot hold/unhold an already PAID salary line.")
        next_hold = not bool(line.is_stop_payment)
        bm = line.salary_sheet.month if line.salary_sheet else ''
        if bm:
            if next_hold:
                SalaryHoldService.place_hold(
                    company=company, user=user, employee_id=str(line.employee_id),
                    billing_month=bm, reason=reason, held_amount=line.net_salary_payable
                )
            else:
                SalaryHoldService.release_hold(
                    company=company, user=user, employee_id=str(line.employee_id),
                    billing_month=bm, release_notes=reason
                )
            line.refresh_from_db()
        else:
            line.is_stop_payment = next_hold
            line.stop_payment_reason = (reason or '').strip() if line.is_stop_payment else ''
            line.save(update_fields=['is_stop_payment', 'stop_payment_reason'])
            if line.payslip:
                line.payslip._allow_frozen_update = True
                line.payslip.is_stop_payment = line.is_stop_payment
                line.payslip.stop_payment_reason = line.stop_payment_reason
                line.payslip.save(update_fields=['is_stop_payment', 'stop_payment_reason'])

        return {
            'success': True,
            'line_id': str(line.id),
            'is_stop_payment': line.is_stop_payment,
            'stop_payment_reason': line.stop_payment_reason,
        }

    @classmethod
    @transaction.atomic
    def pay_salary_sheet_lines(
        cls,
        company,
        user,
        sheet_id: str,
        line_ids: Optional[List[str]] = None,
        treasury_account_id: Optional[str] = None,
        payment_date_str: Optional[str] = None,
        payment_reference: str = '',
        notes: str = '',
        pay_days: Optional[Decimal] = None,
        hold_days: Optional[Decimal] = None,
        hold_reason: str = '',
        deduction_overrides: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        from finance.models import (
            SalarySheet, SalarySheetLine, BankAccount,
            FinancialVoucher, VoucherType, VoucherStatus, PaymentMethod,
            TreasuryTransactionType, EmployeeAdvance, AdvanceStatus, AdvanceRecoveryMethod
        )
        from finance.services.period_service import ensure_open_period_and_foundation
        from finance.services.treasury_service import TreasuryService
        from finance.services.salary_hold_service import SalaryHoldService

        sheet = SalarySheet.objects.filter(id=sheet_id, company=company, is_deleted=False).first()
        if not sheet:
            raise ValidationError("Salary Sheet not found.")

        pay_date = date.fromisoformat(payment_date_str) if payment_date_str else timezone.localdate()
        ensure_open_period_and_foundation(company, pay_date)

        treasury_acc = None
        if treasury_account_id:
            treasury_acc = BankAccount.objects.filter(id=treasury_account_id, company=company, is_deleted=False).first()
        if not treasury_acc:
            treasury_acc = BankAccount.objects.filter(company=company, is_active=True, is_deleted=False).first()
        if not treasury_acc:
            raise ValidationError("No active Bank or Cash Treasury account found. Please configure one in Vouchers & Treasury.")

        if line_ids:
            req_lines = list(SalarySheetLine.objects.select_for_update().filter(
                salary_sheet=sheet, company=company, is_deleted=False, id__in=line_ids
            ))
            held_lines = [ln for ln in req_lines if ln.is_stop_payment]
            if held_lines:
                raise ValidationError(
                    f"Cannot pay salary on HOLD for {', '.join(ln.employee_name for ln in held_lines[:3])}. Release the hold first."
                )
            SalaryHoldService.assert_no_active_hold_for_payment(
                company, [str(ln.employee_id) for ln in req_lines], billing_month=sheet.month
            )

        held_map = SalaryHoldService.get_held_employee_map(company, billing_month=sheet.month)
        lines_qs = SalarySheetLine.objects.select_for_update().filter(
            salary_sheet=sheet, company=company, is_deleted=False,
            payment_status='UNPAID', is_stop_payment=False
        ).select_related('employee')

        if line_ids:
            lines_qs = lines_qs.filter(id__in=line_ids)

        raw_unpaid_lines = [ln for ln in lines_qs if str(ln.employee_id) not in held_map]

        # Apply switchable deduction overrides (remove/restore EOBI, Admin Charges, Insurance) before computing payable
        ded_ov = deduction_overrides or {}
        ded_flags_provided = any(
            k in ded_ov for k in ('eobi_deduction_enabled', 'admin_charges_deduction_enabled', 'insurance_deduction_enabled')
        )
        if ded_flags_provided and raw_unpaid_lines:
            for ln in raw_unpaid_lines:
                draft_payload: Dict[str, Any] = {'month': sheet.month, 'employee_id': str(ln.employee_id)}
                if 'eobi_deduction_enabled' in ded_ov:
                    draft_payload['eobi_deduction_enabled'] = ded_ov['eobi_deduction_enabled']
                if 'admin_charges_deduction_enabled' in ded_ov:
                    draft_payload['admin_charges_deduction_enabled'] = ded_ov['admin_charges_deduction_enabled']
                if 'insurance_deduction_enabled' in ded_ov:
                    draft_payload['insurance_deduction_enabled'] = ded_ov['insurance_deduction_enabled']
                cls.update_draft_line(company, user, draft_payload)

            preview = cls.build_live_salary_sheet_preview(company, sheet.month)
            preview_by_emp = {str(r['employee_id']): r for r in preview.get('rows', [])}
            crm_rules = preview.get('crm_rules') or cls.get_crm_costing_rules(company)

            for ln in raw_unpaid_lines:
                p_row = preview_by_emp.get(str(ln.employee_id))
                if 'eobi_deduction_enabled' in ded_ov:
                    en = bool(ded_ov['eobi_deduction_enabled'])
                    ln.eobi_deduction_enabled = en
                    if not en:
                        ln.eobi_amount = Decimal('0')
                    elif p_row and Decimal(str(p_row.get('eobi_amount') or 0)) > 0:
                        ln.eobi_amount = Decimal(str(p_row['eobi_amount']))
                    elif Decimal(str(ln.eobi_amount or 0)) <= 0:
                        ln.eobi_amount = _round_pkr(crm_rules.get('eobi_rate') or 0)
                if 'admin_charges_deduction_enabled' in ded_ov:
                    en = bool(ded_ov['admin_charges_deduction_enabled'])
                    ln.admin_charges_deduction_enabled = en
                    if not en:
                        ln.admin_charges = Decimal('0')
                    elif p_row and Decimal(str(p_row.get('admin_charges') or 0)) > 0:
                        ln.admin_charges = Decimal(str(p_row['admin_charges']))
                    elif Decimal(str(ln.admin_charges or 0)) <= 0:
                        ln.admin_charges = _round_pkr(Decimal(str(ln.total_salary or 0)) * Decimal(str(crm_rules.get('admin_charges_percentage') or 0)) / Decimal('100'))
                if 'insurance_deduction_enabled' in ded_ov:
                    en = bool(ded_ov['insurance_deduction_enabled'])
                    ln.insurance_deduction_enabled = en
                    if not en:
                        ln.insurance_amount = Decimal('0')
                    elif p_row and Decimal(str(p_row.get('insurance_amount') or 0)) > 0:
                        ln.insurance_amount = Decimal(str(p_row['insurance_amount']))
                    elif Decimal(str(ln.insurance_amount or 0)) <= 0:
                        ln.insurance_amount = _round_pkr(Decimal(str(ln.total_salary or 0)) * Decimal(str(crm_rules.get('insurance_percentage') or 0)) / Decimal('100'))

                ln.total_deduction = (
                    Decimal(str(ln.doc_charges or 0))
                    + Decimal(str(ln.eobi_amount or 0))
                    + Decimal(str(ln.admin_charges or 0))
                    + Decimal(str(ln.fine_amount or 0))
                    + Decimal(str(ln.insurance_amount or 0))
                    + Decimal(str(ln.advance_amount or 0))
                    + Decimal(str(ln.other_deductions or 0))
                )
                ln.net_salary_payable = Decimal(str(ln.gross_salary_payable or 0)) - ln.total_deduction
                ln.save(update_fields=[
                    'eobi_amount', 'eobi_deduction_enabled',
                    'admin_charges', 'admin_charges_deduction_enabled',
                    'insurance_amount', 'insurance_deduction_enabled',
                    'total_deduction', 'net_salary_payable',
                ])

        payable_lines = []
        for ln in raw_unpaid_lines:
            rem_net = Decimal(str(ln.net_salary_payable or 0)) - Decimal(str(getattr(ln, 'partial_paid_amount', 0) or 0))
            if rem_net > Decimal('0.00'):
                payable_lines.append(ln)

        if not payable_lines:
            raise ValidationError("No eligible unpaid, non-hold salary lines with positive net payable were found.")

        # Block paying custom-range lines if those dates overlap any already-PAID sheet line
        sheet_snap = sheet.crm_rules_snapshot if isinstance(sheet.crm_rules_snapshot, dict) else {}
        sheet_custom_map = sheet_snap.get('custom_date_ranges') if isinstance(sheet_snap.get('custom_date_ranges'), dict) else {}
        custom_pay_ranges: Dict[str, Tuple[date, date]] = {}
        custom_pay_labels: Dict[str, str] = {}
        for ln in payable_lines:
            eid_s = str(ln.employee_id)
            c_meta = sheet_custom_map.get(eid_s) if isinstance(sheet_custom_map.get(eid_s), dict) else None
            if c_meta and c_meta.get('start') and c_meta.get('end'):
                try:
                    custom_pay_ranges[eid_s] = (
                        date.fromisoformat(str(c_meta['start'])[:10]),
                        date.fromisoformat(str(c_meta['end'])[:10]),
                    )
                    custom_pay_labels[eid_s] = f"{ln.employee_name} ({ln.oss_code})"
                except Exception:
                    pass
        if custom_pay_ranges:
            cls.assert_no_date_range_overlap(
                company=company,
                employee_ranges=custom_pay_ranges,
                exclude_sheet_id=str(sheet.id),
                only_paid=True,
                emp_labels=custom_pay_labels,
            )

        # Validate & calculate partial-day vs full-day disbursement
        pay_days_dec = Decimal(str(pay_days)).quantize(Decimal('0.01')) if pay_days not in (None, '') else None
        hold_days_dec = Decimal(str(hold_days)).quantize(Decimal('0.01')) if hold_days not in (None, '') else None

        if (pay_days_dec is not None or hold_days_dec is not None) and len(payable_lines) != 1:
            raise ValidationError("Partial days Pay / Hold split is supported when paying 1 employee at a time.")

        disburse_plan: List[Tuple[Any, Decimal, Decimal, Decimal, Decimal, Decimal, bool]] = []
        # tuple: (ln, pay_amt, pay_d, hold_amt, hold_d, prev_paid_amt, is_full_completion)
        total_disbursed = Decimal('0.00')
        for ln in payable_lines:
            line_total_days = Decimal(str(ln.paid_shifts or 0))
            prev_paid_days = Decimal(str(getattr(ln, 'partial_paid_days', 0) or 0))
            prev_paid_amt = Decimal(str(getattr(ln, 'partial_paid_amount', 0) or 0))
            rem_days = max(Decimal('0.00'), line_total_days - prev_paid_days)
            rem_net = max(Decimal('0.00'), Decimal(str(ln.net_salary_payable or 0)) - prev_paid_amt)

            if pay_days_dec is not None:
                if rem_days <= Decimal('0.00'):
                    pay_d = Decimal('0.00')
                    pay_amt = rem_net
                    hold_d = Decimal('0.00')
                    hold_amt = Decimal('0.00')
                    is_full = True
                else:
                    if pay_days_dec <= Decimal('0.00') or pay_days_dec > rem_days:
                        raise ValidationError(
                            f"Pay Days must be between 0.5 and {rem_days} remaining day(s) for {ln.employee_name}."
                        )
                    pay_d = pay_days_dec
                    remaining_after_pay = max(Decimal('0.00'), rem_days - pay_d)
                    hold_d = hold_days_dec if hold_days_dec is not None else remaining_after_pay
                    if hold_d < Decimal('0.00') or hold_d > remaining_after_pay:
                        raise ValidationError(
                            f"Hold Days ({hold_d}) cannot exceed remaining unpaid days ({remaining_after_pay})."
                        )
                    if pay_d >= rem_days:
                        pay_amt = rem_net
                        hold_amt = Decimal('0.00')
                        is_full = True
                    else:
                        pay_amt = _round_pkr((rem_net / rem_days) * pay_d)
                        rem_after_amt = max(Decimal('0.00'), rem_net - pay_amt)
                        hold_amt = rem_after_amt if hold_d >= remaining_after_pay else _round_pkr((rem_net / rem_days) * hold_d)
                        is_full = (rem_after_amt <= Decimal('0.00'))
            else:
                pay_d = rem_days
                pay_amt = rem_net
                hold_d = Decimal('0.00')
                hold_amt = Decimal('0.00')
                is_full = True

            if pay_amt <= Decimal('0.00'):
                raise ValidationError(f"Payable amount for {ln.employee_name} must be greater than PKR 0.")
            total_disbursed += pay_amt
            disburse_plan.append((ln, pay_amt, pay_d, hold_amt, hold_d, prev_paid_amt, is_full))

        voucher = FinancialVoucher.objects.create(
            company=company,
            voucher_type=VoucherType.PAYMENT_VOUCHER,
            date=pay_date,
            amount=total_disbursed,
            total_amount=total_disbursed,
            currency=treasury_acc.currency,
            payment_method=PaymentMethod.BANK_TRANSFER if treasury_acc.account_type == 'BANK' else PaymentMethod.CASH,
            bank_account=treasury_acc,
            payee_name=f"Salary Sheet {sheet.sheet_number} ({sheet.month})",
            description=notes or f"Salary Sheet payment for {sheet.month} ({len(payable_lines)} employees)",
            source_module='PAYROLL',
            source_document_type='SALARY_SHEET_DISBURSEMENT',
            source_document_id=uuid.uuid4(),
            status=VoucherStatus.POSTED,
            approved_by=user,
            approved_at=timezone.now(),
            posted_by=user,
            posted_at=timezone.now(),
        )

        TreasuryService.record_treasury_movement(
            bank_account=treasury_acc,
            voucher=voucher,
            transaction_type=TreasuryTransactionType.MONEY_OUT,
            money_in=Decimal('0.0000'),
            money_out=total_disbursed,
            transaction_date=pay_date,
            reference=payment_reference or sheet.sheet_number,
            description=f"Salary disbursement for {sheet.sheet_number} ({sheet.month})",
            user=user,
        )

        now_ts = timezone.now()
        held_result = None
        for idx, (ln, pay_amt, pay_d, hold_amt, hold_d, prev_paid_amt, is_full) in enumerate(disburse_plan, start=1):
            prev_paid_days = Decimal(str(getattr(ln, 'partial_paid_days', 0) or 0))
            ln.partial_paid_days = prev_paid_days + pay_d
            ln.partial_paid_amount = prev_paid_amt + pay_amt
            ln.paid_at = now_ts
            if is_full:
                ln.payment_status = 'PAID'
                ln.payment_reference = payment_reference or f"{voucher.voucher_number}-{idx}"
            else:
                ln.payment_status = 'UNPAID'
                ln.payment_reference = payment_reference or f"{voucher.voucher_number}-PART({pay_d}D)"
            ln.save(update_fields=['payment_status', 'partial_paid_days', 'partial_paid_amount', 'paid_at', 'payment_reference'])

            emp = ln.employee
            # Settle HR Doc Charges & FIFO advances only once (on first disbursement)
            if prev_paid_amt <= Decimal('0.00'):
                if (
                    emp.doc_charges_enabled
                    and not emp.doc_charges_paid
                    and (ln.doc_charges > 0 or (emp.doc_charges_month or '').strip() == sheet.month)
                ):
                    emp.doc_charges_paid = True
                    emp.doc_charges_paid_at = now_ts
                    emp.save(update_fields=['doc_charges_paid', 'doc_charges_paid_at'])

                if (ln.advance_amount or 0) > 0:
                    remaining_adv = Decimal(str(ln.advance_amount))
                    active_advs = EmployeeAdvance.objects.filter(
                        company=company,
                        employee=emp,
                        status=AdvanceStatus.PAID,
                        outstanding_balance__gt=Decimal('0.00'),
                        recovery_method__in=[AdvanceRecoveryMethod.PAYROLL_DEDUCTION, AdvanceRecoveryMethod.MIXED],
                        is_deleted=False,
                    ).order_by('advance_date', 'created_at')
                    for adv in active_advs:
                        if remaining_adv <= Decimal('0.00'):
                            break
                        can_settle = min(adv.outstanding_balance, remaining_adv)
                        if can_settle > Decimal('0.00'):
                            adv.settled_amount += can_settle
                            adv.outstanding_balance = max(Decimal('0.00'), adv.amount - adv.settled_amount - adv.returned_amount)
                            if adv.outstanding_balance <= Decimal('0.0001'):
                                adv.status = AdvanceStatus.SETTLED
                            adv.save(update_fields=['settled_amount', 'outstanding_balance', 'status'])
                            remaining_adv -= can_settle

            if (not is_full) and hold_d > Decimal('0.00') and hold_amt > Decimal('0.00'):
                total_d_lbl = int(ln.paid_shifts) if ln.paid_shifts == int(ln.paid_shifts) else float(ln.paid_shifts)
                hold_d_lbl = int(hold_d) if hold_d == int(hold_d) else float(hold_d)
                reason_txt = (hold_reason or '').strip() or f"Partial Salary Hold ({hold_d_lbl} of {total_d_lbl} days)"
                held_result = SalaryHoldService.place_hold(
                    company=company,
                    user=user,
                    employee_id=str(ln.employee_id),
                    billing_month=sheet.month,
                    reason=reason_txt,
                    held_amount=hold_amt,
                    held_days=hold_d,
                )

        # Update all sheet totals & payment status accurately
        all_lines = list(SalarySheetLine.objects.filter(salary_sheet=sheet, is_deleted=False))
        cls._recalculate_sheet_totals_and_status(sheet, all_lines)

        msg = f"Disbursed PKR {total_disbursed:,.0f} across {len(payable_lines)} employee(s) ({voucher.voucher_number})."
        if held_result:
            msg += f" Remaining {held_result.get('held_days') or ''} day(s) (PKR {held_result.get('held_amount', 0):,.0f}) placed ON HOLD."

        return {
            'success': True,
            'sheet_id': str(sheet.id),
            'sheet_number': sheet.sheet_number,
            'paid_count': len(payable_lines),
            'total_disbursed': float(total_disbursed),
            'voucher_number': voucher.voucher_number,
            'sheet_status': sheet.status,
            'held_info': held_result,
            'message': msg,
        }

