import calendar
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone


def _q2(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _round_pkr(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)


class IndirectStaffService:
    """
    Manages Indirect (Office / Management) Employee:
    1. Annual Leave Quotas with automatic Jan 1 reset & zero carry-forward
    2. Daily Staff Attendance (P = Full Day, A = Absent 0 Pay, L = Paid Leave deducts Quota)
    3. Effective-Date Prorated Compensation & Per-Day Salary Computation
    4. CEO-Approved Leave Request -> Staff Attendance 'L' Application
    """

    DEFAULT_ANNUAL_LEAVE_QUOTA = Decimal('30.00')

    @classmethod
    def sync_used_leaves_for_year(cls, company, employee, year: int):
        from hrm.models import IndirectStaffAttendance, IndirectStaffLeaveQuota

        quota, _ = IndirectStaffLeaveQuota.objects.get_or_create(
            company=company,
            employee=employee,
            year=year,
            is_deleted=False,
            defaults={'annual_allotment': cls.DEFAULT_ANNUAL_LEAVE_QUOTA, 'used_leaves': Decimal('0.00')},
        )
        used_cnt = Decimal(
            IndirectStaffAttendance.objects.filter(
                company=company,
                employee=employee,
                attendance_date__year=year,
                status='L',
                is_deleted=False,
            ).count()
        ).quantize(Decimal('0.01'))
        if quota.used_leaves != used_cnt:
            quota.used_leaves = used_cnt
            quota.save(update_fields=['used_leaves', 'updated_at'])
        return quota

    @classmethod
    def get_leave_quotas(cls, company, year: Optional[int] = None) -> List[Dict[str, Any]]:
        from hrm.models import Employee

        target_year = int(year or timezone.localdate().year)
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
        out = []
        for emp in emps:
            q = cls.sync_used_leaves_for_year(company, emp, target_year)
            out.append({
                'id': str(q.id),
                'employee_id': str(emp.id),
                'employee_code': emp.previous_employee_code or emp.employee_code or '',
                'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                'designation_name': emp.designation.name if emp.designation else '',
                'department_name': emp.department.name if emp.department else '',
                'year': target_year,
                'annual_allotment': float(q.annual_allotment),
                'used_leaves': float(q.used_leaves),
                'remaining_leaves': float(q.remaining_leaves),
                'notes': q.notes or '',
            })
        return out

    @classmethod
    @transaction.atomic
    def update_leave_quota(cls, company, employee_id: str, year: int, annual_allotment, notes: str = '') -> Dict[str, Any]:
        from hrm.models import Employee

        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).first()
        if not emp:
            raise ValidationError("Employee not found.")
        quota = cls.sync_used_leaves_for_year(company, emp, int(year))
        new_alloc = _q2(annual_allotment)
        if new_alloc < Decimal('0.00'):
            raise ValidationError("Annual leave allotment cannot be negative.")
        if new_alloc < quota.used_leaves:
            raise ValidationError(
                f"Cannot reduce annual allotment to {new_alloc} because employee has already used {quota.used_leaves} leave(s) in {year}."
            )
        quota.annual_allotment = new_alloc
        if notes is not None:
            quota.notes = str(notes)
        quota.save(update_fields=['annual_allotment', 'notes', 'updated_at'])
        return {
            'id': str(quota.id),
            'employee_id': str(emp.id),
            'year': int(year),
            'annual_allotment': float(quota.annual_allotment),
            'used_leaves': float(quota.used_leaves),
            'remaining_leaves': float(quota.remaining_leaves),
            'notes': quota.notes,
        }

    @classmethod
    def resolve_month_bounds(cls, month_param: Optional[str] = None):
        today = timezone.localdate()
        ym = (month_param or '').strip()
        if not ym:
            ym = f"{today.year:04d}-{today.month:02d}"
        try:
            y, m = map(int, ym.split('-'))
            if m < 1 or m > 12:
                raise ValueError
        except Exception:
            y, m = today.year, today.month
            ym = f"{y:04d}-{m:02d}"
        days_in_month = calendar.monthrange(y, m)[1]
        return ym, date(y, m, 1), date(y, m, days_in_month), days_in_month

    @classmethod
    def compute_month_compensation(
        cls,
        company,
        employee,
        period_start: date,
        period_end: date,
        days_in_month: int,
        attendance_by_date: Dict[date, str],
    ) -> Dict[str, Any]:
        """
        Resolves date-effective EmployeeSalaryAssignment per day across [period_start..period_end].
        Supports mid-month revisions accurately: each Present ('P') or Paid Leave ('L') day earns
        the compensation package active on that exact calendar date divided by `days_in_month`.
        """
        from hrm.models import EmployeeSalaryAssignment

        assignments = list(
            EmployeeSalaryAssignment.objects.filter(
                company=company,
                employee=employee,
                status='ACTIVE',
                effective_from__lte=period_end,
                is_deleted=False,
            )
            .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=period_start))
            .order_by('-effective_from', '-created_at')
        )

        def _assign_for_date(dt: date):
            for a in assignments:
                if a.effective_from <= dt and (a.effective_to is None or a.effective_to >= dt):
                    return a
            return None

        dim = Decimal(days_in_month)
        earned_basic = Decimal('0')
        earned_hr = Decimal('0')
        earned_conv = Decimal('0')
        earned_maint = Decimal('0')
        earned_dist = Decimal('0')

        present_days = 0
        leave_days = 0
        absent_days = 0
        latest_assign = None

        cur = period_start
        while cur <= period_end:
            st = attendance_by_date.get(cur)
            a_on_dt = _assign_for_date(cur)
            if a_on_dt:
                latest_assign = a_on_dt
            if st == 'P':
                present_days += 1
            elif st == 'L':
                leave_days += 1
            elif st == 'A':
                absent_days += 1

            if st in ('P', 'L') and a_on_dt:
                earned_basic += Decimal(str(a_on_dt.base_salary or 0)) / dim
                earned_hr += Decimal(str(a_on_dt.house_rent_allowance or 0)) / dim
                earned_conv += Decimal(str(a_on_dt.conveyance_allowance or 0)) / dim
                earned_maint += Decimal(str(a_on_dt.maintenance_allowance or 0)) / dim
                earned_dist += Decimal(str(a_on_dt.disturbance_allowance or 0)) / dim

            cur += timedelta(days=1)

        if not latest_assign and assignments:
            latest_assign = assignments[0]

        paid_days = present_days + leave_days
        # Exact full-month match avoids +/- 1 PKR rounding drift when all days in month are paid under one rate
        if paid_days == days_in_month and len(assignments) == 1 and latest_assign and latest_assign.effective_from <= period_start:
            basic_amt = _round_pkr(latest_assign.base_salary or 0)
            hr_amt = _round_pkr(latest_assign.house_rent_allowance or 0)
            conv_amt = _round_pkr(latest_assign.conveyance_allowance or 0)
            maint_amt = _round_pkr(latest_assign.maintenance_allowance or 0)
            dist_amt = _round_pkr(latest_assign.disturbance_allowance or 0)
        else:
            basic_amt = _round_pkr(earned_basic)
            hr_amt = _round_pkr(earned_hr)
            conv_amt = _round_pkr(earned_conv)
            maint_amt = _round_pkr(earned_maint)
            dist_amt = _round_pkr(earned_dist)

        monthly_pkg = Decimal('0')
        income_tax = Decimal('0')
        eobi_amt = Decimal('0')
        pref_mode = ''
        effective_from_str = None
        if latest_assign:
            monthly_pkg = (
                Decimal(str(latest_assign.base_salary or 0))
                + Decimal(str(latest_assign.house_rent_allowance or 0))
                + Decimal(str(latest_assign.conveyance_allowance or 0))
                + Decimal(str(latest_assign.maintenance_allowance or 0))
                + Decimal(str(latest_assign.disturbance_allowance or 0))
            )
            if paid_days > 0:
                income_tax = _round_pkr(latest_assign.income_tax or 0)
                eobi_amt = _round_pkr(latest_assign.eobi_amount or 0)
            pref_mode = (latest_assign.preferred_payment_mode or '').strip()
            effective_from_str = latest_assign.effective_from.isoformat() if latest_assign.effective_from else None

        return {
            'monthly_package_total': float(_round_pkr(monthly_pkg)),
            'per_day_rate': float(_q2(monthly_pkg / dim)) if dim > 0 else 0.0,
            'effective_from': effective_from_str,
            'basic_salary': float(basic_amt),
            'house_rent_allowance': float(hr_amt),
            'conveyance_allowance': float(conv_amt),
            'maintenance_allowance': float(maint_amt),
            'disturbance_allowance': float(dist_amt),
            'income_tax': float(income_tax),
            'eobi_amount': float(eobi_amt),
            'preferred_payment_mode': pref_mode,
            'total_days': days_in_month,
            'paid_days': paid_days,
            'present_days': present_days,
            'leave_days': leave_days,
            'absent_days': absent_days,
        }

    @classmethod
    def get_monthly_attendance_sheet(cls, company, month_param: Optional[str] = None) -> Dict[str, Any]:
        from hrm.models import Employee, IndirectStaffAttendance

        ym, period_start, period_end, days_in_month = cls.resolve_month_bounds(month_param)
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
        att_rows = IndirectStaffAttendance.objects.filter(
            company=company,
            employee_id__in=emp_ids,
            attendance_date__gte=period_start,
            attendance_date__lte=period_end,
            is_deleted=False,
        )
        att_by_emp_date: Dict[str, Dict[date, str]] = {}
        for ar in att_rows:
            att_by_emp_date.setdefault(str(ar.employee_id), {})[ar.attendance_date] = ar.status

        year_val = period_start.year
        employees_out = []
        for emp in emps:
            eid = str(emp.id)
            by_date = att_by_emp_date.get(eid, {})
            quota = cls.sync_used_leaves_for_year(company, emp, year_val)
            comp_info = cls.compute_month_compensation(
                company, emp, period_start, period_end, days_in_month, by_date
            )
            days_map = {
                dt.isoformat(): st for dt, st in by_date.items()
            }
            earned_gross = (
                comp_info['basic_salary']
                + comp_info['house_rent_allowance']
                + comp_info['conveyance_allowance']
                + comp_info['maintenance_allowance']
                + comp_info['disturbance_allowance']
            )
            employees_out.append({
                'employee_id': eid,
                'employee_code': emp.previous_employee_code or emp.employee_code or '',
                'employee_name': f"{emp.first_name} {emp.last_name}".strip(),
                'designation_name': emp.designation.name if emp.designation else '',
                'department_name': emp.department.name if emp.department else '',
                'days': days_map,
                'leave_quota': {
                    'year': year_val,
                    'annual_allotment': float(quota.annual_allotment),
                    'used_leaves': float(quota.used_leaves),
                    'remaining_leaves': float(quota.remaining_leaves),
                },
                'compensation': comp_info,
                'earned_gross': earned_gross,
            })

        return {
            'month': ym,
            'period_start': period_start.isoformat(),
            'period_end': period_end.isoformat(),
            'days_in_month': days_in_month,
            'employees': employees_out,
        }

    @classmethod
    @transaction.atomic
    def mark_attendance(
        cls,
        company,
        employee_id: str,
        attendance_date: date,
        status: Optional[str],
        user=None,
        leave_request=None,
        notes: str = '',
    ) -> Dict[str, Any]:
        from hrm.models import Employee, IndirectStaffAttendance

        emp = Employee.objects.filter(id=employee_id, company=company, is_deleted=False).first()
        if not emp:
            raise ValidationError("Employee not found.")
        if emp.classification != 'INDIRECT':
            raise ValidationError("Staff Attendance only applies to Indirect employees.")

        existing = IndirectStaffAttendance.objects.filter(
            company=company,
            employee=emp,
            attendance_date=attendance_date,
            is_deleted=False,
        ).first()

        clean_status = (status or '').strip().upper()
        if not clean_status:
            if existing:
                existing.delete()
            quota = cls.sync_used_leaves_for_year(company, emp, attendance_date.year)
            return {
                'employee_id': str(emp.id),
                'attendance_date': attendance_date.isoformat(),
                'status': None,
                'leave_quota': {
                    'year': attendance_date.year,
                    'annual_allotment': float(quota.annual_allotment),
                    'used_leaves': float(quota.used_leaves),
                    'remaining_leaves': float(quota.remaining_leaves),
                },
            }

        if clean_status not in ('P', 'A', 'L'):
            raise ValidationError("Invalid attendance status. Must be 'P', 'A', or 'L'.")

        if clean_status == 'L' and (not existing or existing.status != 'L'):
            quota = cls.sync_used_leaves_for_year(company, emp, attendance_date.year)
            if quota.remaining_leaves < Decimal('1.00'):
                emp_name = f"{emp.first_name} {emp.last_name}".strip()
                raise ValidationError(
                    f"Is employee ki yearly leaves complete ho gayi hain! ({emp_name}: {int(quota.used_leaves)}/{int(quota.annual_allotment)} leaves used in {attendance_date.year}, 0 remaining)."
                )

        if existing:
            existing.status = clean_status
            if leave_request is not None:
                existing.leave_request = leave_request
            if user and getattr(user, 'is_authenticated', False):
                existing.marked_by = user
            if notes:
                existing.notes = notes
            existing.save()
        else:
            IndirectStaffAttendance.objects.create(
                company=company,
                employee=emp,
                attendance_date=attendance_date,
                status=clean_status,
                leave_request=leave_request,
                marked_by=user if (user and getattr(user, 'is_authenticated', False)) else None,
                notes=notes or '',
            )

        quota = cls.sync_used_leaves_for_year(company, emp, attendance_date.year)
        return {
            'employee_id': str(emp.id),
            'attendance_date': attendance_date.isoformat(),
            'status': clean_status,
            'leave_quota': {
                'year': attendance_date.year,
                'annual_allotment': float(quota.annual_allotment),
                'used_leaves': float(quota.used_leaves),
                'remaining_leaves': float(quota.remaining_leaves),
            },
        }

    @classmethod
    @transaction.atomic
    def bulk_mark_attendance(cls, company, entries: List[Dict[str, Any]], user=None) -> Dict[str, Any]:
        updated = 0
        for item in entries:
            eid = item.get('employee_id')
            dt_raw = item.get('attendance_date') or item.get('date')
            st = item.get('status')
            if not eid or not dt_raw:
                continue
            dt = dt_raw if isinstance(dt_raw, date) else date.fromisoformat(str(dt_raw))
            cls.mark_attendance(company, str(eid), dt, st, user=user, notes=item.get('notes', ''))
            updated += 1
        return {'success': True, 'updated_count': updated}

    @classmethod
    @transaction.atomic
    def apply_approved_leave_to_attendance(cls, company, leave_request_id: str, user=None) -> Dict[str, Any]:
        from hrm.models import LeaveRequest, LeaveRequestStatus

        lr = LeaveRequest.objects.select_related('employee').filter(
            id=leave_request_id, company=company, is_deleted=False
        ).first()
        if not lr:
            raise ValidationError("Leave request not found.")
        if lr.status != LeaveRequestStatus.APPROVED:
            raise ValidationError("Only CEO/HR APPROVED leave requests can be applied to Staff Attendance.")
        if lr.applied_to_attendance:
            raise ValidationError("This approved leave has already been applied to Staff Attendance.")
        if lr.employee.classification != 'INDIRECT':
            raise ValidationError("Applying Paid Leave ('L') directly to Staff Attendance is only for Indirect staff.")

        cur = lr.start_date
        applied_dates = []
        while cur <= lr.end_date:
            cls.mark_attendance(
                company=company,
                employee_id=str(lr.employee_id),
                attendance_date=cur,
                status='L',
                user=user,
                leave_request=lr,
                notes=f"Approved Leave Request: {lr.reason or lr.leave_type.name}",
            )
            applied_dates.append(cur.isoformat())
            cur += timedelta(days=1)

        lr.applied_to_attendance = True
        lr.applied_at = timezone.now()
        lr.save(update_fields=['applied_to_attendance', 'applied_at', 'updated_at'])
        return {
            'success': True,
            'leave_request_id': str(lr.id),
            'applied_days': len(applied_dates),
            'dates': applied_dates,
        }
