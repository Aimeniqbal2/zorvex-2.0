import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone


def _q2(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _round_pkr(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)


class StaffSalaryService:
    """
    Indirect (Office / Management) Staff Monthly Salary Sheet Service:
    - HR prepares & edits monthly sheets (auto-pulling Compensation w/ effective date,
      Staff Attendance P+L / days_in_month, Advance recovery, Income Tax, EOBI, Arrears,
      plus manual OverTime Payable, Mess deduction, and Mode of Payment)
    - HR Finalizes & Sends to Finance
    - Finance views Staff Salary Sheets, adds Finance Additions/Deductions,
      Holds/Unholds salaries, and pays Full or Partial (+ Hold remaining) via Treasury.
    """

    INDIRECT_DUTY_OVERTIME_RATE = Decimal('1000')
    _DUTY_DOUBLE_STATUSES = {'PO', 'POD', 'WP', 'WORKED_WEEKLY_OFF', 'WORKED_OFF', 'GAZETTED_G1', 'G1'}
    _DUTY_TRIPLE_STATUSES = {'GAZETTED_G2', 'G2'}
    _DUTY_OT_ONLY_STATUSES = {'OVERTIME', 'O', 'OVERTIME_DOZING', 'OD'}
    _DUTY_HALF_STATUSES = {'HALF_DAY', 'HD'}
    _DUTY_SKIP_STATUSES = {'ABSENT', 'A', 'UNPAID_LEAVE', 'L', 'LEAVE', 'WEEK_OFF', 'W', 'WEEKLY_OFF', 'GAZETTED_G0', 'G0'}

    @classmethod
    def _compute_indirect_muster_duty_shifts(cls, company, emp_ids: List[Any], period_start: date, period_end: date) -> Dict[str, Decimal]:
        """
        Calculates location duties worked by Indirect staff from Monthly Duty Muster (DailyDutyPay).
        One day Present / single duty = 1 (Rs. 1,000); double duty (PO / POD / WP / G1 or 2 rows) = 2 (Rs. 2,000).
        """
        from operations.models import DailyDutyPay, DutyType

        shifts_by_emp: Dict[str, Decimal] = defaultdict(Decimal)
        if not emp_ids:
            return shifts_by_emp

        dp_rows = DailyDutyPay.objects.filter(
            company=company,
            employee_id__in=emp_ids,
            duty_date__gte=period_start,
            duty_date__lte=period_end,
            is_deleted=False,
        ).values_list('employee_id', 'duty_type', 'attendance_status')

        for emp_id, duty_type, att_status in dp_rows:
            att = str(att_status or '').upper().strip()
            dt = str(duty_type or '').upper().strip()
            if dt == DutyType.OVERTIME or att in cls._DUTY_OT_ONLY_STATUSES:
                shifts_by_emp[str(emp_id)] += Decimal('1')
            elif att in cls._DUTY_DOUBLE_STATUSES:
                shifts_by_emp[str(emp_id)] += Decimal('2')
            elif att in cls._DUTY_TRIPLE_STATUSES:
                shifts_by_emp[str(emp_id)] += Decimal('3')
            elif att in cls._DUTY_HALF_STATUSES:
                shifts_by_emp[str(emp_id)] += Decimal('0.5')
            elif att in cls._DUTY_SKIP_STATUSES:
                continue
            else:
                shifts_by_emp[str(emp_id)] += Decimal('1')

        return shifts_by_emp

    @classmethod
    def _recalculate_sheet_totals(cls, sheet, lines: List[Any]):
        t_gross = Decimal('0')
        t_ded = Decimal('0')
        t_net = Decimal('0')
        t_paid = Decimal('0')
        all_paid = bool(lines)
        any_paid = False

        for ln in lines:
            t_gross += _q2(ln.gross_salary_payable)
            t_ded += _q2(ln.total_deduction)
            t_net += _q2(ln.net_salary_payable)
            p_amt = _q2(ln.paid_amount)
            t_paid += p_amt
            if p_amt > Decimal('0'):
                any_paid = True
            if ln.payment_status != 'PAID':
                all_paid = False

        sheet.total_employees = len(lines)
        sheet.total_gross_payable = t_gross
        sheet.total_deductions = t_ded
        sheet.total_net_payable = t_net
        sheet.total_paid = t_paid
        if sheet.sent_to_finance or sheet.status in ('FINALIZED', 'PARTIALLY_PAID', 'PAID'):
            if all_paid and t_net >= Decimal('0'):
                sheet.status = 'PAID'
            elif any_paid:
                sheet.status = 'PARTIALLY_PAID'
            else:
                sheet.status = 'FINALIZED'
        sheet.save(update_fields=[
            'total_employees', 'total_gross_payable', 'total_deductions',
            'total_net_payable', 'total_paid', 'status', 'updated_at',
        ])

    @classmethod
    def _pending_arrears_by_emp(cls, company, current_month: str) -> Dict[str, Dict[str, Any]]:
        """
        Collects prior-month (< current_month) unpaid remaining balances (that are NOT currently on hold
        and not yet settled into a later sheet) so they carry into Arrears automatically.
        """
        from finance.models import StaffSalarySheetLine

        out: Dict[str, Dict[str, Any]] = {}
        prior_lines = (
            StaffSalarySheetLine.objects.filter(
                company=company,
                staff_salary_sheet__month__lt=current_month,
                staff_salary_sheet__sent_to_finance=True,
                is_deleted=False,
                is_on_hold=False,
                arrears_settled_in_sheet_id__isnull=True,
            )
            .exclude(payment_status='PAID')
            .select_related('staff_salary_sheet')
        )
        for ln in prior_lines:
            rem = max(Decimal('0.00'), _q2(ln.net_salary_payable) - _q2(ln.paid_amount))
            if rem > Decimal('0.00'):
                eid = str(ln.employee_id)
                bucket = out.setdefault(eid, {'amount': Decimal('0.00'), 'source_line_ids': []})
                bucket['amount'] += rem
                bucket['source_line_ids'].append(str(ln.id))
        return out

    @classmethod
    def build_live_staff_sheet_preview(cls, company, month_param: Optional[str] = None) -> Dict[str, Any]:
        from hrm.models import Employee, IndirectStaffAttendance
        from hrm.services.indirect_staff_service import IndirectStaffService
        from finance.models import (
            EmployeeAdvance, AdvanceStatus, AdvanceRecoveryMethod,
            EmployeePaymentDestination, StaffSalarySheet, StaffSalarySheetLine,
        )

        ym, period_start, period_end, days_in_month = IndirectStaffService.resolve_month_bounds(month_param)
        existing_sheet = StaffSalarySheet.objects.filter(
            company=company, month=ym, is_deleted=False
        ).first()
        existing_lines_by_emp = {}
        if existing_sheet:
            for ln in StaffSalarySheetLine.objects.filter(staff_salary_sheet=existing_sheet, is_deleted=False):
                existing_lines_by_emp[str(ln.employee_id)] = ln

        emps = list(
            Employee.objects.filter(
                company=company,
                classification='INDIRECT',
                is_deleted=False,
            )
            .exclude(employment_status__in=['DISCHARGED', 'TERMINATED', 'RESIGNED', 'OSL_CONFIRMED'])
            .select_related('designation', 'department')
            .order_by('first_name', 'last_name')
        )
        emp_ids = [e.id for e in emps]

        att_by_emp: Dict[str, Dict[date, str]] = defaultdict(dict)
        for ar in IndirectStaffAttendance.objects.filter(
            company=company,
            employee_id__in=emp_ids,
            attendance_date__gte=period_start,
            attendance_date__lte=period_end,
            is_deleted=False,
        ):
            att_by_emp[str(ar.employee_id)][ar.attendance_date] = ar.status

        dest_by_emp = {}
        for d in EmployeePaymentDestination.objects.filter(
            company=company, employee_id__in=emp_ids, is_active=True, is_deleted=False
        ).order_by('-is_preferred'):
            eid = str(d.employee_id)
            if eid not in dest_by_emp:
                dest_by_emp[eid] = d

        adv_by_emp = defaultdict(Decimal)
        for adv in EmployeeAdvance.objects.filter(
            company=company, employee_id__in=emp_ids,
            status=AdvanceStatus.PAID, outstanding_balance__gt=0, is_deleted=False,
        ).values('employee_id', 'outstanding_balance', 'recovery_method', 'payroll_deduction_ready', 'advance_date', 'expected_settlement_date'):
            due_dt = adv['expected_settlement_date'] or adv['advance_date']
            if (
                adv['payroll_deduction_ready']
                and adv['recovery_method'] in (AdvanceRecoveryMethod.PAYROLL_DEDUCTION, AdvanceRecoveryMethod.MIXED)
                and (due_dt is None or due_dt <= period_end)
            ):
                adv_by_emp[str(adv['employee_id'])] += _q2(adv['outstanding_balance'])

        arrears_map = cls._pending_arrears_by_emp(company, ym)
        duty_shifts_map = cls._compute_indirect_muster_duty_shifts(company, emp_ids, period_start, period_end)

        rows = []
        t_gross = Decimal('0')
        t_ded = Decimal('0')
        t_net = Decimal('0')

        for idx, emp in enumerate(emps, start=1):
            eid = str(emp.id)
            ex_ln = existing_lines_by_emp.get(eid)
            comp = IndirectStaffService.compute_month_compensation(
                company, emp, period_start, period_end, days_in_month, att_by_emp.get(eid, {})
            )
            dest = dest_by_emp.get(eid)
            acct_num = ''
            sec_acct = emp.previous_employee_code or emp.employee_code or ''
            default_mode = comp.get('preferred_payment_mode') or ''
            if dest:
                acct_num = dest.account_number or dest.iban or dest.wallet_number or ''
                if not default_mode:
                    if dest.payment_method == 'BANK_TRANSFER':
                        default_mode = dest.bank_name or 'Bank'
                    elif dest.payment_method == 'CHEQUE':
                        default_mode = 'Chq'
                    elif dest.payment_method == 'WALLET':
                        default_mode = dest.wallet_provider or 'Wallet'
                    else:
                        default_mode = 'Cash'
            if not default_mode:
                default_mode = 'Cash'

            basic = Decimal(str(comp['basic_salary']))
            hr = Decimal(str(comp['house_rent_allowance']))
            conv = Decimal(str(comp['conveyance_allowance']))
            maint = Decimal(str(comp['maintenance_allowance']))
            dist = Decimal(str(comp['disturbance_allowance']))

            auto_arrears = _round_pkr(arrears_map.get(eid, {}).get('amount', Decimal('0')))
            arrears = _round_pkr(ex_ln.arrears_amount) if ex_ln else auto_arrears
            auto_duty_shifts = duty_shifts_map.get(eid, Decimal('0'))
            auto_duty_ot = _round_pkr(auto_duty_shifts * cls.INDIRECT_DUTY_OVERTIME_RATE)
            if ex_ln and ex_ln.payment_status == 'PAID':
                ot_pay = _round_pkr(ex_ln.overtime_payable)
            elif ex_ln and _round_pkr(ex_ln.overtime_payable) > Decimal('0'):
                ot_pay = _round_pkr(ex_ln.overtime_payable)
            else:
                ot_pay = auto_duty_ot
            fin_add = _round_pkr(ex_ln.finance_additions) if ex_ln else Decimal('0')

            gross = basic + hr + conv + maint + dist + arrears + ot_pay + fin_add

            adv_amt = _round_pkr(ex_ln.advance_amount) if (ex_ln and ex_ln.payment_status == 'PAID') else _round_pkr(adv_by_emp.get(eid, Decimal('0')))
            inc_tax = _round_pkr(comp['income_tax'])
            eobi = _round_pkr(comp['eobi_amount'])
            mess = _round_pkr(ex_ln.mess_deduction) if ex_ln else Decimal('0')
            fin_ded = _round_pkr(ex_ln.finance_deductions) if ex_ln else Decimal('0')

            tot_ded = adv_amt + inc_tax + eobi + mess + fin_ded
            net_pay = gross - tot_ded

            mode_val = (ex_ln.mode_of_payment if ex_ln and ex_ln.mode_of_payment else default_mode)
            ex_sec = (ex_ln.secondary_account_number or '').strip() if ex_ln else ''
            if ex_sec and not (emp.previous_employee_code and ex_sec == (emp.employee_code or '').strip()):
                sec_val = ex_sec
            else:
                sec_val = sec_acct

            t_gross += gross
            t_ded += tot_ded
            t_net += net_pay

            rows.append({
                'line_id': str(ex_ln.id) if ex_ln else None,
                'serial_no': idx,
                'employee_id': eid,
                'employee_code': emp.previous_employee_code or emp.employee_code or '',
                'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                'designation_name': emp.designation.name if emp.designation else '',
                'monthly_package_total': comp['monthly_package_total'],
                'effective_from': comp['effective_from'],
                'basic_salary': float(basic),
                'house_rent_allowance': float(hr),
                'conveyance_allowance': float(conv),
                'maintenance_allowance': float(maint),
                'disturbance_allowance': float(dist),
                'total_days': days_in_month,
                'paid_days': comp['paid_days'],
                'present_days': comp['present_days'],
                'leave_days': comp['leave_days'],
                'absent_days': comp['absent_days'],
                'arrears_amount': float(arrears),
                'auto_arrears_amount': float(auto_arrears),
                'auto_duty_shifts': float(auto_duty_shifts),
                'auto_duty_overtime': float(auto_duty_ot),
                'overtime_payable': float(ot_pay),
                'finance_additions': float(fin_add),
                'gross_salary_payable': float(gross),
                'advance_amount': float(adv_amt),
                'income_tax': float(inc_tax),
                'eobi_amount': float(eobi),
                'mess_deduction': float(mess),
                'finance_deductions': float(fin_ded),
                'total_deduction': float(tot_ded),
                'net_salary_payable': float(net_pay),
                'mode_of_payment': mode_val,
                'bank_account_number': acct_num,
                'secondary_account_number': sec_val,
                'payment_status': ex_ln.payment_status if ex_ln else 'UNPAID',
                'paid_amount': float(ex_ln.paid_amount) if ex_ln else 0.0,
                'held_amount': float(ex_ln.held_amount) if ex_ln else 0.0,
                'is_on_hold': bool(ex_ln.is_on_hold) if ex_ln else False,
                'hold_reason': ex_ln.hold_reason if ex_ln else '',
                'notes': ex_ln.notes if ex_ln else '',
            })

        return {
            'month': ym,
            'period_start': period_start.isoformat(),
            'period_end': period_end.isoformat(),
            'days_in_month': days_in_month,
            'sheet_id': str(existing_sheet.id) if existing_sheet else None,
            'sheet_number': existing_sheet.sheet_number if existing_sheet else None,
            'status': existing_sheet.status if existing_sheet else 'DRAFT',
            'sent_to_finance': bool(existing_sheet.sent_to_finance) if existing_sheet else False,
            'totals': {
                'employees': len(rows),
                'gross': float(t_gross),
                'deductions': float(t_ded),
                'net': float(t_net),
                'paid': float(existing_sheet.total_paid or 0) if existing_sheet else 0.0,
            },
            'rows': rows,
        }

    @classmethod
    @transaction.atomic
    def save_or_finalize_sheet(
        cls,
        company,
        user,
        month_param: str,
        lines_data: Optional[List[Dict[str, Any]]] = None,
        finalize: bool = False,
        notes: str = '',
    ):
        from hrm.models import Employee
        from hrm.services.indirect_staff_service import IndirectStaffService
        from finance.models import StaffSalarySheet, StaffSalarySheetLine

        preview = cls.build_live_staff_sheet_preview(company, month_param)
        ym = preview['month']
        ym, period_start, period_end, days_in_month = IndirectStaffService.resolve_month_bounds(ym)
        year_val, month_val = map(int, ym.split('-'))
        month_label = date(year_val, month_val, 1).strftime('%B-%Y').upper()

        sheet = StaffSalarySheet.objects.filter(company=company, month=ym, is_deleted=False).first()
        if sheet and float(sheet.total_paid or 0) > 0 and not finalize:
            # Allow adding/updating only unpaid lines, keep paid lines locked
            pass

        prepared_by_name = ''
        if user and getattr(user, 'is_authenticated', False):
            prepared_by_name = (user.get_full_name() or '').strip() or getattr(user, 'username', '') or getattr(user, 'email', '')

        if not sheet:
            ym_compact = ym.replace('-', '')
            seq = StaffSalarySheet.objects.filter(company=company, month=ym).count() + 1
            sheet = StaffSalarySheet.objects.create(
                company=company,
                sheet_number=f"STF-{ym_compact}-{seq}",
                month=ym,
                title=f"SALARY SHEET FOR THE MONTH OF {month_label}",
                period_start=period_start,
                period_end=period_end,
                days_in_month=days_in_month,
                status='FINALIZED' if finalize else 'DRAFT',
                prepared_by=user if (user and getattr(user, 'is_authenticated', False)) else None,
                prepared_by_name=prepared_by_name,
                sent_to_finance=bool(finalize),
                finalized_at=timezone.now() if finalize else None,
                notes=notes or '',
            )
        else:
            if finalize:
                sheet.sent_to_finance = True
                if sheet.status == 'DRAFT':
                    sheet.status = 'FINALIZED'
                if not sheet.finalized_at:
                    sheet.finalized_at = timezone.now()
            if notes:
                sheet.notes = notes
            sheet.save()

        override_map = {str(item['employee_id']): item for item in (lines_data or []) if item.get('employee_id')}
        saved_lines = []
        for idx, r in enumerate(preview['rows'], start=1):
            eid = r['employee_id']
            ov = override_map.get(eid, {})
            ln = StaffSalarySheetLine.objects.filter(
                staff_salary_sheet=sheet, employee_id=eid, is_deleted=False
            ).first()
            if ln and ln.payment_status != 'UNPAID':
                saved_lines.append(ln)
                continue

            arrears = _round_pkr(ov.get('arrears_amount', r['arrears_amount']))
            ot_pay = _round_pkr(ov.get('overtime_payable', r['overtime_payable']))
            mess = _round_pkr(ov.get('mess_deduction', r['mess_deduction']))
            fin_add = _round_pkr(ln.finance_additions if ln else r['finance_additions'])
            fin_ded = _round_pkr(ln.finance_deductions if ln else r['finance_deductions'])
            mode = (ov.get('mode_of_payment') if ov.get('mode_of_payment') is not None else r['mode_of_payment']) or 'Cash'
            sec_acct = (ov.get('secondary_account_number') if ov.get('secondary_account_number') is not None else r['secondary_account_number']) or ''
            ln_notes = (ov.get('notes') if ov.get('notes') is not None else r['notes']) or ''

            basic = _round_pkr(r['basic_salary'])
            hr = _round_pkr(r['house_rent_allowance'])
            conv = _round_pkr(r['conveyance_allowance'])
            maint = _round_pkr(r['maintenance_allowance'])
            dist = _round_pkr(r['disturbance_allowance'])
            gross = basic + hr + conv + maint + dist + arrears + ot_pay + fin_add

            adv = _round_pkr(r['advance_amount'])
            inc_tax = _round_pkr(r['income_tax'])
            eobi = _round_pkr(r['eobi_amount'])
            tot_ded = adv + inc_tax + eobi + mess + fin_ded
            net_pay = gross - tot_ded

            fields = dict(
                serial_no=idx,
                employee_code=r['employee_code'],
                employee_name=r['employee_name'],
                designation_name=r['designation_name'],
                monthly_package_total=_round_pkr(r['monthly_package_total']),
                basic_salary=basic,
                house_rent_allowance=hr,
                conveyance_allowance=conv,
                maintenance_allowance=maint,
                disturbance_allowance=dist,
                total_days=r['total_days'],
                paid_days=Decimal(str(r['paid_days'])),
                present_days=Decimal(str(r['present_days'])),
                leave_days=Decimal(str(r['leave_days'])),
                absent_days=Decimal(str(r['absent_days'])),
                arrears_amount=arrears,
                overtime_payable=ot_pay,
                finance_additions=fin_add,
                gross_salary_payable=gross,
                advance_amount=adv,
                income_tax=inc_tax,
                eobi_amount=eobi,
                mess_deduction=mess,
                finance_deductions=fin_ded,
                total_deduction=tot_ded,
                net_salary_payable=net_pay,
                mode_of_payment=mode,
                bank_account_number=r['bank_account_number'],
                secondary_account_number=sec_acct,
                notes=ln_notes,
            )
            if ln:
                for k, v in fields.items():
                    setattr(ln, k, v)
                ln.save()
            else:
                ln = StaffSalarySheetLine.objects.create(
                    company=company,
                    staff_salary_sheet=sheet,
                    employee_id=eid,
                    **fields,
                )
            saved_lines.append(ln)

        cls._recalculate_sheet_totals(sheet, saved_lines)
        return sheet

    @classmethod
    @transaction.atomic
    def update_finance_line(cls, company, line_id: str, finance_additions=None, finance_deductions=None, notes: Optional[str] = None):
        from finance.models import StaffSalarySheetLine

        ln = StaffSalarySheetLine.objects.select_related('staff_salary_sheet').filter(
            id=line_id, company=company, is_deleted=False
        ).first()
        if not ln:
            raise ValidationError("Staff salary sheet line not found.")
        if ln.payment_status == 'PAID':
            raise ValidationError("Cannot adjust additions/deductions on a fully PAID line.")

        if finance_additions is not None:
            ln.finance_additions = _round_pkr(finance_additions)
        if finance_deductions is not None:
            ln.finance_deductions = _round_pkr(finance_deductions)
        if notes is not None:
            ln.notes = str(notes)

        ln.gross_salary_payable = (
            _round_pkr(ln.basic_salary)
            + _round_pkr(ln.house_rent_allowance)
            + _round_pkr(ln.conveyance_allowance)
            + _round_pkr(ln.maintenance_allowance)
            + _round_pkr(ln.disturbance_allowance)
            + _round_pkr(ln.arrears_amount)
            + _round_pkr(ln.overtime_payable)
            + _round_pkr(ln.finance_additions)
        )
        ln.total_deduction = (
            _round_pkr(ln.advance_amount)
            + _round_pkr(ln.income_tax)
            + _round_pkr(ln.eobi_amount)
            + _round_pkr(ln.mess_deduction)
            + _round_pkr(ln.finance_deductions)
        )
        ln.net_salary_payable = ln.gross_salary_payable - ln.total_deduction
        ln.save()

        sheet = ln.staff_salary_sheet
        cls._recalculate_sheet_totals(sheet, list(sheet.lines.filter(is_deleted=False)))
        return ln

    @classmethod
    @transaction.atomic
    def toggle_hold_line(cls, company, line_id: str, reason: str = '', held_amount=None):
        from finance.models import StaffSalarySheetLine

        ln = StaffSalarySheetLine.objects.select_related('staff_salary_sheet').filter(
            id=line_id, company=company, is_deleted=False
        ).first()
        if not ln:
            raise ValidationError("Staff salary sheet line not found.")
        if ln.payment_status == 'PAID':
            raise ValidationError("Cannot hold an already PAID salary line.")

        if ln.is_on_hold:
            ln.is_on_hold = False
            ln.hold_reason = ''
            ln.held_amount = Decimal('0.00')
            ln.was_unheld_for_arrears = True
        else:
            rem = max(Decimal('0.00'), _q2(ln.net_salary_payable) - _q2(ln.paid_amount))
            ln.is_on_hold = True
            ln.hold_reason = (reason or '').strip() or 'Held by Finance'
            ln.held_amount = _q2(held_amount) if held_amount is not None else rem
        ln.save(update_fields=['is_on_hold', 'hold_reason', 'held_amount', 'was_unheld_for_arrears', 'updated_at'])
        return ln

    @classmethod
    @transaction.atomic
    def pay_staff_sheet_lines(
        cls,
        company,
        user,
        sheet_id: str,
        line_ids: Optional[List[str]] = None,
        treasury_account_id: Optional[str] = None,
        payment_date_str: Optional[str] = None,
        payment_reference: str = '',
        notes: str = '',
        pay_amount: Optional[Decimal] = None,
        hold_remaining: bool = False,
        hold_reason: str = '',
    ) -> Dict[str, Any]:
        from finance.models import (
            StaffSalarySheet, StaffSalarySheetLine, BankAccount,
            FinancialVoucher, VoucherType, VoucherStatus, PaymentMethod,
            TreasuryTransactionType, EmployeeAdvance, AdvanceStatus, AdvanceRecoveryMethod,
        )
        from finance.services.period_service import ensure_open_period_and_foundation
        from finance.services.treasury_service import TreasuryService

        sheet = StaffSalarySheet.objects.select_for_update().filter(
            id=sheet_id, company=company, is_deleted=False
        ).first()
        if not sheet:
            raise ValidationError("Staff Salary Sheet not found.")
        if not sheet.sent_to_finance:
            raise ValidationError("HR must finalize & send this Staff Salary Sheet to Finance before disbursement.")

        qs = StaffSalarySheetLine.objects.select_for_update().filter(
            staff_salary_sheet=sheet, is_deleted=False
        ).exclude(payment_status='PAID')
        if line_ids:
            qs = qs.filter(id__in=line_ids)
        payable_lines = [ln for ln in qs if not ln.is_on_hold and (ln.net_salary_payable - ln.paid_amount) > Decimal('0')]
        if not payable_lines:
            raise ValidationError("No eligible unpaid (non-hold) staff salary lines selected.")

        if pay_amount is not None and len(payable_lines) != 1:
            raise ValidationError("Custom Pay Amount can only be specified when paying one staff member at a time.")

        treasury_acc = None
        if treasury_account_id:
            treasury_acc = BankAccount.objects.filter(id=treasury_account_id, company=company, is_deleted=False).first()
        if not treasury_acc:
            treasury_acc = BankAccount.objects.filter(company=company, is_active=True, is_deleted=False).first()
        if not treasury_acc:
            raise ValidationError("No active Treasury Bank/Cash account found.")

        pay_date = date.fromisoformat(payment_date_str) if payment_date_str else timezone.localdate()
        ensure_open_period_and_foundation(company, pay_date)

        plan = []
        total_disbursed = Decimal('0.00')
        for ln in payable_lines:
            prev_paid = _q2(ln.paid_amount)
            rem = max(Decimal('0.00'), _q2(ln.net_salary_payable) - prev_paid)
            if pay_amount is not None:
                p_amt = _q2(pay_amount)
                if p_amt <= Decimal('0.00') or p_amt > rem:
                    raise ValidationError(f"Pay amount for {ln.employee_name} must be between 1 and PKR {rem}.")
                rem_after = rem - p_amt
            else:
                p_amt = rem
                rem_after = Decimal('0.00')
            total_disbursed += p_amt
            plan.append((ln, p_amt, rem_after, prev_paid))

        voucher = FinancialVoucher.objects.create(
            company=company,
            voucher_type=VoucherType.PAYMENT_VOUCHER,
            date=pay_date,
            amount=total_disbursed,
            total_amount=total_disbursed,
            currency=treasury_acc.currency,
            payment_method=PaymentMethod.BANK_TRANSFER if treasury_acc.account_type == 'BANK' else PaymentMethod.CASH,
            bank_account=treasury_acc,
            payee_name=f"Staff Salary Sheet {sheet.sheet_number} ({sheet.month})",
            description=notes or f"Indirect Staff Salary disbursement for {sheet.month} ({len(plan)} staff)",
            source_module='PAYROLL',
            source_document_type='STAFF_SALARY_DISBURSEMENT',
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
            description=f"Indirect Staff Salary disbursement for {sheet.sheet_number} ({sheet.month})",
            user=user,
        )

        now_ts = timezone.now()
        arrears_map = cls._pending_arrears_by_emp(company, sheet.month)
        for idx, (ln, p_amt, rem_after, prev_paid) in enumerate(plan, start=1):
            ln.paid_amount = prev_paid + p_amt
            ln.paid_at = now_ts
            if rem_after <= Decimal('0.00'):
                ln.payment_status = 'PAID'
                ln.held_amount = Decimal('0.00')
                ln.is_on_hold = False
                ln.payment_reference = payment_reference or f"{voucher.voucher_number}-{idx}"
            else:
                ln.payment_status = 'PARTIAL'
                ln.payment_reference = payment_reference or f"{voucher.voucher_number}-PART"
                if hold_remaining:
                    ln.is_on_hold = True
                    ln.held_amount = rem_after
                    ln.hold_reason = (hold_reason or '').strip() or f"Remaining PKR {rem_after:,.0f} held during partial payment"
            ln.save()

            # Settle FIFO EmployeeAdvance & prior-month arrears only on first disbursement
            if prev_paid <= Decimal('0.00'):
                if (ln.advance_amount or 0) > 0:
                    rem_adv = Decimal(str(ln.advance_amount))
                    active_advs = EmployeeAdvance.objects.filter(
                        company=company, employee=ln.employee,
                        status=AdvanceStatus.PAID, outstanding_balance__gt=Decimal('0.00'),
                        recovery_method__in=[AdvanceRecoveryMethod.PAYROLL_DEDUCTION, AdvanceRecoveryMethod.MIXED],
                        is_deleted=False,
                    ).order_by('advance_date', 'created_at')
                    for adv in active_advs:
                        if rem_adv <= Decimal('0.00'):
                            break
                        can_settle = min(adv.outstanding_balance, rem_adv)
                        if can_settle > Decimal('0.00'):
                            adv.settled_amount += can_settle
                            adv.outstanding_balance = max(Decimal('0.00'), adv.amount - adv.settled_amount - adv.returned_amount)
                            if adv.outstanding_balance <= Decimal('0.0001'):
                                adv.status = AdvanceStatus.SETTLED
                            adv.save(update_fields=['settled_amount', 'outstanding_balance', 'status'])
                            rem_adv -= can_settle

                src_ids = arrears_map.get(str(ln.employee_id), {}).get('source_line_ids', [])
                if src_ids and (ln.arrears_amount or 0) > 0:
                    StaffSalarySheetLine.objects.filter(id__in=src_ids).update(arrears_settled_in_sheet_id=sheet.id)

                if (ln.advance_amount or 0) > 0:
                    from finance.models import AdvanceSheetLine
                    AdvanceSheetLine.objects.filter(
                        company=company,
                        employee=ln.employee,
                        payment_status='PAID',
                        deduction_status='NOT_DEDUCTED',
                        advance_sheet__sheet_scope='INDIRECT',
                        advance_sheet__period_end__lte=sheet.period_end,
                        is_deleted=False,
                    ).update(
                        deduction_status='CLEARED',
                        cleared_at=now_ts,
                    )

        cls._recalculate_sheet_totals(sheet, list(sheet.lines.filter(is_deleted=False)))
        return {
            'success': True,
            'paid_count': len(plan),
            'total_disbursed': float(total_disbursed),
            'voucher_number': voucher.voucher_number,
            'message': f"Disbursed PKR {total_disbursed:,.0f} for {len(plan)} staff member(s) via {voucher.voucher_number}.",
        }
