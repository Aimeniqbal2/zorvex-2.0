import logging
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import viewsets, filters, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from erp_core.views import TenantModelViewSet
from erp_core.permissions import RolePermission
from erp_core.middleware import get_current_company
from platform_core.permissions import ModulePermission

logger = logging.getLogger(__name__)
from .models import (
    Department, Position, Designation, Employee, Employment,
    EmployeeRecord, Attendance
)
from .serializers import (
    DepartmentSerializer, PositionSerializer, DesignationSerializer,
    EmployeeSerializer, EmploymentSerializer,
    EmployeeRecordSerializer, AttendanceSerializer
)

class DepartmentViewSet(TenantModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated]

class PositionViewSet(TenantModelViewSet):
    queryset = Position.objects.select_related('department').all()
    serializer_class = PositionSerializer
    permission_classes = [IsAuthenticated]

class DesignationViewSet(TenantModelViewSet):
    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer
    permission_classes = [IsAuthenticated]


def check_security_workforce_access(request, employee):
    """
    Enforces the 5 security workforce authorization pillars:
    1. Tenant Isolation
    2. Company Industry Capability
    3. Enabled CompanyModule
    4. UserModuleAccess / access_mode
    5. RBAC permissions
    """
    from rest_framework.exceptions import PermissionDenied
    from erp_core.middleware import get_current_company
    from platform_core.services import is_module_enabled

    # 1. Tenant Isolation
    active_company_id = get_current_company()
    if not active_company_id and not request.user.is_superuser:
        active_company_id = getattr(request.user, 'company_id', None)

    if active_company_id and str(employee.company_id) != str(active_company_id):
        raise PermissionDenied("Cross-tenant access prohibited.")

    if not request.user.is_superuser and getattr(request.user, 'company_id', None):
        if str(employee.company_id) != str(request.user.company_id):
            raise PermissionDenied("Cross-tenant access prohibited.")

    # 2. Industry Capability
    company = employee.company
    is_sec = str(getattr(company, 'business_type', '')).lower() == 'security'
    if not is_sec:
        try:
            from industries.common.registry import get_industry_package
            pkg = get_industry_package(company.business_type)
            is_sec = bool(pkg and pkg.code == 'security')
        except Exception:
            is_sec = False
    if not is_sec:
        raise PermissionDenied("This operation is only available for security industry companies.")

    # 3. Enabled CompanyModule
    if not is_module_enabled(company.id, 'hr'):
        raise PermissionDenied("HR module is disabled for this company.")
    if not (is_module_enabled(company.id, 'operations') or is_module_enabled(company.id, 'security_ops')):
        raise PermissionDenied("Security operations module is disabled for this company.")

    # 4. UserModuleAccess / access_mode
    if not request.user.is_superuser:
        if getattr(request.user, 'access_mode', 'FULL_COMPANY') == 'CUSTOM':
            granted = set(request.user.custom_module_access.filter(enabled=True).values_list('module__code', flat=True))
            if 'hr' not in granted:
                raise PermissionDenied("User does not have custom module access to HR.")
            # If the guard is restricted (exclusive HR control lock), HR users with 'hr' module access are authorized to manage deployments.
            # Otherwise, general deployment records require explicit grant to security operations.
            is_guard_restricted = bool(getattr(employee, 'is_restricted', False))
            if not is_guard_restricted and not ({'operations', 'security_ops', 'guards_staff'} & granted):
                raise PermissionDenied("User does not have custom module access to security operations.")

    # 5. RBAC permissions
    if not request.user.is_superuser:
        role = getattr(request.user, 'role', None)
        company_role = getattr(request.user, 'company_role', None)
        perms = set(company_role.permissions) if company_role and hasattr(company_role, 'permissions') else set()

        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            allowed_roles = ['admin', 'super_admin', 'manager', 'staff']
            if role not in allowed_roles and not ({'operations.read', 'hrm.view_employee', 'hrm.read'} & perms):
                raise PermissionDenied("Insufficient read permissions for security workforce records.")
        else:
            allowed_roles = ['admin', 'super_admin', 'manager']
            if role not in allowed_roles and not ({'hrm.change_employee', 'operations.write'} & perms):
                raise PermissionDenied("Insufficient permissions to perform this security workforce action.")


from rest_framework.pagination import PageNumberPagination

class EmployeePagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = 'page_size'
    max_page_size = 2000

class EmployeeViewSet(TenantModelViewSet):
    required_module = 'hr'
    queryset = Employee.objects.select_related(
        'user', 'crm_entity', 'department', 'position', 'designation', 'branch'
    ).prefetch_related(
        'next_of_kin', 'documents', 'trainings', 'history_logs', 'salary_assignments', 'statutory_enrollments'
    ).all()
    serializer_class = EmployeeSerializer
    permission_classes = [IsAuthenticated, ModulePermission]
    pagination_class = EmployeePagination

    def get_queryset(self):
        qs = super().get_queryset()
        if not hasattr(self, 'request') or not self.request:
            return qs
        classification = self.request.query_params.get('classification') or self.request.query_params.get('workforce_type')
        if classification:
            qs = qs.filter(classification=classification)
        department = self.request.query_params.get('department')
        if department:
            qs = qs.filter(department_id=department)
        designation = self.request.query_params.get('designation')
        if designation:
            qs = qs.filter(designation_id=designation)
        employment_status = self.request.query_params.get('employment_status')
        if employment_status:
            if str(employment_status).upper() == 'OSL':
                qs = qs.filter(employment_status__in=['OSL', 'JUMP'])
            else:
                qs = qs.filter(employment_status=employment_status)
        background_type = self.request.query_params.get('background_type')
        if background_type:
            qs = qs.filter(background_type=background_type)
        city = self.request.query_params.get('city') or self.request.query_params.get('station')
        if city and city.strip().upper() not in ('ALL', ''):
            qs = qs.filter(city__iexact=city.strip())
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            if is_active.lower() in ('true', '1'):
                qs = qs.filter(is_active=True)
            elif is_active.lower() in ('false', '0'):
                qs = qs.filter(is_active=False)
        joining_date_from = self.request.query_params.get('joining_date_from') or self.request.query_params.get('hire_date_from')
        if joining_date_from and str(joining_date_from).strip():
            try:
                from datetime import datetime
                parsed_from = datetime.strptime(str(joining_date_from).strip(), '%Y-%m-%d').date()
                qs = qs.filter(hire_date__gte=parsed_from)
            except (ValueError, TypeError):
                pass
        joining_date_to = self.request.query_params.get('joining_date_to') or self.request.query_params.get('hire_date_to')
        if joining_date_to and str(joining_date_to).strip():
            try:
                from datetime import datetime
                parsed_to = datetime.strptime(str(joining_date_to).strip(), '%Y-%m-%d').date()
                qs = qs.filter(hire_date__lte=parsed_to)
            except (ValueError, TypeError):
                pass
        cnic_expiring = self.request.query_params.get('cnic_expiring')
        if cnic_expiring and str(cnic_expiring).lower() in ('true', '1'):
            from datetime import date, timedelta
            today = date.today()
            six_months_ahead = today + timedelta(days=183)
            qs = qs.filter(
                cnic_expiry_date__isnull=False,
                cnic_expiry_date__lte=six_months_ahead
            ).order_by('cnic_expiry_date')
        site_id = self.request.query_params.get('site_id') or self.request.query_params.get('location_id')
        client_id = self.request.query_params.get('client_id')
        deployment_status = self.request.query_params.get('deployment_status')
        if deployment_status or site_id or client_id:
            try:
                from operations.models import Deployment, DeploymentStatus
                dep_qs = Deployment.objects.filter(
                    status=DeploymentStatus.ACTIVE,
                    is_deleted=False
                )
                if site_id:
                    dep_qs = dep_qs.filter(site_id=site_id)
                if client_id:
                    dep_qs = dep_qs.filter(site__crm_entity_id=client_id)
                active_dep_emp_ids = dep_qs.values_list('employee_id', flat=True).distinct()
                if str(deployment_status).upper() == 'DEPLOYED' or site_id or client_id:
                    qs = qs.filter(id__in=active_dep_emp_ids)
                elif str(deployment_status).upper() == 'UNDEPLOYED':
                    qs = qs.exclude(id__in=active_dep_emp_ids)
            except Exception:
                pass

        status_param = self.request.query_params.get('status')
        if status_param and str(status_param).upper() != 'ALL':
            if str(status_param).upper() == 'ACTIVE':
                qs = qs.filter(is_active=True, employment_status='ACTIVE')
            elif str(status_param).upper() == 'INACTIVE':
                qs = qs.filter(is_active=False)
            else:
                qs = qs.filter(employment_status=str(status_param).upper())

        code_param = self.request.query_params.get('employee_code') or self.request.query_params.get('code')
        if code_param:
            from django.db.models import Q
            c_val = str(code_param).strip()
            c_no_zero = c_val.lstrip('0')
            q_code = Q(previous_employee_code__iexact=c_val) | Q(employee_code__iexact=c_val)
            if c_no_zero:
                q_code |= Q(previous_employee_code__iexact=c_no_zero)
            qs = qs.filter(q_code)

        search = self.request.query_params.get('search')
        search_field = (self.request.query_params.get('search_field') or 'ALL').upper()
        if search:
            from django.db.models import Q
            s_val = str(search).strip()
            s_no_zero = s_val.lstrip('0')
            q_code = Q(previous_employee_code__icontains=s_val) | Q(employee_code__icontains=s_val)
            if s_no_zero:
                q_code |= Q(previous_employee_code__icontains=s_no_zero)

            if search_field == 'NAME':
                qs = qs.filter(Q(first_name__icontains=s_val) | Q(last_name__icontains=s_val) | Q(father_name__icontains=s_val))
            elif search_field == 'CODE':
                qs = qs.filter(q_code)
            elif search_field == 'CNIC':
                qs = qs.filter(cnic_number__icontains=s_val)
            elif search_field == 'PHONE':
                qs = qs.filter(Q(phone__icontains=s_val) | Q(telephone_number__icontains=s_val))
            else:
                qs = qs.filter(
                    Q(first_name__icontains=s_val) |
                    Q(last_name__icontains=s_val) |
                    Q(father_name__icontains=s_val) |
                    q_code |
                    Q(cnic_number__icontains=s_val) |
                    Q(phone__icontains=s_val) |
                    Q(telephone_number__icontains=s_val) |
                    Q(caste__icontains=s_val)
                )
        return qs

    def perform_create(self, serializer):
        from erp_core.middleware import get_current_company
        company_id = get_current_company() or getattr(self.request.user, 'company_id', None)
        
        provided_code = serializer.validated_data.get('employee_code')
        if not provided_code:
            from erp_core.models import DocumentSequence
            from companies.models import Company
            comp = Company.objects.get(pk=company_id)
            new_code = DocumentSequence.get_next_number(comp, "EMPLOYEE", "EMP")
            employee = serializer.save(company_id=company_id, employee_code=new_code)
        else:
            employee = serializer.save(company_id=company_id)

        # Restricted guard initial deployment upon hire
        site_id = self.request.data.get('restricted_site_id')
        if employee.is_restricted and site_id:
            try:
                from datetime import date
                from decimal import Decimal
                from operations.models import OperationalSite, SecurityPost, Deployment, DeploymentStatus, ServiceContract
                site = OperationalSite.objects.filter(id=site_id, company_id=company_id, is_deleted=False).first()
                if site:
                    post_id = self.request.data.get('restricted_post_id')
                    post = SecurityPost.objects.filter(id=post_id, site=site, is_deleted=False).first() if post_id else SecurityPost.objects.filter(site=site, is_active=True, is_deleted=False).first()
                    contract = post.service_contract if post and post.service_contract else ServiceContract.objects.filter(crm_entity=site.crm_entity, company_id=company_id, is_deleted=False).first()
                    if contract and not contract.sites.filter(id=site.id).exists():
                        contract.sites.add(site)
                    salary = self.request.data.get('restricted_pay_rate')
                    monthly_sal = Decimal(str(salary)) if salary else (post.monthly_pay_rate if post and post.monthly_pay_rate else None)
                    hire_start = employee.hire_date or timezone.now().date()
                    if isinstance(hire_start, str):
                        try:
                            hire_start = date.fromisoformat(hire_start)
                        except Exception:
                            hire_start = timezone.now().date()
                    Deployment.objects.create(
                        company_id=company_id,
                        employee=employee,
                        site=site,
                        post=post,
                        crm_entity=site.crm_entity,
                        service_contract=contract,
                        designation=post.required_designation if post and post.required_designation else employee.designation,
                        assignment_type='PERMANENT',
                        start_date=hire_start,
                        status=DeploymentStatus.ACTIVE,
                        location_monthly_salary=monthly_sal,
                        assigned_by=self.request.user if self.request.user.is_authenticated else None
                    )
                    try:
                        from notifications.services import notify_module
                        full_name = f"{employee.first_name} {employee.last_name}".strip()
                        comp_obj = getattr(employee, 'company', None) or site.company
                        notify_module(
                            company=comp_obj,
                            module='HR',
                            title=f"Restricted Guard Deployed: {full_name}",
                            message=f"{full_name} ({employee.employee_code}) deployed to {site.name} under exclusive HR control.",
                            severity='WARNING',
                            action_url='/team',
                            metadata={'employee_id': str(employee.id), 'site_name': site.name}
                        )
                        notify_module(
                            company=comp_obj,
                            module='OPERATIONS',
                            title=f"New Restricted Guard at Site: {site.name}",
                            message=f"{full_name} deployed to {site.name}. Post operations locked to exclusive HR management.",
                            severity='INFO',
                            action_url='/monthly-muster',
                            metadata={'employee_id': str(employee.id), 'site_name': site.name}
                        )
                    except Exception:
                        pass
            except Exception as ex:
                logger.warning(f"Failed to auto-deploy restricted employee on create: {ex}")

    @action(detail=False, methods=['get'], url_path='check-duplicate')
    def check_duplicate(self, request):
        field_type = request.query_params.get('field', '').strip().lower()
        value = request.query_params.get('value', '').strip()
        exclude_id = request.query_params.get('exclude_id', '').strip()

        if not field_type or not value:
            return Response({'exists': False})

        qs = self.get_queryset()
        if exclude_id:
            qs = qs.exclude(id=exclude_id)

        from django.db.models import Q
        from hrm.models import BlacklistedIndividual

        company = getattr(request, 'company', None) or (qs.first().company if qs.exists() else None)

        if field_type == 'cnic':
            clean_cnic = value.replace(' ', '').strip()
            raw_digits = ''.join(filter(str.isdigit, clean_cnic))
            if len(raw_digits) == 13:
                formatted_cnic = f"{raw_digits[:5]}-{raw_digits[5:12]}-{raw_digits[12]}"
            else:
                formatted_cnic = clean_cnic

            # 1. Check Enterprise Blacklist first
            bl_qs = BlacklistedIndividual.objects.filter(is_active_blacklist=True)
            if company:
                bl_qs = bl_qs.filter(company=company)
            bl = bl_qs.filter(
                Q(cnic_number=formatted_cnic) |
                Q(cnic_number=clean_cnic) |
                Q(cnic_number=raw_digits)
            ).first()
            if bl:
                return Response({
                    'exists': True,
                    'is_blacklisted': True,
                    'message': f"CRITICAL BLACKLIST ALERT: Individual '{bl.full_name}' (CNIC: {bl.cnic_number}) is on the Enterprise BLACKLIST (Reason: {bl.reason}). They cannot be registered or hired unless formally delisted by Company Admin / Executive.",
                    'blacklisted_by': bl.blacklisted_by.get_full_name() if bl.blacklisted_by else 'Executive'
                })

            # 2. Check existing employee duplicate
            matched = qs.filter(
                Q(cnic_number=formatted_cnic) |
                Q(cnic_number=clean_cnic) |
                Q(cnic_number=raw_digits)
            ).first()
            if matched:
                emp_name = f"{matched.first_name} {matched.last_name or ''}".strip()
                code = matched.previous_employee_code or matched.employee_code
                return Response({
                    'exists': True,
                    'is_blacklisted': False,
                    'message': f"This CNIC is already assigned to {emp_name} ({code}). Please enter a unique CNIC.",
                    'employee_name': emp_name,
                    'employee_code': code,
                    'employee_id': str(matched.id)
                })
        elif field_type == 'phone':
            clean_phone = ''.join(filter(str.isdigit, value))[-10:]
            if len(clean_phone) >= 7:
                bl_qs = BlacklistedIndividual.objects.filter(is_active_blacklist=True)
                if company:
                    bl_qs = bl_qs.filter(company=company)
                bl = bl_qs.filter(phone_number__icontains=clean_phone).first()
                if bl:
                    return Response({
                        'exists': True,
                        'is_blacklisted': True,
                        'message': f"CRITICAL BLACKLIST ALERT: Mobile number is linked to BLACKLISTED individual '{bl.full_name}' (CNIC: {bl.cnic_number}). Reason: {bl.reason}.",
                        'blacklisted_by': bl.blacklisted_by.get_full_name() if bl.blacklisted_by else 'Executive'
                    })
        elif field_type == 'code':
            matched = qs.filter(
                Q(previous_employee_code__iexact=value) |
                Q(employee_code__iexact=value)
            ).first()
            if matched:
                emp_name = f"{matched.first_name} {matched.last_name or ''}".strip()
                code = matched.previous_employee_code or matched.employee_code
                return Response({
                    'exists': True,
                    'message': f"Employee Code / Badge '{value}' is already used by {emp_name} ({code}).",
                    'employee_name': emp_name,
                    'employee_code': code,
                    'employee_id': str(matched.id)
                })

        return Response({'exists': False})

    @action(detail=False, methods=['get'], url_path='directory')
    def directory(self, request):
        """
        Ultra-fast lightweight workforce directory for selectors, rosters, and attendance registers.
        Bypasses heavy relations (next_of_kin, documents, trainings, history_logs) for sub-200ms response time.
        """
        from erp_core.middleware import get_current_company
        company_id = get_current_company() or getattr(request.user, 'company_id', None)
        qs = Employee.objects.filter(is_deleted=False)
        if company_id:
            qs = qs.filter(company_id=company_id)
        
        status_param = request.query_params.get('status')
        if status_param and str(status_param).upper() != 'ALL':
            if str(status_param).upper() == 'ACTIVE':
                qs = qs.filter(is_active=True)
            elif str(status_param).upper() == 'INACTIVE':
                qs = qs.filter(is_active=False)
            else:
                qs = qs.filter(employment_status=str(status_param).upper())
        else:
            qs = qs.filter(is_active=True)

        raw_emps = list(qs.select_related('designation').values(
            'id', 'first_name', 'last_name', 'employee_code', 'previous_employee_code',
            'cnic_number', 'phone', 'designation_id', 'designation__name'
        ).order_by('first_name', 'last_name')[:3000])

        results = []
        for emp in raw_emps:
            disp_code = emp.get('previous_employee_code') or emp.get('employee_code') or ''
            results.append({
                'id': str(emp['id']),
                'first_name': emp.get('first_name') or '',
                'last_name': emp.get('last_name') or '',
                'full_name': f"{emp.get('first_name') or ''} {emp.get('last_name') or ''}".strip(),
                'employee_code': emp.get('employee_code') or '',
                'previous_employee_code': emp.get('previous_employee_code') or '',
                'display_code': disp_code,
                'designation_id': str(emp['designation_id']) if emp.get('designation_id') else None,
                'designation_name': emp.get('designation__name') or 'Security Guard',
                'cnic_number': emp.get('cnic_number') or '',
                'phone': emp.get('phone') or '',
            })

        return Response({'count': len(results), 'results': results})

    @action(detail=False, methods=['get'], url_path='cnic-alerts-summary')
    def cnic_alerts_summary(self, request):
        from datetime import date, timedelta
        today = date.today()
        six_months_ahead = today + timedelta(days=183)
        qs = self.get_queryset()

        expired_count = qs.filter(cnic_expiry_date__isnull=False, cnic_expiry_date__lt=today).count()
        expiring_soon_count = qs.filter(
            cnic_expiry_date__isnull=False,
            cnic_expiry_date__gte=today,
            cnic_expiry_date__lte=six_months_ahead
        ).count()
        total_alerts = expired_count + expiring_soon_count

        return Response({
            'total_alerts': total_alerts,
            'expired_count': expired_count,
            'expiring_soon_count': expiring_soon_count,
        })

    @action(detail=True, methods=['post'], url_path='remove-photo')
    def remove_photo(self, request, pk=None):
        employee = self.get_object()
        if employee.photograph:
            try:
                employee.photograph.delete(save=False)
            except Exception:
                pass
            employee.photograph = None
            employee.save(update_fields=['photograph'])
        return Response({'status': 'Photo removed successfully', 'photograph': None})

    @action(detail=False, methods=['get'], url_path='operational-sites')
    def operational_sites(self, request):
        """
        Returns active operational sites with their security posts & requirements
        for HR deployment assignment (Restricted Guard assignment modal).
        """
        from erp_core.middleware import get_current_company
        company_id = get_current_company() or getattr(request.user, 'company_id', None)
        if not company_id and request.user.is_superuser:
            from platform_core.views import _get_company_for_user
            comp, _ = _get_company_for_user(request)
            if comp:
                company_id = comp.id
        from operations.models import OperationalSite
        sites = OperationalSite.objects.filter(
            company_id=company_id, is_active=True, is_deleted=False
        ).select_related('crm_entity').prefetch_related('security_posts').order_by('name')

        data = []
        for s in sites:
            posts = s.security_posts.filter(is_active=True, is_deleted=False).select_related('required_designation')
            post_list = []
            for p in posts:
                post_list.append({
                    'id': str(p.id),
                    'post_name': p.post_name,
                    'designation_id': str(p.required_designation_id) if p.required_designation_id else None,
                    'designation_name': p.required_designation.name if p.required_designation else 'Security Guard',
                    'required_headcount': p.required_headcount,
                    'monthly_pay_rate': float(p.monthly_pay_rate or 0),
                    'daily_pay_rate': float(p.daily_pay_rate or 0)
                })
            data.append({
                'id': str(s.id),
                'name': s.name,
                'client_name': s.crm_entity.name if s.crm_entity else 'Direct Client',
                'address': s.address or '',
                'posts': post_list
            })
        return Response(data)

    @action(detail=True, methods=['get'], url_path='deployments')
    def deployments(self, request, pk=None):
        employee = self.get_object()
        check_security_workforce_access(request, employee)
        from operations.models import Deployment, DeploymentStatus
        from operations.serializers import DeploymentListSerializer
        deps = Deployment.objects.filter(
            company=employee.company,
            employee=employee,
            is_deleted=False
        ).select_related('site', 'post', 'service_contract', 'designation', 'crm_entity').order_by('-start_date')
        
        active_deps = deps.filter(status=DeploymentStatus.ACTIVE)
        current = active_deps.first()
        return Response({
            'current': DeploymentListSerializer(current).data if current else None,
            'active_deployments': DeploymentListSerializer(active_deps, many=True).data,
            'history': DeploymentListSerializer(deps, many=True).data
        })

    @action(detail=True, methods=['post'], url_path='assign-deployment')
    def assign_deployment(self, request, pk=None):
        """
        HR action to deploy/assign an employee (restricted or regular) to an operational site and position.
        """
        from decimal import Decimal
        employee = self.get_object()
        company = employee.company
        site_id = request.data.get('site_id')
        post_id = request.data.get('post_id')
        desig_id = request.data.get('designation_id')
        salary = request.data.get('monthly_pay_rate')
        from datetime import date
        start_date_val = request.data.get('start_date') or timezone.now().date()
        if isinstance(start_date_val, str):
            try:
                start_date_val = date.fromisoformat(start_date_val)
            except Exception:
                start_date_val = timezone.now().date()
        assignment_type = request.data.get('assignment_type', 'PERMANENT')

        if not site_id:
            return Response({'error': 'site_id is required.'}, status=400)

        from operations.models import OperationalSite, SecurityPost, Deployment, DeploymentStatus, ServiceContract
        from operations.serializers import DeploymentListSerializer
        from hrm.models import Designation, EmploymentHistory

        site = get_object_or_404(OperationalSite, id=site_id, company=company, is_deleted=False)
        post = None
        if post_id:
            post = SecurityPost.objects.filter(id=post_id, site=site, is_deleted=False).first()
        if not post:
            post = SecurityPost.objects.filter(site=site, is_active=True, is_deleted=False).first()

        desig = None
        if desig_id:
            desig = Designation.objects.filter(id=desig_id, company=company, is_deleted=False).first()
        if not desig and post and post.required_designation:
            desig = post.required_designation
        if not desig:
            desig = employee.designation or Designation.objects.filter(company=company, is_deleted=False).first()

        contract = post.service_contract if post and post.service_contract else ServiceContract.objects.filter(crm_entity=site.crm_entity, company=company, is_deleted=False).first()
        if contract and not contract.sites.filter(id=site.id).exists():
            contract.sites.add(site)

        monthly_sal = Decimal(str(salary)) if salary else (
            post.monthly_pay_rate if (post and post.monthly_pay_rate) else None
        )

        dep, created = Deployment.objects.get_or_create(
            company=company,
            employee=employee,
            site=site,
            post=post,
            defaults={
                'crm_entity': site.crm_entity,
                'service_contract': contract,
                'designation': desig,
                'assignment_type': assignment_type,
                'start_date': start_date_val,
                'status': DeploymentStatus.ACTIVE,
                'location_monthly_salary': monthly_sal,
                'assigned_by': request.user if request.user.is_authenticated else None
            }
        )
        if not created:
            dep.status = DeploymentStatus.ACTIVE
            dep.end_date = None
            dep.relieved_date = None
            dep.start_date = start_date_val
            dep.location_monthly_salary = monthly_sal
            dep.designation = desig
            dep.assigned_by = request.user if request.user.is_authenticated else None
            dep.save()

        try:
            EmploymentHistory.objects.create(
                company=company,
                employee=employee,
                event_type='TRANSFER',
                effective_date=start_date_val,
                changed_by=request.user if request.user.is_authenticated else None,
                notes=f"HR Deployment Assignment: Assigned to Site '{site.name}', Post '{post.post_name if post else 'General'}'"
            )
        except Exception:
            pass

        active_deps = Deployment.objects.filter(company=company, employee=employee, status=DeploymentStatus.ACTIVE, is_deleted=False).select_related('site', 'post', 'service_contract', 'designation', 'crm_entity').order_by('-start_date')
        return Response({
            'status': 'success',
            'message': f"Assigned {employee.first_name} to {site.name} ({post.post_name if post else 'General'}).",
            'deployment': DeploymentListSerializer(dep).data,
            'active_deployments': DeploymentListSerializer(active_deps, many=True).data
        })

    @action(detail=True, methods=['post'], url_path='relieve-deployment')
    def relieve_deployment(self, request, pk=None):
        """
        HR action to relieve an employee from a specific location assignment.
        """
        employee = self.get_object()
        company = employee.company
        dep_id = request.data.get('deployment_id')
        relief_reason = request.data.get('relief_reason', 'Relieved by HR')
        from datetime import date
        relieved_date = request.data.get('relieved_date') or timezone.now().date()
        if isinstance(relieved_date, str):
            try:
                relieved_date = date.fromisoformat(relieved_date)
            except Exception:
                relieved_date = timezone.now().date()

        if not dep_id:
            return Response({'error': 'deployment_id is required.'}, status=400)

        from operations.models import Deployment, DeploymentStatus
        from operations.serializers import DeploymentListSerializer
        from hrm.models import EmploymentHistory

        dep = get_object_or_404(Deployment, id=dep_id, company=company, employee=employee, is_deleted=False)
        if dep.start_date and relieved_date < dep.start_date:
            relieved_date = dep.start_date

        dep.status = DeploymentStatus.RELIEVED
        dep.end_date = relieved_date
        dep.relieved_date = relieved_date
        dep.relief_reason = relief_reason
        dep.relieved_by = request.user if request.user.is_authenticated else None
        dep.save()

        try:
            EmploymentHistory.objects.create(
                company=company,
                employee=employee,
                event_type='TRANSFER',
                effective_date=relieved_date,
                changed_by=request.user if request.user.is_authenticated else None,
                notes=f"HR Deployment Relief: Relieved from Site '{dep.site.name}'. Reason: {relief_reason}"
            )
        except Exception:
            pass

        try:
            from notifications.services import notify_module
            full_name = f"{employee.first_name} {employee.last_name}".strip()
            notify_module(
                company=company,
                module='HR',
                title=f"Workforce Relieved: {full_name}",
                message=f"Guard {full_name} ({employee.employee_code}) was relieved from {dep.site.name}. Reason: {relief_reason or 'HR Action'}.",
                severity='INFO',
                action_url='/team',
                metadata={'employee_id': str(employee.id), 'site_name': dep.site.name}
            )
            notify_module(
                company=company,
                module='OPERATIONS',
                title=f"Guard Relieved from Post: {dep.site.name}",
                message=f"{full_name} was relieved from {dep.site.name}. Duty replacement required.",
                severity='WARNING',
                action_url='/monthly-muster',
                metadata={'employee_id': str(employee.id), 'site_name': dep.site.name}
            )
        except Exception:
            pass

        active_deps = Deployment.objects.filter(company=company, employee=employee, status=DeploymentStatus.ACTIVE, is_deleted=False).select_related('site', 'post', 'service_contract', 'designation', 'crm_entity').order_by('-start_date')
        return Response({
            'status': 'success',
            'message': f"Relieved from {dep.site.name}.",
            'active_deployments': DeploymentListSerializer(active_deps, many=True).data
        })

    @action(detail=True, methods=['post'], url_path='promote')
    def promote(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import PromoteDesignationActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = PromoteDesignationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from hrm.models import Designation
        new_desig = get_object_or_404(Designation, pk=data['new_designation'], company=employee.company)
        history = LifecycleService.promote_or_change_designation(
            employee=employee,
            new_designation=new_desig,
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            is_promotion=data.get('is_promotion', True),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='change-department')
    def change_department(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ChangeDepartmentActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ChangeDepartmentActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from hrm.models import Department
        new_dept = get_object_or_404(Department, pk=data['new_department'], company=employee.company)
        history = LifecycleService.change_department(
            employee=employee,
            new_department=new_dept,
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='change-classification')
    def change_classification(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ChangeClassificationActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ChangeClassificationActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = LifecycleService.change_classification(
            employee=employee,
            new_classification=data['new_classification'],
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='revise-salary')
    def revise_salary(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ReviseSalaryActionSerializer, EmployeeSalaryAssignmentSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ReviseSalaryActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        curr_model = None
        if data.get('currency'):
            from finance.models import Currency
            curr_model = get_object_or_404(Currency, pk=data['currency'], company=employee.company)

        struct_model = None
        if data.get('salary_structure'):
            from hrm.models import SalaryStructure
            struct_model = get_object_or_404(SalaryStructure, pk=data['salary_structure'], company=employee.company)

        assignment, history = LifecycleService.revise_salary(
            employee=employee,
            base_salary=data['base_salary'],
            effective_date=data.get('effective_date'),
            daily_rate=data.get('daily_rate'),
            single_ot_rate=data.get('single_ot_rate'),
            double_ot_rate=data.get('double_ot_rate'),
            currency=curr_model,
            salary_structure=struct_model,
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'assignment': EmployeeSalaryAssignmentSerializer(assignment).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='transfer')
    def transfer(self, request, pk=None):
        employee = self.get_object()
        check_security_workforce_access(request, employee)
        from hrm.serializers import TransferDeploymentActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        from operations.serializers import DeploymentListSerializer
        serializer = TransferDeploymentActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        from operations.models import OperationalSite, SecurityPost, ServiceContract
        new_site = get_object_or_404(OperationalSite, pk=data['new_site'], company=employee.company)
        new_post = None
        if data.get('new_post'):
            new_post = get_object_or_404(SecurityPost, pk=data['new_post'], site=new_site)
        new_sc = None
        if data.get('new_service_contract'):
            new_sc = get_object_or_404(ServiceContract, pk=data['new_service_contract'], company=employee.company)
        new_desig = None
        if data.get('new_designation'):
            from hrm.models import Designation
            new_desig = get_object_or_404(Designation, pk=data['new_designation'], company=employee.company)

        new_dep, history = LifecycleService.transfer_deployment(
            employee=employee,
            new_site=new_site,
            new_post=new_post,
            new_service_contract=new_sc,
            new_designation=new_desig,
            start_date=data.get('start_date'),
            relief_reason=data.get('relief_reason', ''),
            notes=data.get('notes', ''),
            approved_by=request.user,
            user=request.user
        )
        return Response({
            'status': 'success',
            'deployment': DeploymentListSerializer(new_dep).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='relieve')
    def relieve(self, request, pk=None):
        employee = self.get_object()
        check_security_workforce_access(request, employee)
        from hrm.serializers import RelieveDeploymentActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        from operations.serializers import DeploymentListSerializer
        serializer = RelieveDeploymentActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        dep, history = LifecycleService.relieve_deployment(
            employee=employee,
            relieved_date=data.get('relieved_date'),
            relief_reason=data.get('relief_reason', ''),
            notes=data.get('notes', ''),
            approved_by=request.user,
            user=request.user
        )
        return Response({
            'status': 'success',
            'deployment': DeploymentListSerializer(dep).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='suspend')
    def suspend(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import SuspendEmployeeActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = SuspendEmployeeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = LifecycleService.suspend_employee(
            employee=employee,
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='reinstate')
    def reinstate(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ReinstateEmployeeActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ReinstateEmployeeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = LifecycleService.reinstate_employee(
            employee=employee,
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='resign')
    def resign(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ResignEmployeeActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ResignEmployeeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = LifecycleService.resign_employee(
            employee=employee,
            resignation_date=data.get('resignation_date'),
            last_working_date=data.get('last_working_date'),
            reason=data.get('reason', ''),
            notice_details=data.get('notice_details', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='terminate')
    def terminate(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import TerminateEmployeeActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = TerminateEmployeeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = LifecycleService.terminate_employee(
            employee=employee,
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            category=data.get('category', ''),
            authorized_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='resolve-jump')
    def resolve_jump(self, request, pk=None):
        employee = self.get_object()
        check_security_workforce_access(request, employee)
        from hrm.serializers import ResolveJumpActionSerializer, EmploymentHistorySerializer, JumpRecordSerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ResolveJumpActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        jump_rec, history = LifecycleService.resolve_jump(
            employee=employee,
            outcome=data['outcome'],
            jump_record_id=data.get('jump_record_id'),
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'history': EmploymentHistorySerializer(history).data if history else None,
            'jump_record': JumpRecordSerializer(jump_rec).data if jump_rec else None
        })

    @action(detail=True, methods=['post'], url_path='rehire')
    def rehire(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import RehireEmployeeActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = RehireEmployeeActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        desig_model = None
        if data.get('designation'):
            from hrm.models import Designation
            desig_model = get_object_or_404(Designation, pk=data['designation'], company=employee.company)

        dept_model = None
        if data.get('department'):
            from hrm.models import Department
            dept_model = get_object_or_404(Department, pk=data['department'], company=employee.company)

        emp, assign, history = LifecycleService.rehire_employee(
            employee=employee,
            new_employee_code=data['new_employee_code'],
            rehire_date=data.get('rehire_date'),
            designation=desig_model,
            department=dept_model,
            classification=data.get('classification'),
            base_salary=data.get('base_salary'),
            daily_rate=data.get('daily_rate'),
            single_ot_rate=data.get('single_ot_rate'),
            double_ot_rate=data.get('double_ot_rate'),
            approved_by=request.user,
            user=request.user,
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(emp).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='report-osl')
    def report_osl(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ReportOSLActionSerializer, EmploymentHistorySerializer, JumpRecordSerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ReportOSLActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        jump_rec, history = LifecycleService.report_osl(
            employee=employee,
            reported_by_department=data.get('reported_by_department', 'HR'),
            effective_date=data.get('effective_date'),
            reason=data.get('reason', ''),
            notes=data.get('notes', ''),
            user=request.user
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(employee).data,
            'jump_record': JumpRecordSerializer(jump_rec).data if jump_rec else None,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='cancel-osl')
    def cancel_osl(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import CancelOSLActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = CancelOSLActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        emp, history = LifecycleService.cancel_osl(
            employee=employee,
            user=request.user,
            reason=data.get('reason', ''),
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(emp).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['post'], url_path='confirm-osl')
    def confirm_osl(self, request, pk=None):
        employee = self.get_object()
        from hrm.serializers import ConfirmOSLActionSerializer, EmploymentHistorySerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = ConfirmOSLActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        emp, history = LifecycleService.confirm_osl(
            employee=employee,
            effective_date=data.get('effective_date'),
            user=request.user,
            reason=data.get('reason', ''),
            notes=data.get('notes', '')
        )
        return Response({
            'status': 'success',
            'employee': EmployeeSerializer(emp).data,
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=True, methods=['get'], url_path='timeline')
    def timeline(self, request, pk=None):
        employee = self.get_object()
        from hrm.services.lifecycle_service import LifecycleService
        timeline_data = LifecycleService.get_unified_timeline(employee)
        return Response(timeline_data)

    @action(detail=True, methods=['post'], url_path='record-event')
    def record_event(self, request, pk=None):
        employee = self.get_object()
        from hrm.models import EmploymentHistory
        from hrm.serializers import CreateLifecycleEventActionSerializer, EmploymentHistorySerializer
        from datetime import date
        serializer = CreateLifecycleEventActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        history = EmploymentHistory.objects.create(
            company=employee.company,
            employee=employee,
            event_type=data['event_type'],
            effective_date=data.get('effective_date') or date.today(),
            old_value=data.get('old_value', ''),
            new_value=data.get('new_value', ''),
            reason=data.get('reason', ''),
            notes=data.get('notes', ''),
            approved_by=request.user,
            changed_by=request.user,
            metadata=data.get('metadata', {})
        )
        return Response({
            'status': 'success',
            'history': EmploymentHistorySerializer(history).data
        })

    @action(detail=False, methods=['get'], url_path='export-register')
    def export_register(self, request):
        import csv
        import io
        from django.http import HttpResponse
        qs = self.filter_queryset(self.get_queryset())
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow([
            'Employee Code', 'System ID (Auto)', 'Station / City', 'Full Name', 'Father/Husband Name',
            'Gender', 'DOB', 'CNIC', 'Phone', 'Landline', 'Department', 'Designation',
            'Deployed Site', 'Workforce Type', 'Joining Date', 'Status', 'EOBI #', 'SESSI #', 'Address'
        ])
        for emp in qs:
            dep_site = "Undeployed"
            try:
                from operations.models import Deployment, DeploymentStatus
                dep = Deployment.objects.filter(employee=emp, status=DeploymentStatus.ACTIVE, is_deleted=False).select_related('site', 'crm_entity').first()
                if dep and dep.site:
                    dep_site = f"{dep.crm_entity.name} - {dep.site.name}" if dep.crm_entity else dep.site.name
            except Exception:
                pass

            writer.writerow([
                emp.display_code,
                emp.system_id,
                emp.city or 'KHI',
                emp.get_full_name(),
                emp.father_name,
                emp.gender,
                emp.date_of_birth.strftime('%Y-%m-%d') if emp.date_of_birth else '',
                emp.cnic_number,
                emp.phone or emp.telephone_number,
                emp.telephone_number,
                emp.department.name if emp.department else '',
                emp.designation.name if emp.designation else '',
                dep_site,
                emp.workforce_type,
                emp.joining_date.strftime('%Y-%m-%d') if emp.joining_date else '',
                'ACTIVE' if emp.is_active else 'INACTIVE',
                emp.eobi_number,
                emp.sessi_number,
                emp.permanent_address or emp.current_address
            ])
        response = HttpResponse(output.getvalue(), content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="employee_register.csv"'
        return response

    @action(detail=False, methods=['get'], url_path='import-template')
    def import_template(self, request):
        from hrm.services.employee_import_service import EmployeeImportService
        from django.http import HttpResponse
        csv_data = EmployeeImportService.get_template_csv()
        response = HttpResponse(csv_data, content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="employee_import_template.csv"'
        return response

    @action(detail=False, methods=['post'], url_path='import-preview')
    def import_preview(self, request):
        from hrm.services.employee_import_service import EmployeeImportService
        file_obj = request.FILES.get('file')
        content = file_obj if file_obj else request.data.get('content', '')
        if not content:
            return Response({'error': 'CSV file or content is required.'}, status=status.HTTP_400_BAD_REQUEST)
        company_id = get_current_company() or getattr(request.user, 'company_id', None)
        res = EmployeeImportService.preview(company_id=company_id, file_content=content)
        return Response(res, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='import-execute')
    def import_execute(self, request):
        from hrm.services.employee_import_service import EmployeeImportService
        file_obj = request.FILES.get('file')
        content = file_obj if file_obj else request.data.get('content', '')
        if not content:
            return Response({'error': 'CSV file or content is required.'}, status=status.HTTP_400_BAD_REQUEST)
        update_existing = request.data.get('update_existing', False)
        if isinstance(update_existing, str):
            update_existing = update_existing.lower() in ('true', '1')
        company_id = get_current_company() or getattr(request.user, 'company_id', None)
        res = EmployeeImportService.execute(
            company_id=company_id,
            file_content=content,
            update_existing=update_existing,
            user=request.user
        )
        return Response(res, status=status.HTTP_200_OK)

class EmploymentViewSet(TenantModelViewSet):
    required_module = 'hr'
    queryset = Employment.objects.select_related(
        'employee', 'department', 'position', 'designation', 'branch'
    ).all()
    serializer_class = EmploymentSerializer
    permission_classes = [IsAuthenticated, ModulePermission]

class EmployeeRecordViewSet(TenantModelViewSet):
    required_module = 'hr'
    queryset = EmployeeRecord.objects.select_related('user', 'crm_entity', 'department').all()
    serializer_class = EmployeeRecordSerializer
    permission_classes = [IsAuthenticated, ModulePermission]

    def create(self, request, *args, **kwargs):
        from hrm.models import Employee, Employment, EmployeeRecord
        from crm.models import CRMEntity
        from django.utils import timezone
        
        company_id = request.user.company_id
        
        # We need to bridge legacy create to Universal
        # Standard legacy payload has 'user', 'department', 'salary' etc.
        data = request.data
        
        user_id = data.get('user')
        department_id = data.get('department')
        
        first_name = data.get('first_name', 'Employee')
        last_name = data.get('last_name', 'Unknown')
        
        # 1. Create Universal Employee
        employee = Employee.objects.create(
            company_id=company_id,
            user_id=user_id,
            department_id=department_id,
            first_name=first_name,
            last_name=last_name,
            is_active=True
        )
        
        # 2. Create Universal Employment
        Employment.objects.create(
            company_id=company_id,
            employee=employee,
            department_id=department_id,
            employment_status='ACTIVE',
            employment_type='FULL_TIME',
            start_date=timezone.now().date(),
            is_current=True
        )
        
        # 3. Create the historical EmployeeRecord
        legacy_record = super().create(request, *args, **kwargs)
        record = EmployeeRecord.objects.get(id=legacy_record.data['id'])
        record.employee = employee
        record.save(update_fields=['employee'])
        
        legacy_record.data['id'] = record.id
        return legacy_record

class AttendanceViewSet(TenantModelViewSet):
    required_module = 'hr'
    queryset = Attendance.objects.select_related('employee').all()
    serializer_class = AttendanceSerializer
    permission_classes = [IsAuthenticated, ModulePermission]

    def create(self, request, *args, **kwargs):
        from hrm.models import WorkforceAttendance, Attendance
        from django.utils import timezone
        import datetime
        
        # 1. Create the legacy attendance
        legacy_response = super().create(request, *args, **kwargs)
        legacy = Attendance.objects.get(id=legacy_response.data['id'])
        
        # 2. Bridge to WorkforceAttendance
        if legacy.employee and legacy.employee.employee:
            new_att = WorkforceAttendance.objects.create(
                company_id=legacy.company_id,
                employee=legacy.employee.employee,
                date=legacy.date,
                check_in=datetime.datetime.combine(legacy.date, legacy.check_in) if legacy.check_in else None,
                check_out=datetime.datetime.combine(legacy.date, legacy.check_out) if legacy.check_out else None,
                source='MIGRATION'
            )
            legacy.workforce_attendance = new_att
            legacy.save(update_fields=['workforce_attendance'])
            
        return legacy_response

from .models import (
    WorkforceAttendance, Shift, WorkSchedule, LeaveType, LeaveBalance, LeaveRequest, Holiday, OvertimeRecord
)
from .serializers import (
    WorkforceAttendanceSerializer, ShiftSerializer, WorkScheduleSerializer, LeaveTypeSerializer, 
    LeaveBalanceSerializer, LeaveRequestSerializer, HolidaySerializer, OvertimeRecordSerializer
)

class WorkforceAttendanceViewSet(TenantModelViewSet):
    queryset = WorkforceAttendance.objects.select_related('employee', 'employment').all()
    serializer_class = WorkforceAttendanceSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=['get'], url_path='register')
    def register(self, request):
        import logging
        logger = logging.getLogger(__name__)
        company_id = self._get_company_id(request)
        from hrm.services.attendance_register_service import AttendanceRegisterService
        try:
            data = AttendanceRegisterService.get_attendance_register(
                company_id=company_id,
                date_from=request.query_params.get('date_from'),
                date_to=request.query_params.get('date_to'),
                month=request.query_params.get('month'),
                year=request.query_params.get('year'),
                employee_id=request.query_params.get('employee_id'),
                employee_from=request.query_params.get('employee_from'),
                employee_to=request.query_params.get('employee_to'),
                workforce_type=request.query_params.get('workforce_type'),
                department_id=request.query_params.get('department_id'),
                designation_id=request.query_params.get('designation_id'),
                site_id=request.query_params.get('site_id'),
                shift_id=request.query_params.get('shift_id'),
                client_id=request.query_params.get('client_id'),
                status_filter=request.query_params.get('status'),
                search=request.query_params.get('search'),
                marked_only=request.query_params.get('marked_only', False),
            )
            data['exported_by'] = (
                (request.user.get_full_name() if hasattr(request.user, 'get_full_name') else '')
                or getattr(request.user, 'username', '')
                or getattr(request.user, 'email', '')
                or 'OPERATION'
            )
            try:
                from companies.models import Company
                data['company_name'] = Company.objects.filter(id=company_id).values_list('name', flat=True).first() or ''
            except Exception:
                data['company_name'] = ''
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            logger.exception("Error generating attendance register: %s", e)
            return Response({'error': str(e), 'rows': [], 'summary': {}}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='export-register')
    def export_register(self, request):
        import logging
        logger = logging.getLogger(__name__)
        company_id = self._get_company_id(request)
        from hrm.services.attendance_register_service import AttendanceRegisterService
        try:
            data = AttendanceRegisterService.get_attendance_register(
                company_id=company_id,
                date_from=request.query_params.get('date_from'),
                date_to=request.query_params.get('date_to'),
                month=request.query_params.get('month'),
                year=request.query_params.get('year'),
                employee_id=request.query_params.get('employee_id'),
                employee_from=request.query_params.get('employee_from'),
                employee_to=request.query_params.get('employee_to'),
                workforce_type=request.query_params.get('workforce_type'),
                department_id=request.query_params.get('department_id'),
                designation_id=request.query_params.get('designation_id'),
                site_id=request.query_params.get('site_id'),
                shift_id=request.query_params.get('shift_id'),
                client_id=request.query_params.get('client_id'),
                status_filter=request.query_params.get('status'),
                search=request.query_params.get('search'),
                marked_only=request.query_params.get('marked_only', False),
            )
            from django.http import HttpResponse
            export_format = (request.query_params.get('export_format') or 'csv').strip().lower()
            year_val = data.get('year', '')
            month_val = str(data.get('month', '')).zfill(2)

            if export_format in ('xlsx', 'excel'):
                company_name = ''
                try:
                    from companies.models import Company
                    company_name = Company.objects.filter(id=company_id).values_list('name', flat=True).first() or ''
                except Exception:
                    pass
                exported_by = (
                    (request.user.get_full_name() if hasattr(request.user, 'get_full_name') else '')
                    or getattr(request.user, 'username', '')
                    or getattr(request.user, 'email', '')
                    or 'OPERATION'
                )
                xlsx_bytes = AttendanceRegisterService.export_attendance_register_xlsx(
                    data,
                    company_name=company_name,
                    exported_by=exported_by,
                )
                response = HttpResponse(
                    xlsx_bytes,
                    content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                )
                response['Content-Disposition'] = f'attachment; filename="attendance_register_{year_val}_{month_val}.xlsx"'
                return response

            csv_content = AttendanceRegisterService.export_attendance_register_csv(data)
            response = HttpResponse(csv_content, content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = f'attachment; filename="attendance_register_{year_val}_{month_val}.csv"'
            return response
        except Exception as e:
            logger.exception("Error exporting attendance register: %s", e)
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class ShiftViewSet(TenantModelViewSet):
    queryset = Shift.objects.all()
    serializer_class = ShiftSerializer

class WorkScheduleViewSet(TenantModelViewSet):
    queryset = WorkSchedule.objects.select_related('employee', 'employment', 'shift').all()
    serializer_class = WorkScheduleSerializer

class LeaveTypeViewSet(TenantModelViewSet):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer

class LeaveBalanceViewSet(TenantModelViewSet):
    queryset = LeaveBalance.objects.select_related('employee', 'employment', 'leave_type').all()
    serializer_class = LeaveBalanceSerializer

class LeaveRequestViewSet(TenantModelViewSet):
    queryset = LeaveRequest.objects.select_related('employee', 'employment', 'leave_type', 'approved_by').all()
    serializer_class = LeaveRequestSerializer

class HolidayViewSet(TenantModelViewSet):
    queryset = Holiday.objects.all()
    serializer_class = HolidaySerializer

class OvertimeRecordViewSet(TenantModelViewSet):
    queryset = OvertimeRecord.objects.select_related('employee', 'employment', 'attendance', 'approved_by').all()
    serializer_class = OvertimeRecordSerializer


# ============================================================================
# PHASE 7D: UNIVERSAL PAYROLL FOUNDATION VIEWS
# ============================================================================

from hrm.models import (
    SalaryComponent, SalaryStructure, SalaryStructureComponent, EmployeeSalaryAssignment,
    PayrollPeriod, PayrollRun, Payslip, PayslipLine
)
from hrm.serializers import (
    SalaryComponentSerializer, SalaryStructureSerializer, SalaryStructureComponentSerializer,
    EmployeeSalaryAssignmentSerializer, PayrollPeriodSerializer, PayrollRunSerializer,
    PayslipSerializer, PayslipLineSerializer
)

class SalaryComponentViewSet(TenantModelViewSet):
    queryset = SalaryComponent.objects.filter(is_deleted=False)
    serializer_class = SalaryComponentSerializer
    module_name = 'HRM'

class SalaryStructureViewSet(TenantModelViewSet):
    queryset = SalaryStructure.objects.filter(is_deleted=False)
    serializer_class = SalaryStructureSerializer
    module_name = 'HRM'

class SalaryStructureComponentViewSet(TenantModelViewSet):
    queryset = SalaryStructureComponent.objects.filter(is_deleted=False)
    serializer_class = SalaryStructureComponentSerializer
    module_name = 'HRM'

class EmployeeSalaryAssignmentViewSet(TenantModelViewSet):
    queryset = EmployeeSalaryAssignment.objects.filter(is_deleted=False)
    serializer_class = EmployeeSalaryAssignmentSerializer
    module_name = 'HRM'

class PayrollPeriodViewSet(TenantModelViewSet):
    queryset = PayrollPeriod.objects.filter(is_deleted=False)
    serializer_class = PayrollPeriodSerializer
    module_name = 'HRM'

from hrm.services.payroll_calculation import calculate_payroll_for_run, finalize_payroll_run, PayrollCalculationError

class PayrollRunViewSet(TenantModelViewSet):
    queryset = PayrollRun.objects.filter(is_deleted=False)
    serializer_class = PayrollRunSerializer
    module_name = 'HRM'
    permission_classes = [IsAuthenticated, RolePermission]
    required_read_permissions = ['hrm.read']
    required_write_permissions = ['hrm.write']
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    
    @action(detail=True, methods=['post'], url_path='calculate', url_name='calculate')
    def calculate_payroll(self, request, pk=None):
        payroll_run = self.get_object()
        try:
            results = calculate_payroll_for_run(
                company_id=request.user.company_id,
                run_id=payroll_run.id,
                user_id=request.user.id
            )
            # ExtraDuty reinjection
            try:
                from operations.services.payroll_bridge import reinject_approved_bridges_for_run
                reinject_results = reinject_approved_bridges_for_run(
                    payroll_run_id=payroll_run.id,
                    company_id=request.user.company_id
                )
                results['extra_duty_reinjection'] = reinject_results
            except ImportError:
                pass
            return Response({'status': 'calculation complete', 'results': results}, status=status.HTTP_200_OK)
        except PayrollCalculationError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': f'Unexpected error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='finalize', url_name='finalize')
    def finalize_payroll(self, request, pk=None):
        payroll_run = self.get_object()
        try:
            finalize_payroll_run(
                company_id=request.user.company_id,
                run_id=payroll_run.id,
                user_id=request.user.id
            )
            return Response({'status': 'payroll finalized'}, status=status.HTTP_200_OK)
        except PayrollCalculationError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': f'Unexpected error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['get', 'post'], url_path='preview-finance', url_name='preview-finance')
    def preview_finance(self, request, pk=None):
        payroll_run = self.get_object()
        try:
            from hrm.services.finance_integration import preview_payroll_journal
            from rest_framework.exceptions import ValidationError
            lines = preview_payroll_journal(payroll_run)
            return Response({'status': 'preview generated', 'lines': [
                {
                    'account_id': l['account'].id,
                    'account_name': l['account'].name,
                    'description': l['description'],
                    'debit': str(l['debit']),
                    'credit': str(l['credit']),
                } for l in lines
            ]}, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': f'Unexpected error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='post-finance', url_name='post-finance')
    def post_finance(self, request, pk=None):
        payroll_run = self.get_object()
        try:
            from hrm.services.finance_integration import post_payroll_to_finance
            from rest_framework.exceptions import ValidationError
            journal_entry = post_payroll_to_finance(payroll_run.id, request.user.id)
            return Response({'status': 'finance posted', 'journal_entry_id': journal_entry.id}, status=status.HTTP_200_OK)
        except ValidationError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({'error': f'Unexpected error: {str(e)}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class PayslipViewSet(TenantModelViewSet):
    queryset = Payslip.objects.filter(is_deleted=False)
    serializer_class = PayslipSerializer
    module_name = 'HRM'

    @action(detail=True, methods=['post'], url_path='toggle-hold')
    def toggle_hold(self, request, pk=None):
        company_id = (
            (request.META.get('HTTP_X_COMPANY_ID') if hasattr(request, 'META') else None)
            or get_current_company()
            or getattr(request.user, 'company_id', None)
        )
        payslip = Payslip.objects.filter(id=pk, is_deleted=False).first()
        if payslip:
            payslip.is_stop_payment = not payslip.is_stop_payment
            if payslip.is_stop_payment:
                payslip.stop_payment_reason = request.data.get('reason', 'Payment hold placed')
                payslip.stop_payment_at = timezone.now()
                payslip.stop_payment_by = request.user
            else:
                payslip.stop_payment_reason = ''
                payslip.stop_payment_at = None
                payslip.stop_payment_by = None
            payslip.save()
            return Response(PayslipSerializer(payslip).data, status=status.HTTP_200_OK)

        # Fallback: toggle hold on finalized SalarySheetLine
        from finance.services.salary_sheet_service import SalarySheetService
        from companies.models import Company
        company = Company.objects.filter(id=company_id).first() if company_id else None
        if not company:
            return Response({'detail': 'Company context required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            res = SalarySheetService.toggle_line_hold(company, request.user, pk, reason=request.data.get('reason', 'Payment hold placed'))
            return Response(res, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='report')
    def report(self, request):
        company_id = (
            (request.META.get('HTTP_X_COMPANY_ID') if hasattr(request, 'META') else None)
            or get_current_company()
            or getattr(request.user, 'company_id', None)
        )
        try:
            from hrm.services.payslip_report_service import PayslipReportService
            data = PayslipReportService.get_payslip_report(
                company_id=company_id,
                month=request.query_params.get('month'),
                date_from=request.query_params.get('date_from'),
                date_to=request.query_params.get('date_to'),
                month_from=request.query_params.get('month_from'),
                month_to=request.query_params.get('month_to'),
                date_range_preset=request.query_params.get('date_range_preset'),
                employee_from=request.query_params.get('employee_from'),
                employee_to=request.query_params.get('employee_to'),
                employee_id=request.query_params.get('employee_id'),
                site_id=request.query_params.get('site_id') or request.query_params.get('location_id'),
                client_id=request.query_params.get('client_id'),
                region=request.query_params.get('region'),
                is_paid=request.query_params.get('is_paid', 'BOTH'),
                is_stop_payment=request.query_params.get('is_stop_payment', 'BOTH'),
                account_type=request.query_params.get('account_type', 'ALL'),
                mode_of_payment=request.query_params.get('mode_of_payment'),
                in_main_payroll=request.query_params.get('in_main_payroll', 'true').lower() in ('true', '1')
            )
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            logger.exception("[PAYSLIP_REPORT] Error generating report: %s", e)
            return Response({'detail': f"Failed to generate payslips report: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='export-report')
    def export_report(self, request):
        company_id = (
            (request.META.get('HTTP_X_COMPANY_ID') if hasattr(request, 'META') else None)
            or get_current_company()
            or getattr(request.user, 'company_id', None)
        )
        try:
            from hrm.services.payslip_report_service import PayslipReportService
            data = PayslipReportService.get_payslip_report(
                company_id=company_id,
                month=request.query_params.get('month'),
                date_from=request.query_params.get('date_from'),
                date_to=request.query_params.get('date_to'),
                month_from=request.query_params.get('month_from'),
                month_to=request.query_params.get('month_to'),
                date_range_preset=request.query_params.get('date_range_preset'),
                employee_from=request.query_params.get('employee_from'),
                employee_to=request.query_params.get('employee_to'),
                employee_id=request.query_params.get('employee_id'),
                site_id=request.query_params.get('site_id') or request.query_params.get('location_id'),
                client_id=request.query_params.get('client_id'),
                region=request.query_params.get('region'),
                is_paid=request.query_params.get('is_paid', 'BOTH'),
                is_stop_payment=request.query_params.get('is_stop_payment', 'BOTH'),
                account_type=request.query_params.get('account_type', 'ALL'),
                mode_of_payment=request.query_params.get('mode_of_payment'),
                in_main_payroll=request.query_params.get('in_main_payroll', 'true').lower() in ('true', '1')
            )
            csv_content = PayslipReportService.export_payslip_report_csv(data)
            from django.http import HttpResponse
            response = HttpResponse(csv_content, content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="payslips_report_{request.query_params.get("month", "all")}.csv"'
            return response
        except Exception as e:
            logger.exception("[PAYSLIP_REPORT] Error exporting CSV: %s", e)
            return Response({'detail': f"Failed to export CSV: {str(e)}"}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['post'], url_path='bulk-print')
    def bulk_print(self, request):
        company_id = (
            (request.META.get('HTTP_X_COMPANY_ID') if hasattr(request, 'META') else None)
            or get_current_company()
            or getattr(request.user, 'company_id', None)
        )
        payslip_ids = request.data.get('payslip_ids', [])
        from hrm.services.payslip_report_service import PayslipReportService
        data = PayslipReportService.get_payslip_report(
            company_id=company_id,
            month=request.data.get('month'),
            is_paid='BOTH',
            is_stop_payment='BOTH',
            account_type='ALL',
            in_main_payroll=False
        )
        if payslip_ids:
            p_set = set(str(pid) for pid in payslip_ids)
            data['rows'] = [
                r for r in data['rows']
                if str(r.get('payslip_id')) in p_set or str(r.get('line_id')) in p_set or str(r.get('id')) in p_set
            ]
        return Response(data, status=status.HTTP_200_OK)

class PayslipLineViewSet(TenantModelViewSet):
    queryset = PayslipLine.objects.filter(is_deleted=False)
    serializer_class = PayslipLineSerializer
    module_name = 'HRM'

from .serializers import (
    PayrollAccountingConfigurationSerializer,
    CompanyPayrollPolicySerializer,
    PayrollDisbursementSerializer,
    PayslipDisbursementSerializer
)
from .models import (
    PayrollAccountingConfiguration,
    CompanyPayrollPolicy,
    PayrollDisbursement,
    PayslipDisbursement
)

class CompanyPayrollPolicyViewSet(TenantModelViewSet):
    serializer_class = CompanyPayrollPolicySerializer

    def get_queryset(self):
        company_id = getattr(self.request.user, 'company_id', None)
        return CompanyPayrollPolicy.objects.filter(company_id=company_id, is_deleted=False)
        
    def perform_create(self, serializer):
        company_id = getattr(self.request.user, 'company_id', None)
        # Ensure only one active policy
        CompanyPayrollPolicy.objects.filter(company_id=company_id, is_active=True).update(is_active=False)
        serializer.save(company_id=company_id)

class PayrollAccountingConfigurationViewSet(TenantModelViewSet):
    queryset = PayrollAccountingConfiguration.objects.all()
    serializer_class = PayrollAccountingConfigurationSerializer
    module_name = 'HRM'


# ============================================================================
# PHASE C-1: RECRUITMENT & VETTING
# ============================================================================
from .models import Candidate, CandidateDocument, CandidateVerification
from .serializers import CandidateSerializer, CandidateDocumentSerializer, CandidateVerificationSerializer
from django.db import transaction
import datetime
from django.http import HttpResponseForbidden, FileResponse

class CandidateViewSet(TenantModelViewSet):
    queryset = Candidate.objects.all()
    serializer_class = CandidateSerializer
    filterset_fields = ['status', 'applied_designation']
    search_fields = ['candidate_number', 'first_name', 'last_name', 'national_id', 'phone']

    @action(detail=True, methods=['post'])
    def select(self, request, pk=None):
        candidate = self.get_object()
        if candidate.status not in ['APPLIED', 'SCREENING', 'VERIFICATION']:
            return Response({'error': 'Invalid status transition'}, status=400)
        candidate.status = 'SELECTED'
        candidate.selection_date = datetime.date.today()
        candidate.selected_by = request.user
        candidate.save()
        return Response(CandidateSerializer(candidate).data)

    @action(detail=True, methods=['post'])
    def hire(self, request, pk=None):
        candidate = self.get_object()
        if candidate.status != 'SELECTED' and candidate.status != 'VERIFICATION':
            return Response({'error': 'Candidate must be SELECTED or VERIFICATION to hire'}, status=400)
        
        if candidate.converted_employee:
            return Response({'error': 'Candidate already hired'}, status=400)

        with transaction.atomic():
            from .models import Employee, Employment
            employee = Employee.objects.create(
                company=request.company,
                first_name=candidate.first_name,
                last_name=candidate.last_name,
                email=candidate.email,
                phone=candidate.phone,
                date_of_birth=candidate.date_of_birth,
                hire_date=datetime.date.today(),
                designation=candidate.applied_designation,
                is_active=True
            )
            
            Employment.objects.create(
                company=request.company,
                employee=employee,
                employment_type='FULL_TIME',
                employment_status='ACTIVE',
                designation=candidate.applied_designation,
                start_date=datetime.date.today(),
                is_current=True
            )
            
            candidate.converted_employee = employee
            candidate.status = 'HIRED'
            candidate.save()

        return Response(CandidateSerializer(candidate).data)

class CandidateDocumentViewSet(TenantModelViewSet):
    queryset = CandidateDocument.objects.all()
    serializer_class = CandidateDocumentSerializer
    filterset_fields = ['candidate', 'document_type']

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        doc = self.get_object()
        if not doc.attachment:
            return Response({'error': 'No attachment'}, status=404)
        return FileResponse(doc.attachment.open('rb'), as_attachment=True, filename=doc.attachment.name)

class CandidateVerificationViewSet(TenantModelViewSet):
    queryset = CandidateVerification.objects.all()
    serializer_class = CandidateVerificationSerializer
    filterset_fields = ['candidate', 'status', 'verification_type']

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        ver = self.get_object()
        if not ver.attachment:
            return Response({'error': 'No attachment'}, status=404)
        return FileResponse(ver.attachment.open('rb'), as_attachment=True, filename=ver.attachment.name)

# ==============================================================================
# PHASE C-6: STATUTORY PAYROLL & PAYROLL DISBURSEMENT
# ==============================================================================
from .models import (
    StatutoryScheme, StatutoryRule, EmployeeStatutoryEnrollment,
    PayslipStatutoryDeduction, PayrollDisbursement, PayslipDisbursement
)
from .serializers import (
    StatutorySchemeSerializer, StatutoryRuleSerializer, EmployeeStatutoryEnrollmentSerializer,
    PayslipStatutoryDeductionSerializer, PayrollDisbursementSerializer, PayslipDisbursementSerializer
)

class StatutorySchemeViewSet(TenantModelViewSet):
    queryset = StatutoryScheme.objects.all()
    serializer_class = StatutorySchemeSerializer

class StatutoryRuleViewSet(TenantModelViewSet):
    queryset = StatutoryRule.objects.all()
    serializer_class = StatutoryRuleSerializer

class EmployeeStatutoryEnrollmentViewSet(TenantModelViewSet):
    queryset = EmployeeStatutoryEnrollment.objects.all()
    serializer_class = EmployeeStatutoryEnrollmentSerializer

class PayrollDisbursementViewSet(TenantModelViewSet):
    queryset = PayrollDisbursement.objects.all()
    serializer_class = PayrollDisbursementSerializer

    @action(detail=True, methods=['post'])
    def process_disbursement(self, request, pk=None):
        disbursement = self.get_object()
        from .services.payroll_disbursement_service import execute_payroll_disbursement
        try:
            execute_payroll_disbursement(disbursement, request.user)
            return Response({'status': 'Disbursement completed successfully.'})
        except Exception as e:
            return Response({'detail': str(e)}, status=status.HTTP_400_BAD_REQUEST)

class PayslipDisbursementViewSet(TenantModelViewSet):
    queryset = PayslipDisbursement.objects.all()
    serializer_class = PayslipDisbursementSerializer


# ==============================================================================
# PHASE S-5A: WORKFORCE FOUNDATION VIEWSETS
# ==============================================================================
from .models import (
    EmployeeNextOfKin, EmployeeDocument, EmployeeTraining, EmploymentHistory,
    StatutorySchemeRateHistory, EmployeeReference
)
from .serializers import (
    EmployeeNextOfKinSerializer, EmployeeDocumentSerializer, EmployeeTrainingSerializer,
    EmploymentHistorySerializer, StatutorySchemeRateHistorySerializer, EmployeeReferenceSerializer
)

class EmployeeNextOfKinViewSet(TenantModelViewSet):
    queryset = EmployeeNextOfKin.objects.select_related('employee').all()
    serializer_class = EmployeeNextOfKinSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['employee', 'is_primary']

    def get_queryset(self):
        qs = super().get_queryset()
        emp_id = self.request.query_params.get('employee') or self.request.query_params.get('employee_id')
        if emp_id:
            qs = qs.filter(employee_id=emp_id)
        is_primary = self.request.query_params.get('is_primary')
        if is_primary is not None:
            if is_primary.lower() in ('true', '1'):
                qs = qs.filter(is_primary=True)
            elif is_primary.lower() in ('false', '0'):
                qs = qs.filter(is_primary=False)
        return qs

class EmployeeDocumentViewSet(TenantModelViewSet):
    queryset = EmployeeDocument.objects.select_related('employee', 'verified_by').all()
    serializer_class = EmployeeDocumentSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['employee', 'document_type', 'verification_status']

    def get_queryset(self):
        qs = super().get_queryset()
        emp_id = self.request.query_params.get('employee') or self.request.query_params.get('employee_id')
        if emp_id:
            qs = qs.filter(employee_id=emp_id)
        doc_type = self.request.query_params.get('document_type')
        if doc_type:
            qs = qs.filter(document_type=doc_type)
        status_val = self.request.query_params.get('verification_status')
        if status_val:
            qs = qs.filter(verification_status=status_val)
        return qs

    @action(detail=True, methods=['post'])
    def verify(self, request, pk=None):
        doc = self.get_object()
        verification_status = request.data.get('verification_status', 'VERIFIED')
        notes = request.data.get('notes', '')
        doc.verify(user=request.user, status_val=verification_status, notes_val=notes)
        return Response(EmployeeDocumentSerializer(doc).data, status=status.HTTP_200_OK)

class EmployeeTrainingViewSet(TenantModelViewSet):
    queryset = EmployeeTraining.objects.select_related('employee').all()
    serializer_class = EmployeeTrainingSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['employee', 'status', 'training_type']

    def get_queryset(self):
        qs = super().get_queryset()
        emp_id = self.request.query_params.get('employee') or self.request.query_params.get('employee_id')
        if emp_id:
            qs = qs.filter(employee_id=emp_id)
        training_type = self.request.query_params.get('training_type')
        if training_type:
            qs = qs.filter(training_type=training_type)
        status_val = self.request.query_params.get('status')
        if status_val:
            qs = qs.filter(status=status_val)
        return qs

class EmploymentHistoryViewSet(TenantModelViewSet):
    queryset = EmploymentHistory.objects.select_related('employee', 'changed_by').all()
    serializer_class = EmploymentHistorySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['employee', 'event_type']

    def get_queryset(self):
        qs = super().get_queryset()
        emp_id = self.request.query_params.get('employee') or self.request.query_params.get('employee_id')
        if emp_id:
            qs = qs.filter(employee_id=emp_id)
        event_type = self.request.query_params.get('event_type')
        if event_type:
            qs = qs.filter(event_type=event_type)
        return qs

class StatutorySchemeRateHistoryViewSet(TenantModelViewSet):
    queryset = StatutorySchemeRateHistory.objects.select_related('scheme').all()
    serializer_class = StatutorySchemeRateHistorySerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['scheme']

class EmployeeReferenceViewSet(TenantModelViewSet):
    queryset = EmployeeReference.objects.select_related('employee', 'verified_by').all()
    serializer_class = EmployeeReferenceSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['employee', 'is_verified']

    def get_queryset(self):
        qs = super().get_queryset()
        emp_id = self.request.query_params.get('employee') or self.request.query_params.get('employee_id')
        if emp_id:
            qs = qs.filter(employee_id=emp_id)
        is_verified = self.request.query_params.get('is_verified')
        if is_verified is not None:
            if is_verified.lower() in ('true', '1'):
                qs = qs.filter(is_verified=True)
            elif is_verified.lower() in ('false', '0'):
                qs = qs.filter(is_verified=False)
        return qs

    @action(detail=True, methods=['post'], url_path='verify')
    def verify(self, request, pk=None):
        ref = self.get_object()
        ref.is_verified = True
        ref.verified_by = request.user
        ref.verified_at = timezone.now()
        ref.remarks = request.data.get('remarks', ref.remarks)
        ref.save()
        return Response(EmployeeReferenceSerializer(ref).data, status=status.HTTP_200_OK)

class BlacklistedIndividualViewSet(TenantModelViewSet):
    """
    Enterprise Blacklist Management.
    Enforces tenant-scoped listing and privileged delisting.
    """
    from hrm.models import BlacklistedIndividual
    from hrm.serializers import BlacklistedIndividualSerializer
    queryset = BlacklistedIndividual.objects.all()
    serializer_class = BlacklistedIndividualSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['full_name', 'cnic_number', 'phone_number', 'previous_employee_code', 'reason']
    ordering_fields = ['blacklisted_at', 'full_name', 'created_at']
    ordering = ['-blacklisted_at']

    def get_queryset(self):
        qs = super().get_queryset()
        active_param = self.request.query_params.get('is_active')
        if active_param is not None:
            if active_param.lower() in ('true', '1'):
                qs = qs.filter(is_active_blacklist=True)
            elif active_param.lower() in ('false', '0'):
                qs = qs.filter(is_active_blacklist=False)
        return qs

    @action(detail=True, methods=['post'], url_path='delist')
    def delist(self, request, pk=None):
        entry = self.get_object()
        user = request.user
        role = getattr(user, 'role', '')
        allowed_roles = ['COMPANY_ADMIN', 'CEO', 'COO', 'GENERAL_MANAGER', 'HR_MANAGER']
        if not (user.is_superuser or user.is_staff or role in allowed_roles):
            return Response(
                {'error': 'You do not have permission to delist blacklisted individuals. Only Company Admin, CEO, COO, General Manager, or HR Manager can perform this action.'},
                status=status.HTTP_403_FORBIDDEN
            )

        from hrm.serializers import DelistBlacklistActionSerializer
        from hrm.services.lifecycle_service import LifecycleService
        serializer = DelistBlacklistActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data['removal_reason']

        LifecycleService.delist_from_blacklist(entry, user=user, removal_reason=reason)
        from hrm.serializers import BlacklistedIndividualSerializer
        return Response({
            'status': 'success',
            'data': BlacklistedIndividualSerializer(entry).data,
            'message': f"Individual '{entry.full_name}' has been successfully delisted from the Blacklist."
        })

    @action(detail=False, methods=['get'], url_path='check')
    def check_blacklist(self, request):
        cnic = request.query_params.get('cnic', '').strip()
        phone = request.query_params.get('phone', '').strip()
        from django.db.models import Q
        from hrm.models import BlacklistedIndividual
        from hrm.serializers import BlacklistedIndividualSerializer

        cond = Q()
        if cnic:
            clean_cnic = cnic.replace('-', '').strip()
            cond |= Q(cnic_number=cnic) | Q(cnic_number=clean_cnic)
        if phone:
            cond |= Q(phone_number__icontains=phone)

        if not cond:
            return Response({'is_blacklisted': False, 'entry': None})

        bl = self.get_queryset().filter(is_active_blacklist=True).filter(cond).first()
        if bl:
            return Response({
                'is_blacklisted': True,
                'entry': BlacklistedIndividualSerializer(bl).data
            })
        return Response({'is_blacklisted': False, 'entry': None})
