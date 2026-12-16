from datetime import date
from rest_framework import serializers
from django.db import models
from erp_core.middleware import get_current_company
from .models import (
    Department, Position, Designation, Employee, Employment, EmployeeRecord, Attendance,
    EmployeeNextOfKin, EmployeeDocument, EmployeeTraining, EmploymentHistory, StatutorySchemeRateHistory,
    EmployeeReference
)

class BaseTenantSerializer(serializers.ModelSerializer):
    def validate(self, attrs):
        request = self.context.get('request')
        company_id = get_current_company()
        if not company_id and request:
            company_id = request.META.get('HTTP_X_COMPANY_ID') or getattr(request.user, 'company_id', None)
        if not company_id:
            return attrs
            
        for field_name, value in attrs.items():
            if value and isinstance(value, models.Model) and hasattr(value, 'company_id'):
                if str(getattr(value, 'company_id')) != str(company_id):
                    raise serializers.ValidationError({
                        field_name: f"{value.__class__.__name__} must belong to your company."
                    })
        return attrs

class DepartmentSerializer(BaseTenantSerializer):
    class Meta:
        model = Department
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']
        
    def validate_name(self, value):
        company_id = get_current_company() or (self.context['request'].user.company_id if 'request' in self.context else None)
        if Department.objects.filter(company_id=company_id, name__iexact=value, is_deleted=False).exists():
            raise serializers.ValidationError("A department with this name already exists.")
        return value

class PositionSerializer(BaseTenantSerializer):
    class Meta:
        model = Position
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']
        
    def validate_name(self, value):
        company_id = get_current_company() or (self.context['request'].user.company_id if 'request' in self.context else None)
        if Position.objects.filter(company_id=company_id, name__iexact=value, is_deleted=False).exists():
            raise serializers.ValidationError("A position with this name already exists.")
        return value

class DesignationSerializer(BaseTenantSerializer):
    class Meta:
        model = Designation
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']
        
    def validate_name(self, value):
        company_id = get_current_company() or (self.context['request'].user.company_id if 'request' in self.context else None)
        if Designation.objects.filter(company_id=company_id, name__iexact=value, is_deleted=False).exists():
            raise serializers.ValidationError("A designation with this name already exists.")
        return value

class EmployeeNextOfKinSerializer(BaseTenantSerializer):
    class Meta:
        model = EmployeeNextOfKin
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmployeeDocumentSerializer(BaseTenantSerializer):
    verified_by_name = serializers.CharField(source='verified_by.get_full_name', read_only=True)
    document_type_display = serializers.CharField(source='get_document_type_display', read_only=True)
    verification_status_display = serializers.CharField(source='get_verification_status_display', read_only=True)

    class Meta:
        model = EmployeeDocument
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'verified_by', 'verified_at']

class EmployeeReferenceSerializer(BaseTenantSerializer):
    verified_by_name = serializers.CharField(source='verified_by.get_full_name', read_only=True)

    class Meta:
        model = EmployeeReference
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'verified_by', 'verified_at']

class EmployeeTrainingSerializer(BaseTenantSerializer):
    class Meta:
        model = EmployeeTraining
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmploymentHistorySerializer(BaseTenantSerializer):
    changed_by_name = serializers.CharField(source='changed_by.get_full_name', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.get_full_name', read_only=True)

    class Meta:
        model = EmploymentHistory
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class StatutorySchemeRateHistorySerializer(BaseTenantSerializer):
    class Meta:
        model = StatutorySchemeRateHistory
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmployeeSerializer(BaseTenantSerializer):
    architecture_state = serializers.SerializerMethodField()
    legacy_record = serializers.PrimaryKeyRelatedField(read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    designation_name = serializers.CharField(source='designation.name', read_only=True)
    city_display = serializers.CharField(source='get_city_display', read_only=True)
    deployed_site_name = serializers.SerializerMethodField()
    deployment_status = serializers.SerializerMethodField()
    joining_date = serializers.DateField(required=False, allow_null=True)
    hire_date = serializers.DateField(required=False, allow_null=True)
    date_of_birth = serializers.DateField(required=False, allow_null=True)
    cnic_issue_date = serializers.DateField(required=False, allow_null=True)
    cnic_expiry_date = serializers.DateField(required=False, allow_null=True)
    age = serializers.IntegerField(read_only=True)
    training_completed = serializers.BooleanField(read_only=True)
    full_name = serializers.CharField(read_only=True)
    name = serializers.CharField(source='full_name', required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True, default='')
    next_of_kin = EmployeeNextOfKinSerializer(many=True, read_only=True)
    documents = EmployeeDocumentSerializer(many=True, read_only=True)
    trainings = EmployeeTrainingSerializer(many=True, read_only=True)
    history_logs = EmploymentHistorySerializer(many=True, read_only=True)
    references = EmployeeReferenceSerializer(many=True, read_only=True)
    preferred_payment_destination = serializers.SerializerMethodField()

    # Write-only payment fields to sync with finance.EmployeePaymentDestination
    payment_method = serializers.CharField(write_only=True, required=False, allow_blank=True)
    bank_name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    account_title = serializers.CharField(write_only=True, required=False, allow_blank=True)
    account_number = serializers.CharField(write_only=True, required=False, allow_blank=True)
    iban = serializers.CharField(write_only=True, required=False, allow_blank=True)
    wallet_provider = serializers.CharField(write_only=True, required=False, allow_blank=True)
    system_id = serializers.CharField(read_only=True)
    display_code = serializers.CharField(read_only=True)
    is_blacklisted = serializers.SerializerMethodField()
    doc_charges_status = serializers.SerializerMethodField()
    active_compensation = serializers.SerializerMethodField()

    def get_active_compensation(self, obj):
        try:
            prefetched = getattr(obj, '_prefetched_objects_cache', {})
            if 'salary_assignments' in prefetched:
                active_comps = [
                    c for c in obj.salary_assignments.all()
                    if getattr(c, 'status', None) == 'ACTIVE' and not getattr(c, 'is_deleted', False)
                ]
                active_comps.sort(
                    key=lambda c: (c.effective_from or date.min, c.created_at),
                    reverse=True,
                )
                comp = active_comps[0] if active_comps else None
            else:
                comp = EmployeeSalaryAssignment.objects.filter(
                    company_id=obj.company_id,
                    employee=obj,
                    status='ACTIVE',
                    is_deleted=False,
                ).order_by('-effective_from', '-created_at').first()
            if not comp:
                return None
            return {
                'id': str(comp.id),
                'base_salary': float(comp.base_salary or 0),
                'house_rent_allowance': float(comp.house_rent_allowance or 0),
                'conveyance_allowance': float(comp.conveyance_allowance or 0),
                'maintenance_allowance': float(comp.maintenance_allowance or 0),
                'disturbance_allowance': float(comp.disturbance_allowance or 0),
                'income_tax': float(comp.income_tax or 0),
                'eobi_amount': float(comp.eobi_amount or 0),
                'preferred_payment_mode': comp.preferred_payment_mode or '',
                'single_ot_rate': float(comp.single_ot_rate or 0),
                'double_ot_rate': float(comp.double_ot_rate or 0),
                'effective_from': comp.effective_from.isoformat() if comp.effective_from else None,
                'effective_to': comp.effective_to.isoformat() if comp.effective_to else None,
                'notes': comp.notes or '',
            }
        except Exception:
            return None

    class Meta:
        model = Employee
        fields = '__all__'
        read_only_fields = ['id', 'company', 'employee_code', 'created_at', 'updated_at', 'is_deleted']

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        # Software-wide Employee Code: display company-assigned badge/code (from previous_employee_code)
        # System ID (EMP-XXXXXX) is preserved in system_id strictly for HR profile view.
        ret['system_id'] = instance.employee_code or ''
        ret['display_code'] = instance.previous_employee_code or instance.employee_code or ''
        ret['employee_code'] = instance.previous_employee_code or instance.employee_code or ''
        return ret

    def to_internal_value(self, data):
        data = data.copy() if hasattr(data, 'copy') else dict(data)
        
        # Single full name support: allows "name", "full_name", or "first_name" without requiring last_name
        name_val = data.get('first_name') or data.get('full_name') or data.get('name')
        if name_val is not None:
            data['first_name'] = str(name_val).strip()
            data['last_name'] = str(data.get('last_name') or '').strip()

        date_fields = [
            'date_of_birth', 'hire_date', 'joining_date', 
            'confirmation_date', 'resignation_date', 'termination_date',
            'last_working_date', 'rehire_date', 'cnic_issue_date', 'cnic_expiry_date'
        ]
        for f in date_fields:
            if f in data and (data[f] == '' or data[f] is None):
                data[f] = None
        if data.get('joining_date') and not data.get('hire_date'):
            data['hire_date'] = data['joining_date']

        # Safely normalize background_type to either EX_ARMY or CIVILIAN
        if 'background_type' in data and data['background_type']:
            bg_raw = str(data['background_type']).strip().upper()
            if any(k in bg_raw for k in ('ARMY', 'MILITARY', 'RANGERS', 'MUJAHID', 'POLICE', 'FORCE', 'EX')):
                data['background_type'] = 'EX_ARMY'
            else:
                data['background_type'] = 'CIVILIAN'

        # Normalize city/station code
        if 'city' in data and data['city']:
            raw_city = str(data['city']).strip().upper()
            if 'LAHORE' in raw_city or 'LHR' in raw_city:
                data['city'] = 'LHR'
            elif 'KARACHI' in raw_city or 'KHI' in raw_city:
                data['city'] = 'KHI'
            elif 'ISLAMABAD' in raw_city or 'ISB' in raw_city:
                data['city'] = 'ISB'
            elif 'RAWALPINDI' in raw_city or 'RAW' in raw_city or 'PINDI' in raw_city:
                data['city'] = 'RAW'
            elif 'MULTAN' in raw_city or 'MUL' in raw_city:
                data['city'] = 'MUL'
            elif 'FAISALABAD' in raw_city or 'FSD' in raw_city:
                data['city'] = 'FSD'
            elif 'PESHAWAR' in raw_city or 'PEW' in raw_city:
                data['city'] = 'PEW'
            elif 'QUETTA' in raw_city or 'QTA' in raw_city:
                data['city'] = 'QTA'
            else:
                data['city'] = raw_city[:20]

        # Normalize doc_charges fields safely
        if 'doc_charges_amount' in data and (data['doc_charges_amount'] == '' or data['doc_charges_amount'] is None):
            data['doc_charges_amount'] = '0'
        if 'doc_charges_month' in data and data['doc_charges_month'] is None:
            data['doc_charges_month'] = ''

        return super().to_internal_value(data)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        doc_en = attrs.get('doc_charges_enabled', getattr(self.instance, 'doc_charges_enabled', False) if self.instance else False)
        doc_amt = attrs.get('doc_charges_amount', getattr(self.instance, 'doc_charges_amount', 0) if self.instance else 0)
        doc_mo = attrs.get('doc_charges_month', getattr(self.instance, 'doc_charges_month', '') if self.instance else '')
        if doc_en:
            from decimal import Decimal
            if not doc_mo or len(str(doc_mo).strip()) != 7:
                raise serializers.ValidationError({'doc_charges_month': 'Please select the deduction month (YYYY-MM) when Doc Charges is enabled.'})
            try:
                if Decimal(str(doc_amt or 0)) <= 0:
                    raise serializers.ValidationError({'doc_charges_amount': 'Please enter a valid positive Doc Charges amount (PKR).'})
            except Exception:
                raise serializers.ValidationError({'doc_charges_amount': 'Invalid Doc Charges amount.'})
        company_id = get_current_company()
        if not company_id and 'request' in self.context and self.context['request']:
            company_id = self.context['request'].META.get('HTTP_X_COMPANY_ID') or getattr(self.context['request'].user, 'company_id', None)
        if not company_id and self.instance:
            company_id = getattr(self.instance, 'company_id', None)

        # 1. Phone validation (exact 11 digits)
        phone = attrs.get('phone')
        if phone:
            raw_phone = str(phone).strip()
            digits_phone = ''.join(filter(str.isdigit, raw_phone))
            if len(digits_phone) != 11:
                raise serializers.ValidationError({
                    'phone': "Mobile number must be exactly 11 digits (e.g. 03001234567)."
                })
            attrs['phone'] = digits_phone

        # 2. CNIC format & uniqueness validation
        cnic = attrs.get('cnic_number')
        if cnic:
            raw_cnic_str = str(cnic).strip()
            digits_cnic = ''.join(filter(str.isdigit, raw_cnic_str))
            if len(digits_cnic) != 13:
                raise serializers.ValidationError({
                    'cnic_number': "CNIC must be exactly 13 digits in standard format (XXXXX-XXXXXXX-X)."
                })
            formatted_cnic = f"{digits_cnic[:5]}-{digits_cnic[5:12]}-{digits_cnic[12]}"

            if company_id:
                dup_cnic = Employee.objects.filter(
                    company_id=company_id,
                    is_deleted=False
                ).filter(
                    models.Q(cnic_number=formatted_cnic) | models.Q(cnic_number=digits_cnic)
                )
                if self.instance:
                    dup_cnic = dup_cnic.exclude(pk=self.instance.pk)
                dup_emp = dup_cnic.first()
                if dup_emp:
                    emp_name = f"{dup_emp.first_name} {dup_emp.last_name or ''}".strip()
                    code = dup_emp.previous_employee_code or dup_emp.employee_code
                    raise serializers.ValidationError({
                        'cnic_number': f"This CNIC is already assigned to {emp_name} ({code}). Please enter a unique CNIC."
                    })
            attrs['cnic_number'] = formatted_cnic

        # 3. Badge / Previous Employee Code uniqueness
        badge_code = attrs.get('previous_employee_code')
        if badge_code:
            code_str = str(badge_code).strip()
            if code_str and company_id:
                dup_code = Employee.objects.filter(
                    company_id=company_id,
                    is_deleted=False
                ).filter(
                    models.Q(previous_employee_code__iexact=code_str) |
                    models.Q(employee_code__iexact=code_str)
                )
                if self.instance:
                    dup_code = dup_code.exclude(pk=self.instance.pk)
                dup_emp_code = dup_code.first()
                if dup_emp_code:
                    emp_name = f"{dup_emp_code.first_name} {dup_emp_code.last_name or ''}".strip()
                    existing_code = dup_emp_code.previous_employee_code or dup_emp_code.employee_code
                    raise serializers.ValidationError({
                        'previous_employee_code': f"Employee Code / Badge '{code_str}' is already assigned to {emp_name} ({existing_code})."
                    })
            attrs['previous_employee_code'] = code_str

        # 4. Active Blacklist Check
        if company_id:
            from hrm.models import BlacklistedIndividual
            bl_q = models.Q()
            if attrs.get('cnic_number'):
                bl_q |= models.Q(cnic_number=attrs['cnic_number'])
            if attrs.get('phone'):
                bl_q |= models.Q(phone_number=attrs['phone'])
            if bl_q:
                bl_rec = BlacklistedIndividual.objects.filter(
                    company_id=company_id,
                    is_active_blacklist=True
                ).filter(bl_q).first()
                if bl_rec and (not self.instance or attrs.get('employment_status') == 'ACTIVE'):
                    raise serializers.ValidationError({
                        'cnic_number': f"This individual '{bl_rec.full_name}' (CNIC: {bl_rec.cnic_number}) is BLACKLISTED. Reason: {bl_rec.reason}. Cannot register or activate without formal executive delisting."
                    })

        return attrs

    def get_doc_charges_status(self, obj):
        if not getattr(obj, 'doc_charges_enabled', False) or float(getattr(obj, 'doc_charges_amount', 0) or 0) <= 0:
            return 'NONE'
        if getattr(obj, 'doc_charges_paid', False):
            return 'PAID'
        bulk_paid = self.context.get('_bulk_paid_doc_pairs')
        if bulk_paid is not None:
            if (str(obj.id), (getattr(obj, 'doc_charges_month', '') or '').strip()) in bulk_paid:
                return 'PAID'
            return 'PENDING'
        try:
            from finance.models import SalarySheetLine
            paid_line_exists = SalarySheetLine.objects.filter(
                company_id=obj.company_id,
                employee_id=obj.id,
                salary_sheet__month=obj.doc_charges_month,
                salary_sheet__is_deleted=False,
                is_deleted=False,
                payment_status='PAID',
                doc_charges__gt=0,
            ).exists()
            if paid_line_exists:
                return 'PAID'
        except Exception:
            pass
        return 'PENDING'

    def get_is_blacklisted(self, obj):
        bulk_bl = self.context.get('_bulk_blacklist')
        if bulk_bl is not None:
            if str(obj.id) in bulk_bl.get('emp_ids', ()):
                return True
            if obj.cnic_number and str(obj.cnic_number).strip() in bulk_bl.get('cnics', ()):
                return True
            obj_phone = getattr(obj, 'phone', None) or getattr(obj, 'telephone_number', None)
            if obj_phone:
                digits = ''.join(ch for ch in str(obj_phone) if ch.isdigit())
                tail = digits[-10:] if len(digits) >= 7 else str(obj_phone).strip()
                if tail and any(tail in bp or bp in tail for bp in bulk_bl.get('phones10', ())):
                    return True
            return False
        try:
            from hrm.models import BlacklistedIndividual
            from django.db.models import Q
            q = Q(employee=obj)
            if obj.cnic_number:
                q |= Q(cnic_number=obj.cnic_number)
            obj_phone = getattr(obj, 'phone', None) or getattr(obj, 'telephone_number', None)
            if obj_phone:
                q |= Q(phone_number__icontains=str(obj_phone)[-10:])
            return BlacklistedIndividual.objects.filter(
                company_id=obj.company_id,
                is_active_blacklist=True
            ).filter(q).exists()
        except Exception:
            return False

    def get_architecture_state(self, obj):
        from hrm.services.compatibility import get_hr_architecture_state
        return get_hr_architecture_state(obj)

    def get_preferred_payment_destination(self, obj):
        try:
            prefetched = getattr(obj, '_prefetched_objects_cache', {})
            if 'payment_destinations' in prefetched:
                active_dests = [d for d in obj.payment_destinations.all() if getattr(d, 'is_active', False)]
                dest = next((d for d in active_dests if getattr(d, 'is_preferred', False)), None) or (active_dests[0] if active_dests else None)
            else:
                dest = obj.payment_destinations.filter(is_active=True, is_preferred=True).first()
                if not dest:
                    dest = obj.payment_destinations.filter(is_active=True).first()
            if dest:
                return {
                    'id': str(dest.id),
                    'payment_method': dest.payment_method,
                    'bank_name': dest.bank_name,
                    'account_title': dest.account_title,
                    'account_number': dest.account_number,
                    'iban': dest.iban,
                    'wallet_provider': dest.wallet_provider,
                    'wallet_number': dest.wallet_number,
                    'is_preferred': dest.is_preferred,
                }
        except Exception:
            pass
        return None

    def get_deployed_site_name(self, obj):
        bulk_deps = self.context.get('_bulk_active_deployments')
        if bulk_deps is not None:
            entry = bulk_deps.get(str(obj.id))
            return entry[1] if entry else 'Undeployed'
        try:
            from operations.models import Deployment, DeploymentStatus
            dep = Deployment.objects.filter(
                employee=obj,
                status=DeploymentStatus.ACTIVE,
                is_deleted=False
            ).select_related('site', 'crm_entity').first()
            if dep and dep.site:
                client = dep.crm_entity.name if dep.crm_entity else ''
                site = dep.site.name or ''
                return f"{client} — {site}" if client and site and client != site else (site or client)
        except Exception:
            pass
        return "Undeployed"

    def get_deployment_status(self, obj):
        bulk_deps = self.context.get('_bulk_active_deployments')
        if bulk_deps is not None:
            entry = bulk_deps.get(str(obj.id))
            return entry[0] if entry else 'UNDEPLOYED'
        try:
            from operations.models import Deployment, DeploymentStatus
            if Deployment.objects.filter(
                employee=obj,
                status=DeploymentStatus.ACTIVE,
                is_deleted=False
            ).exists():
                return 'DEPLOYED'
        except Exception:
            pass
        return 'UNDEPLOYED'

    def _sync_payment_destination(self, employee, validated_data):
        payment_method = validated_data.pop('payment_method', None)
        bank_name = validated_data.pop('bank_name', '')
        account_title = validated_data.pop('account_title', '')
        account_number = validated_data.pop('account_number', '')
        iban = validated_data.pop('iban', '')
        wallet_provider = validated_data.pop('wallet_provider', '')
        wallet_number = validated_data.pop('wallet_number', '')

        if payment_method or bank_name or account_number or wallet_number:
            from finance.models import EmployeePaymentDestination
            method = payment_method or ('WALLET' if wallet_number else ('BANK_TRANSFER' if account_number else 'CASH'))
            dest = employee.payment_destinations.filter(is_preferred=True, is_active=True).first()
            if not dest:
                dest = employee.payment_destinations.filter(is_active=True).first()
            
            if dest:
                dest.payment_method = method
                if bank_name:
                    dest.bank_name = bank_name
                if account_title:
                    dest.account_title = account_title
                if account_number:
                    dest.account_number = account_number
                if iban:
                    dest.iban = iban
                if wallet_provider:
                    dest.wallet_provider = wallet_provider
                if wallet_number:
                    dest.wallet_number = wallet_number
                dest.save()
            else:
                EmployeePaymentDestination.objects.create(
                    company=employee.company,
                    employee=employee,
                    payment_method=method,
                    bank_name=bank_name or '',
                    account_title=account_title or '',
                    account_number=account_number or '',
                    iban=iban or '',
                    wallet_provider=wallet_provider or '',
                    wallet_number=wallet_number or '',
                    is_preferred=True,
                    is_active=True,
                )

    def create(self, validated_data):
        payment_keys = ['payment_method', 'bank_name', 'account_title', 'account_number', 'iban', 'wallet_provider', 'wallet_number']
        payment_data = {k: validated_data.pop(k, None) for k in payment_keys if k in validated_data}
        employee = super().create(validated_data)
        if payment_data:
            self._sync_payment_destination(employee, payment_data)
        return employee

    def update(self, instance, validated_data):
        payment_keys = ['payment_method', 'bank_name', 'account_title', 'account_number', 'iban', 'wallet_provider', 'wallet_number']
        payment_data = {k: validated_data.pop(k, None) for k in payment_keys if k in validated_data}
        employee = super().update(instance, validated_data)
        if payment_data:
            self._sync_payment_destination(employee, payment_data)
        return employee

class EmploymentSerializer(BaseTenantSerializer):
    class Meta:
        model = Employment
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmployeeRecordSerializer(BaseTenantSerializer):
    architecture_state = serializers.SerializerMethodField()
    employee = serializers.PrimaryKeyRelatedField(read_only=True)
    crm_entity = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = EmployeeRecord
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'employee', 'crm_entity']

    def get_architecture_state(self, obj):
        from hrm.services.compatibility import get_hr_architecture_state
        return get_hr_architecture_state(obj)

class AttendanceSerializer(BaseTenantSerializer):
    class Meta:
        model = Attendance
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']


from .models import (
    Candidate, CandidateDocument, CandidateVerification,
    WorkforceAttendance, Shift, WorkSchedule, LeaveType, LeaveBalance, LeaveRequest, Holiday, OvertimeRecord,
    EmployeeAttendanceState, JumpRecord
)

class WorkforceAttendanceSerializer(BaseTenantSerializer):
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    employee_code = serializers.CharField(source='employee.display_code', read_only=True)
    site_name = serializers.CharField(source='site.name', read_only=True)
    post_name = serializers.CharField(source='post.post_name', read_only=True)
    shift_name = serializers.CharField(source='shift.name', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.get_full_name', read_only=True)

    class Meta:
        model = WorkforceAttendance
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmployeeAttendanceStateSerializer(BaseTenantSerializer):
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    employee_code = serializers.CharField(source='employee.display_code', read_only=True)

    class Meta:
        model = EmployeeAttendanceState
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class JumpRecordSerializer(BaseTenantSerializer):
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    employee_code = serializers.CharField(source='employee.display_code', read_only=True)
    reinstated_by_name = serializers.CharField(source='reinstated_by.get_full_name', read_only=True)
    resolved_by_name = serializers.CharField(source='resolved_by.get_full_name', read_only=True)

    class Meta:
        model = JumpRecord
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class ShiftSerializer(BaseTenantSerializer):
    duration_hours = serializers.FloatField(read_only=True)

    class Meta:
        model = Shift
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class WorkScheduleSerializer(BaseTenantSerializer):
    class Meta:
        model = WorkSchedule
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class LeaveTypeSerializer(BaseTenantSerializer):
    class Meta:
        model = LeaveType
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class LeaveBalanceSerializer(BaseTenantSerializer):
    class Meta:
        model = LeaveBalance
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'remaining']

class LeaveRequestSerializer(BaseTenantSerializer):
    employee_name = serializers.SerializerMethodField()
    employee_code = serializers.SerializerMethodField()
    classification = serializers.CharField(source='employee.classification', read_only=True)
    leave_type_name = serializers.CharField(source='leave_type.name', read_only=True)
    approved_by_name = serializers.SerializerMethodField()

    def get_employee_name(self, obj):
        return f"{obj.employee.first_name} {obj.employee.last_name}".strip() if obj.employee else ''

    def get_employee_code(self, obj):
        if not obj.employee:
            return ''
        return obj.employee.previous_employee_code or obj.employee.employee_code or ''

    def get_approved_by_name(self, obj):
        if not obj.approved_by:
            return ''
        return obj.approved_by.get_full_name() or obj.approved_by.username or ''

    class Meta:
        model = LeaveRequest
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'status', 'approved_by', 'approved_at', 'rejection_reason', 'applied_to_attendance', 'applied_at']

    def to_internal_value(self, data):
        data = data.copy() if hasattr(data, 'copy') else dict(data)
        if not data.get('requested_days') and data.get('start_date') and data.get('end_date'):
            try:
                from datetime import date
                sd = date.fromisoformat(str(data['start_date'])[:10])
                ed = date.fromisoformat(str(data['end_date'])[:10])
                data['requested_days'] = max(1, (ed - sd).days + 1)
            except Exception:
                pass
        return super().to_internal_value(data)

class HolidaySerializer(BaseTenantSerializer):
    class Meta:
        model = Holiday
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class OvertimeRecordSerializer(BaseTenantSerializer):
    class Meta:
        model = OvertimeRecord
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted', 'status', 'approved_by', 'approved_at']


# ============================================================================
# PHASE 7D: UNIVERSAL PAYROLL FOUNDATION SERIALIZERS
# ============================================================================

from hrm.models import (
    SalaryComponent, SalaryStructure, SalaryStructureComponent, EmployeeSalaryAssignment,
    PayrollPeriod, PayrollRun, Payslip, PayslipLine
)

class SalaryComponentSerializer(BaseTenantSerializer):
    class Meta:
        model = SalaryComponent
        fields = [
            'id', 'company', 'name', 'code', 'description', 'component_type',
            'calculation_type', 'is_taxable', 'is_recurring', 'display_order',
            'is_active', 'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class SalaryStructureComponentSerializer(BaseTenantSerializer):
    salary_component_detail = SalaryComponentSerializer(source='salary_component', read_only=True)
    
    class Meta:
        model = SalaryStructureComponent
        fields = [
            'id', 'company', 'salary_structure', 'salary_component', 'salary_component_detail',
            'sequence', 'amount', 'percentage', 'effective_from', 'effective_to',
            'is_active', 'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class SalaryStructureSerializer(BaseTenantSerializer):
    components = SalaryStructureComponentSerializer(many=True, read_only=True)
    
    class Meta:
        model = SalaryStructure
        fields = [
            'id', 'company', 'name', 'code', 'description', 'currency',
            'effective_from', 'effective_to', 'is_active', 'components',
            'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class EmployeeSalaryAssignmentSerializer(BaseTenantSerializer):
    class Meta:
        model = EmployeeSalaryAssignment
        fields = [
            'id', 'company', 'employee', 'employment', 'salary_structure', 'currency',
            'base_salary', 'house_rent_allowance', 'conveyance_allowance',
            'maintenance_allowance', 'disturbance_allowance', 'income_tax', 'eobi_amount',
            'preferred_payment_mode', 'single_ot_rate', 'double_ot_rate',
            'effective_from', 'effective_to', 'status', 'notes',
            'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class PayrollPeriodSerializer(BaseTenantSerializer):
    class Meta:
        model = PayrollPeriod
        fields = [
            'id', 'company', 'name', 'start_date', 'end_date', 'payment_date',
            'status', 'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class PayrollRunSerializer(BaseTenantSerializer):
    class Meta:
        model = PayrollRun
        fields = [
            'id', 'company', 'payroll_period', 'run_number', 'status',
            'processed_at', 'finalized_at', 'notes', 'finalized_by',
            'journal_entry', 'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = [
            'id', 'company', 'run_number', 'processed_at', 'finalized_at',
            'finalized_by', 'journal_entry', 'created_at', 'updated_at', 'is_deleted'
        ]

class PayslipLineSerializer(BaseTenantSerializer):
    salary_component_detail = SalaryComponentSerializer(source='salary_component', read_only=True)
    
    class Meta:
        model = PayslipLine
        fields = [
            'id', 'company', 'payslip', 'salary_component', 'salary_component_detail',
            'description', 'component_type', 'amount', 'sequence',
            'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class PayslipSerializer(BaseTenantSerializer):
    lines = PayslipLineSerializer(many=True, read_only=True)
    employee_code = serializers.CharField(source='employee.display_code', read_only=True)
    previous_employee_code = serializers.CharField(source='employee.previous_employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.get_full_name', read_only=True)
    department_name = serializers.CharField(source='employee.department.name', read_only=True)
    designation_name = serializers.CharField(source='employee.designation.name', read_only=True)
    stop_payment_by_name = serializers.CharField(source='stop_payment_by.get_full_name', read_only=True)
    
    class Meta:
        model = Payslip
        fields = [
            'id', 'company', 'payroll_run', 'employee', 'employment',
            'employee_code', 'previous_employee_code', 'employee_name', 'department_name', 'designation_name',
            'salary_assignment', 'payslip_number', 'status', 'currency',
            'gross_amount', 'deduction_amount', 'tax_amount', 'net_amount', 'lines',
            'is_stop_payment', 'stop_payment_reason', 'stop_payment_at', 'stop_payment_by', 'stop_payment_by_name',
            'created_at', 'updated_at', 'is_deleted'
        ]
        read_only_fields = [
            'id', 'company', 'payslip_number', 'gross_amount', 'deduction_amount',
            'tax_amount', 'net_amount', 'stop_payment_at', 'stop_payment_by',
            'created_at', 'updated_at', 'is_deleted'
        ]

from hrm.models import    PayrollDisbursement, PayslipDisbursement, CompanyPayrollPolicy, PayrollAccountingConfiguration

class CompanyPayrollPolicySerializer(BaseTenantSerializer):
    class Meta:
        model = CompanyPayrollPolicy
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']

class PayrollAccountingConfigurationSerializer(BaseTenantSerializer):
    class Meta:
        model = PayrollAccountingConfiguration
        fields = '__all__'
        read_only_fields = ['id', 'company', 'created_at', 'updated_at', 'is_deleted']


# ============================================================================
# PHASE C-1: RECRUITMENT & VETTING
# ============================================================================

class CandidateDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateDocument
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class CandidateVerificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateVerification
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class CandidateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='full_name', read_only=True)
    full_name = serializers.CharField(read_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True, default='')
    last_name = serializers.CharField(required=False, allow_blank=True, default='')
    documents = CandidateDocumentSerializer(many=True, read_only=True)
    verifications = CandidateVerificationSerializer(many=True, read_only=True)
    applied_designation_name = serializers.CharField(source='applied_designation.name', read_only=True)
    
    class Meta:
        model = Candidate
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at', 'candidate_number', 'converted_employee']

    def to_internal_value(self, data):
        ret = super().to_internal_value(data)
        raw_name = data.get('name') or data.get('full_name') or data.get('first_name') or ''
        if raw_name:
            ret['first_name'] = str(raw_name).strip()
            ret['last_name'] = str(data.get('last_name') or '').strip()
        return ret

# ==============================================================================
# PHASE C-6: STATUTORY PAYROLL & PAYROLL DISBURSEMENT
# ==============================================================================
from .models import (
    StatutoryScheme, StatutoryRule, EmployeeStatutoryEnrollment,
    PayslipStatutoryDeduction, PayrollDisbursement, PayslipDisbursement
)

class StatutoryRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = StatutoryRule
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class StatutorySchemeSerializer(serializers.ModelSerializer):
    rules = StatutoryRuleSerializer(many=True, read_only=True)
    class Meta:
        model = StatutoryScheme
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class EmployeeStatutoryEnrollmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = EmployeeStatutoryEnrollment
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class PayslipStatutoryDeductionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayslipStatutoryDeduction
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class PayslipDisbursementSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayslipDisbursement
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

class PayrollDisbursementSerializer(serializers.ModelSerializer):
    payslips = PayslipDisbursementSerializer(many=True, read_only=True)
    class Meta:
        model = PayrollDisbursement
        fields = '__all__'
        read_only_fields = ['company', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']


# ============================================================================
# Phase S-5H: Workforce Lifecycle Action Serializers
# ============================================================================

class PromoteDesignationActionSerializer(serializers.Serializer):
    new_designation = serializers.UUIDField()
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    is_promotion = serializers.BooleanField(required=False, default=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ChangeDepartmentActionSerializer(serializers.Serializer):
    new_department = serializers.UUIDField()
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ChangeClassificationActionSerializer(serializers.Serializer):
    new_classification = serializers.ChoiceField(choices=['DIRECT', 'INDIRECT'])
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ReviseSalaryActionSerializer(serializers.Serializer):
    base_salary = serializers.DecimalField(max_digits=12, decimal_places=2)
    house_rent_allowance = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    conveyance_allowance = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    maintenance_allowance = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    disturbance_allowance = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    income_tax = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    eobi_amount = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
    preferred_payment_mode = serializers.CharField(max_length=50, required=False, allow_blank=True, default='')
    effective_date = serializers.DateField(required=True)
    daily_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    single_ot_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0)
    double_ot_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, default=0)
    currency = serializers.UUIDField(required=False, allow_null=True)
    salary_structure = serializers.UUIDField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class TransferDeploymentActionSerializer(serializers.Serializer):
    new_site = serializers.UUIDField()
    new_post = serializers.UUIDField(required=False, allow_null=True)
    new_service_contract = serializers.UUIDField(required=False, allow_null=True)
    new_designation = serializers.UUIDField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, default=date.today)
    relief_reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class RelieveDeploymentActionSerializer(serializers.Serializer):
    relieved_date = serializers.DateField(required=False, default=date.today)
    relief_reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class SuspendEmployeeActionSerializer(serializers.Serializer):
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ReinstateEmployeeActionSerializer(serializers.Serializer):
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ResignEmployeeActionSerializer(serializers.Serializer):
    resignation_date = serializers.DateField(required=False, default=date.today)
    last_working_date = serializers.DateField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notice_details = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class TerminateEmployeeActionSerializer(serializers.Serializer):
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    category = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ResolveJumpActionSerializer(serializers.Serializer):
    outcome = serializers.ChoiceField(choices=['RETURNED', 'REINSTATED', 'RESIGNED', 'TERMINATED', 'OTHER'])
    jump_record_id = serializers.UUIDField(required=False, allow_null=True)
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class RehireEmployeeActionSerializer(serializers.Serializer):
    new_employee_code = serializers.CharField(required=True)
    rehire_date = serializers.DateField(required=False, default=date.today)
    designation = serializers.UUIDField(required=False, allow_null=True)
    department = serializers.UUIDField(required=False, allow_null=True)
    classification = serializers.ChoiceField(choices=['DIRECT', 'INDIRECT'], required=False, allow_null=True)
    base_salary = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, allow_null=True)
    daily_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    single_ot_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    double_ot_rate = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class CreateLifecycleEventActionSerializer(serializers.Serializer):
    event_type = serializers.CharField(max_length=50)
    effective_date = serializers.DateField(required=False, default=date.today)
    old_value = serializers.CharField(required=False, allow_blank=True, default='')
    new_value = serializers.CharField(required=False, allow_blank=True, default='')
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    metadata = serializers.JSONField(required=False, default=dict)

class ReportOSLActionSerializer(serializers.Serializer):
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    reported_by_department = serializers.ChoiceField(choices=['HR', 'OPERATIONS'], default='HR')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class CancelOSLActionSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class ConfirmOSLActionSerializer(serializers.Serializer):
    effective_date = serializers.DateField(required=False, default=date.today)
    reason = serializers.CharField(required=False, allow_blank=True, default='')
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class BlacklistedIndividualSerializer(serializers.ModelSerializer):
    blacklisted_by_name = serializers.SerializerMethodField()
    removed_by_name = serializers.SerializerMethodField()
    father_name = serializers.SerializerMethodField()
    designation_name = serializers.SerializerMethodField()
    department_name = serializers.SerializerMethodField()
    employment_status = serializers.SerializerMethodField()
    blacklisted_date = serializers.SerializerMethodField()

    class Meta:
        from hrm.models import BlacklistedIndividual
        model = BlacklistedIndividual
        fields = [
            'id',
            'company',
            'employee',
            'full_name',
            'father_name',
            'cnic_number',
            'phone_number',
            'previous_employee_code',
            'designation_name',
            'department_name',
            'employment_status',
            'reason',
            'category',
            'blacklisted_at',
            'blacklisted_date',
            'blacklisted_by',
            'blacklisted_by_name',
            'is_active_blacklist',
            'removed_at',
            'removed_by',
            'removed_by_name',
            'removal_reason',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'company', 'blacklisted_at', 'blacklisted_by', 'removed_at', 'removed_by', 'created_at', 'updated_at']

    def get_blacklisted_by_name(self, obj):
        return obj.blacklisted_by.get_full_name() or obj.blacklisted_by.username if obj.blacklisted_by else None

    def get_removed_by_name(self, obj):
        return obj.removed_by.get_full_name() or obj.removed_by.username if obj.removed_by else None

    def get_father_name(self, obj):
        return obj.employee.father_name if obj.employee else ''

    def get_designation_name(self, obj):
        return obj.employee.designation.name if (obj.employee and obj.employee.designation) else ''

    def get_department_name(self, obj):
        return obj.employee.department.name if (obj.employee and obj.employee.department) else ''

    def get_employment_status(self, obj):
        return obj.employee.employment_status if obj.employee else ''

    def get_blacklisted_date(self, obj):
        return obj.blacklisted_at.strftime('%Y-%m-%d') if obj.blacklisted_at else None


class DelistBlacklistActionSerializer(serializers.Serializer):
    removal_reason = serializers.CharField(required=True)


class FullAndFinalSettlementSerializer(serializers.ModelSerializer):
    processed_by_name = serializers.SerializerMethodField()
    can_undo = serializers.SerializerMethodField()
    undo_expires_at = serializers.SerializerMethodField()

    class Meta:
        from hrm.models import FullAndFinalSettlement
        model = FullAndFinalSettlement
        fields = '__all__'
        read_only_fields = ['id', 'company', 'settlement_number', 'processed_by', 'processed_at', 'created_at', 'updated_at']

    def get_processed_by_name(self, obj):
        if obj.processed_by:
            return obj.processed_by.get_full_name() or obj.processed_by.username or obj.processed_by.email
        return None

    def get_can_undo(self, obj):
        from hrm.services.lifecycle_service import LifecycleService
        can_undo, _ = LifecycleService.get_full_and_final_undo_window(obj)
        return can_undo

    def get_undo_expires_at(self, obj):
        from hrm.services.lifecycle_service import LifecycleService
        _, expires_at = LifecycleService.get_full_and_final_undo_window(obj)
        return expires_at.isoformat() if expires_at else None
