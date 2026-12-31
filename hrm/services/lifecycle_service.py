import json
import logging
from datetime import date, timedelta
from django.db import transaction
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.utils import timezone

from hrm.models import (
    Employee,
    EmploymentHistory,
    EmployeeSalaryAssignment,
    Designation,
    Department,
    SalaryStructure,
    JumpRecord,
    JumpRecordStatus,
)

logger = logging.getLogger(__name__)


class LifecycleEventType:
    JOIN = 'JOIN'
    CONFIRMATION = 'CONFIRMATION'
    PROMOTION = 'PROMOTION'
    DESIGNATION_CHANGE = 'DESIGNATION_CHANGE'
    DEPARTMENT_CHANGE = 'DEPARTMENT_CHANGE'
    CLASSIFICATION_CHANGE = 'CLASSIFICATION_CHANGE'
    SALARY_REVISION = 'SALARY_REVISION'
    TRANSFER = 'TRANSFER'
    RELIEF = 'RELIEF'
    SUSPENSION = 'SUSPENSION'
    REINSTATEMENT = 'REINSTATEMENT'
    RESIGNATION = 'RESIGNATION'
    TERMINATION = 'TERMINATION'
    JUMP_OUTCOME = 'JUMP_OUTCOME'
    REHIRE = 'REHIRE'
    OSL_REPORTED = 'OSL_REPORTED'
    OSL_CONFIRMED = 'OSL_CONFIRMED'
    OSL_CANCELLED = 'OSL_CANCELLED'
    DELIST_BLACKLIST = 'DELIST_BLACKLIST'

    CHOICES = [
        (JOIN, 'Join'),
        (CONFIRMATION, 'Confirmation'),
        (PROMOTION, 'Promotion'),
        (DESIGNATION_CHANGE, 'Designation Change'),
        (DEPARTMENT_CHANGE, 'Department Change'),
        (CLASSIFICATION_CHANGE, 'Classification Change'),
        (SALARY_REVISION, 'Salary Revision'),
        (TRANSFER, 'Transfer'),
        (RELIEF, 'Relief'),
        (SUSPENSION, 'Suspension'),
        (REINSTATEMENT, 'Reinstatement'),
        (RESIGNATION, 'Resignation'),
        (TERMINATION, 'Termination'),
        (JUMP_OUTCOME, 'JUMP Outcome'),
        (REHIRE, 'Rehire'),
        (OSL_REPORTED, 'OSL Reported'),
        (OSL_CONFIRMED, 'OSL Confirmed'),
        (OSL_CANCELLED, 'OSL Cancelled'),
        (DELIST_BLACKLIST, 'Delisted from Blacklist'),
    ]


class LifecycleService:
    """
    Phase S-5H: Comprehensive Workforce Lifecycle Engine.
    Coordinates promotions, department/classification transfers, salary revisions,
    deployment transfers/reliefs, suspension/reinstatement, separations (resignation/termination),
    JUMP outcomes, and rehire without duplicate employee masters.
    """

    @classmethod
    def promote_or_change_designation(
        cls,
        employee: Employee,
        new_designation: Designation,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
        is_promotion: bool = True,
    ) -> EmploymentHistory:
        """
        Promotes employee or updates designation with effective dating,
        preserving previous designation history in EmploymentHistory.
        """
        if not new_designation:
            raise ValidationError({'designation': 'New designation is required.'})
        if str(new_designation.company_id) != str(employee.company_id):
            raise ValidationError({'designation': 'Designation must belong to the same company.'})

        d = effective_date or date.today()
        old_desig = employee.designation
        old_val = old_desig.name if old_desig else 'Unassigned'
        new_val = new_designation.name

        with transaction.atomic():
            employee.designation = new_designation
            employee._skip_history_log = True
            employee.save(update_fields=['designation', 'updated_at'])

            event_type = LifecycleEventType.PROMOTION if is_promotion else LifecycleEventType.DESIGNATION_CHANGE
            summary = notes or f"{'Promoted' if is_promotion else 'Designation changed'} from {old_val} to {new_val}"

            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=event_type,
                effective_date=d,
                old_value=old_val,
                new_value=new_val,
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'old_designation_id': str(old_desig.id) if old_desig else None,
                    'new_designation_id': str(new_designation.id),
                    'is_promotion': is_promotion,
                }
            )
            return history

    @classmethod
    def change_department(
        cls,
        employee: Employee,
        new_department: Department,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Changes employee department with historical event tracking.
        """
        if not new_department:
            raise ValidationError({'department': 'New department is required.'})
        if str(new_department.company_id) != str(employee.company_id):
            raise ValidationError({'department': 'Department must belong to the same company.'})

        d = effective_date or date.today()
        old_dept = employee.department
        old_val = old_dept.name if old_dept else 'Unassigned'
        new_val = new_department.name

        with transaction.atomic():
            employee.department = new_department
            employee._skip_history_log = True
            employee.save(update_fields=['department', 'updated_at'])

            summary = notes or f"Department transferred from {old_val} to {new_val}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.DEPARTMENT_CHANGE,
                effective_date=d,
                old_value=old_val,
                new_value=new_val,
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'old_department_id': str(old_dept.id) if old_dept else None,
                    'new_department_id': str(new_department.id),
                }
            )
            return history

    @classmethod
    def change_classification(
        cls,
        employee: Employee,
        new_classification: str,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Changes employee classification (DIRECT vs INDIRECT).
        """
        if new_classification not in ['DIRECT', 'INDIRECT']:
            raise ValidationError({'classification': "Classification must be 'DIRECT' or 'INDIRECT'."})

        d = effective_date or date.today()
        old_cls = employee.classification

        with transaction.atomic():
            employee.classification = new_classification
            employee._skip_history_log = True
            employee.save(update_fields=['classification', 'updated_at'])

            summary = notes or f"Classification changed from {old_cls} to {new_classification}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.CLASSIFICATION_CHANGE,
                effective_date=d,
                old_value=old_cls,
                new_value=new_classification,
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'old_classification': old_cls,
                    'new_classification': new_classification,
                }
            )
            return history

    @classmethod
    def revise_salary(
        cls,
        employee: Employee,
        base_salary,
        effective_date: date = None,
        daily_rate=None,
        single_ot_rate=None,
        double_ot_rate=None,
        house_rent_allowance=0,
        conveyance_allowance=0,
        maintenance_allowance=0,
        disturbance_allowance=0,
        income_tax=0,
        eobi_amount=0,
        preferred_payment_mode: str = '',
        currency=None,
        salary_structure=None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> tuple[EmployeeSalaryAssignment, EmploymentHistory]:
        """
        Creates a new effective EmployeeSalaryAssignment rather than editing historical rates.
        Finalized historical payroll runs and payslips remain completely unaffected.
        """
        d = effective_date or date.today()

        with transaction.atomic():
            curr_assign = EmployeeSalaryAssignment.objects.filter(
                company=employee.company,
                employee=employee,
                status='ACTIVE',
                is_deleted=False
            ).order_by('-effective_from').first()

            old_comp = {}
            if curr_assign:
                old_comp = {
                    'base_salary': str(curr_assign.base_salary),
                    'daily_rate': str(curr_assign.daily_rate) if curr_assign.daily_rate is not None else None,
                    'single_ot_rate': str(curr_assign.single_ot_rate),
                    'double_ot_rate': str(curr_assign.double_ot_rate),
                    'effective_from': str(curr_assign.effective_from),
                    'effective_to': str(curr_assign.effective_to) if curr_assign.effective_to else None,
                }
                # If current active assignment starts on or after the new effective date, supersede it
                if curr_assign.effective_from >= d:
                    curr_assign.status = 'SUPERSEDED'
                    curr_assign.save(update_fields=['status', 'updated_at'])
                else:
                    # Cap active assignment to the day before new effective date
                    curr_assign.effective_to = d - timedelta(days=1)
                    curr_assign.save(update_fields=['effective_to', 'updated_at'])

            # Determine currency
            if not currency:
                if curr_assign and curr_assign.currency:
                    currency = curr_assign.currency
                else:
                    from finance.models import Currency
                    currency = (
                        Currency.objects.filter(company=employee.company, is_base_currency=True).first()
                        or Currency.objects.filter(company=employee.company).first()
                    )

            if not currency:
                raise ValidationError({'currency': 'Base currency is required for salary assignment.'})

            struct = salary_structure or (curr_assign.salary_structure if curr_assign else None)

            # Create new effective assignment
            new_assign = EmployeeSalaryAssignment(
                company=employee.company,
                employee=employee,
                salary_structure=struct,
                currency=currency,
                base_salary=base_salary,
                house_rent_allowance=house_rent_allowance or 0,
                conveyance_allowance=conveyance_allowance or 0,
                maintenance_allowance=maintenance_allowance or 0,
                disturbance_allowance=disturbance_allowance or 0,
                income_tax=income_tax or 0,
                eobi_amount=eobi_amount or 0,
                preferred_payment_mode=preferred_payment_mode or '',
                daily_rate=daily_rate,
                single_ot_rate=single_ot_rate if single_ot_rate is not None else 0,
                double_ot_rate=double_ot_rate if double_ot_rate is not None else 0,
                effective_from=d,
                effective_to=None,
                status='ACTIVE',
                notes=notes or reason or f"Salary revised on {d}"
            )
            new_assign.clean()
            new_assign.save()

            new_comp = {
                'base_salary': str(base_salary),
                'house_rent_allowance': str(new_assign.house_rent_allowance),
                'conveyance_allowance': str(new_assign.conveyance_allowance),
                'maintenance_allowance': str(new_assign.maintenance_allowance),
                'disturbance_allowance': str(new_assign.disturbance_allowance),
                'income_tax': str(new_assign.income_tax),
                'eobi_amount': str(new_assign.eobi_amount),
                'preferred_payment_mode': new_assign.preferred_payment_mode,
                'daily_rate': str(daily_rate) if daily_rate is not None else None,
                'single_ot_rate': str(new_assign.single_ot_rate),
                'double_ot_rate': str(new_assign.double_ot_rate),
                'effective_from': str(d),
            }

            summary = notes or f"Salary revised to Base {base_salary} (Effective {d})"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.SALARY_REVISION,
                effective_date=d,
                old_value=json.dumps(old_comp) if old_comp else '',
                new_value=json.dumps(new_comp),
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'old_compensation': old_comp,
                    'new_compensation': new_comp,
                    'assignment_id': str(new_assign.id),
                }
            )

            return new_assign, history

    @classmethod
    def transfer_deployment(
        cls,
        employee: Employee,
        new_site,
        new_post=None,
        new_service_contract=None,
        new_designation=None,
        start_date: date = None,
        relief_reason: str = '',
        notes: str = '',
        approved_by=None,
        user=None,
    ) -> tuple:
        """
        Coordinates deployment transfer by reusing existing S-5B Deployment workflow.
        Relieves previous active deployment and provisions new active deployment.
        """
        from operations.models import Deployment, DeploymentStatus, DeploymentAssignmentType

        d = start_date or date.today()

        with transaction.atomic():
            old_dep = Deployment.objects.filter(
                company=employee.company,
                employee=employee,
                status=DeploymentStatus.ACTIVE,
                is_deleted=False
            ).first()

            if not old_dep:
                raise ValidationError({'deployment': 'No ACTIVE deployment found to transfer.'})

            old_site_name = old_dep.site.name if old_dep.site else 'Site'
            new_site_name = new_site.name if hasattr(new_site, 'name') else 'New Site'

            # 1. Relieve old deployment
            old_dep.status = DeploymentStatus.RELIEVED
            old_dep.end_date = d
            old_dep.relieved_date = d
            old_dep.relief_reason = relief_reason or f"Transferred to {new_site_name}"
            old_dep.relieved_by = user
            old_dep.save()

            # 2. Resolve contract if not passed
            sc = new_service_contract
            if not sc:
                sc = new_site.service_contracts.filter(status='ACTIVE').first() or old_dep.service_contract

            # 3. Create new deployment
            new_dep = Deployment(
                company=employee.company,
                employee=employee,
                site=new_site,
                post=new_post,
                service_contract=sc,
                designation=new_designation or employee.designation,
                assignment_type=DeploymentAssignmentType.PERMANENT,
                start_date=d,
                status=DeploymentStatus.ACTIVE,
                assigned_by=user,
                notes=notes or f"Transferred from {old_site_name}"
            )
            new_dep.clean()
            new_dep.save()

            # 4. Record history
            summary = notes or f"Transferred deployment from {old_site_name} to {new_site_name}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.TRANSFER,
                effective_date=d,
                old_value=f"Site: {old_site_name}",
                new_value=f"Site: {new_site_name}",
                reason=relief_reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'old_deployment_id': str(old_dep.id),
                    'new_deployment_id': str(new_dep.id),
                    'old_site_id': str(old_dep.site_id),
                    'new_site_id': str(new_site.id),
                }
            )

            return new_dep, history

    @classmethod
    def relieve_deployment(
        cls,
        employee: Employee,
        relieved_date: date = None,
        relief_reason: str = '',
        notes: str = '',
        approved_by=None,
        user=None,
    ) -> tuple:
        """
        Coordinates deployment relief reusing existing S-5B Deployment workflow.
        """
        from operations.models import Deployment, DeploymentStatus, DailyDutyPay
        from hrm.models import WorkforceAttendance

        d = relieved_date or date.today()

        with transaction.atomic():
            dep = Deployment.objects.filter(
                company=employee.company,
                employee=employee,
                status=DeploymentStatus.ACTIVE,
                is_deleted=False
            ).first()

            if not dep:
                raise ValidationError({'deployment': 'No ACTIVE deployment found to relieve.'})

            if dep.start_date and d < dep.start_date:
                d = dep.start_date

            site_name = dep.site.name if dep.site else 'Site'
            dep.status = DeploymentStatus.RELIEVED
            dep.end_date = d
            dep.relieved_date = d
            dep.relief_reason = relief_reason or 'Relieved from site deployment'
            dep.relieved_by = user
            dep.save()

            if dep.site_id:
                DailyDutyPay.objects.filter(
                    company=employee.company,
                    site_id=dep.site_id,
                    employee=employee,
                    duty_date__gt=d,
                    is_frozen=False,
                    is_deleted=False,
                ).delete()
                WorkforceAttendance.objects.filter(
                    company=employee.company,
                    site_id=dep.site_id,
                    employee=employee,
                    date__gt=d,
                    is_deleted=False,
                ).delete()

            summary = notes or f"Relieved from {site_name}. Reason: {relief_reason or 'Relieved'}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.RELIEF,
                effective_date=d,
                old_value=f"Site: {site_name}",
                new_value='Unassigned (Relieved)',
                reason=relief_reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'deployment_id': str(dep.id),
                    'site_id': str(dep.site_id),
                }
            )
            return dep, history

    @classmethod
    def _auto_undeploy_employee(
        cls,
        employee: Employee,
        effective_date: date,
        relief_reason: str,
        user=None,
    ) -> int:
        """
        Automatically relieves all ACTIVE site deployments for the employee on the given
        effective date and removes any unfrozen future duty/attendance rows past that date.
        """
        from operations.models import Deployment, DeploymentStatus, DailyDutyPay
        from hrm.models import WorkforceAttendance

        eff_base = effective_date or date.today()
        active_deps = list(
            Deployment.objects.filter(
                company=employee.company,
                employee=employee,
                status=DeploymentStatus.ACTIVE,
                is_deleted=False,
            )
        )
        relieved_sites = set()
        for dep in active_deps:
            eff_dt = eff_base
            if dep.start_date and eff_dt < dep.start_date:
                eff_dt = dep.start_date
            dep.status = DeploymentStatus.RELIEVED
            dep.end_date = eff_dt
            dep.relieved_date = eff_dt
            dep.relief_reason = relief_reason
            dep.relieved_by = user
            dep.save()
            if dep.site_id:
                relieved_sites.add((dep.site_id, eff_dt))

        for site_id, cutoff_dt in relieved_sites:
            DailyDutyPay.objects.filter(
                company=employee.company,
                site_id=site_id,
                employee=employee,
                duty_date__gt=cutoff_dt,
                is_frozen=False,
                is_deleted=False,
            ).delete()
            WorkforceAttendance.objects.filter(
                company=employee.company,
                site_id=site_id,
                employee=employee,
                date__gt=cutoff_dt,
                is_deleted=False,
            ).delete()

        return len(active_deps)

    @classmethod
    def suspend_employee(
        cls,
        employee: Employee,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Suspends employee (ACTIVE -> SUSPENDED).
        - Automatically relieves any active site deployments
        - Automatically places all remaining unpaid & current-month salaries on HOLD in Finance
        - Blocks normal active deployment and duty assignments per existing validation rules.
        """
        if employee.employment_status == 'SUSPENDED':
            raise ValidationError({'employment_status': 'Employee is already SUSPENDED.'})
        if employee.employment_status in ['RESIGNED', 'TERMINATED', 'DISCHARGED']:
            raise ValidationError({'employment_status': f'Cannot suspend separated employee ({employee.employment_status}).'})

        d = effective_date or date.today()
        old_status = employee.employment_status
        hold_reason = f"Suspended: {reason or 'Administrative suspension'}"

        with transaction.atomic():
            undeployed_count = cls._auto_undeploy_employee(
                employee=employee,
                effective_date=d,
                relief_reason=hold_reason,
                user=user,
            )

            employee.employment_status = 'SUSPENDED'
            employee._skip_history_log = True
            employee.save(update_fields=['employment_status', 'updated_at'])

            from finance.services.salary_hold_service import SalaryHoldService
            held_records = SalaryHoldService.hold_remaining_and_current_salaries(
                company=employee.company,
                employee=employee,
                effective_date=d,
                reason=hold_reason,
                user=user,
            )

            summary = notes or f"Employee suspended from active duty. Reason: {reason or 'Administrative suspension'}. Auto-undeployed ({undeployed_count} site(s)) and placed {len(held_records)} salary month(s) on Hold."
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.SUSPENSION,
                effective_date=d,
                old_value=old_status,
                new_value='SUSPENDED',
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'previous_status': old_status,
                    'auto_undeployed_count': undeployed_count,
                    'held_months': [h.get('billing_month') for h in held_records],
                }
            )
            return history

    @classmethod
    def reinstate_employee(
        cls,
        employee: Employee,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Reinstates employee back to active duty (SUSPENDED / JUMP -> ACTIVE).
        """
        if employee.employment_status not in ['SUSPENDED', 'JUMP']:
            raise ValidationError({'employment_status': f"Only SUSPENDED or JUMP employees can be reinstated (currently {employee.employment_status})."})

        d = effective_date or date.today()
        old_status = employee.employment_status

        with transaction.atomic():
            # If in JUMP, also restore JumpRecord and attendance state
            if old_status == 'JUMP':
                from operations.services.attendance_service import restore_employee_from_jump
                restore_employee_from_jump(
                    company=employee.company,
                    employee_id=employee.id,
                    user=user,
                    restore_date=d,
                    notes=notes or reason or 'Reinstated from JUMP'
                )
                employee.refresh_from_db()
            else:
                employee.employment_status = 'ACTIVE'
                employee.is_active = True
                employee._skip_history_log = True
                employee.save(update_fields=['employment_status', 'is_active', 'updated_at'])

            summary = notes or f"Employee reinstated to ACTIVE duty from {old_status}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.REINSTATEMENT,
                effective_date=d,
                old_value=old_status,
                new_value='ACTIVE',
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'previous_status': old_status,
                }
            )
            return history

    @classmethod
    def resign_employee(
        cls,
        employee: Employee,
        resignation_date: date = None,
        last_working_date: date = None,
        reason: str = '',
        notice_details: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Handles resignation workflow:
        - Relieves any active deployments immediately
        - Sets employee status -> RESIGNED, is_active -> False
        - Automatically places all remaining unpaid & current-month salaries on HOLD in Finance
        - Preserves all workforce, history, and compensation records
        - Does NOT delete employee
        """
        if employee.employment_status in ['RESIGNED', 'TERMINATED', 'DISCHARGED']:
            raise ValidationError({'employment_status': f'Employee is already separated ({employee.employment_status}).'})

        res_date = resignation_date or date.today()
        lwd = last_working_date or res_date
        old_status = employee.employment_status
        hold_reason = f"Resigned: {reason or 'Employee resigned'}"

        with transaction.atomic():
            # 1. Automatically undeploy active site deployments
            undeployed_count = cls._auto_undeploy_employee(
                employee=employee,
                effective_date=lwd,
                relief_reason=hold_reason,
                user=user,
            )

            # 2. Update employee master
            employee.employment_status = 'RESIGNED'
            employee.is_active = False
            employee.resignation_date = res_date
            employee.last_working_date = lwd
            employee._skip_history_log = True
            employee.save(update_fields=[
                'employment_status', 'is_active', 'resignation_date', 'last_working_date', 'updated_at'
            ])

            # 3. Automatically put remaining & resignation-month salaries on Hold in Finance
            from finance.services.salary_hold_service import SalaryHoldService
            held_records = SalaryHoldService.hold_remaining_and_current_salaries(
                company=employee.company,
                employee=employee,
                effective_date=res_date,
                reason=hold_reason,
                user=user,
            )

            # 4. Record history
            summary = notes or f"Employee resigned. Last working date: {lwd}. Reason: {reason or 'Voluntary resignation'}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.RESIGNATION,
                effective_date=res_date,
                old_value=old_status,
                new_value='RESIGNED',
                reason=reason,
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'resignation_date': str(res_date),
                    'last_working_date': str(lwd),
                    'notice_details': notice_details,
                    'previous_status': old_status,
                    'auto_undeployed_count': undeployed_count,
                    'held_months': [h.get('billing_month') for h in held_records],
                }
            )
            return history

    @classmethod
    def terminate_employee(
        cls,
        employee: Employee,
        effective_date: date = None,
        reason: str = '',
        category: str = '',
        authorized_by=None,
        user=None,
        notes: str = '',
    ) -> EmploymentHistory:
        """
        Handles controlled termination:
        - Automatically relieves active deployments
        - Sets employee status -> TERMINATED, is_active -> False
        - Automatically places all remaining unpaid & current-month salaries on HOLD in Finance
        - Automatically registers individual into Enterprise Blacklist
        - Preserves full audit and employment history
        """
        if employee.employment_status in ['RESIGNED', 'TERMINATED', 'DISCHARGED']:
            raise ValidationError({'employment_status': f'Employee is already separated ({employee.employment_status}).'})

        d = effective_date or date.today()
        old_status = employee.employment_status
        hold_reason = f"Terminated: {reason or 'Company termination'}"

        with transaction.atomic():
            # 1. Automatically undeploy active site deployments
            undeployed_count = cls._auto_undeploy_employee(
                employee=employee,
                effective_date=d,
                relief_reason=hold_reason,
                user=user,
            )

            # 2. Update employee
            employee.employment_status = 'TERMINATED'
            employee.is_active = False
            employee.termination_date = d
            employee._skip_history_log = True
            employee.save(update_fields=['employment_status', 'is_active', 'termination_date', 'updated_at'])

            # 3. Automatically put remaining & termination-month salaries on Hold in Finance
            from finance.services.salary_hold_service import SalaryHoldService
            held_records = SalaryHoldService.hold_remaining_and_current_salaries(
                company=employee.company,
                employee=employee,
                effective_date=d,
                reason=hold_reason,
                user=user,
            )

            # 4. Automatically add to Enterprise Blacklist
            from hrm.models import BlacklistedIndividual
            bl_full_name = employee.full_name or f"{employee.first_name or ''} {employee.last_name or ''}".strip() or 'Terminated Employee'
            BlacklistedIndividual.objects.create(
                company=employee.company,
                employee=employee,
                full_name=bl_full_name,
                cnic_number=employee.cnic_number or '',
                phone_number=getattr(employee, 'phone', None) or getattr(employee, 'telephone_number', '') or '',
                previous_employee_code=employee.employee_code or employee.previous_employee_code or '',
                reason=reason or notes or f"Terminated by management ({category or 'General'})",
                category=category or 'TERMINATION',
                blacklisted_at=timezone.now(),
                blacklisted_by=user or authorized_by,
                is_active_blacklist=True
            )

            # 5. Record history
            summary = notes or f"Employment terminated effective {d}. Category: {category or 'General'}. Reason: {reason or 'Separation'}. Automatically blacklisted."
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.TERMINATION,
                effective_date=d,
                old_value=old_status,
                new_value='TERMINATED (BLACKLISTED)',
                reason=reason,
                notes=summary,
                approved_by=authorized_by,
                changed_by=user,
                metadata={
                    'termination_date': str(d),
                    'category': category,
                    'previous_status': old_status,
                    'is_blacklisted': True,
                    'auto_undeployed_count': undeployed_count,
                    'held_months': [h.get('billing_month') for h in held_records],
                }
            )
            return history

    @classmethod
    def resolve_jump(
        cls,
        employee: Employee,
        outcome: str,
        jump_record_id=None,
        effective_date: date = None,
        reason: str = '',
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> tuple:
        """
        Resolves an active JumpRecord under HR control:
        - RETURNED / REINSTATED: Restores to ACTIVE using S-5D attendance restoration flow
        - RESIGNED: Triggers resignation workflow and marks jump record resolved
        - TERMINATED: Triggers termination workflow and marks jump record resolved
        - OTHER: Marks jump record resolved with resolution notes
        JUMP itself does NOT automatically choose separation outcome.
        """
        valid_outcomes = ['RETURNED', 'REINSTATED', 'RESIGNED', 'TERMINATED', 'OTHER']
        if outcome not in valid_outcomes:
            raise ValidationError({'outcome': f"Outcome must be one of {valid_outcomes}"})

        d = effective_date or date.today()

        with transaction.atomic():
            jump_qs = JumpRecord.objects.filter(
                company=employee.company,
                employee=employee,
                status=JumpRecordStatus.ACTIVE_JUMP
            )
            if jump_record_id:
                jump_rec = jump_qs.filter(pk=jump_record_id).first()
            else:
                jump_rec = jump_qs.first()

            history = None
            if outcome in ['RETURNED', 'REINSTATED']:
                from operations.services.attendance_service import restore_employee_from_jump
                restore_employee_from_jump(
                    company=employee.company,
                    employee_id=employee.id,
                    user=user,
                    restore_date=d,
                    notes=notes or reason or 'JUMP resolved: Reinstated / Returned'
                )
                if jump_rec:
                    jump_rec.refresh_from_db()
                    jump_rec.resolution_type = 'REINSTATED'
                    jump_rec.resolved_at = timezone.now()
                    jump_rec.resolved_by = user
                    jump_rec.resolution_notes = notes or reason or 'Returned to duty'
                    jump_rec.save(update_fields=['resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

                summary = notes or f"JUMP resolved: Employee returned / reinstated to active duty on {d}"
                history = EmploymentHistory.objects.create(
                    company=employee.company,
                    employee=employee,
                    event_type=LifecycleEventType.JUMP_OUTCOME,
                    effective_date=d,
                    old_value='JUMP',
                    new_value='REINSTATED',
                    reason=reason,
                    notes=summary,
                    approved_by=approved_by,
                    changed_by=user,
                    metadata={
                        'outcome': 'REINSTATED',
                        'jump_record_id': str(jump_rec.id) if jump_rec else None,
                    }
                )

            elif outcome == 'RESIGNED':
                history = cls.resign_employee(
                    employee=employee,
                    resignation_date=d,
                    reason=reason or 'Resignation following unexcused absence (JUMP)',
                    approved_by=approved_by,
                    user=user,
                    notes=notes or 'JUMP resolved via formal resignation'
                )
                if jump_rec:
                    jump_rec.status = JumpRecordStatus.RESIGNED
                    jump_rec.resolution_type = 'RESIGNED'
                    jump_rec.resolved_at = timezone.now()
                    jump_rec.resolved_by = user
                    jump_rec.resolution_notes = notes or reason or 'Resolved as Resigned'
                    jump_rec.save(update_fields=['status', 'resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

            elif outcome == 'TERMINATED':
                history = cls.terminate_employee(
                    employee=employee,
                    effective_date=d,
                    reason=reason or 'Termination following persistent unexcused absence (JUMP)',
                    category='ABSENTEEISM',
                    authorized_by=approved_by,
                    user=user,
                    notes=notes or 'JUMP resolved via HR termination'
                )
                if jump_rec:
                    jump_rec.status = JumpRecordStatus.TERMINATED
                    jump_rec.resolution_type = 'TERMINATED'
                    jump_rec.resolved_at = timezone.now()
                    jump_rec.resolved_by = user
                    jump_rec.resolution_notes = notes or reason or 'Resolved as Terminated'
                    jump_rec.save(update_fields=['status', 'resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

            else:  # OTHER
                if jump_rec:
                    jump_rec.status = JumpRecordStatus.OTHER
                    jump_rec.resolution_type = 'OTHER'
                    jump_rec.resolved_at = timezone.now()
                    jump_rec.resolved_by = user
                    jump_rec.resolution_notes = notes or reason or 'Other resolution'
                    jump_rec.save(update_fields=['status', 'resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

                summary = notes or f"JUMP outcome resolved as OTHER: {reason}"
                history = EmploymentHistory.objects.create(
                    company=employee.company,
                    employee=employee,
                    event_type=LifecycleEventType.JUMP_OUTCOME,
                    effective_date=d,
                    old_value='JUMP',
                    new_value='OTHER',
                    reason=reason,
                    notes=summary,
                    approved_by=approved_by,
                    changed_by=user,
                    metadata={
                        'outcome': 'OTHER',
                        'jump_record_id': str(jump_rec.id) if jump_rec else None,
                    }
                )

            return jump_rec, history

    @classmethod
    def rehire_employee(
        cls,
        employee: Employee,
        new_employee_code: str,
        rehire_date: date = None,
        designation: Designation = None,
        department: Department = None,
        classification: str = None,
        base_salary=None,
        daily_rate=None,
        single_ot_rate=None,
        double_ot_rate=None,
        currency=None,
        salary_structure=None,
        approved_by=None,
        user=None,
        notes: str = '',
    ) -> tuple:
        """
        Rehires a previously separated (RESIGNED, TERMINATED, OSL_CONFIRMED) employee.
        Strictly requires a NEW Employee Code (cannot reuse old badge code).
        Enforces active Enterprise Blacklist check (rehire blocked if blacklisted).
        """
        if employee.employment_status not in ['RESIGNED', 'TERMINATED', 'INACTIVE', 'OSL_CONFIRMED', 'DISCHARGED']:
            raise ValidationError({'employment_status': f"Only separated, discharged, or confirmed OSL employees can be rehired. Current status: {employee.employment_status}"})

        # 1. Active Blacklist Check
        from hrm.models import BlacklistedIndividual
        from django.db.models import Q
        bl_cond = Q(employee=employee)
        if employee.cnic_number:
            bl_cond |= Q(cnic_number=employee.cnic_number)
        emp_phone = getattr(employee, 'phone', None) or getattr(employee, 'telephone_number', None)
        if emp_phone:
            bl_cond |= Q(phone_number__icontains=str(emp_phone)[-10:])

        bl_entry = BlacklistedIndividual.objects.filter(
            company=employee.company,
            is_active_blacklist=True
        ).filter(bl_cond).first()

        if bl_entry:
            raise ValidationError({
                'employee': f"Cannot rehire '{bl_entry.full_name}' (CNIC: {bl_entry.cnic_number}). "
                            f"This individual is currently on the Enterprise BLACKLIST (Reason: {bl_entry.reason}). "
                            f"They must be formally removed from the Blacklist by an authorized executive (Admin/CEO/COO/GM/HR Manager) before rehire."
            })

        # 2. Mandatory New Employee Code Validation
        clean_new_code = str(new_employee_code or '').strip()
        if not clean_new_code:
            raise ValidationError({'new_employee_code': 'A new employee code is strictly required when rehiring. Cannot rehire without a new code.'})

        old_code = str(employee.employee_code or '').strip()
        if clean_new_code.lower() == old_code.lower():
            raise ValidationError({'new_employee_code': f"Employee cannot be reactivated with previous code '{old_code}'. A NEW distinct employee code is required."})

        # Ensure new code is not duplicate in company
        dup_emp = Employee.objects.filter(
            company=employee.company,
            is_deleted=False
        ).filter(
            Q(employee_code__iexact=clean_new_code) | Q(previous_employee_code__iexact=clean_new_code)
        ).exclude(pk=employee.pk).first()

        if dup_emp:
            existing_name = dup_emp.full_name or f"{dup_emp.first_name} {dup_emp.last_name or ''}".strip()
            raise ValidationError({'new_employee_code': f"Employee code '{clean_new_code}' is already assigned to {existing_name} ({dup_emp.employee_code})."})

        d = rehire_date or date.today()
        old_status = employee.employment_status

        with transaction.atomic():
            employee.previous_employee_code = old_code
            employee.employee_code = clean_new_code
            employee.employment_status = 'ACTIVE'
            employee.is_active = True
            employee.rehire_date = d

            if designation:
                if str(designation.company_id) != str(employee.company_id):
                    raise ValidationError({'designation': 'Designation must belong to the same company.'})
                employee.designation = designation

            if department:
                if str(department.company_id) != str(employee.company_id):
                    raise ValidationError({'department': 'Department must belong to the same company.'})
                employee.department = department

            if classification:
                if classification not in ['DIRECT', 'INDIRECT']:
                    raise ValidationError({'classification': "Classification must be 'DIRECT' or 'INDIRECT'."})
                employee.classification = classification

            employee._skip_history_log = True
            employee.save()

            # Provision new compensation assignment if salary details supplied
            new_assign = None
            if base_salary is not None:
                new_assign, _ = cls.revise_salary(
                    employee=employee,
                    base_salary=base_salary,
                    effective_date=d,
                    daily_rate=daily_rate,
                    single_ot_rate=single_ot_rate,
                    double_ot_rate=double_ot_rate,
                    currency=currency,
                    salary_structure=salary_structure,
                    reason=f"Rehire compensation package effective {d}",
                    approved_by=approved_by,
                    user=user,
                    notes=notes or f"Rehired compensation on {d}"
                )

            summary = notes or f"Employee rehired into active duty on {d} with NEW code {clean_new_code} (Old: {old_code}) as {employee.designation.name if employee.designation else 'Guard'} ({employee.classification})"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.REHIRE,
                effective_date=d,
                old_value=f"Separated ({old_status}) [Old Code: {old_code}]",
                new_value=f"Active - Code: {clean_new_code} - {employee.designation.name if employee.designation else ''} ({employee.classification})",
                reason='Rehire',
                notes=summary,
                approved_by=approved_by,
                changed_by=user,
                metadata={
                    'rehire_date': str(d),
                    'previous_status': old_status,
                    'old_employee_code': old_code,
                    'new_employee_code': clean_new_code,
                    'designation_id': str(employee.designation_id) if employee.designation_id else None,
                    'department_id': str(employee.department_id) if employee.department_id else None,
                    'classification': employee.classification,
                    'has_new_salary': new_assign is not None,
                }
            )

            return employee, new_assign, history

    @classmethod
    def report_osl(
        cls,
        employee: Employee,
        reported_by_department: str = 'HR',
        effective_date: date = None,
        reason: str = '',
        notes: str = '',
        user=None,
    ) -> tuple:
        """
        Reports employee as OSL (Overstayed Leave / Absentee / Bhag gaya).
        Can be initiated by HR or Operations.
        Sets employment_status -> 'OSL' while keeping is_active = True during review.
        Creates/updates JumpRecord in active jump status.
        """
        if employee.employment_status in ['RESIGNED', 'TERMINATED']:
            raise ValidationError({'employment_status': f"Cannot mark separated employee ({employee.employment_status}) as OSL."})

        d = effective_date or date.today()
        old_status = employee.employment_status

        with transaction.atomic():
            employee.employment_status = 'OSL'
            employee._skip_history_log = True
            employee._skip_osl_notif = True
            employee.save(update_fields=['employment_status', 'updated_at'])

            # Create or update JumpRecord
            from hrm.models import JumpRecord, JumpRecordStatus
            jump_rec, created = JumpRecord.objects.get_or_create(
                company=employee.company,
                employee=employee,
                status=JumpRecordStatus.ACTIVE_JUMP,
                defaults={
                    'absent_since': d,
                    'consecutive_absent_days': 1,
                    'reason': reason or f"Reported as OSL by {reported_by_department}",
                    'reported_by_department': reported_by_department,
                    'reported_by': user,
                }
            )
            if not created:
                jump_rec.absent_since = d
                jump_rec.reported_by_department = reported_by_department
                jump_rec.reported_by = user
                jump_rec.reason = reason or f"Reported as OSL by {reported_by_department}"
                jump_rec._skip_osl_notif = True
                jump_rec.save(update_fields=['absent_since', 'reported_by_department', 'reported_by', 'reason', 'updated_at'])

            summary = notes or f"Employee reported as OSL by {reported_by_department}. Reason: {reason or 'Unexcused absence'}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.OSL_REPORTED,
                effective_date=d,
                old_value=old_status,
                new_value='OSL',
                reason=reason,
                notes=summary,
                approved_by=None,
                changed_by=user,
                metadata={
                    'reported_by_department': reported_by_department,
                    'jump_record_id': str(jump_rec.id),
                    'previous_status': old_status,
                }
            )

            def _send_osl_reported_notif():
                try:
                    from notifications.services import notify_module
                    full_name = f"{employee.first_name} {employee.last_name}".strip()
                    code = getattr(employee, 'display_code', None) or employee.employee_code or 'EMP'
                    actor_name = (user.get_full_name() or user.username) if user else reported_by_department
                    rsn = reason or 'Absent from assigned post without notice'
                    notify_module(
                        company=employee.company,
                        module='HR',
                        title=f"OSL Request from {reported_by_department}: {full_name} ({code})",
                        message=f"{actor_name} ({reported_by_department}) reported {full_name} ({code}) as OSL effective {d}. Reason: {rsn}. Please review & Confirm or Cancel.",
                        severity='WARNING',
                        action_url=f"/team?tab=EMPLOYEES&filter=OSL&search={code}",
                        metadata={'employee_id': str(employee.id), 'code': code, 'jump_record_id': str(jump_rec.id), 'event': 'OSL_REPORTED'},
                        source_id=f"hr_osl_rep_{employee.id}_{jump_rec.id}_{d}",
                    )
                    notify_module(
                        company=employee.company,
                        module='OPERATIONS',
                        title=f"OSL Reported: {full_name} ({code})",
                        message=f"Guard {full_name} ({code}) marked OSL by {reported_by_department} effective {d}. Awaiting HR review.",
                        severity='WARNING',
                        action_url=f"/employee-info?filter=OSL&search={code}",
                        metadata={'employee_id': str(employee.id), 'code': code, 'jump_record_id': str(jump_rec.id), 'event': 'OSL_REPORTED'},
                        source_id=f"op_osl_rep_{employee.id}_{jump_rec.id}_{d}",
                    )
                except Exception:
                    pass

            transaction.on_commit(_send_osl_reported_notif)
            return jump_rec, history

    @classmethod
    def cancel_osl(
        cls,
        employee: Employee,
        user=None,
        reason: str = '',
        notes: str = '',
    ) -> tuple:
        """
        HR cancels OSL (e.g. guard returned or reported in error).
        Restores employment_status -> 'ACTIVE', is_active = True.
        Resolves JumpRecord as CANCELLED with no penalty.
        """
        if employee.employment_status not in ('OSL', 'JUMP'):
            raise ValidationError({'employment_status': f"Employee is not currently in OSL status (current: {employee.employment_status})."})

        d = date.today()
        old_status = employee.employment_status

        with transaction.atomic():
            if old_status == 'JUMP':
                try:
                    from operations.services.attendance_service import restore_employee_from_jump
                    restore_employee_from_jump(
                        company=employee.company,
                        employee_id=employee.id,
                        user=user,
                        restore_date=d,
                        notes=reason or notes or 'OSL cancelled by HR: guard returned / reported in error'
                    )
                    employee.refresh_from_db()
                except Exception:
                    employee.employment_status = 'ACTIVE'
                    employee.is_active = True
                    employee._skip_history_log = True
                    employee.save(update_fields=['employment_status', 'is_active', 'updated_at'])
            else:
                employee.employment_status = 'ACTIVE'
                employee.is_active = True
                employee._skip_history_log = True
                employee._skip_osl_notif = True
                employee.save(update_fields=['employment_status', 'is_active', 'updated_at'])

            from hrm.models import JumpRecord, JumpRecordStatus
            active_jumps = JumpRecord.objects.filter(
                company=employee.company,
                employee=employee,
                status__in=[JumpRecordStatus.ACTIVE_JUMP, JumpRecordStatus.OSL_PENDING]
            )
            for j in active_jumps:
                j.status = JumpRecordStatus.RESTORED
                j.resolution_type = 'CANCELLED'
                j.resolved_at = timezone.now()
                j.resolved_by = user
                j.resolution_notes = reason or notes or 'OSL cancelled by HR: guard returned / reported in error'
                j._skip_osl_notif = True
                j.save(update_fields=['status', 'resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

            summary = notes or f"OSL cancelled by HR. Guard restored to ACTIVE duty without penalty. Reason: {reason or 'Returned / mistake'}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.OSL_CANCELLED,
                effective_date=d,
                old_value=old_status,
                new_value='ACTIVE',
                reason=reason,
                notes=summary,
                approved_by=user,
                changed_by=user,
                metadata={
                    'cancelled_by': user.get_full_name() if user else None,
                }
            )

            def _send_osl_cancelled_notif():
                try:
                    from notifications.services import notify_module
                    full_name = f"{employee.first_name} {employee.last_name}".strip()
                    code = getattr(employee, 'display_code', None) or employee.employee_code or 'EMP'
                    for mod, url in (('HR', f"/team?tab=EMPLOYEES&search={code}"), ('OPERATIONS', f"/employee-info?search={code}")):
                        notify_module(
                            company=employee.company,
                            module=mod,
                            title=f"OSL Cancelled (Restored ACTIVE): {full_name} ({code})",
                            message=f"HR cancelled OSL for {full_name} ({code}). Guard restored to ACTIVE duty. Reason: {reason or 'Returned / reported in error'}.",
                            severity='SUCCESS',
                            action_url=url,
                            metadata={'employee_id': str(employee.id), 'code': code, 'event': 'OSL_CANCELLED'},
                        )
                except Exception:
                    pass

            transaction.on_commit(_send_osl_cancelled_notif)
            return employee, history

    @classmethod
    def confirm_osl(
        cls,
        employee: Employee,
        effective_date: date = None,
        user=None,
        reason: str = '',
        notes: str = '',
    ) -> tuple:
        """
        HR confirms OSL (absconded / bhag gaya).
        - Sets employment_status -> 'OSL_CONFIRMED', is_active = False.
        - Automatically relieves any active deployments + future unfrozen duties.
        - Automatically places all remaining unpaid & confirmation-month salaries on HOLD in Finance.
        - Resolves JumpRecord as OSL_CONFIRMED.
        """
        if employee.employment_status not in ('OSL', 'JUMP'):
            raise ValidationError({'employment_status': f"Employee must be in pending OSL status to confirm (current: {employee.employment_status})."})

        d = effective_date or date.today()
        old_status = employee.employment_status
        hold_reason = f"Confirmed OSL: {reason or 'Employee absconded / bhag gaya'}"

        with transaction.atomic():
            # 1. Automatically undeploy active site deployments
            undeployed_count = cls._auto_undeploy_employee(
                employee=employee,
                effective_date=d,
                relief_reason=hold_reason,
                user=user,
            )

            # 2. Update employee
            employee.employment_status = 'OSL_CONFIRMED'
            employee.is_active = False
            employee._skip_history_log = True
            employee._skip_osl_notif = True
            employee.save(update_fields=['employment_status', 'is_active', 'updated_at'])

            # 3. Automatically put remaining & OSL-confirmation month salaries on Hold in Finance
            from finance.services.salary_hold_service import SalaryHoldService
            held_records = SalaryHoldService.hold_remaining_and_current_salaries(
                company=employee.company,
                employee=employee,
                effective_date=d,
                reason=hold_reason,
                user=user,
            )

            # 4. Resolve JumpRecord
            from hrm.models import JumpRecord, JumpRecordStatus
            active_jumps = JumpRecord.objects.filter(
                company=employee.company,
                employee=employee,
                status__in=[JumpRecordStatus.ACTIVE_JUMP, JumpRecordStatus.OSL_PENDING]
            )
            for j in active_jumps:
                j.status = JumpRecordStatus.TERMINATED
                j.resolution_type = 'OSL_CONFIRMED'
                j.resolved_at = timezone.now()
                j.resolved_by = user
                j.resolution_notes = reason or notes or 'OSL confirmed by HR: guard absconded'
                j._skip_osl_notif = True
                j.save(update_fields=['status', 'resolution_type', 'resolved_at', 'resolved_by', 'resolution_notes', 'updated_at'])

            summary = notes or f"OSL confirmed by HR. Employee marked inactive (absconded). Auto-undeployed ({undeployed_count} site(s)) and placed {len(held_records)} salary month(s) on Hold. Reason: {reason or 'Absconded'}"
            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type=LifecycleEventType.OSL_CONFIRMED,
                effective_date=d,
                old_value=old_status,
                new_value='OSL_CONFIRMED',
                reason=reason,
                notes=summary,
                approved_by=user,
                changed_by=user,
                metadata={
                    'confirmed_by': user.get_full_name() if user else None,
                    'auto_undeployed_count': undeployed_count,
                    'held_months': [h.get('billing_month') for h in held_records],
                }
            )

            def _send_osl_confirmed_notif():
                try:
                    from notifications.services import notify_module
                    full_name = f"{employee.first_name} {employee.last_name}".strip()
                    code = getattr(employee, 'display_code', None) or employee.employee_code or 'EMP'
                    msg = f"OSL confirmed for {full_name} ({code}). Auto-undeployed from {undeployed_count} site(s); {len(held_records)} salary month(s) placed on HOLD."
                    for mod, url in (
                        ('HR', f"/team?tab=EMPLOYEES&search={code}"),
                        ('OPERATIONS', f"/employee-info?search={code}"),
                        ('FINANCE', '/accounting?tab=payroll'),
                    ):
                        notify_module(
                            company=employee.company,
                            module=mod,
                            title=f"OSL Confirmed: {full_name} ({code})",
                            message=msg,
                            severity='CRITICAL',
                            action_url=url,
                            metadata={'employee_id': str(employee.id), 'code': code, 'event': 'OSL_CONFIRMED'},
                        )
                except Exception:
                    pass

            transaction.on_commit(_send_osl_confirmed_notif)
            return employee, history

    @classmethod
    def delist_from_blacklist(
        cls,
        blacklist_entry,
        user=None,
        removal_reason: str = '',
    ):
        """
        Removes an individual from the Enterprise Blacklist (delist / whitelist).
        Restricted to privileged roles.
        Allows subsequent rehire with a mandatory NEW employee code.
        """
        if not blacklist_entry.is_active_blacklist:
            raise ValidationError({'blacklist': 'This record is already delisted from the blacklist.'})

        if not str(removal_reason or '').strip():
            raise ValidationError({'removal_reason': 'A detailed reason for removing from the blacklist is required.'})

        with transaction.atomic():
            blacklist_entry.is_active_blacklist = False
            blacklist_entry.removed_at = timezone.now()
            blacklist_entry.removed_by = user
            blacklist_entry.removal_reason = removal_reason
            blacklist_entry.save(update_fields=['is_active_blacklist', 'removed_at', 'removed_by', 'removal_reason', 'updated_at'])

            if blacklist_entry.employee:
                summary = f"Delisted from enterprise Blacklist by {user.get_full_name() if user else 'Executive'}. Reason: {removal_reason}"
                EmploymentHistory.objects.create(
                    company=blacklist_entry.company,
                    employee=blacklist_entry.employee,
                    event_type=LifecycleEventType.DELIST_BLACKLIST,
                    effective_date=date.today(),
                    old_value='BLACKLISTED',
                    new_value='DELISTED (Eligible for Rehire)',
                    reason=removal_reason,
                    notes=summary,
                    approved_by=user,
                    changed_by=user,
                    metadata={
                        'blacklist_id': str(blacklist_entry.id),
                        'removal_reason': removal_reason,
                    }
                )
        return blacklist_entry

    @classmethod
    def get_unified_timeline(cls, employee: Employee) -> list[dict]:
        """
        Compiles a comprehensive chronological timeline of the employee's entire lifecycle
        by aggregating source records:
        - EmploymentHistory (JOIN, PROMOTION, TRANSFER, RELIEF, SALARY, SUSPENSION, REINSTATEMENT, RESIGNATION, TERMINATION, REHIRE)
        - Deployments (Site start & relief facts)
        - JumpRecords (Absence alert triggers & restorations)
        - SalaryAssignments (Historical compensation tiers)
        """
        timeline = []

        # 1. Employment History Logs
        hist_qs = EmploymentHistory.objects.filter(
            company=employee.company,
            employee=employee,
            is_deleted=False
        ).select_related('changed_by', 'approved_by')

        for h in hist_qs:
            actor = h.approved_by.get_full_name() if h.approved_by else (h.changed_by.get_full_name() if h.changed_by else None)
            # Prioritize employee's actual hire_date/joining_date over system upload timestamps
            event_date = h.effective_date
            if h.event_type in ['JOINING', 'JOIN', LifecycleEventType.JOIN] and employee.hire_date:
                event_date = employee.hire_date
            elif not event_date:
                event_date = h.created_at.date()

            ts = f"{event_date}T00:00:00" if (h.event_type in ['JOINING', 'JOIN', LifecycleEventType.JOIN] and employee.hire_date) else h.created_at.isoformat()
            timeline.append({
                'id': f"hist_{h.id}",
                'source_type': 'EMPLOYMENT_HISTORY',
                'source_id': str(h.id),
                'event_type': h.event_type,
                'date': str(event_date),
                'timestamp': ts,
                'title': cls._format_history_title(h),
                'description': h.notes or h.reason or '',
                'reason': h.reason,
                'old_value': h.old_value,
                'new_value': h.new_value,
                'actor': actor,
                'metadata': h.metadata or {},
            })

        # 2. Deployments (if not already captured as a history event)
        from operations.models import Deployment
        deps = Deployment.objects.filter(
            company=employee.company,
            employee=employee,
            is_deleted=False
        ).select_related('site', 'post', 'service_contract', 'assigned_by', 'relieved_by')

        for d in deps:
            site_title = d.site.name if d.site else 'Site'
            post_title = f" - {d.post.post_name}" if (d.post and hasattr(d.post, 'post_name')) else ''
            
            # Start of deployment
            timeline.append({
                'id': f"dep_start_{d.id}",
                'source_type': 'DEPLOYMENT',
                'source_id': str(d.id),
                'event_type': 'DEPLOYMENT_START',
                'date': str(d.start_date),
                'timestamp': d.created_at.isoformat(),
                'title': f"Deployed to {site_title}{post_title}",
                'description': f"Assignment Type: {d.assignment_type}. {d.notes or ''}".strip(),
                'reason': '',
                'old_value': '',
                'new_value': f"{site_title}{post_title}",
                'actor': d.assigned_by.get_full_name() if d.assigned_by else None,
                'metadata': {
                    'deployment_id': str(d.id),
                    'site_id': str(d.site_id),
                    'status': d.status,
                    'assignment_type': d.assignment_type,
                }
            })

            # Relief of deployment (if relieved)
            if d.status == 'RELIEVED' and d.relieved_date:
                timeline.append({
                    'id': f"dep_relief_{d.id}",
                    'source_type': 'DEPLOYMENT',
                    'source_id': str(d.id),
                    'event_type': 'DEPLOYMENT_RELIEF',
                    'date': str(d.relieved_date),
                    'timestamp': d.updated_at.isoformat(),
                    'title': f"Relieved from {site_title}{post_title}",
                    'description': f"Relief Reason: {d.relief_reason or 'None'}",
                    'reason': d.relief_reason,
                    'old_value': f"{site_title}{post_title}",
                    'new_value': 'Relieved',
                    'actor': d.relieved_by.get_full_name() if d.relieved_by else None,
                    'metadata': {
                        'deployment_id': str(d.id),
                        'site_id': str(d.site_id),
                        'relief_reason': d.relief_reason,
                    }
                })

        # 3. Jump Records
        jumps = JumpRecord.objects.filter(
            company=employee.company,
            employee=employee,
            is_deleted=False
        ).select_related('reinstated_by', 'resolved_by')

        for j in jumps:
            timeline.append({
                'id': f"jump_trigger_{j.id}",
                'source_type': 'JUMP_RECORD',
                'source_id': str(j.id),
                'event_type': 'JUMP_TRIGGERED',
                'date': str(j.absent_since),
                'timestamp': j.jump_triggered_at.isoformat(),
                'title': f"JUMP Triggered ({j.consecutive_absent_days} consecutive unexcused absences)",
                'description': j.reason or '7 consecutive absent days detected',
                'reason': j.reason,
                'old_value': 'ACTIVE',
                'new_value': 'JUMP',
                'actor': 'System Automated S-5D',
                'metadata': {
                    'jump_id': str(j.id),
                    'status': j.status,
                    'consecutive_absent_days': j.consecutive_absent_days,
                }
            })

        # Ensure a JOINING event exists if employee has an actual hire_date
        has_join_event = any(item['event_type'] in ['JOINING', 'JOIN', LifecycleEventType.JOIN] for item in timeline)
        if not has_join_event and employee.hire_date:
            timeline.append({
                'id': f"emp_join_{employee.id}",
                'source_type': 'EMPLOYEE_MASTER',
                'source_id': str(employee.id),
                'event_type': 'JOINING',
                'date': str(employee.hire_date),
                'timestamp': f"{employee.hire_date}T00:00:00",
                'title': 'Joined Organization',
                'description': f"Employee enrolled with status {employee.employment_status} and code {employee.employee_code}",
                'reason': '',
                'old_value': '',
                'new_value': employee.employment_status,
                'actor': None,
                'metadata': {},
            })

        # Sort chronological descending (by date, then by timestamp)
        timeline.sort(key=lambda x: (x['date'], x['timestamp']), reverse=True)
        return timeline

    @classmethod
    def _format_history_title(cls, h: EmploymentHistory) -> str:
        etype = h.event_type
        if etype in [LifecycleEventType.PROMOTION, 'PROMOTION']:
            return f"Promoted: {h.new_value}"
        elif etype in [LifecycleEventType.DESIGNATION_CHANGE, 'DESIGNATION_CHANGE']:
            return f"Designation Changed: {h.new_value}"
        elif etype in [LifecycleEventType.DEPARTMENT_CHANGE, 'DEPARTMENT_CHANGE']:
            return f"Department Changed: {h.new_value}"
        elif etype in [LifecycleEventType.CLASSIFICATION_CHANGE, 'CLASSIFICATION_CHANGE']:
            return f"Classification Changed: {h.new_value}"
        elif etype in [LifecycleEventType.SALARY_REVISION, 'SALARY_REVISION', 'SALARY_CHANGE']:
            return "Compensation Revised"
        elif etype in [LifecycleEventType.TRANSFER, 'TRANSFER']:
            return f"Transferred: {h.new_value}"
        elif etype in [LifecycleEventType.RELIEF, 'RELIEF']:
            return f"Relieved: {h.old_value}"
        elif etype in [LifecycleEventType.SUSPENSION, 'SUSPENSION']:
            return "Suspended from Active Duty"
        elif etype in [LifecycleEventType.REINSTATEMENT, 'REINSTATEMENT']:
            return "Reinstated to Active Duty"
        elif etype in [LifecycleEventType.RESIGNATION, 'RESIGNATION']:
            return "Resignation / Separation"
        elif etype in [LifecycleEventType.TERMINATION, 'TERMINATION']:
            return "Employment Terminated"
        elif etype in [LifecycleEventType.JUMP_OUTCOME, 'JUMP_OUTCOME']:
            return f"JUMP Outcome: {h.new_value}"
        elif etype in [LifecycleEventType.REHIRE, 'REHIRE']:
            return "Rehired into Active Employment"
        elif etype in [LifecycleEventType.OSL_REPORTED, 'OSL_REPORTED']:
            return "Reported as OSL (Absentee / Bhag gaya)"
        elif etype in [LifecycleEventType.OSL_CONFIRMED, 'OSL_CONFIRMED']:
            return "OSL Confirmed (Absconded / Inactive)"
        elif etype in [LifecycleEventType.OSL_CANCELLED, 'OSL_CANCELLED']:
            return "OSL Cancelled (Restored to Active)"
        elif etype in [LifecycleEventType.DELIST_BLACKLIST, 'DELIST_BLACKLIST']:
            return "Delisted from Blacklist" 
        elif etype in ['FULL_AND_FINAL']:
            return "Full & Final Settlement (Discharged)"
        elif etype in ['FULL_AND_FINAL_UNDONE']:
            return "Full & Final Settlement Undone (Reversed)"
        elif etype in [LifecycleEventType.CONFIRMATION, 'CONFIRMATION']:
            return "Employment Confirmed"
        elif etype in [LifecycleEventType.JOIN, 'JOIN', 'JOINING']:
            return "Joined Organization"
        return f"Lifecycle Event: {etype}"

    @classmethod
    def get_full_and_final_status(cls, employee: Employee, date_of_discharge: date = None) -> dict:
        import calendar
        from decimal import Decimal, ROUND_HALF_UP
        from finance.services.salary_hold_service import SalaryHoldService
        from finance.services.salary_sheet_service import SalarySheetService, _round_pkr
        from finance.models import (
            SalarySheetLine, EmployeeAdvance, AdvanceStatus, AdvanceSheetLine, MonthlyPayrollDraftInput
        )
        from operations.models import (
            Deployment, DailyDutyPay, DutyType, PayrollAddition, PayrollAdditionFrequency,
            PayrollDeduction, PayrollDeductionType, PayrollDeductionFrequency
        )
        from hrm.models import FullAndFinalSettlement, OvertimeRecord, OvertimeStatus, OvertimeType, CompanyPayrollPolicy

        def _q2(val):
            return Decimal(str(val or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        d = date_of_discharge or employee.last_working_date or employee.termination_date or employee.resignation_date or date.today()
        holds = SalaryHoldService.get_active_holds(employee.company, employee_id=str(employee.id))
        crm_rules = SalarySheetService.get_crm_costing_rules(employee.company)
        loc_by_key, loc_by_name = SalarySheetService._build_location_lookup(employee.company)
        policy = CompanyPayrollPolicy.objects.filter(company=employee.company, is_active=True).first()

        # Most recent/active deployment for Location & rate fallback
        last_dep = Deployment.objects.filter(
            company=employee.company, employee=employee, is_deleted=False
        ).select_related('site').order_by('-status', '-start_date').first()
        location_obj = last_dep.site if (last_dep and last_dep.site) else None
        location_name = location_obj.name if location_obj else ''
        location_code = getattr(location_obj, 'code', '') or (str(location_obj.id)[:6].upper() if location_obj else '')

        # Rate salary lookup
        curr_assign = EmployeeSalaryAssignment.objects.filter(
            company=employee.company, employee=employee, is_deleted=False
        ).order_by('-status', '-effective_from').first()
        rate_salary = _q2(curr_assign.base_salary) if (curr_assign and curr_assign.base_salary) else Decimal('0.00')
        if rate_salary <= 0 and last_dep and getattr(last_dep, 'location_monthly_salary', None):
            rate_salary = _q2(last_dep.location_monthly_salary)

        # Already completed settlement in current stint?
        fnf_qs = FullAndFinalSettlement.objects.filter(
            company=employee.company, employee=employee, status='COMPLETED', is_deleted=False
        ).order_by('-created_at')
        if employee.rehire_date:
            fnf_qs = fnf_qs.filter(date_of_discharge__gte=employee.rehire_date)
        existing_fnf = fnf_qs.first()
        already_discharged = bool(existing_fnf) or employee.employment_status == 'DISCHARGED'

        # Load ALL SalarySheetLines (across all months) to detect custom date ranges cleanly
        discharge_ym = d.strftime('%Y-%m')
        emp_id_str = str(employee.id)
        all_emp_sheet_lines = list(
            SalarySheetLine.objects.filter(
                company=employee.company, employee=employee, is_deleted=False,
                salary_sheet__is_deleted=False,
            ).select_related('salary_sheet', 'primary_site')
        )

        def _line_effective_range(ln):
            sh = ln.salary_sheet
            snap = sh.crm_rules_snapshot if (sh and isinstance(sh.crm_rules_snapshot, dict)) else {}
            c_map = snap.get('custom_date_ranges') if isinstance(snap.get('custom_date_ranges'), dict) else {}
            c_meta = c_map.get(emp_id_str) if isinstance(c_map.get(emp_id_str), dict) else None
            if c_meta and c_meta.get('start') and c_meta.get('end'):
                try:
                    return (
                        date.fromisoformat(str(c_meta['start'])[:10]),
                        date.fromisoformat(str(c_meta['end'])[:10]),
                        True,
                    )
                except Exception:
                    pass
            return (sh.period_start if sh else None, sh.period_end if sh else None, False)

        has_any_custom_range = any(_line_effective_range(ln)[2] for ln in all_emp_sheet_lines)

        paid_date_ranges = []
        paid_sheet_months = set()
        unpaid_lines = []
        for ln in all_emp_sheet_lines:
            bm_ln = ln.salary_sheet.month if ln.salary_sheet else ''
            r_start, r_end, _is_cust = _line_effective_range(ln)
            is_paid_ln = (ln.payment_status == 'PAID') or bool(getattr(ln, 'is_fnf_settled', False))
            if is_paid_ln:
                if bm_ln:
                    paid_sheet_months.add(bm_ln)
                if r_start and r_end:
                    paid_date_ranges.append((r_start, r_end))
            else:
                if has_any_custom_range:
                    if r_start and r_start <= d:
                        unpaid_lines.append(ln)
                else:
                    if bm_ln and bm_ln <= discharge_ym:
                        unpaid_lines.append(ln)

        def _date_in_ranges(dt_val, rng_list):
            if not dt_val or not rng_list:
                return False
            return any(rs <= dt_val <= re for rs, re in rng_list)

        def _ranges_overlap(a_s, a_e, b_s, b_e):
            return a_s <= b_e and b_s <= a_e

        # Check worked DailyDutyPay entries AFTER date_of_discharge for notification + exclusion
        OT_STATUSES = {'OVERTIME', 'O', 'OVERTIME_DOZING', 'OD'}
        PRESENT_PLUS_OT = {'PO', 'POD', 'WP', 'WORKED_WEEKLY_OFF', 'WORKED_OFF', 'GAZETTED_G1', 'G1'}
        GAZETTED_G2_STATUSES = {'GAZETTED_G2', 'G2'}
        HALF_STATUSES = {'HALF_DAY', 'HD'}
        ABSENT_STATUSES = {'ABSENT', 'A', 'UNPAID_LEAVE', 'L', 'LEAVE'}

        post_dp_rows = list(
            DailyDutyPay.objects.filter(
                company=employee.company, employee=employee, is_deleted=False, duty_date__gt=d
            ).exclude(attendance_status__in=list(ABSENT_STATUSES)).order_by('duty_date')
        )
        post_months_map = {}
        post_days_count = Decimal('0.00')
        post_total_amt = Decimal('0.00')
        post_latest_dt = None
        for pdp in post_dp_rows:
            pm = pdp.duty_date.strftime('%Y-%m')
            att_p = str(pdp.attendance_status or '').upper().strip()
            d_inc = Decimal('0.50') if att_p in HALF_STATUSES else (Decimal('0.00') if (str(pdp.duty_type or '').upper() == 'OVERTIME' or att_p in OT_STATUSES) else Decimal('1.00'))
            p_amt = _q2(pdp.payable_amount)
            post_days_count += d_inc
            post_total_amt += p_amt
            post_latest_dt = pdp.duty_date
            ent = post_months_map.setdefault(pm, {'month': pm, 'days': Decimal('0.00'), 'amount': Decimal('0.00'), 'max_date': pdp.duty_date.isoformat()})
            ent['days'] += d_inc
            ent['amount'] += p_amt
            ent['max_date'] = pdp.duty_date.isoformat()

        has_post_discharge = bool(post_dp_rows and (post_days_count > 0 or post_total_amt > 0))
        post_discharge_warning = {
            'has_post_discharge_days': has_post_discharge,
            'days_count': float(post_days_count),
            'total_amount': float(post_total_amt),
            'latest_date': post_latest_dt.isoformat() if post_latest_dt else None,
            'months': [
                {'month': v['month'], 'days': float(v['days']), 'amount': float(v['amount']), 'max_date': v['max_date']}
                for v in post_months_map.values()
            ],
            'message': (
                f"Employee has {float(post_days_count):g} worked day(s) (PKR {float(post_total_amt):,.2f}) after Discharge Date {d.isoformat()} "
                f"(through {post_latest_dt.isoformat()}). Post-discharge days are excluded from this Full & Final settlement and remain unpaid."
                if has_post_discharge else ''
            ),
        }

        unpaid_lines_by_month = {}
        covered_unpaid_ranges = []
        included_unpaid_sheet_line_ids = []
        if has_any_custom_range:
            for ln in unpaid_lines:
                bm_ln = ln.salary_sheet.month if ln.salary_sheet else ''
                r_start, r_end, _is_cust = _line_effective_range(ln)
                if not bm_ln or not r_start or not r_end:
                    continue
                # Include verbatim ONLY if the line's full effective range ends on/before discharge
                # date AND does not overlap any already-PAID range. Otherwise DailyDutyPay calculates
                # strictly the uncovered unpaid dates <= d.
                if r_end <= d and not any(_ranges_overlap(r_start, r_end, ps, pe) for ps, pe in paid_date_ranges):
                    unpaid_lines_by_month[bm_ln] = ln
                    covered_unpaid_ranges.append((r_start, r_end))
                    included_unpaid_sheet_line_ids.append(str(ln.id))
        else:
            for ln in unpaid_lines:
                bm_ln = ln.salary_sheet.month if ln.salary_sheet else ''
                if not bm_ln:
                    continue
                # If discharge-month SalarySheet includes post-discharge attendance, exclude full-month sheet line
                # and fall back to DailyDutyPay(duty_date <= d) so post-discharge days are not paid.
                if bm_ln == discharge_ym and bm_ln in post_months_map:
                    continue
                unpaid_lines_by_month[bm_ln] = ln
                included_unpaid_sheet_line_ids.append(str(ln.id))

        if rate_salary <= 0 and (unpaid_lines or all_emp_sheet_lines):
            src_ln = unpaid_lines[0] if unpaid_lines else all_emp_sheet_lines[0]
            rate_salary = _q2(src_ln.basic_salary or src_ln.total_salary)

        # Duty days from DailyDutyPay up to date_of_discharge for any unpaid month/date
        dp_months = set()
        uncovered_dp_by_month = {}
        if has_any_custom_range:
            all_excl_ranges = paid_date_ranges + covered_unpaid_ranges
            for dp_obj in DailyDutyPay.objects.filter(
                company=employee.company, employee=employee, is_deleted=False, duty_date__lte=d
            ).select_related('site').order_by('duty_date'):
                if _date_in_ranges(dp_obj.duty_date, all_excl_ranges):
                    continue
                m_str = dp_obj.duty_date.strftime('%Y-%m')
                dp_months.add(m_str)
                uncovered_dp_by_month.setdefault(m_str, []).append(dp_obj)
            for m_str in unpaid_lines_by_month.keys():
                dp_months.add(m_str)
        else:
            for dt in DailyDutyPay.objects.filter(
                company=employee.company, employee=employee, is_deleted=False, duty_date__lte=d
            ).dates('duty_date', 'month'):
                m_str = dt.strftime('%Y-%m')
                if m_str not in paid_sheet_months:
                    dp_months.add(m_str)
            for m_str in unpaid_lines_by_month.keys():
                if m_str not in paid_sheet_months:
                    dp_months.add(m_str)

        present_days_total = Decimal('0.00')
        calculated_salary_total = Decimal('0.00')
        ot_hours_total = Decimal('0.00')
        ot_shifts_total = Decimal('0.00')
        ot_amount_total = Decimal('0.00')
        total_additions = Decimal('0.00')
        penalty_total = Decimal('0.00')
        mess_total = Decimal('0.00')
        eobi_total = Decimal('0.00')
        admin_total = Decimal('0.00')
        insurance_total = Decimal('0.00')
        doc_charges_total = Decimal('0.00')
        other_ded_total = Decimal('0.00')
        sheet_adv_total = Decimal('0.00')
        explicit_adv_total = Decimal('0.00')
        unpaid_months_breakdown = []

        OT_STATUSES = {'OVERTIME', 'O', 'OVERTIME_DOZING', 'OD'}
        PRESENT_PLUS_OT = {'PO', 'POD', 'WP', 'WORKED_WEEKLY_OFF', 'WORKED_OFF', 'GAZETTED_G1', 'G1'}
        GAZETTED_G2_STATUSES = {'GAZETTED_G2', 'G2'}
        HALF_STATUSES = {'HALF_DAY', 'HD'}
        ABSENT_STATUSES = {'ABSENT', 'A', 'UNPAID_LEAVE', 'L', 'LEAVE'}

        for bm in sorted(dp_months):
            ln = unpaid_lines_by_month.get(bm)
            if ln:
                part_paid_d = _q2(getattr(ln, 'partial_paid_days', 0) or 0)
                part_paid_a = _q2(getattr(ln, 'partial_paid_amount', 0) or 0)
                p_days = max(Decimal('0.00'), _q2(ln.paid_shifts) - part_paid_d)
                calc_sal = max(Decimal('0.00'), _q2(ln.prorated_salary) - part_paid_a)
                ot_sh = _q2(ln.overtime_shifts)
                ot_hrs = _q2(ot_sh * Decimal('8'))
                ot_amt = _q2(ln.overtime_payable)
                food_alw = _q2(ln.food_allowance)
                eobi_m = _q2(ln.eobi_amount)
                adm_m = _q2(ln.admin_charges)
                fine_m = _q2(ln.fine_amount)
                ins_m = _q2(ln.insurance_amount)
                doc_m = _q2(ln.doc_charges)
                oth_m = _q2(ln.other_deductions)
                adv_m = _q2(ln.advance_amount)
                if not location_name and ln.locations_text:
                    location_name = ln.locations_text.split('(')[0].strip()
                if not location_obj and ln.primary_site:
                    location_obj = ln.primary_site
                present_days_total += p_days
                calculated_salary_total += calc_sal
                ot_shifts_total += ot_sh
                ot_hours_total += ot_hrs
                ot_amount_total += ot_amt
                total_additions += food_alw
                penalty_total += fine_m
                eobi_total += eobi_m
                admin_total += adm_m
                insurance_total += ins_m
                doc_charges_total += doc_m
                other_ded_total += oth_m
                sheet_adv_total += adv_m
                rem_net_ln = max(Decimal('0.00'), _q2(ln.net_salary_payable) - part_paid_a)
                ln_rs, ln_re, ln_is_cust = _line_effective_range(ln)
                unpaid_months_breakdown.append({
                    'month': bm,
                    'source': 'SALARY_SHEET',
                    'period_start': ln_rs.isoformat() if ln_rs else None,
                    'period_end': ln_re.isoformat() if ln_re else None,
                    'is_custom_date_range': ln_is_cust,
                    'present_days': float(p_days),
                    'salary': float(calc_sal),
                    'ot_amount': float(ot_amt),
                    'additions': float(food_alw),
                    'deductions': float(ln.total_deduction or 0),
                    'net_salary': float(rem_net_ln),
                    'partial_paid_amount': float(part_paid_a),
                    'is_on_hold': bool(ln.is_stop_payment),
                    'hold_reason': ln.stop_payment_reason or '',
                })

            # For custom-range guards, also evaluate any genuinely UNCOVERED DailyDutyPay tail
            # dates in this calendar month even if `ln` already covered an earlier custom cycle!
            if (not ln) or (has_any_custom_range and uncovered_dp_by_month.get(bm)):
                yr_i, mo_i = map(int, bm.split('-'))
                days_in_m = calendar.monthrange(yr_i, mo_i)[1]
                if has_any_custom_range:
                    dp_rows = uncovered_dp_by_month.get(bm, [])
                    if not dp_rows:
                        continue
                    m_start = min(dp.duty_date for dp in dp_rows)
                    m_end = max(dp.duty_date for dp in dp_rows)
                else:
                    m_start = date(yr_i, mo_i, 1)
                    m_end = min(d, date(yr_i, mo_i, days_in_m))
                    dp_rows = list(DailyDutyPay.objects.filter(
                        company=employee.company, employee=employee,
                        duty_date__gte=m_start, duty_date__lte=m_end, is_deleted=False
                    ).select_related('site'))
                month_already_charged_sheet = bool(has_any_custom_range and (ln is not None or bm in paid_sheet_months))
                p_days = Decimal('0.00')
                calc_sal = Decimal('0.00')
                ot_sh = Decimal('0.00')
                ot_amt = Decimal('0.00')
                daily_rates = []
                site_shifts = {}
                for dp in dp_rows:
                    if not location_obj and dp.site:
                        location_obj = dp.site
                        location_name = dp.site.name
                        location_code = getattr(dp.site, 'code', '') or location_code
                    att = str(dp.attendance_status or '').upper().strip()
                    dtype = str(dp.duty_type or '').upper().strip()
                    amt = _q2(dp.payable_amount)
                    drate = _q2(dp.daily_payable_rate)
                    if drate > 0:
                        daily_rates.append(drate)

                    reg_inc = Decimal('0.00')
                    ot_inc = Decimal('0.00')
                    if dtype == DutyType.OVERTIME or att in OT_STATUSES:
                        ot_sh += Decimal('1.00')
                        ot_amt += amt
                        ot_inc = Decimal('1.00')
                    elif att in PRESENT_PLUS_OT:
                        p_days += Decimal('1.00')
                        ot_sh += Decimal('1.00')
                        reg_inc = Decimal('1.00')
                        ot_inc = Decimal('1.00')
                        if drate > 0 and amt > drate:
                            calc_sal += drate
                            ot_amt += (amt - drate)
                        else:
                            calc_sal += amt
                    elif att in GAZETTED_G2_STATUSES:
                        p_days += Decimal('1.00')
                        ot_sh += Decimal('2.00')
                        reg_inc = Decimal('1.00')
                        ot_inc = Decimal('2.00')
                        if drate > 0 and amt > drate:
                            calc_sal += drate
                            ot_amt += (amt - drate)
                        else:
                            calc_sal += drate
                            ot_amt += (drate * Decimal('2.00'))
                    elif att in HALF_STATUSES:
                        p_days += Decimal('0.50')
                        reg_inc = Decimal('0.50')
                        calc_sal += amt
                    elif att in ABSENT_STATUSES:
                        pass
                    else:
                        p_days += Decimal('1.00')
                        reg_inc = Decimal('1.00')
                        calc_sal += amt

                    if dp.site and (reg_inc > 0 or ot_inc > 0):
                        sk = str(dp.site_id)
                        se = site_shifts.get(sk)
                        if se is None:
                            se = {
                                'site_id': sk,
                                'site_name': (dp.site.name or '').strip(),
                                'crm_entity_id': str(dp.site.crm_entity_id or dp.client_id or ''),
                                'regular_shifts': Decimal('0.00'),
                                'ot_shifts': Decimal('0.00'),
                            }
                            site_shifts[sk] = se
                        se['regular_shifts'] += reg_inc
                        se['ot_shifts'] += ot_inc

                if rate_salary <= 0 and daily_rates:
                    rate_salary = _q2((sum(daily_rates) / Decimal(len(daily_rates))) * Decimal(days_in_m))

                # Resolve CRM location costing rules (Food Allowance, EOBI, Admin, Insurance) same as SalarySheetService
                worked_sites = list(site_shifts.values())
                if not worked_sites and last_dep and last_dep.site:
                    worked_sites = [{
                        'site_id': str(last_dep.site_id),
                        'site_name': (last_dep.site.name or '').strip(),
                        'crm_entity_id': str(last_dep.site.crm_entity_id or ''),
                        'regular_shifts': Decimal('0.00'),
                        'ot_shifts': Decimal('0.00'),
                    }]

                eobi_enabled = False
                eobi_rate_val = crm_rules['eobi_rate']
                admin_enabled = False
                admin_pct_val = crm_rules['admin_charges_percentage']
                insurance_enabled = False
                insurance_pct_val = crm_rules['insurance_percentage']
                loc_food_allowance = Decimal('0.00')

                sorted_worked_sites = sorted(
                    worked_sites,
                    key=lambda x: x['regular_shifts'] + x['ot_shifts'],
                    reverse=True,
                )
                for ws in sorted_worked_sites:
                    cl = SalarySheetService._resolve_client_location(
                        loc_by_key, loc_by_name, ws['crm_entity_id'], ws['site_name']
                    )
                    if cl:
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

                draft_in = MonthlyPayrollDraftInput.objects.filter(
                    company=employee.company, employee=employee, month=bm, is_deleted=False
                ).first()

                # Food Allowance: location food allowance prorated by worked shifts (matching Salary Sheet)
                if draft_in and draft_in.food_allowance_override is not None:
                    monthly_food = _q2(draft_in.food_allowance_override)
                elif p_days > 0:
                    monthly_food = loc_food_allowance
                else:
                    monthly_food = Decimal('0.00')

                if monthly_food > 0 and p_days > 0:
                    m_food = (
                        _round_pkr(monthly_food)
                        if p_days >= Decimal(days_in_m)
                        else _round_pkr((monthly_food / Decimal(days_in_m)) * p_days)
                    )
                else:
                    m_food = Decimal('0.00')

                # Basic + Total Salary for month (matches SalarySheetService percentage base)
                m_sa = EmployeeSalaryAssignment.objects.filter(
                    company=employee.company, employee=employee, status='ACTIVE', is_deleted=False,
                    effective_from__lte=m_end,
                ).filter(
                    Q(effective_to__isnull=True) | Q(effective_to__gte=m_end)
                ).order_by('-effective_from').first() or curr_assign

                if m_sa and m_sa.base_salary and m_sa.base_salary > 0:
                    m_basic_sal = _round_pkr(m_sa.base_salary)
                elif daily_rates:
                    m_basic_sal = _round_pkr((sum(daily_rates) / Decimal(len(daily_rates))) * Decimal(days_in_m))
                else:
                    m_basic_sal = _round_pkr(rate_salary)
                m_total_sal = m_basic_sal + monthly_food

                # Approved OvertimeRecord in this period (with SalarySheetService fallback chain)
                ot_rec_hrs = Decimal('0.00')
                for ot_r in OvertimeRecord.objects.filter(
                    company=employee.company, employee=employee,
                    date__gte=m_start, date__lte=m_end, status=OvertimeStatus.APPROVED, is_deleted=False
                ):
                    ot_rec_hrs += _q2(ot_r.hours)
                    is_dbl = (ot_r.ot_type == OvertimeType.DOUBLE_OT)
                    if ot_r.rate_override and ot_r.rate_override > 0:
                        ot_rate = _q2(ot_r.rate_override)
                    elif m_sa and is_dbl and m_sa.double_ot_rate and m_sa.double_ot_rate > 0:
                        ot_rate = _q2(m_sa.double_ot_rate)
                    elif m_sa and (not is_dbl) and m_sa.single_ot_rate and m_sa.single_ot_rate > 0:
                        ot_rate = _q2(m_sa.single_ot_rate)
                    elif policy and is_dbl and getattr(policy, 'default_double_ot_rate', None):
                        ot_rate = _q2(policy.default_double_ot_rate)
                    elif policy and (not is_dbl) and getattr(policy, 'default_single_ot_rate', None):
                        ot_rate = _q2(policy.default_single_ot_rate)
                    elif m_total_sal > 0:
                        std_h = Decimal(str(getattr(policy, 'standard_monthly_hours', 240) or 240))
                        ot_rate = _q2((m_total_sal / std_h) * (Decimal('2') if is_dbl else Decimal('1')))
                    else:
                        ot_rate = Decimal('0.00')
                    ot_amt += _q2(ot_r.hours * ot_rate)

                ot_hrs = ot_rec_hrs if ot_rec_hrs > 0 else _q2(ot_sh * Decimal('8'))

                # Additions & Deductions
                m_add = m_food
                for add in PayrollAddition.objects.filter(
                    company=employee.company, employee=employee, is_active=True, is_approved=True, is_deleted=False
                ).filter(
                    (Q(frequency=PayrollAdditionFrequency.ONE_TIME) & Q(effective_date__gte=m_start) & Q(effective_date__lte=m_end)) |
                    (Q(frequency=PayrollAdditionFrequency.RECURRING) & Q(effective_from__lte=m_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=m_start)))
                ):
                    m_add += _q2(add.amount)

                m_fine = Decimal('0.00')
                m_oth = Decimal('0.00')
                m_mess = Decimal('0.00')
                m_adv_explicit = Decimal('0.00')
                for ded in PayrollDeduction.objects.filter(
                    company=employee.company, employee=employee, is_active=True, is_approved=True, is_deleted=False
                ).filter(
                    (Q(frequency=PayrollDeductionFrequency.ONE_TIME) & Q(effective_date__gte=m_start) & Q(effective_date__lte=m_end)) |
                    (Q(frequency=PayrollDeductionFrequency.RECURRING) & Q(effective_from__lte=m_end) & (Q(effective_to__isnull=True) | Q(effective_to__gte=m_start)))
                ):
                    if ded.deduction_type == 'FINE':
                        m_fine += _q2(ded.amount)
                    elif ded.deduction_type == PayrollDeductionType.ADVANCE_RECOVERY:
                        m_adv_explicit += _q2(ded.amount)
                    elif 'mess' in str(ded.description or '').lower():
                        m_mess += _q2(ded.amount)
                    else:
                        m_oth += _q2(ded.amount)

                if (not month_already_charged_sheet) and draft_in and draft_in.fine_amount:
                    m_fine += _q2(draft_in.fine_amount)

                # Statutory / CRM Location Deductions (matching SalarySheetService; avoid double-charging tail days)
                m_eobi = Decimal('0.00') if month_already_charged_sheet else (_round_pkr(eobi_rate_val) if (eobi_enabled and p_days > 0) else Decimal('0.00'))
                m_admin = Decimal('0.00') if month_already_charged_sheet else (_round_pkr(m_total_sal * admin_pct_val / Decimal('100')) if (admin_enabled and p_days > 0 and m_total_sal > 0) else Decimal('0.00'))
                m_ins = Decimal('0.00') if month_already_charged_sheet else (_round_pkr(m_total_sal * insurance_pct_val / Decimal('100')) if (insurance_enabled and p_days > 0 and m_total_sal > 0) else Decimal('0.00'))

                present_days_total += p_days
                calculated_salary_total += calc_sal
                ot_shifts_total += ot_sh
                ot_hours_total += ot_hrs
                ot_amount_total += ot_amt
                total_additions += m_add
                penalty_total += m_fine
                mess_total += m_mess
                other_ded_total += m_oth
                eobi_total += m_eobi
                admin_total += m_admin
                insurance_total += m_ins
                explicit_adv_total += m_adv_explicit

                m_total_ded = m_fine + m_mess + m_oth + m_eobi + m_admin + m_ins
                if calc_sal > 0 or ot_amt > 0 or p_days > 0 or m_add > 0:
                    unpaid_months_breakdown.append({
                        'month': bm,
                        'source': 'ATTENDANCE_LIVE',
                        'period_start': m_start.isoformat() if m_start else None,
                        'period_end': m_end.isoformat() if m_end else None,
                        'is_custom_date_range': bool(has_any_custom_range),
                        'present_days': float(p_days),
                        'salary': float(calc_sal),
                        'ot_amount': float(ot_amt),
                        'additions': float(m_add),
                        'food_allowance': float(m_food),
                        'eobi_amount': float(m_eobi),
                        'admin_charges': float(m_admin),
                        'insurance_amount': float(m_ins),
                        'deductions': float(m_total_ded),
                        'net_salary': float(calc_sal + ot_amt + m_add - m_total_ded),
                        'is_on_hold': any(h.get('billing_month') == bm for h in holds),
                        'hold_reason': next((h.get('reason', '') for h in holds if h.get('billing_month') == bm), ''),
                    })

        # Open advances (EmployeeAdvance + PAID & NOT_DEDUCTED AdvanceSheetLine)
        open_advances = EmployeeAdvance.objects.filter(
            company=employee.company,
            employee=employee,
            is_deleted=False,
            status__in=[AdvanceStatus.APPROVED, AdvanceStatus.PAID],
        )
        adv_bal = sum(
            (_q2(a.outstanding_balance if a.outstanding_balance is not None else (a.amount or 0)) for a in open_advances),
            Decimal('0.00')
        )
        open_sheet_advs = AdvanceSheetLine.objects.filter(
            company=employee.company,
            employee=employee,
            payment_status='PAID',
            deduction_status='NOT_DEDUCTED',
            is_deleted=False,
        )
        sheet_adv_unsettled = sum((_q2(a.amount) for a in open_sheet_advs), Decimal('0.00'))
        advance_deduction = max(adv_bal, sheet_adv_unsettled, sheet_adv_total, explicit_adv_total)

        # Unpaid Documentation Charges
        if employee.doc_charges_enabled and not employee.doc_charges_paid and (employee.doc_charges_amount or 0) > 0:
            if doc_charges_total <= Decimal('0.00'):
                doc_charges_total = _q2(employee.doc_charges_amount)

        gross_salary = _q2(calculated_salary_total + ot_amount_total + total_additions)
        total_deductions = _q2(
            advance_deduction + penalty_total + other_ded_total + mess_total +
            eobi_total + admin_total + insurance_total + doc_charges_total
        )
        net_salary = _q2(gross_salary - total_deductions)

        return {
            'employee_id': str(employee.id),
            'employee_code': employee.display_code or employee.employee_code or '',
            'employee_name': f"{employee.first_name} {employee.last_name}".strip(),
            'father_name': employee.father_name or '',
            'cnic_number': employee.cnic_number or '',
            'phone': employee.phone or '',
            'location_id': str(location_obj.id) if location_obj else None,
            'location_code': location_code,
            'location_name': location_name,
            'designation_name': employee.designation.name if employee.designation else '',
            'department_name': employee.department.name if employee.department else '',
            'enrollment_date': employee.hire_date.isoformat() if employee.hire_date else '',
            'date_of_discharge': d.isoformat(),
            'employment_status': employee.employment_status,
            'is_eligible': (not bool(holds)) and (not already_discharged),
            'blocked_by_salary_hold': bool(holds),
            'already_discharged': already_discharged,
            'active_holds': holds,
            'unpaid_salary_sheets': [
                {
                    'month': ln.salary_sheet.month if ln.salary_sheet else '',
                    'period_start': _line_effective_range(ln)[0].isoformat() if _line_effective_range(ln)[0] else None,
                    'period_end': _line_effective_range(ln)[1].isoformat() if _line_effective_range(ln)[1] else None,
                    'is_custom_date_range': _line_effective_range(ln)[2],
                    'net_salary': float(ln.net_salary_payable or 0),
                    'is_on_hold': bool(ln.is_stop_payment),
                    'hold_reason': ln.stop_payment_reason or '',
                }
                for ln in unpaid_lines
            ],
            'unpaid_months_breakdown': unpaid_months_breakdown,
            'included_unpaid_sheet_line_ids': included_unpaid_sheet_line_ids,
            'has_custom_date_range_history': has_any_custom_range,
            'post_discharge_warning': post_discharge_warning,
            'outstanding_advance_balance': float(advance_deduction),
            'calculation': {
                'rate_salary': float(rate_salary),
                'present_days': float(present_days_total),
                'calculated_salary': float(calculated_salary_total),
                'ot_hours': float(ot_hours_total),
                'ot_shifts': float(ot_shifts_total),
                'ot_amount': float(ot_amount_total),
                'total_additions': float(total_additions),
                'gross_salary': float(gross_salary),
                'advance_deduction': float(advance_deduction),
                'penalty_deduction': float(penalty_total),
                'other_deduction': float(other_ded_total),
                'mess_deduction': float(mess_total),
                'eobi_deduction': float(eobi_total),
                'admin_deduction': float(admin_total),
                'insurance_deduction': float(insurance_total),
                'document_charges_deduction': float(doc_charges_total),
                'total_deductions': float(total_deductions),
                'net_salary': float(net_salary),
                'reason_for_discharge': (
                    existing_fnf.reason_for_discharge if existing_fnf else ''
                ),
            },
            'existing_settlement': cls._serialize_existing_settlement_meta(existing_fnf),
        }

    FULL_AND_FINAL_UNDO_WINDOW_HOURS = 24

    @classmethod
    def get_full_and_final_undo_window(cls, settlement) -> tuple:
        """
        Returns (can_undo: bool, undo_expires_at: datetime | None) for a FullAndFinalSettlement.
        HR has 1 day (24 hours) from completion (`processed_at` or `created_at`) to undo.
        """
        if not settlement or getattr(settlement, 'is_deleted', False) or getattr(settlement, 'status', '') != 'COMPLETED':
            return False, None
        ref_ts = getattr(settlement, 'processed_at', None) or getattr(settlement, 'created_at', None)
        if not ref_ts:
            return False, None
        expires_at = ref_ts + timedelta(hours=cls.FULL_AND_FINAL_UNDO_WINDOW_HOURS)
        return (timezone.now() <= expires_at), expires_at

    @classmethod
    def _serialize_existing_settlement_meta(cls, existing_fnf):
        if not existing_fnf:
            return None
        can_undo, expires_at = cls.get_full_and_final_undo_window(existing_fnf)
        return {
            'id': str(existing_fnf.id),
            'settlement_number': existing_fnf.settlement_number,
            'date_of_discharge': existing_fnf.date_of_discharge.isoformat() if existing_fnf.date_of_discharge else '',
            'net_salary': float(existing_fnf.net_salary or 0),
            'reason_for_discharge': existing_fnf.reason_for_discharge or '',
            'processed_at': existing_fnf.processed_at.isoformat() if existing_fnf.processed_at else None,
            'can_undo': can_undo,
            'undo_expires_at': expires_at.isoformat() if expires_at else None,
        }

    @classmethod
    def process_full_and_final(
        cls,
        employee: Employee,
        settlement_date: date = None,
        reason: str = '',
        user=None,
        notes: str = '',
        payload: dict = None,
    ) -> tuple:
        """
        Completes employee Full & Final settlement:
        - Strictly BLOCKED if the employee has any active Finance Salary Hold.
        - Persists FullAndFinalSettlement record with full earnings/8 deductions breakdown.
        - Auto-undeploys any active site deployment & settles open advances / doc charges / unpaid salary sheet lines.
        - Marks employee status -> DISCHARGED (is_active = False).
        Returns (EmploymentHistory, FullAndFinalSettlement).
        """
        from decimal import Decimal, ROUND_HALF_UP
        from finance.services.salary_hold_service import SalaryHoldService
        from finance.models import (
            SalarySheetLine, SalarySheet, EmployeeAdvance, AdvanceStatus,
            AdvanceRecoveryMethod, AdvanceSheetLine
        )
        from hrm.models import FullAndFinalSettlement

        SalaryHoldService.assert_no_active_hold_for_full_and_final(employee.company, str(employee.id))

        data = payload or {}
        d = settlement_date or date.today()
        old_status = employee.employment_status

        if employee.employment_status == 'DISCHARGED':
            raise ValidationError({'employment_status': 'Employee is already DISCHARGED with Full & Final Settlement completed.'})

        existing_qs = FullAndFinalSettlement.objects.filter(
            company=employee.company,
            employee=employee,
            status='COMPLETED',
            is_deleted=False,
        )
        if employee.rehire_date:
            existing_qs = existing_qs.filter(date_of_discharge__gte=employee.rehire_date)
        if existing_qs.exists():
            raise ValidationError({'employment_status': 'Full & Final Settlement has already been processed for this employee.'})

        def _dec(key, default_val=0):
            raw = data.get(key, default_val)
            try:
                return Decimal(str(raw if raw not in (None, '') else 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            except Exception:
                return Decimal('0.00')

        preview = cls.get_full_and_final_status(employee, date_of_discharge=d)
        calc_defaults = preview.get('calculation', {})

        rate_salary = _dec('rate_salary', calc_defaults.get('rate_salary', 0))
        present_days = _dec('present_days', calc_defaults.get('present_days', 0))
        calculated_salary = _dec('calculated_salary', calc_defaults.get('calculated_salary', 0))
        ot_hours = _dec('ot_hours', calc_defaults.get('ot_hours', 0))
        ot_amount = _dec('ot_amount', calc_defaults.get('ot_amount', 0))
        total_additions = _dec('total_additions', calc_defaults.get('total_additions', 0))
        gross_salary = (calculated_salary + ot_amount + total_additions).quantize(Decimal('0.01'))

        adv_ded = _dec('advance_deduction', calc_defaults.get('advance_deduction', 0))
        pen_ded = _dec('penalty_deduction', calc_defaults.get('penalty_deduction', 0))
        oth_ded = _dec('other_deduction', calc_defaults.get('other_deduction', 0))
        mess_ded = _dec('mess_deduction', calc_defaults.get('mess_deduction', 0))
        eobi_ded = _dec('eobi_deduction', calc_defaults.get('eobi_deduction', 0))
        adm_ded = _dec('admin_deduction', calc_defaults.get('admin_deduction', 0))
        ins_ded = _dec('insurance_deduction', calc_defaults.get('insurance_deduction', 0))
        doc_ded = _dec('document_charges_deduction', calc_defaults.get('document_charges_deduction', 0))
        total_deductions = (adv_ded + pen_ded + oth_ded + mess_ded + eobi_ded + adm_ded + ins_ded + doc_ded).quantize(Decimal('0.01'))
        net_salary = (gross_salary - total_deductions).quantize(Decimal('0.01'))

        reason_final = (
            data.get('reason_for_discharge')
            or reason
            or notes
            or f"Full & Final Settlement (Previous status: {old_status})"
        ).strip()

        with transaction.atomic():
            from operations.models import Deployment, DeploymentStatus
            pre_undo_snapshot = {
                'previous_employment_status': old_status,
                'previous_is_active': bool(employee.is_active),
                'previous_last_working_date': employee.last_working_date.isoformat() if employee.last_working_date else None,
                'previous_doc_charges_paid': bool(employee.doc_charges_paid),
                'previous_doc_charges_paid_at': employee.doc_charges_paid_at.isoformat() if employee.doc_charges_paid_at else None,
                'relieved_deployment_ids': [
                    str(did) for did in Deployment.objects.filter(
                        company=employee.company, employee=employee,
                        status=DeploymentStatus.ACTIVE, is_deleted=False,
                    ).values_list('id', flat=True)
                ],
                'settled_salary_line_ids': [],
                'settled_salary_lines': [],
                'settled_snapshot_ids': [],
                'settled_advances': [],
                'cleared_advance_sheet_line_ids': [],
                'fnf_voucher_id': None,
            }

            # 1. Auto-undeploy any active deployments
            cls._auto_undeploy_employee(
                employee=employee,
                effective_date=d,
                relief_reason=f"Full & Final Discharge: {reason_final}",
                user=user,
            )

            # 2. Generate settlement number
            ym = d.strftime('%Y%m')
            prefix = f"FNF-{ym}-"
            seq = FullAndFinalSettlement.objects.filter(
                company=employee.company, settlement_number__startswith=prefix
            ).count() + 1
            settlement_number = f"{prefix}{seq:04d}"

            discharge_ym = d.strftime('%Y-%m')
            settled_months = sorted({
                m['month'] for m in preview.get('unpaid_months_breakdown', [])
                if isinstance(m, dict) and m.get('month') and m['month'] <= discharge_ym
            })
            if not settled_months:
                settled_months = [discharge_ym]

            loc_id = data.get('location_id') or preview.get('location_id')
            settlement = FullAndFinalSettlement.objects.create(
                company=employee.company,
                settlement_number=settlement_number,
                employee=employee,
                previous_status=old_status,
                employee_code=preview.get('employee_code') or employee.display_code or employee.employee_code or '',
                employee_name=preview.get('employee_name') or employee.full_name,
                father_name=data.get('father_name') or preview.get('father_name') or '',
                cnic_number=preview.get('cnic_number') or employee.cnic_number or '',
                designation_name=data.get('designation_name') or preview.get('designation_name') or '',
                location_id=loc_id or None,
                location_name=data.get('location_name') or preview.get('location_name') or '',
                enrollment_date=employee.hire_date,
                date_of_discharge=d,
                settlement_month=discharge_ym,
                rate_salary=rate_salary,
                present_days=present_days,
                calculated_salary=calculated_salary,
                ot_hours=ot_hours,
                ot_amount=ot_amount,
                total_additions=total_additions,
                gross_salary=gross_salary,
                advance_deduction=adv_ded,
                penalty_deduction=pen_ded,
                other_deduction=oth_ded,
                mess_deduction=mess_ded,
                eobi_deduction=eobi_ded,
                admin_deduction=adm_ded,
                insurance_deduction=ins_ded,
                document_charges_deduction=doc_ded,
                total_deductions=total_deductions,
                net_salary=net_salary,
                reason_for_discharge=reason_final,
                notes=notes or reason_final,
                breakdown_json={
                    'unpaid_months': preview.get('unpaid_months_breakdown', []),
                    'settled_months': settled_months,
                    'actual_fnf_paid': float(net_salary),
                    'post_discharge_warning': preview.get('post_discharge_warning') or {},
                },
                status='COMPLETED',
                processed_by=user,
                processed_at=timezone.now(),
            )

            # 3. Settle unpaid SalarySheetLines (strictly within settled_months <= discharge_date,
            #    and for custom date range guards strictly only the exact lines covered in preview)
            #    and unpaid PayrollEmployeeFinanceSnapshots so Finance stays 100% synced.
            now_ts = timezone.now()
            from finance.models import PayrollEmployeeFinanceSnapshot
            if preview.get('has_custom_date_range_history'):
                incl_ids = preview.get('included_unpaid_sheet_line_ids') or []
                unpaid_lines_qs = SalarySheetLine.objects.filter(
                    company=employee.company, employee=employee, is_deleted=False,
                    payment_status='UNPAID', is_stop_payment=False,
                    id__in=incl_ids,
                ).select_related('salary_sheet') if incl_ids else SalarySheetLine.objects.none()
            else:
                unpaid_lines_qs = SalarySheetLine.objects.filter(
                    company=employee.company, employee=employee, is_deleted=False,
                    payment_status='UNPAID', is_stop_payment=False,
                    salary_sheet__month__in=settled_months,
                ).select_related('salary_sheet')
            touched_sheets = set()
            for ln in unpaid_lines_qs:
                pre_undo_snapshot['settled_salary_line_ids'].append(str(ln.id))
                pre_undo_snapshot['settled_salary_lines'].append({
                    'id': str(ln.id),
                    'prev_partial_days': str(getattr(ln, 'partial_paid_days', 0) or 0),
                    'prev_partial_amount': str(getattr(ln, 'partial_paid_amount', 0) or 0),
                })
                ln.payment_status = 'PAID'
                ln.partial_paid_days = ln.paid_shifts
                ln.partial_paid_amount = ln.net_salary_payable
                ln.paid_at = now_ts
                ln.payment_reference = settlement_number
                ln.is_fnf_settled = True
                ln.fnf_settlement_number = settlement_number
                ln.fnf_paid_amount = net_salary
                ln.save(update_fields=[
                    'payment_status', 'partial_paid_days', 'partial_paid_amount',
                    'paid_at', 'payment_reference', 'is_fnf_settled',
                    'fnf_settlement_number', 'fnf_paid_amount',
                ])
                if ln.salary_sheet_id:
                    touched_sheets.add(ln.salary_sheet_id)
            for sid in touched_sheets:
                sh = SalarySheet.objects.filter(id=sid).first()
                if sh:
                    from finance.services.salary_sheet_service import SalarySheetService
                    SalarySheetService._recalculate_sheet_totals_and_status(
                        sh, list(sh.lines.filter(is_deleted=False))
                    )

            for snap in PayrollEmployeeFinanceSnapshot.objects.filter(
                company=employee.company, employee=employee, is_deleted=False,
                integration__payroll_run__period_start__lte=d,
            ).exclude(payment_status='PAID').select_related('integration__payroll_run'):
                pr = getattr(getattr(snap, 'integration', None), 'payroll_run', None)
                pr_m = pr.period_start.strftime('%Y-%m') if (pr and getattr(pr, 'period_start', None)) else ''
                if not pr_m or pr_m in settled_months:
                    pre_undo_snapshot['settled_snapshot_ids'].append(str(snap.id))
                    snap.payment_status = 'PAID'
                    snap.save(update_fields=['payment_status'])

            # 3B. Record actual Finance Payment Voucher + Treasury deduction for F&F Net Payable
            fnf_voucher_number = ''
            treasury_title = ''
            if net_salary > Decimal('0.00'):
                from finance.models import (
                    BankAccount, FinancialVoucher, VoucherType, VoucherStatus,
                    PaymentMethod, TreasuryTransactionType
                )
                from finance.services.period_service import ensure_open_period_and_foundation
                from finance.services.treasury_service import TreasuryService

                t_acc_id = data.get('treasury_account_id')
                treasury_acc = None
                if t_acc_id:
                    treasury_acc = BankAccount.objects.filter(
                        id=t_acc_id, company=employee.company, is_deleted=False
                    ).first()
                if not treasury_acc:
                    treasury_acc = BankAccount.objects.filter(
                        company=employee.company, is_active=True, is_deleted=False
                    ).first()
                if treasury_acc:
                    ensure_open_period_and_foundation(employee.company, d)
                    fnf_voucher = FinancialVoucher.objects.create(
                        company=employee.company,
                        voucher_type=VoucherType.PAYMENT_VOUCHER,
                        date=d,
                        amount=net_salary,
                        total_amount=net_salary,
                        currency=treasury_acc.currency,
                        payment_method=PaymentMethod.BANK_TRANSFER if treasury_acc.account_type == 'BANK' else PaymentMethod.CASH,
                        bank_account=treasury_acc,
                        payee_name=settlement.employee_name,
                        description=f"Full & Final Settlement {settlement_number} ({', '.join(settled_months)})",
                        source_module='PAYROLL',
                        source_document_type='FULL_AND_FINAL',
                        source_document_id=settlement.id,
                        status=VoucherStatus.POSTED,
                        approved_by=user,
                        approved_at=now_ts,
                        posted_by=user,
                        posted_at=now_ts,
                    )
                    TreasuryService.record_treasury_movement(
                        bank_account=treasury_acc,
                        voucher=fnf_voucher,
                        transaction_type=TreasuryTransactionType.MONEY_OUT,
                        money_in=Decimal('0.0000'),
                        money_out=net_salary,
                        transaction_date=d,
                        reference=settlement_number,
                        description=f"Full & Final Payment {settlement_number} for {settlement.employee_name} ({', '.join(settled_months)})",
                        user=user,
                    )
                    pre_undo_snapshot['fnf_voucher_id'] = str(fnf_voucher.id)
                    fnf_voucher_number = fnf_voucher.voucher_number
                    treasury_title = treasury_acc.account_title

            # 4. Settle FIFO open advances & AdvanceSheetLines up to advance_deduction
            if adv_ded > Decimal('0.00'):
                rem_adv = adv_ded
                for adv in EmployeeAdvance.objects.filter(
                    company=employee.company, employee=employee, status__in=[AdvanceStatus.APPROVED, AdvanceStatus.PAID],
                    outstanding_balance__gt=0, is_deleted=False
                ).order_by('advance_date', 'created_at'):
                    if rem_adv <= Decimal('0.00'):
                        break
                    can_settle = min(adv.outstanding_balance, rem_adv)
                    if can_settle > Decimal('0.00'):
                        pre_undo_snapshot['settled_advances'].append({
                            'id': str(adv.id),
                            'amount': str(can_settle),
                            'prev_status': adv.status,
                        })
                        adv.settled_amount += can_settle
                        adv.outstanding_balance = max(Decimal('0.00'), adv.amount - adv.settled_amount - adv.returned_amount)
                        if adv.outstanding_balance <= Decimal('0.0001'):
                            adv.status = AdvanceStatus.SETTLED
                        adv.save(update_fields=['settled_amount', 'outstanding_balance', 'status'])
                        rem_adv -= can_settle
                asl_qs = AdvanceSheetLine.objects.filter(
                    company=employee.company, employee=employee,
                    payment_status='PAID', deduction_status='NOT_DEDUCTED', is_deleted=False
                )
                pre_undo_snapshot['cleared_advance_sheet_line_ids'] = [
                    str(aid) for aid in asl_qs.values_list('id', flat=True)
                ]
                asl_qs.update(deduction_status='CLEARED', cleared_at=now_ts)

            # Persist undo snapshot & Finance voucher details on settlement breakdown_json
            bj = dict(settlement.breakdown_json or {})
            bj['_undo_snapshot'] = pre_undo_snapshot
            if fnf_voucher_number:
                bj['fnf_voucher_number'] = fnf_voucher_number
                bj['treasury_account_title'] = treasury_title
            settlement.breakdown_json = bj
            settlement.save(update_fields=['breakdown_json'])

            # 5. Mark Employee DISCHARGED & Doc Charges PAID if deducted
            employee.employment_status = 'DISCHARGED'
            employee.is_active = False
            employee.last_working_date = d
            update_flds = ['employment_status', 'is_active', 'last_working_date', 'updated_at']
            if doc_ded > Decimal('0.00') and employee.doc_charges_enabled and not employee.doc_charges_paid:
                employee.doc_charges_paid = True
                employee.doc_charges_paid_at = now_ts
                update_flds.extend(['doc_charges_paid', 'doc_charges_paid_at'])
            employee._skip_history_log = True
            employee.save(update_fields=update_flds)

            history = EmploymentHistory.objects.create(
                company=employee.company,
                employee=employee,
                event_type='FULL_AND_FINAL',
                effective_date=d,
                old_value=old_status,
                new_value='DISCHARGED',
                reason=reason_final,
                notes=notes or f"Full & Final Settlement {settlement_number} completed on {d}. Net Salary: PKR {net_salary:,.2f}. Employee marked DISCHARGED.",
                approved_by=user,
                changed_by=user,
                metadata={
                    'settlement_id': str(settlement.id),
                    'settlement_number': settlement_number,
                    'settlement_date': str(d),
                    'previous_status': old_status,
                    'gross_salary': float(gross_salary),
                    'total_deductions': float(total_deductions),
                    'net_salary': float(net_salary),
                },
            )
            return history, settlement

    @classmethod
    def undo_full_and_final(cls, settlement, user=None, reason: str = '') -> tuple:
        """
        Reverses a COMPLETED Full & Final settlement strictly within 24 hours (1 day)
        of completion (`processed_at` or `created_at`). Restores employee status,
        active flag, deployments, salary sheet lines, advances, and doc charges flag.
        Returns (EmploymentHistory, FullAndFinalSettlement, Employee).
        """
        from decimal import Decimal
        from datetime import datetime
        from django.db.models import Sum as _Sum
        from finance.models import (
            SalarySheetLine, SalarySheet, EmployeeAdvance, AdvanceStatus, AdvanceSheetLine
        )
        from hrm.models import FullAndFinalSettlement
        from operations.models import Deployment, DeploymentStatus

        if not settlement or settlement.is_deleted:
            raise ValidationError({'settlement': 'Full & Final Settlement record not found.'})
        if settlement.status != 'COMPLETED':
            raise ValidationError({'status': f"Settlement {settlement.settlement_number} is already {settlement.status} and cannot be undone."})

        can_undo, _expires_at = cls.get_full_and_final_undo_window(settlement)
        if not can_undo:
            raise ValidationError({
                'undo': f"Undo window expired. Full & Final settlement {settlement.settlement_number} can only be undone within 24 hours (1 day) of completion."
            })

        undo_reason = (reason or '').strip() or 'Reversed by HR within 1-day undo window'

        with transaction.atomic():
            locked_settlement = FullAndFinalSettlement.objects.select_for_update().filter(
                id=settlement.id, is_deleted=False
            ).first()
            if not locked_settlement or locked_settlement.status != 'COMPLETED':
                raise ValidationError({'status': 'Settlement has already been undone or modified.'})

            employee = Employee.objects.select_for_update().filter(
                id=locked_settlement.employee_id, company=locked_settlement.company, is_deleted=False
            ).first()
            if not employee:
                raise ValidationError({'employee': 'Employee record not found.'})

            undo_snap = (locked_settlement.breakdown_json or {}).get('_undo_snapshot') or {}

            # 1. Revert SalarySheetLines settled by this F&F back to UNPAID & recalculate sheets
            line_ids = undo_snap.get('settled_salary_line_ids')
            prev_line_meta = {
                str(x.get('id')): x for x in (undo_snap.get('settled_salary_lines') or []) if isinstance(x, dict)
            }
            lines_qs = SalarySheetLine.objects.filter(
                company=locked_settlement.company,
                employee=employee,
                is_deleted=False,
                payment_status='PAID',
                payment_reference=locked_settlement.settlement_number,
            )
            if line_ids:
                lines_qs = lines_qs.filter(id__in=line_ids)
            touched_sheets = set()
            for ln in lines_qs:
                p_meta = prev_line_meta.get(str(ln.id)) or {}
                ln.payment_status = 'UNPAID'
                ln.partial_paid_days = Decimal(str(p_meta.get('prev_partial_days') or '0'))
                ln.partial_paid_amount = Decimal(str(p_meta.get('prev_partial_amount') or '0'))
                ln.paid_at = None
                ln.payment_reference = ''
                ln.is_fnf_settled = False
                ln.fnf_settlement_number = ''
                ln.fnf_paid_amount = Decimal('0')
                ln.save(update_fields=[
                    'payment_status', 'partial_paid_days', 'partial_paid_amount',
                    'paid_at', 'payment_reference', 'is_fnf_settled',
                    'fnf_settlement_number', 'fnf_paid_amount',
                ])
                if ln.salary_sheet_id:
                    touched_sheets.add(ln.salary_sheet_id)
            for sid in touched_sheets:
                sh = SalarySheet.objects.filter(id=sid).first()
                if sh:
                    from finance.services.salary_sheet_service import SalarySheetService
                    SalarySheetService._recalculate_sheet_totals_and_status(
                        sh, list(sh.lines.filter(is_deleted=False))
                    )

            # 1B. Revert settled PayrollEmployeeFinanceSnapshots & Finance Treasury Voucher
            from finance.models import PayrollEmployeeFinanceSnapshot, FinancialVoucher, VoucherStatus
            from finance.services.treasury_service import TreasuryService
            snap_ids = undo_snap.get('settled_snapshot_ids') or []
            if snap_ids:
                PayrollEmployeeFinanceSnapshot.objects.filter(
                    id__in=snap_ids, company=locked_settlement.company, employee=employee
                ).update(payment_status='UNPAID')
            fnf_v_id = undo_snap.get('fnf_voucher_id')
            if fnf_v_id:
                v_obj = FinancialVoucher.objects.filter(id=fnf_v_id, company=locked_settlement.company, is_deleted=False).first()
                if v_obj and v_obj.status != VoucherStatus.CANCELLED:
                    TreasuryService.reverse_treasury_entries_for_voucher(v_obj, reversal_reason=undo_reason, user=user)
                    v_obj.status = VoucherStatus.CANCELLED
                    v_obj.reversed_by = user
                    v_obj.reversed_at = timezone.now()
                    v_obj.reversal_reason = undo_reason
                    v_obj.save(update_fields=['status', 'reversed_by', 'reversed_at', 'reversal_reason'])

            # 2. Restore EmployeeAdvance balances & statuses settled in this F&F
            for adv_info in undo_snap.get('settled_advances', []):
                adv = EmployeeAdvance.objects.filter(
                    id=adv_info.get('id'), company=locked_settlement.company, employee=employee, is_deleted=False
                ).first()
                if adv:
                    delta = Decimal(str(adv_info.get('amount') or '0'))
                    adv.settled_amount = max(Decimal('0.00'), Decimal(str(adv.settled_amount or 0)) - delta)
                    adv.outstanding_balance = max(
                        Decimal('0.00'),
                        Decimal(str(adv.amount or 0)) - adv.settled_amount - Decimal(str(adv.returned_amount or 0))
                    )
                    adv.status = adv_info.get('prev_status') or (
                        AdvanceStatus.PAID if adv.outstanding_balance > 0 else AdvanceStatus.SETTLED
                    )
                    adv.save(update_fields=['settled_amount', 'outstanding_balance', 'status'])

            # 3. Revert AdvanceSheetLines cleared in this F&F
            cleared_asl_ids = undo_snap.get('cleared_advance_sheet_line_ids') or []
            if cleared_asl_ids:
                AdvanceSheetLine.objects.filter(
                    id__in=cleared_asl_ids,
                    company=locked_settlement.company,
                    employee=employee,
                    deduction_status='CLEARED',
                    is_deleted=False,
                ).update(deduction_status='NOT_DEDUCTED', cleared_at=None)

            # 4. Restore Employee status, active state, last_working_date, and doc_charges_paid BEFORE restoring deployments
            prev_status = undo_snap.get('previous_employment_status') or locked_settlement.previous_status or 'ACTIVE'
            if 'previous_is_active' in undo_snap:
                prev_is_active = bool(undo_snap['previous_is_active'])
            else:
                prev_is_active = prev_status in ('ACTIVE', 'OSL', 'JUMP', 'PROBATION', 'SUSPENDED')

            employee.employment_status = prev_status
            employee.is_active = prev_is_active
            update_flds = ['employment_status', 'is_active', 'updated_at']

            if 'previous_last_working_date' in undo_snap:
                raw_lwd = undo_snap['previous_last_working_date']
                employee.last_working_date = date.fromisoformat(raw_lwd) if raw_lwd else None
                update_flds.append('last_working_date')
            elif employee.last_working_date == locked_settlement.date_of_discharge:
                employee.last_working_date = None
                update_flds.append('last_working_date')

            if 'previous_doc_charges_paid' in undo_snap:
                employee.doc_charges_paid = bool(undo_snap['previous_doc_charges_paid'])
                raw_dcp_at = undo_snap.get('previous_doc_charges_paid_at')
                employee.doc_charges_paid_at = datetime.fromisoformat(raw_dcp_at) if raw_dcp_at else None
                update_flds.extend(['doc_charges_paid', 'doc_charges_paid_at'])
            elif Decimal(str(locked_settlement.document_charges_deduction or 0)) > Decimal('0.00') and employee.doc_charges_paid:
                employee.doc_charges_paid = False
                employee.doc_charges_paid_at = None
                update_flds.extend(['doc_charges_paid', 'doc_charges_paid_at'])

            employee._skip_history_log = True
            employee.save(update_fields=update_flds)

            # 5. Restore auto-relieved deployments back to ACTIVE (now that employee status is restored)
            relieved_dep_ids = undo_snap.get('relieved_deployment_ids')
            if relieved_dep_ids:
                dep_qs = Deployment.objects.filter(
                    id__in=relieved_dep_ids,
                    company=locked_settlement.company,
                    employee=employee,
                    status=DeploymentStatus.RELIEVED,
                    is_deleted=False,
                )
            elif relieved_dep_ids is None:
                # Legacy fallback when snapshot absent
                dep_qs = Deployment.objects.filter(
                    company=locked_settlement.company,
                    employee=employee,
                    status=DeploymentStatus.RELIEVED,
                    relief_reason__startswith='Full & Final Discharge:',
                    end_date=locked_settlement.date_of_discharge,
                    is_deleted=False,
                )
            else:
                dep_qs = Deployment.objects.none()

            for dep in dep_qs:
                dep.status = DeploymentStatus.ACTIVE
                dep.end_date = None
                dep.relieved_date = None
                dep.relief_reason = ''
                dep.relieved_by = None
                dep.save(update_fields=['status', 'end_date', 'relieved_date', 'relief_reason', 'relieved_by', 'updated_at'])

            # 6. Mark settlement CANCELLED (preserving audit history)
            bj = dict(locked_settlement.breakdown_json or {})
            bj['_undo_info'] = {
                'undone_at': timezone.now().isoformat(),
                'undone_by_id': str(user.id) if user else None,
                'undone_by_name': (user.get_full_name() or getattr(user, 'username', '')) if user else '',
                'reason': undo_reason,
                'restored_status': prev_status,
            }
            locked_settlement.status = 'CANCELLED'
            locked_settlement.breakdown_json = bj
            locked_settlement.save(update_fields=['status', 'breakdown_json', 'updated_at'])

            history = EmploymentHistory.objects.create(
                company=locked_settlement.company,
                employee=employee,
                event_type='FULL_AND_FINAL_UNDONE',
                effective_date=timezone.localdate(),
                old_value='DISCHARGED',
                new_value=prev_status,
                reason=undo_reason,
                notes=f"Full & Final Settlement {locked_settlement.settlement_number} undone within 1-day window. Status restored to {prev_status}.",
                approved_by=user,
                changed_by=user,
                metadata={
                    'settlement_id': str(locked_settlement.id),
                    'settlement_number': locked_settlement.settlement_number,
                    'restored_status': prev_status,
                },
            )
            return history, locked_settlement, employee
