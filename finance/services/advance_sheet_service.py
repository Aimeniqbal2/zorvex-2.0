"""
finance/services/advance_sheet_service.py

Operations -> Finance Monthly Advance Sheet engine:
- Auto-populates all employees with deployed locations dynamically derived from
  where Present attendance is marked in the selected month (falling back to active Deployment).
- Supports draft entry per month, immutable monthly AdvanceSheet generation,
  Finance batch/selective Pay (with FinancialVoucher + Treasury MONEY_OUT + EmployeeAdvance)
  and Reject actions, plus automatic Salary Deduction status tracking ('NOT_DEDUCTED' / 'CLEARED').
"""
import calendar
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

if TYPE_CHECKING:
    from finance.models import AdvanceSheet


def _round_pkr(val: Any) -> Decimal:
    if val is None:
        return Decimal('0')
    d = Decimal(str(val)) if not isinstance(val, Decimal) else val
    return d.quantize(Decimal('1'), rounding=ROUND_HALF_UP)


class AdvanceSheetService:
    ABSENT_OR_OFF_STATUSES = {'ABSENT', 'A', 'UNPAID_LEAVE', 'LEAVE', 'L', 'WEEK_OFF', 'W'}

    @staticmethod
    def normalize_scope(scope: Optional[str]) -> str:
        val = (scope or 'DIRECT').strip().upper()
        return 'INDIRECT' if val == 'INDIRECT' else 'DIRECT'

    @classmethod
    def _ensure_sheet_scope_column(cls) -> None:
        from finance.services.salary_sheet_service import ensure_payroll_schema_synced
        ensure_payroll_schema_synced()

    @classmethod
    def resolve_month_context(
        cls,
        company,
        month_param: Optional[str] = None,
        scope: Optional[str] = None,
    ) -> Tuple[str, str, List[str], date, date]:
        from operations.models import DailyDutyPay
        from finance.models import AdvanceSheet, AdvanceDraftInput

        cls._ensure_sheet_scope_column()
        norm_scope = cls.normalize_scope(scope) if scope else None

        today = timezone.localdate()
        current_month = f"{today.year:04d}-{today.month:02d}"
        if today.month == 1:
            prev_month = f"{today.year - 1:04d}-12"
        else:
            prev_month = f"{today.year:04d}-{today.month - 1:02d}"

        avail_set = {current_month, prev_month}
        for d in DailyDutyPay.objects.filter(company=company, is_deleted=False).dates('duty_date', 'month', order='DESC')[:24]:
            avail_set.add(f"{d.year:04d}-{d.month:02d}")
        sheet_qs = AdvanceSheet.objects.filter(company=company, is_deleted=False)
        if norm_scope:
            sheet_qs = sheet_qs.filter(sheet_scope=norm_scope)
        for m in sheet_qs.values_list('month', flat=True):
            if m and len(str(m)) == 7:
                avail_set.add(str(m))
        draft_qs = AdvanceDraftInput.objects.filter(company=company, is_deleted=False)
        if norm_scope == 'INDIRECT':
            draft_qs = draft_qs.filter(employee__classification='INDIRECT')
        elif norm_scope == 'DIRECT':
            draft_qs = draft_qs.exclude(employee__classification='INDIRECT')
        for m in draft_qs.values_list('month', flat=True):
            if m and len(str(m)) == 7:
                avail_set.add(str(m))

        selected_month = (month_param or '').strip()
        if not selected_month or selected_month.upper() == 'AUTO':
            selected_month = current_month

        try:
            year_val, month_val = map(int, selected_month.split('-'))
            if month_val < 1 or month_val > 12:
                raise ValueError
        except Exception:
            year_val, month_val = int(current_month[:4]), int(current_month[5:7])
            selected_month = current_month

        days_in_month = calendar.monthrange(year_val, month_val)[1]
        period_start = date(year_val, month_val, 1)
        period_end = date(year_val, month_val, days_in_month)
        available_months = sorted(avail_set | {selected_month}, reverse=True)

        return selected_month, current_month, available_months, period_start, period_end

    @classmethod
    def _compute_auto_locations(cls, company, period_start: date, period_end: date, emp_ids: List[str]) -> Dict[str, str]:
        """
        Determines each employee's deployed location automatically from Present attendance
        in the selected month (Ordered by most recent / most frequent site worked),
        falling back to active Deployment.site.
        """
        from operations.models import DailyDutyPay, Deployment

        present_sites_by_emp: Dict[str, Counter] = defaultdict(Counter)
        latest_site_by_emp: Dict[str, Tuple[date, str]] = {}

        dp_rows = (
            DailyDutyPay.objects.filter(
                company=company,
                employee_id__in=emp_ids,
                duty_date__gte=period_start,
                duty_date__lte=period_end,
                is_deleted=False,
                site__isnull=False,
            )
            .values_list('employee_id', 'site__name', 'attendance_status', 'duty_date')
            .order_by('duty_date')
        )

        for emp_id, site_name, att_status, d_date in dp_rows:
            att = str(att_status or '').upper().strip()
            if att in cls.ABSENT_OR_OFF_STATUSES:
                continue
            s_name = (site_name or '').strip()
            if not s_name:
                continue
            eid = str(emp_id)
            present_sites_by_emp[eid][s_name] += 1
            prev = latest_site_by_emp.get(eid)
            if prev is None or d_date >= prev[0]:
                latest_site_by_emp[eid] = (d_date, s_name)

        active_dep_by_emp: Dict[str, str] = {}
        for d_eid, s_name in Deployment.objects.filter(
            company=company,
            employee_id__in=emp_ids,
            is_deleted=False,
            status='ACTIVE',
            site__isnull=False,
        ).values_list('employee_id', 'site__name'):
            eid = str(d_eid)
            if eid not in active_dep_by_emp and s_name:
                active_dep_by_emp[eid] = s_name.strip()

        resolved: Dict[str, str] = {}
        for eid in emp_ids:
            counts = present_sites_by_emp.get(eid)
            if counts:
                ordered_sites = [s for s, _cnt in counts.most_common()]
                # Ensure latest site appears cleanly if worked across multiple locations
                resolved[eid] = ', '.join(ordered_sites)
            elif eid in active_dep_by_emp:
                resolved[eid] = active_dep_by_emp[eid]
            else:
                resolved[eid] = 'Unassigned'
        return resolved

    @classmethod
    def build_live_advance_builder(
        cls,
        company,
        month_param: Optional[str] = None,
        scope: str = 'DIRECT',
    ) -> Dict[str, Any]:
        from hrm.models import Employee
        from finance.models import AdvanceDraftInput, AdvanceSheet, AdvanceSheetLine

        norm_scope = cls.normalize_scope(scope)
        selected_month, current_month, available_months, period_start, period_end = cls.resolve_month_context(
            company, month_param, scope=norm_scope
        )

        # Include all active employees in the requested scope plus anyone with drafts/advance lines in this month
        draft_qs = AdvanceDraftInput.objects.filter(
            company=company, month=selected_month, is_deleted=False
        )
        if norm_scope == 'INDIRECT':
            draft_qs = draft_qs.filter(employee__classification='INDIRECT')
        else:
            draft_qs = draft_qs.exclude(employee__classification='INDIRECT')
        draft_rows = {str(d.employee_id): d for d in draft_qs}

        submitted_lines_by_emp: Dict[str, List[AdvanceSheetLine]] = defaultdict(list)
        for ln in (
            AdvanceSheetLine.objects.filter(
                company=company,
                advance_sheet__month=selected_month,
                advance_sheet__sheet_scope=norm_scope,
                advance_sheet__is_deleted=False,
                is_deleted=False,
            )
            .select_related('advance_sheet')
            .order_by('-created_at')
        ):
            submitted_lines_by_emp[str(ln.employee_id)].append(ln)

        extra_emp_ids = list(set(draft_rows.keys()) | set(submitted_lines_by_emp.keys()))
        emp_qs = Employee.objects.filter(company=company, is_deleted=False)
        if norm_scope == 'INDIRECT':
            emp_qs = emp_qs.filter(classification='INDIRECT')
        else:
            emp_qs = emp_qs.exclude(classification='INDIRECT')
        employees = list(
            emp_qs.filter(Q(is_active=True, employment_status='ACTIVE') | Q(id__in=extra_emp_ids))
            .select_related('designation', 'department')
        )

        def _code_sort_key(emp_obj):
            raw = getattr(emp_obj, 'display_code', None) or getattr(emp_obj, 'employee_code', '') or ''
            digits = ''.join(ch for ch in str(raw) if ch.isdigit())
            return (0, int(digits), str(raw)) if digits else (1, 0, (emp_obj.first_name or '').lower())

        employees.sort(key=_code_sort_key)
        emp_ids = [str(e.id) for e in employees]

        locations_map = cls._compute_auto_locations(company, period_start, period_end, emp_ids)

        existing_sheets = list(
            AdvanceSheet.objects.filter(
                company=company, month=selected_month, sheet_scope=norm_scope, is_deleted=False
            ).order_by('-created_at')
        )

        rows: List[Dict[str, Any]] = []
        total_draft_amount = Decimal('0')
        total_submitted_amount = Decimal('0')

        for idx, emp in enumerate(employees, start=1):
            eid = str(emp.id)
            draft = draft_rows.get(eid)
            draft_amt = _round_pkr(draft.amount) if draft else Decimal('0')
            emp_lines = submitted_lines_by_emp.get(eid, [])

            sub_total = sum((_round_pkr(l.amount) for l in emp_lines), Decimal('0'))
            paid_total = sum((_round_pkr(l.amount) for l in emp_lines if l.payment_status == 'PAID'), Decimal('0'))
            pending_total = sum((_round_pkr(l.amount) for l in emp_lines if l.payment_status == 'PENDING'), Decimal('0'))
            rejected_total = sum((_round_pkr(l.amount) for l in emp_lines if l.payment_status == 'REJECTED'), Decimal('0'))
            cleared_any = any(l.deduction_status == 'CLEARED' for l in emp_lines)
            latest_line = emp_lines[0] if emp_lines else None

            total_draft_amount += draft_amt
            total_submitted_amount += sub_total

            oss_code = getattr(emp, 'display_code', None) or emp.employee_code or eid[:6]
            emp_name = f"{emp.first_name} {emp.last_name}".strip()

            resolved_loc = locations_map.get(eid, 'Unassigned')
            if norm_scope == 'INDIRECT' and resolved_loc == 'Unassigned':
                resolved_loc = (emp.department.name if emp.department else '') or 'Head Office'

            rows.append({
                'serial_no': idx,
                'employee_id': eid,
                'oss_code': oss_code,
                'employee_name': emp_name,
                'father_name': emp.father_name or '',
                'designation_name': emp.designation.name if emp.designation else ('Staff' if norm_scope == 'INDIRECT' else 'Security Guard'),
                'location_deployed': resolved_loc,
                'draft_amount': float(draft_amt),
                'notes': draft.notes if draft else '',
                'submitted_total': float(sub_total),
                'paid_total': float(paid_total),
                'pending_total': float(pending_total),
                'rejected_total': float(rejected_total),
                'latest_payment_status': latest_line.payment_status if latest_line else None,
                'latest_deduction_status': ('CLEARED' if cleared_any else latest_line.deduction_status) if latest_line else None,
            })

        return {
            'month': selected_month,
            'current_month': current_month,
            'available_months': available_months,
            'period_start': period_start.isoformat(),
            'period_end': period_end.isoformat(),
            'employee_count': len(rows),
            'total_draft_amount': float(total_draft_amount),
            'total_submitted_amount': float(total_submitted_amount),
            'existing_sheets': [
                {
                    'id': str(s.id),
                    'sheet_number': s.sheet_number,
                    'status': s.status,
                    'total_employees': s.total_employees,
                    'total_requested_amount': float(s.total_requested_amount),
                    'total_paid_amount': float(s.total_paid_amount),
                }
                for s in existing_sheets
            ],
            'rows': rows,
        }

    @classmethod
    @transaction.atomic
    def update_draft(
        cls,
        company,
        month: str,
        employee_id: str,
        amount: Any,
        notes: str = '',
        scope: str = 'DIRECT',
    ) -> Dict[str, Any]:
        from hrm.models import Employee
        from finance.models import AdvanceDraftInput

        cls._ensure_sheet_scope_column()
        norm_scope = cls.normalize_scope(scope)
        month = (month or '').strip()
        if not month or not employee_id:
            raise ValidationError("month and employee_id are required.")

        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).first()
        if not emp:
            raise ValidationError("Employee not found.")
        if norm_scope == 'INDIRECT' and emp.classification != 'INDIRECT':
            raise ValidationError("HR Advance Sheets only allow Indirect Staff.")
        if norm_scope == 'DIRECT' and emp.classification == 'INDIRECT':
            raise ValidationError("Operations Advance Sheets only allow Direct Staff. Use HR Advance Sheets for Indirect Staff.")

        amt = max(Decimal('0'), _round_pkr(amount))
        draft, _ = AdvanceDraftInput.objects.get_or_create(
            company=company, employee=emp, month=month, defaults={'is_deleted': False}
        )
        draft.amount = amt
        if notes is not None:
            draft.notes = str(notes)
        draft.save()
        return {'success': True, 'employee_id': str(emp.id), 'month': month, 'amount': float(amt)}

    @classmethod
    @transaction.atomic
    def make_advance_sheet(
        cls,
        company,
        user,
        month_param: str,
        overrides: Optional[List[Dict[str, Any]]] = None,
        notes: str = '',
        scope: str = 'DIRECT',
    ) -> 'AdvanceSheet':
        from finance.models import AdvanceDraftInput, AdvanceSheet, AdvanceSheetLine

        norm_scope = cls.normalize_scope(scope)
        selected_month, _, _, period_start, period_end = cls.resolve_month_context(
            company, month_param, scope=norm_scope
        )

        if overrides:
            for ov in overrides:
                if ov.get('employee_id') is not None:
                    cls.update_draft(
                        company,
                        selected_month,
                        ov['employee_id'],
                        ov.get('amount', 0),
                        ov.get('notes', ''),
                        scope=norm_scope,
                    )

        drafts_qs = AdvanceDraftInput.objects.filter(
            company=company, month=selected_month, is_deleted=False, amount__gt=0
        )
        if norm_scope == 'INDIRECT':
            drafts_qs = drafts_qs.filter(employee__classification='INDIRECT')
        else:
            drafts_qs = drafts_qs.exclude(employee__classification='INDIRECT')

        drafts = list(drafts_qs.select_related('employee', 'employee__designation', 'employee__department'))
        if not drafts:
            label = 'Indirect Staff' if norm_scope == 'INDIRECT' else 'Direct Staff'
            raise ValidationError(f"Please enter an Advance Amount (> 0) for at least one {label} employee for {selected_month}.")

        def _code_sort_key(d):
            raw = getattr(d.employee, 'display_code', None) or getattr(d.employee, 'employee_code', '') or ''
            digits = ''.join(ch for ch in str(raw) if ch.isdigit())
            return (0, int(digits), str(raw)) if digits else (1, 0, (d.employee.first_name or '').lower())

        drafts.sort(key=_code_sort_key)
        emp_ids = [str(d.employee_id) for d in drafts]
        locations_map = cls._compute_auto_locations(company, period_start, period_end, emp_ids)

        year_val, month_val = map(int, selected_month.split('-'))
        month_label = date(year_val, month_val, 1).strftime('%B-%Y').upper()
        prepared_by_name = ''
        if user:
            prepared_by_name = (user.get_full_name() or '').strip() or getattr(user, 'username', '') or getattr(user, 'email', '')

        sheet_title = (
            f"INDIRECT STAFF ADVANCE SHEET FOR THE MONTH OF {month_label}"
            if norm_scope == 'INDIRECT'
            else f"ADVANCE SHEET FOR THE MONTH OF {month_label}"
        )

        sheet = AdvanceSheet.objects.create(
            company=company,
            sheet_scope=norm_scope,
            month=selected_month,
            title=sheet_title[:255],
            period_start=period_start,
            period_end=period_end,
            status='SUBMITTED',
            prepared_by=user,
            prepared_by_name=(prepared_by_name or '')[:255],
            total_employees=len(drafts),
            notes=notes or '',
        )

        lines_to_create = []
        total_req = Decimal('0')
        for idx, d in enumerate(drafts, start=1):
            emp = d.employee
            amt = _round_pkr(d.amount)
            total_req += amt
            oss_code = getattr(emp, 'display_code', None) or emp.employee_code or str(emp.id)[:6]
            emp_name = f"{emp.first_name} {emp.last_name}".strip()
            resolved_loc = locations_map.get(str(emp.id), 'Unassigned') or 'Unassigned'
            if norm_scope == 'INDIRECT' and resolved_loc == 'Unassigned':
                resolved_loc = (emp.department.name if emp.department else '') or 'Head Office'
            lines_to_create.append(
                AdvanceSheetLine(
                    company=company,
                    advance_sheet=sheet,
                    employee=emp,
                    serial_no=idx,
                    oss_code=(oss_code or '')[:60],
                    employee_name=(emp_name or '')[:255],
                    father_name=(emp.father_name or '')[:255],
                    designation_name=(emp.designation.name if emp.designation else ('Staff' if norm_scope == 'INDIRECT' else 'Security Guard'))[:150],
                    location_deployed=resolved_loc,
                    amount=amt,
                    payment_status='PENDING',
                    deduction_status='NOT_DEDUCTED',
                    notes=d.notes or '',
                )
            )

        AdvanceSheetLine.objects.bulk_create(lines_to_create, batch_size=500)
        sheet.total_requested_amount = total_req
        sheet.save(update_fields=['total_requested_amount'])

        # Clear drafts ONLY for this scope so Operations and HR never wipe each other's drafts
        clear_qs = AdvanceDraftInput.objects.filter(
            company=company, month=selected_month, is_deleted=False, amount__gt=0
        )
        if norm_scope == 'INDIRECT':
            clear_qs = clear_qs.filter(employee__classification='INDIRECT')
        else:
            clear_qs = clear_qs.exclude(employee__classification='INDIRECT')
        clear_qs.update(amount=Decimal('0'))

        return sheet

    @classmethod
    @transaction.atomic
    def delete_advance_sheet(cls, company, sheet_id: str, scope: Optional[str] = None) -> Dict[str, Any]:
        from finance.models import AdvanceSheet

        cls._ensure_sheet_scope_column()
        qs = AdvanceSheet.objects.filter(id=sheet_id, company=company, is_deleted=False)
        if scope:
            qs = qs.filter(sheet_scope=cls.normalize_scope(scope))
        sheet = qs.first()
        if not sheet:
            raise ValidationError("Advance Sheet not found.")
        if sheet.lines.filter(payment_status='PAID', is_deleted=False).exists() or (sheet.total_paid_amount or 0) > 0:
            raise ValidationError("Cannot delete an Advance Sheet that already has PAID disbursements.")

        sheet_number = sheet.sheet_number
        month = sheet.month
        sheet.lines.all().delete()
        sheet.delete()
        return {'success': True, 'deleted_sheet_number': sheet_number, 'deleted_month': month}

    @classmethod
    @transaction.atomic
    def process_lines(
        cls,
        company,
        user,
        sheet_id: str,
        action_type: str,
        line_ids: Optional[List[str]] = None,
        treasury_account_id: Optional[str] = None,
        payment_date_str: Optional[str] = None,
        payment_reference: str = '',
        rejection_reason: str = '',
    ) -> Dict[str, Any]:
        from finance.models import (
            AdvanceSheet,
            AdvanceSheetLine,
            AdvanceRecoveryMethod,
            AdvanceStatus,
            BankAccount,
            EmployeeAdvance,
            EmployeeAdvanceType,
            FinancialVoucher,
            PaymentMethod,
            TreasuryTransactionType,
            VoucherStatus,
            VoucherType,
        )
        from finance.services.period_service import ensure_open_period_and_foundation
        from finance.services.treasury_service import TreasuryService

        sheet = AdvanceSheet.objects.filter(id=sheet_id, company=company, is_deleted=False).first()
        if not sheet:
            raise ValidationError("Advance Sheet not found.")

        act = (action_type or '').strip().upper()
        if act not in ('PAY', 'REJECT'):
            raise ValidationError("action must be PAY or REJECT.")

        lines_qs = AdvanceSheetLine.objects.filter(
            advance_sheet=sheet, company=company, is_deleted=False, payment_status='PENDING'
        ).select_related('employee')

        if line_ids:
            lines_qs = lines_qs.filter(id__in=line_ids)

        target_lines = [ln for ln in lines_qs if (ln.amount or 0) > 0]
        if not target_lines:
            raise ValidationError("No pending advance lines selected.")

        now_ts = timezone.now()

        if act == 'REJECT':
            reason = (rejection_reason or '').strip() or 'Rejected by Finance'
            for ln in target_lines:
                ln.payment_status = 'REJECTED'
                ln.rejected_at = now_ts
                ln.rejected_by = user
                ln.rejection_reason = reason
                ln.save(update_fields=['payment_status', 'rejected_at', 'rejected_by', 'rejection_reason'])

            cls._refresh_sheet_totals(sheet)
            return {
                'success': True,
                'action': 'REJECT',
                'processed_count': len(target_lines),
                'sheet_status': sheet.status,
                'message': f"Rejected {len(target_lines)} advance request(s) in {sheet.sheet_number}.",
            }

        # act == 'PAY': Treasury deduction + Voucher + EmployeeAdvance (for Salary Sheet deduction)
        pay_date = date.fromisoformat(payment_date_str) if payment_date_str else timezone.localdate()
        ensure_open_period_and_foundation(company, pay_date)

        treasury_acc = None
        if treasury_account_id:
            treasury_acc = BankAccount.objects.filter(id=treasury_account_id, company=company, is_deleted=False).first()
        if not treasury_acc:
            treasury_acc = BankAccount.objects.filter(company=company, is_active=True, is_deleted=False).first()
        if not treasury_acc:
            raise ValidationError("No active Bank or Cash Treasury account found. Please configure one in Vouchers & Treasury.")

        total_paid = sum((Decimal(str(ln.amount)) for ln in target_lines), Decimal('0.00'))
        if treasury_acc.account_type == 'CASH':
            v_type = VoucherType.CASH_PAYMENT
            p_method = PaymentMethod.CASH
        elif treasury_acc.account_type == 'PETTY_CASH':
            v_type = VoucherType.PETTY_CASH_VOUCHER
            p_method = PaymentMethod.CASH
        else:
            v_type = VoucherType.BANK_PAYMENT
            p_method = PaymentMethod.BANK_TRANSFER

        source_label = "HR Indirect Staff" if sheet.sheet_scope == 'INDIRECT' else "Operations"
        voucher = FinancialVoucher.objects.create(
            company=company,
            voucher_type=v_type,
            date=pay_date,
            amount=total_paid,
            total_amount=total_paid,
            currency=treasury_acc.currency,
            payment_method=p_method,
            bank_account=treasury_acc,
            payee_name=f"Advance Sheet {sheet.sheet_number} ({sheet.month})",
            description=f"{source_label} Advance Sheet {sheet.sheet_number} disbursement ({len(target_lines)} employees)",
            source_module='FINANCE_ADVANCE',
            source_document_type='ADVANCE_SHEET',
            source_document_id=str(sheet.id),
            status=VoucherStatus.POSTED,
            approved_by=user,
            approved_at=now_ts,
            posted_by=user,
            posted_at=now_ts,
        )

        TreasuryService.record_treasury_movement(
            bank_account=treasury_acc,
            voucher=voucher,
            transaction_type=TreasuryTransactionType.MONEY_OUT,
            money_in=Decimal('0.0000'),
            money_out=total_paid,
            transaction_date=pay_date,
            reference=payment_reference or sheet.sheet_number,
            description=f"Advance Sheet disbursement for {sheet.sheet_number} ({sheet.month})",
            user=user,
        )

        for idx, ln in enumerate(target_lines, start=1):
            amt_dec = Decimal(str(ln.amount)).quantize(Decimal('0.0001'))
            emp_adv = EmployeeAdvance.objects.create(
                company=company,
                employee=ln.employee,
                advance_type=EmployeeAdvanceType.OPERATIONAL_ADVANCE,
                amount=amt_dec,
                settled_amount=Decimal('0.0000'),
                returned_amount=Decimal('0.0000'),
                outstanding_balance=amt_dec,
                advance_date=pay_date,
                expected_settlement_date=sheet.period_end,
                recovery_method=AdvanceRecoveryMethod.PAYROLL_DEDUCTION,
                purpose=f"Advance Sheet {sheet.sheet_number} ({sheet.month}) - {ln.location_deployed}",
                status=AdvanceStatus.PAID,
                bank_account=treasury_acc,
                voucher=voucher,
                payroll_deduction_ready=True,
                created_by=user,
                approved_by=user,
                approved_at=now_ts,
                paid_by=user,
                paid_at=now_ts,
            )

            ln.employee_advance = emp_adv
            ln.payment_status = 'PAID'
            ln.paid_at = now_ts
            ln.paid_by = user
            ln.payment_reference = payment_reference or f"{voucher.voucher_number}-{idx}"
            ln.treasury_account = treasury_acc
            ln.voucher = voucher
            ln.save(
                update_fields=[
                    'employee_advance',
                    'payment_status',
                    'paid_at',
                    'paid_by',
                    'payment_reference',
                    'treasury_account',
                    'voucher',
                ]
            )

        cls._refresh_sheet_totals(sheet)
        return {
            'success': True,
            'action': 'PAY',
            'processed_count': len(target_lines),
            'total_paid': float(total_paid),
            'voucher_number': voucher.voucher_number,
            'sheet_status': sheet.status,
            'message': f"Approved & Paid PKR {total_paid:,.0f} across {len(target_lines)} employee(s) ({voucher.voucher_number}). Advances will auto-deduct in {sheet.month} Salary Sheet.",
        }

    @classmethod
    def _refresh_sheet_totals(cls, sheet) -> None:
        all_lines = list(sheet.lines.filter(is_deleted=False))
        paid_amt = sum((Decimal(str(l.amount)) for l in all_lines if l.payment_status == 'PAID'), Decimal('0'))
        rej_amt = sum((Decimal(str(l.amount)) for l in all_lines if l.payment_status == 'REJECTED'), Decimal('0'))
        has_pending = any(l.payment_status == 'PENDING' for l in all_lines)
        has_processed = any(l.payment_status in ('PAID', 'REJECTED') for l in all_lines)

        sheet.total_paid_amount = paid_amt
        sheet.total_rejected_amount = rej_amt
        if not has_pending:
            sheet.status = 'PROCESSED'
        elif has_processed:
            sheet.status = 'PARTIALLY_PROCESSED'
        else:
            sheet.status = 'SUBMITTED'
        sheet.save(update_fields=['total_paid_amount', 'total_rejected_amount', 'status'])

    @classmethod
    @transaction.atomic
    def import_advance_excel(
        cls,
        company,
        month_param: Optional[str],
        file_obj,
        scope: str = 'DIRECT',
    ) -> Dict[str, Any]:
        """
        Imports Employee Advance amounts from an uploaded Excel (.xlsx/.xlsm) file.
        Strictly extracts ONLY two columns:
          1. Employee Code / Employee No (matched against Zorvex Employee codes in scope)
          2. Advance amount (entered into AdvanceDraftInput for verification before Make Sheet)
        Does NOT insert or modify any other employee or operational data.
        """
        import re
        import openpyxl
        from hrm.models import Employee
        from finance.models import AdvanceDraftInput

        if not file_obj:
            raise ValidationError("Please select an Excel file (.xlsx / .xlsm) to upload.")

        norm_scope = cls.normalize_scope(scope)
        selected_month, _cm, _avail, _ps, _pe = cls.resolve_month_context(company, month_param, scope=norm_scope)

        try:
            wb = openpyxl.load_workbook(file_obj, data_only=True, read_only=True)
        except Exception as exc:
            raise ValidationError(f"Could not read Excel file. Please upload a valid .xlsx workbook ({exc}).")

        def _norm_hdr(val: Any) -> str:
            return ' '.join(re.sub(r'[^a-z0-9]+', ' ', str(val or '').lower()).split())

        def _is_code_col(h: str) -> int:
            if not h or 'name' in h or h in ('s', 's no', 'sr no', 'serial', 'serial no'):
                return 0
            if h in ('employee code', 'emp code', 'employee no', 'emp no', 'oss code', 'employee number', 'emp number'):
                return 3
            if h == 'code':
                return 2
            if ('employee' in h or 'emp' in h or 'oss' in h) and ('code' in h or 'no' in h or 'num' in h or 'id' in h):
                return 2
            return 0

        def _is_adv_col(h: str) -> int:
            if not h or 'sheet' in h or 'status' in h or 'month' in h:
                return 0
            if h in ('advance', 'advance amount', 'advance amount pkr', 'advance pkr', 'adv amount', 'adv'):
                return 3
            if 'advance' in h and 'total' not in h:
                return 2
            return 0

        chosen_ws = None
        header_row_idx = None
        code_col_idx = None
        adv_col_idx = None

        for ws in wb.worksheets:
            for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), start=1):
                if not row:
                    continue
                best_code = (0, None)
                best_adv = (0, None)
                for c_idx, cell_val in enumerate(row):
                    nh = _norm_hdr(cell_val)
                    cs = _is_code_col(nh)
                    if cs > best_code[0]:
                        best_code = (cs, c_idx)
                    as_score = _is_adv_col(nh)
                    if as_score > best_adv[0]:
                        best_adv = (as_score, c_idx)
                if best_code[0] > 0 and best_adv[0] > 0 and best_code[1] != best_adv[1]:
                    chosen_ws = ws
                    header_row_idx = r_idx
                    code_col_idx = best_code[1]
                    adv_col_idx = best_adv[1]
                    break
            if chosen_ws is not None:
                break

        if chosen_ws is None or code_col_idx is None or adv_col_idx is None:
            wb.close()
            raise ValidationError(
                "Could not find both 'Employee Code' (or 'Employee No') and 'Advance' columns in the uploaded Excel file."
            )

        # Build Employee code index (exact match prioritized over normalized / zero-stripped codes)
        exact_map: Dict[str, Employee] = {}
        norm_map: Dict[str, Employee] = {}
        emp_qs = Employee.objects.filter(company=company, is_deleted=False)
        if norm_scope == 'INDIRECT':
            emp_qs = emp_qs.filter(classification='INDIRECT')
        else:
            emp_qs = emp_qs.exclude(classification='INDIRECT')
        employees = list(emp_qs.order_by('-is_active', 'created_at'))
        # Iterate inactive first then active so active employees overwrite duplicates cleanly
        employees_ordered = sorted(employees, key=lambda e: (1 if (e.is_active and e.employment_status == 'ACTIVE') else 0))
        for emp in employees_ordered:
            raw_codes = [
                getattr(emp, 'display_code', None),
                getattr(emp, 'employee_code', None),
                getattr(emp, 'previous_employee_code', None),
            ]
            for rc in raw_codes:
                if not rc:
                    continue
                s = str(rc).strip()
                if not s:
                    continue
                exact_map[s.lower()] = emp
                digits_only = s.lstrip('0') or '0' if s.isdigit() else None
                if digits_only:
                    norm_map[digits_only] = emp
                    norm_map[s.zfill(6).lower()] = emp
                else:
                    compact = re.sub(r'[\s\-]+', '', s).lower()
                    norm_map[compact] = emp

        def _clean_code_cell(val: Any) -> str:
            if val is None:
                return ''
            if isinstance(val, bool):
                return ''
            if isinstance(val, int):
                return str(val)
            if isinstance(val, float):
                if val.is_integer():
                    return str(int(val))
                return str(val).strip()
            s = str(val).strip()
            if s.endswith('.0') and s[:-2].isdigit():
                s = s[:-2]
            return s

        def _parse_amount_cell(val: Any) -> Optional[Decimal]:
            if val is None:
                return None
            if isinstance(val, (int, float, Decimal)):
                d = Decimal(str(val))
                return max(Decimal('0'), _round_pkr(d))
            raw = str(val).strip()
            if not raw or raw in ('-', '--', 'N/A', 'n/a', 'nil', 'NIL'):
                return None
            cleaned = re.sub(r'(?i)(rs\.?|pkr|,|\s+)', '', raw)
            if not cleaned:
                return None
            try:
                d = Decimal(cleaned)
                return max(Decimal('0'), _round_pkr(d))
            except Exception:
                return None

        # Parse rows after header_row_idx
        matched_updates: Dict[str, Tuple[Employee, Decimal]] = {}
        unmatched_codes: List[str] = []
        skipped_blank = 0

        for row in chosen_ws.iter_rows(min_row=header_row_idx + 1, values_only=True):
            if not row:
                continue
            raw_code_val = row[code_col_idx] if code_col_idx < len(row) else None
            code_str = _clean_code_cell(raw_code_val)
            if not code_str or _norm_hdr(code_str) in ('total', 'grand total', 'sub total'):
                continue

            raw_adv_val = row[adv_col_idx] if adv_col_idx < len(row) else None
            adv_amt = _parse_amount_cell(raw_adv_val)
            if adv_amt is None:
                skipped_blank += 1
                continue

            emp = exact_map.get(code_str.lower())
            if not emp:
                if code_str.isdigit():
                    emp = norm_map.get(code_str.lstrip('0') or '0') or norm_map.get(code_str.zfill(6).lower())
                else:
                    emp = norm_map.get(re.sub(r'[\s\-]+', '', code_str).lower())

            if not emp:
                if code_str not in unmatched_codes:
                    unmatched_codes.append(code_str)
                continue

            matched_updates[str(emp.id)] = (emp, adv_amt)

        wb.close()

        if not matched_updates and not unmatched_codes:
            raise ValidationError("No employee code & advance rows were found in the uploaded Excel file.")

        total_imported = Decimal('0')
        positive_count = 0
        for emp_id_str, (emp, amt) in matched_updates.items():
            draft, _ = AdvanceDraftInput.objects.get_or_create(
                company=company, employee=emp, month=selected_month, defaults={'is_deleted': False}
            )
            draft.amount = amt
            draft.save(update_fields=['amount', 'updated_at'])
            total_imported += amt
            if amt > 0:
                positive_count += 1

        return {
            'success': True,
            'month': selected_month,
            'matched_count': len(matched_updates),
            'positive_count': positive_count,
            'total_imported_amount': float(total_imported),
            'unmatched_count': len(unmatched_codes),
            'unmatched_codes': unmatched_codes[:50],
            'skipped_blank_count': skipped_blank,
            'message': (
                f"Imported advances for {len(matched_updates)} employee(s) "
                f"(Total Rs {int(total_imported):,}) into {selected_month} draft."
                + (f" {len(unmatched_codes)} code(s) not matched." if unmatched_codes else "")
            ),
        }


