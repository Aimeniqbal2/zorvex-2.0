from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone


class SalaryHoldService:
    """
    Unified Finance Salary Hold management service.
    Synchronizes active holds across:
      - finance.SalaryHold (per employee & billing month YYYY-MM)
      - finance.SalarySheetLine (is_stop_payment / stop_payment_reason)
      - hrm.Payslip (is_stop_payment / stop_payment_reason)

    Enforces two core controls:
      1. While held, salary remains Pending (ON HOLD) for that month and CANNOT be paid.
      2. While any salary is held for an employee, Full & Final Settlement / Exit CANNOT proceed.
    """

    _table_verified = False

    @classmethod
    def _ensure_salary_hold_table(cls):
        if cls._table_verified:
            return
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name = 'finance_salaryhold';
                """
            )
            cols = {row[0] for row in cursor.fetchall()}
            if not cols:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS finance_salaryhold (
                        id uuid PRIMARY KEY,
                        created_at timestamp with time zone NOT NULL DEFAULT NOW(),
                        updated_at timestamp with time zone NOT NULL DEFAULT NOW(),
                        is_deleted boolean NOT NULL DEFAULT false,
                        deleted_at timestamp with time zone NULL,
                        company_id uuid NOT NULL,
                        employee_id uuid NOT NULL,
                        billing_month varchar(7) NOT NULL,
                        status varchar(20) NOT NULL DEFAULT 'HELD',
                        held_amount numeric(14, 2) NOT NULL DEFAULT 0,
                        held_days numeric(6, 2) NULL,
                        reason text NOT NULL DEFAULT '',
                        held_by_id uuid NULL,
                        held_at timestamp with time zone NULL,
                        released_by_id uuid NULL,
                        released_at timestamp with time zone NULL,
                        release_notes text NOT NULL DEFAULT ''
                    );
                    """
                )
            elif 'held_days' not in cols:
                cursor.execute(
                    "ALTER TABLE IF EXISTS finance_salaryhold ADD COLUMN IF NOT EXISTS held_days numeric(6, 2) NULL;"
                )
        cls._table_verified = True

    @classmethod
    def _enrich_holds_with_sites(cls, company, hold_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Populate `sites` and `locations_text` from SalarySheetLine, DailyDutyPay, and Deployment."""
        if not hold_items or not company:
            for item in hold_items:
                item.setdefault('sites', [])
                item.setdefault('locations_text', '')
            return hold_items

        import calendar
        from collections import defaultdict
        from datetime import date
        from finance.models import SalarySheetLine
        from operations.models import DailyDutyPay, Deployment

        emp_ids = list({item['employee_id'] for item in hold_items if item.get('employee_id')})
        if not emp_ids:
            return hold_items

        sites_by_emp_month = defaultdict(set)
        fallback_sites_by_emp = defaultdict(set)

        # 1. SalarySheetLine locations for the employee/month
        for eid, bm, loc_sum, loc_txt, p_site_name in SalarySheetLine.objects.filter(
            company=company, employee_id__in=emp_ids, is_deleted=False
        ).values_list('employee_id', 'salary_sheet__month', 'locations_summary', 'locations_text', 'primary_site__name'):
            eid_s = str(eid)
            bm_s = (bm or '').strip()
            names = []
            if isinstance(loc_sum, list):
                for entry in loc_sum:
                    if isinstance(entry, dict) and entry.get('site_name'):
                        names.append(str(entry['site_name']).strip())
            if p_site_name:
                names.append(str(p_site_name).strip())
            if not names and loc_txt:
                for part in str(loc_txt).split(','):
                    clean_p = part.split('(')[0].strip()
                    if clean_p:
                        names.append(clean_p)
            for nm in names:
                if nm:
                    if bm_s:
                        sites_by_emp_month[(eid_s, bm_s)].add(nm)
                    fallback_sites_by_emp[eid_s].add(nm)

        # 2. DailyDutyPay worked attendance sites in relevant billing months
        valid_months = sorted({
            item['billing_month'] for item in hold_items
            if item.get('billing_month') and len(str(item['billing_month'])) == 7 and '-' in str(item['billing_month'])
        })
        if valid_months:
            try:
                min_y, min_m = map(int, valid_months[0].split('-'))
                max_y, max_m = map(int, valid_months[-1].split('-'))
                min_dt = date(min_y, min_m, 1)
                max_dt = date(max_y, max_m, calendar.monthrange(max_y, max_m)[1])
                for eid, d_dt, s_name in DailyDutyPay.objects.filter(
                    company=company, employee_id__in=emp_ids, is_deleted=False,
                    site__isnull=False, duty_date__gte=min_dt, duty_date__lte=max_dt
                ).values_list('employee_id', 'duty_date', 'site__name'):
                    if s_name and d_dt:
                        eid_s = str(eid)
                        bm_s = d_dt.strftime('%Y-%m')
                        clean_nm = str(s_name).strip()
                        sites_by_emp_month[(eid_s, bm_s)].add(clean_nm)
                        fallback_sites_by_emp[eid_s].add(clean_nm)
            except Exception:
                pass

        # 3. Active / recent Deployment site fallback
        for eid, s_name in Deployment.objects.filter(
            company=company, employee_id__in=emp_ids, is_deleted=False, site__isnull=False
        ).order_by('-status', '-start_date').values_list('employee_id', 'site__name'):
            if s_name:
                fallback_sites_by_emp[str(eid)].add(str(s_name).strip())

        for item in hold_items:
            eid_s = item.get('employee_id', '')
            bm_s = (item.get('billing_month') or '').strip()
            matched = sites_by_emp_month.get((eid_s, bm_s)) or fallback_sites_by_emp.get(eid_s) or set()
            sorted_sites = sorted(s for s in matched if s)
            item['sites'] = sorted_sites
            item['locations_text'] = ', '.join(sorted_sites)
        return hold_items

    @classmethod
    def get_active_holds(
        cls,
        company,
        employee_id: Optional[str] = None,
        billing_month: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        cls._ensure_salary_hold_table()
        from finance.models import SalaryHold, SalaryHoldStatus, SalarySheetLine
        from hrm.models import Payslip

        holds: List[Dict[str, Any]] = []
        seen_keys = set()  # (emp_id_str, month_str)

        sh_qs = SalaryHold.objects.filter(
            company=company,
            is_deleted=False,
            status=SalaryHoldStatus.HELD,
        ).select_related('employee', 'employee__designation', 'held_by')
        if employee_id:
            sh_qs = sh_qs.filter(employee_id=employee_id)
        if billing_month:
            sh_qs = sh_qs.filter(billing_month=billing_month)

        for h in sh_qs.order_by('-billing_month', '-held_at'):
            eid = str(h.employee_id)
            bm = (h.billing_month or '').strip()
            seen_keys.add((eid, bm))
            emp = h.employee
            holds.append({
                'id': str(h.id),
                'source': 'SALARY_HOLD',
                'employee_id': eid,
                'employee_code': getattr(emp, 'display_code', None) or getattr(emp, 'employee_code', '') or eid[:8],
                'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                'father_name': getattr(emp, 'father_name', '') or '',
                'cnic_number': getattr(emp, 'cnic_number', '') or '',
                'employment_status': getattr(emp, 'employment_status', '') or '',
                'designation_name': emp.designation.name if getattr(emp, 'designation', None) else '',
                'billing_month': bm,
                'status': h.status,
                'held_days': float(h.held_days) if getattr(h, 'held_days', None) is not None else None,
                'held_amount': float(h.held_amount or 0),
                'reason': h.reason or 'Verification Pending',
                'held_at': h.held_at.isoformat() if h.held_at else None,
                'held_by_name': (
                    (h.held_by.get_full_name() or h.held_by.username or h.held_by.email)
                    if h.held_by else None
                ),
            })

        # Fallback: include unpaid SalarySheetLines marked is_stop_payment=True
        line_qs = SalarySheetLine.objects.filter(
            company=company,
            is_deleted=False,
            is_stop_payment=True,
            payment_status='UNPAID',
        ).select_related('salary_sheet', 'employee', 'employee__designation')
        if employee_id:
            line_qs = line_qs.filter(employee_id=employee_id)
        if billing_month:
            line_qs = line_qs.filter(salary_sheet__month=billing_month)

        for ln in line_qs:
            eid = str(ln.employee_id)
            bm = (ln.salary_sheet.month if ln.salary_sheet else '') or ''
            if (eid, bm) in seen_keys:
                continue
            seen_keys.add((eid, bm))
            emp = ln.employee
            holds.append({
                'id': str(ln.id),
                'source': 'SALARY_SHEET_LINE',
                'line_id': str(ln.id),
                'salary_sheet_id': str(ln.salary_sheet_id),
                'employee_id': eid,
                'employee_code': ln.oss_code or getattr(emp, 'display_code', None) or getattr(emp, 'employee_code', '') or eid[:8],
                'employee_name': ln.employee_name or f"{emp.first_name} {emp.last_name}".strip(),
                'father_name': ln.father_name or getattr(emp, 'father_name', '') or '',
                'cnic_number': ln.cnic_number or getattr(emp, 'cnic_number', '') or '',
                'employment_status': getattr(emp, 'employment_status', '') or '',
                'designation_name': ln.designation_name or (emp.designation.name if getattr(emp, 'designation', None) else ''),
                'billing_month': bm,
                'status': SalaryHoldStatus.HELD,
                'held_days': float(ln.paid_shifts - (ln.partial_paid_days or 0)) if getattr(ln, 'partial_paid_days', 0) else None,
                'held_amount': float(max(Decimal('0'), Decimal(str(ln.net_salary_payable or 0)) - Decimal(str(getattr(ln, 'partial_paid_amount', 0) or 0)))),
                'reason': ln.stop_payment_reason or 'Salary On Hold',
                'held_at': ln.updated_at.isoformat() if getattr(ln, 'updated_at', None) else None,
                'held_by_name': None,
            })

        # Fallback: include unpaid Payslips marked is_stop_payment=True
        ps_qs = Payslip.objects.filter(
            company=company,
            is_deleted=False,
            is_stop_payment=True,
        ).exclude(status='PAID').select_related('employee', 'employee__designation', 'payroll_run')
        if employee_id:
            ps_qs = ps_qs.filter(employee_id=employee_id)

        for ps in ps_qs:
            eid = str(ps.employee_id)
            pr = getattr(ps, 'payroll_run', None)
            bm = ''
            if pr and getattr(pr, 'period_start', None):
                bm = pr.period_start.strftime('%Y-%m')
            elif getattr(ps, 'created_at', None):
                bm = ps.created_at.strftime('%Y-%m')
            if billing_month and bm and bm != billing_month:
                continue
            if (eid, bm) in seen_keys:
                continue
            seen_keys.add((eid, bm))
            emp = ps.employee
            holds.append({
                'id': str(ps.id),
                'source': 'PAYSLIP',
                'payslip_id': str(ps.id),
                'employee_id': eid,
                'employee_code': getattr(emp, 'display_code', None) or getattr(emp, 'employee_code', '') or eid[:8],
                'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                'father_name': getattr(emp, 'father_name', '') or '',
                'cnic_number': getattr(emp, 'cnic_number', '') or '',
                'employment_status': getattr(emp, 'employment_status', '') or '',
                'designation_name': emp.designation.name if getattr(emp, 'designation', None) else '',
                'billing_month': bm,
                'status': SalaryHoldStatus.HELD,
                'held_amount': float(getattr(ps, 'net_salary', 0) or 0),
                'reason': ps.stop_payment_reason or 'Payslip On Hold',
                'held_at': ps.stop_payment_at.isoformat() if getattr(ps, 'stop_payment_at', None) else None,
                'held_by_name': None,
            })

        return cls._enrich_holds_with_sites(company, holds)

    @classmethod
    def get_all_holds(
        cls,
        company,
        employee_id: Optional[str] = None,
        billing_month: Optional[str] = None,
        status_filter: str = 'ALL',
    ) -> Dict[str, Any]:
        """
        Returns complete hold register (HELD + RELEASED if requested) plus summary totals
        for both Finance Hold Salaries Tab and HR Read-Only Hold Salaries Tab.
        """
        cls._ensure_salary_hold_table()
        from finance.models import SalaryHold, SalaryHoldStatus

        sf = (status_filter or 'ALL').strip().upper()
        active_holds = cls.get_active_holds(company, employee_id=employee_id, billing_month=billing_month)
        for item in active_holds:
            item.setdefault('released_at', None)
            item.setdefault('released_by_name', None)
            item.setdefault('release_notes', '')

        rows: List[Dict[str, Any]] = []
        if sf in ('ALL', 'HELD'):
            rows.extend(active_holds)

        if sf in ('ALL', 'RELEASED'):
            rel_qs = SalaryHold.objects.filter(
                company=company,
                is_deleted=False,
                status=SalaryHoldStatus.RELEASED,
            ).select_related('employee', 'employee__designation', 'held_by', 'released_by')
            if employee_id:
                rel_qs = rel_qs.filter(employee_id=employee_id)
            if billing_month:
                rel_qs = rel_qs.filter(billing_month=billing_month)
            for h in rel_qs.order_by('-released_at', '-billing_month'):
                emp = h.employee
                rows.append({
                    'id': str(h.id),
                    'source': 'SALARY_HOLD',
                    'employee_id': str(h.employee_id),
                    'employee_code': getattr(emp, 'display_code', None) or getattr(emp, 'employee_code', '') or str(h.employee_id)[:8],
                    'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                    'father_name': getattr(emp, 'father_name', '') or '',
                    'cnic_number': getattr(emp, 'cnic_number', '') or '',
                    'employment_status': getattr(emp, 'employment_status', '') or '',
                    'designation_name': emp.designation.name if getattr(emp, 'designation', None) else '',
                    'billing_month': (h.billing_month or '').strip(),
                    'status': h.status,
                    'held_days': float(h.held_days) if getattr(h, 'held_days', None) is not None else None,
                    'held_amount': float(h.held_amount or 0),
                    'reason': h.reason or '',
                    'held_at': h.held_at.isoformat() if h.held_at else None,
                    'held_by_name': (
                        (h.held_by.get_full_name() or h.held_by.username or h.held_by.email)
                        if h.held_by else None
                    ),
                    'released_at': h.released_at.isoformat() if h.released_at else None,
                    'released_by_name': (
                        (h.released_by.get_full_name() or h.released_by.username or h.released_by.email)
                        if h.released_by else None
                    ),
                    'release_notes': h.release_notes or '',
                })

        cls._enrich_holds_with_sites(company, rows)
        all_held_now = active_holds if sf in ('ALL', 'HELD') else cls.get_active_holds(company, employee_id=employee_id, billing_month=billing_month)
        released_count = SalaryHold.objects.filter(
            company=company, is_deleted=False, status=SalaryHoldStatus.RELEASED
        ).count()
        total_held_amount = sum(float(item.get('held_amount') or 0) for item in all_held_now)

        return {
            'count': len(rows),
            'results': rows,
            'summary': {
                'held_count': len(all_held_now),
                'held_employee_count': len({x['employee_id'] for x in all_held_now}),
                'total_held_amount': round(total_held_amount, 2),
                'released_count': released_count,
            },
        }

    @classmethod
    def get_held_employee_map(
        cls,
        company,
        billing_month: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """Returns {employee_id_str: hold_dict} for a month (or latest across months)."""
        res: Dict[str, Dict[str, Any]] = {}
        for item in cls.get_active_holds(company, billing_month=billing_month):
            res.setdefault(item['employee_id'], item)
        return res

    @classmethod
    def assert_no_active_hold_for_payment(
        cls,
        company,
        employee_ids: Iterable[str],
        billing_month: Optional[str] = None,
    ):
        emp_set = {str(eid) for eid in employee_ids if eid}
        if not emp_set:
            return
        holds = [
            h for h in cls.get_active_holds(company, billing_month=billing_month)
            if h['employee_id'] in emp_set
        ]
        if holds:
            sample = "; ".join(
                f"{h['employee_name']} ({h['billing_month'] or 'Current'} — {h['reason']})"
                for h in holds[:3]
            )
            more = f" (+{len(holds) - 3} more)" if len(holds) > 3 else ""
            raise ValidationError(
                f"Cannot pay salary while ON HOLD in Finance: {sample}{more}. Unhold salary first."
            )

    @classmethod
    def assert_no_active_hold_for_full_and_final(cls, company, employee_id: str):
        holds = cls.get_active_holds(company, employee_id=str(employee_id), billing_month=None)
        if holds:
            months_txt = ", ".join(
                f"{h['billing_month'] or 'Pending'} ({h['reason']})" for h in holds[:4]
            )
            emp_name = holds[0]['employee_name']
            raise ValidationError({
                'salary_hold': (
                    f"Cannot process Full & Final / Separation for {emp_name}: "
                    f"Salary is ON HOLD in Finance for {months_txt}. Unhold the salary in Finance first."
                )
            })

    @classmethod
    def _sync_linked_lines_and_payslips(
        cls,
        company,
        employee_id: str,
        billing_month: str,
        is_hold: bool,
        reason: str = '',
        user=None,
    ):
        from finance.models import SalarySheetLine
        from hrm.models import Payslip

        clean_reason = (reason or 'Salary placed on hold').strip() if is_hold else ''
        lines = SalarySheetLine.objects.filter(
            company=company,
            employee_id=employee_id,
            salary_sheet__month=billing_month,
            is_deleted=False,
        ).exclude(payment_status='PAID')
        lines.update(
            is_stop_payment=is_hold,
            stop_payment_reason=clean_reason,
        )

        # Match payslips belonging to that YYYY-MM period
        try:
            yr, mo = map(int, billing_month.split('-'))
            payslips = Payslip.objects.filter(
                company=company,
                employee_id=employee_id,
                is_deleted=False,
                payroll_run__period_start__year=yr,
                payroll_run__period_start__month=mo,
            ).exclude(status='PAID')
            for ps in payslips:
                ps._allow_frozen_update = True
                ps.is_stop_payment = is_hold
                ps.stop_payment_reason = clean_reason
                ps.stop_payment_at = timezone.now() if is_hold else None
                ps.stop_payment_by = user if is_hold else None
                ps.save(update_fields=['is_stop_payment', 'stop_payment_reason', 'stop_payment_at', 'stop_payment_by'])
        except Exception:
            pass

    @classmethod
    @transaction.atomic
    def place_hold(
        cls,
        company,
        user,
        employee_id: str,
        billing_month: str,
        reason: str = '',
        held_amount=None,
        held_days=None,
    ) -> Dict[str, Any]:
        cls._ensure_salary_hold_table()
        from finance.models import SalaryHold, SalaryHoldStatus, SalarySheetLine, PayrollEmployeeFinanceSnapshot
        from hrm.models import Employee

        bm = (billing_month or '').strip()[:7]
        if not bm or len(bm) != 7:
            raise ValidationError("Valid billing_month (YYYY-MM) is required.")

        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).first()
        if not emp:
            raise ValidationError("Employee not found for this company.")

        # Block holding an already-PAID salary for that month
        if SalarySheetLine.objects.filter(
            company=company, employee=emp, salary_sheet__month=bm, is_deleted=False, payment_status='PAID'
        ).exists():
            raise ValidationError(f"Salary for {emp} in {bm} is already PAID and cannot be placed on hold.")

        try:
            yr, mo = map(int, bm.split('-'))
            if PayrollEmployeeFinanceSnapshot.objects.filter(
                company=company, employee=emp, is_deleted=False, payment_status='PAID',
                integration__payroll_run__period_start__year=yr,
                integration__payroll_run__period_start__month=mo,
            ).exists():
                raise ValidationError(f"Salary for {emp} in {bm} is already PAID and cannot be placed on hold.")
        except ValueError:
            raise ValidationError("Invalid billing_month format. Expected YYYY-MM.")

        clean_reason = (reason or '').strip() or 'Verification Pending'
        amt_dec = Decimal(str(held_amount or 0)).quantize(Decimal('0.01'))
        days_dec = Decimal(str(held_days)).quantize(Decimal('0.01')) if held_days is not None else None

        existing = SalaryHold.objects.filter(
            company=company,
            employee=emp,
            billing_month=bm,
            is_deleted=False,
            status=SalaryHoldStatus.HELD,
        ).first()
        if existing:
            existing.reason = clean_reason
            if amt_dec > Decimal('0.00'):
                existing.held_amount = amt_dec
            if days_dec is not None:
                existing.held_days = days_dec
            existing.save(update_fields=['reason', 'held_amount', 'held_days', 'updated_at'])
            hold_obj = existing
        else:
            hold_obj = SalaryHold.objects.create(
                company=company,
                employee=emp,
                billing_month=bm,
                status=SalaryHoldStatus.HELD,
                held_days=days_dec,
                held_amount=amt_dec,
                reason=clean_reason,
                held_by=user,
                held_at=timezone.now(),
            )

        cls._sync_linked_lines_and_payslips(
            company=company,
            employee_id=str(emp.id),
            billing_month=bm,
            is_hold=True,
            reason=clean_reason,
            user=user,
        )

        return {
            'success': True,
            'hold_id': str(hold_obj.id),
            'employee_id': str(emp.id),
            'billing_month': bm,
            'status': SalaryHoldStatus.HELD,
            'is_on_hold': True,
            'held_days': float(hold_obj.held_days) if hold_obj.held_days is not None else None,
            'held_amount': float(hold_obj.held_amount or 0),
            'reason': hold_obj.reason,
        }

    @classmethod
    @transaction.atomic
    def release_hold(
        cls,
        company,
        user,
        employee_id: str,
        billing_month: str,
        release_notes: str = '',
    ) -> Dict[str, Any]:
        cls._ensure_salary_hold_table()
        from finance.models import SalaryHold, SalaryHoldStatus

        bm = (billing_month or '').strip()[:7]
        now = timezone.now()
        holds_qs = SalaryHold.objects.filter(
            company=company,
            employee_id=employee_id,
            is_deleted=False,
            status=SalaryHoldStatus.HELD,
        )
        if bm:
            holds_qs = holds_qs.filter(billing_month=bm)

        months_touched = set()
        for h in holds_qs:
            months_touched.add(h.billing_month)
            h.status = SalaryHoldStatus.RELEASED
            h.released_by = user
            h.released_at = now
            h.release_notes = (release_notes or '').strip()
            h.save(update_fields=['status', 'released_by', 'released_at', 'release_notes', 'updated_at'])

        if bm:
            months_touched.add(bm)

        for m in months_touched:
            if m:
                cls._sync_linked_lines_and_payslips(
                    company=company,
                    employee_id=str(employee_id),
                    billing_month=m,
                    is_hold=False,
                    reason='',
                    user=user,
                )

        return {
            'success': True,
            'employee_id': str(employee_id),
            'billing_month': bm,
            'status': SalaryHoldStatus.RELEASED,
            'is_on_hold': False,
        }

    @classmethod
    @transaction.atomic
    def toggle_hold(
        cls,
        company,
        user,
        employee_id: str,
        billing_month: str,
        reason: str = '',
        held_amount=None,
    ) -> Dict[str, Any]:
        bm = (billing_month or '').strip()[:7]
        active = cls.get_active_holds(company, employee_id=str(employee_id), billing_month=bm)
        if active:
            return cls.release_hold(company, user, employee_id=str(employee_id), billing_month=bm, release_notes=reason)
        return cls.place_hold(company, user, employee_id=str(employee_id), billing_month=bm, reason=reason, held_amount=held_amount)

    @classmethod
    @transaction.atomic
    def hold_remaining_and_current_salaries(
        cls,
        company,
        employee,
        effective_date=None,
        reason: str = '',
        user=None,
    ) -> List[Dict[str, Any]]:
        """
        Automatically places Salary Hold on:
          1. The salary for the month in which Suspend / Confirm OSL / Terminate / Resign occurred.
          2. Any remaining unpaid salaries from earlier or other months (SalarySheetLine,
             PayrollEmployeeFinanceSnapshot, Payslip, or DailyDutyPay attendance entries).
        Any month already marked PAID is skipped cleanly.
        """
        from django.db.models import Sum
        from finance.models import SalarySheetLine, PayrollEmployeeFinanceSnapshot
        from hrm.models import Payslip
        from operations.models import DailyDutyPay

        cls._ensure_salary_hold_table()
        eff_date = effective_date or timezone.localdate()
        current_bm = eff_date.strftime('%Y-%m')
        emp_id = str(employee.id)

        paid_months = set(
            SalarySheetLine.objects.filter(
                company=company,
                employee=employee,
                is_deleted=False,
                payment_status='PAID',
            ).values_list('salary_sheet__month', flat=True)
        )
        for snap in PayrollEmployeeFinanceSnapshot.objects.filter(
            company=company,
            employee=employee,
            is_deleted=False,
            payment_status='PAID',
        ).select_related('integration__payroll_run'):
            pr = getattr(getattr(snap, 'integration', None), 'payroll_run', None)
            if pr and getattr(pr, 'period_start', None):
                paid_months.add(pr.period_start.strftime('%Y-%m'))

        month_amounts: Dict[str, Decimal] = {}
        if current_bm not in paid_months:
            month_amounts[current_bm] = Decimal('0.00')

        # 1. Unpaid SalarySheetLines
        for ln in SalarySheetLine.objects.filter(
            company=company,
            employee=employee,
            is_deleted=False,
            payment_status='UNPAID',
        ).select_related('salary_sheet'):
            m = (ln.salary_sheet.month if ln.salary_sheet else '') or ''
            if m and m not in paid_months:
                amt = Decimal(str(ln.net_salary_payable or 0))
                if amt > month_amounts.get(m, Decimal('0.00')):
                    month_amounts[m] = amt

        # 2. Unpaid PayrollEmployeeFinanceSnapshots
        for snap in PayrollEmployeeFinanceSnapshot.objects.filter(
            company=company,
            employee=employee,
            is_deleted=False,
        ).exclude(payment_status='PAID').select_related('integration__payroll_run'):
            pr = getattr(getattr(snap, 'integration', None), 'payroll_run', None)
            m = pr.period_start.strftime('%Y-%m') if (pr and getattr(pr, 'period_start', None)) else ''
            if m and m not in paid_months:
                amt = Decimal(str(snap.net_salary or 0))
                if amt > month_amounts.get(m, Decimal('0.00')):
                    month_amounts[m] = amt

        # 3. Unpaid Payslips
        for ps in Payslip.objects.filter(
            company=company,
            employee=employee,
            is_deleted=False,
        ).exclude(status='PAID').select_related('payroll_run'):
            pr = getattr(ps, 'payroll_run', None)
            m = ''
            if pr and getattr(pr, 'period_start', None):
                m = pr.period_start.strftime('%Y-%m')
            elif getattr(ps, 'created_at', None):
                m = ps.created_at.strftime('%Y-%m')
            if m and m not in paid_months:
                amt = Decimal(str(getattr(ps, 'net_salary', 0) or 0))
                if amt > month_amounts.get(m, Decimal('0.00')):
                    month_amounts[m] = amt

        # 4. DailyDutyPay months with unpaid duty records
        dp_months = DailyDutyPay.objects.filter(
            company=company,
            employee=employee,
            is_deleted=False,
        ).dates('duty_date', 'month')
        for dm in dp_months:
            m = dm.strftime('%Y-%m')
            if m in paid_months:
                continue
            dp_sum = DailyDutyPay.objects.filter(
                company=company,
                employee=employee,
                duty_date__year=dm.year,
                duty_date__month=dm.month,
                is_deleted=False,
            ).aggregate(tot=Sum('payable_amount'))['tot'] or Decimal('0.00')
            if m not in month_amounts or (dp_sum > Decimal('0.00') and month_amounts[m] <= Decimal('0.00')):
                month_amounts[m] = Decimal(str(dp_sum))

        clean_reason = (reason or 'Auto Salary Hold on HR Status Change').strip()
        placed = []
        for bm in sorted(month_amounts.keys()):
            amt = month_amounts[bm]
            res = cls.place_hold(
                company=company,
                user=user,
                employee_id=emp_id,
                billing_month=bm,
                reason=clean_reason,
                held_amount=amt,
            )
            placed.append(res)
        return placed
