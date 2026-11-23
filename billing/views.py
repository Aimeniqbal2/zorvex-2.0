"""
billing/views.py — Phase 8C

ViewSets for billing models, plus explicit @action endpoints for:
  - Generating a ServiceInvoice from DutyAssignments
  - Posting a ServiceInvoice to Finance
  - Processing an ExtraDuty through the payroll bridge
  - Syncing a DutyAssignment to WorkforceAttendance
"""
import logging
import re
from datetime import datetime
from django.db.models import Q
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from erp_core.views import TenantModelViewSet
from erp_core.permissions import RolePermission
from platform_core.permissions import ModulePermission

from .models import (
    ServiceInvoice, ServiceInvoiceLine,
    ExtraDutyPayrollBridge, BillingAccountingConfiguration,
    BillingPeriod, BillingSheet,
    ClientInvoice, ClientInvoiceLine, ClientInvoiceStatus,
    ClientReceipt, RecoveryActivity
)
from .serializers import (
    ServiceInvoiceSerializer, ServiceInvoiceLineSerializer,
    ExtraDutyPayrollBridgeSerializer, BillingAccountingConfigurationSerializer,
    BillingPeriodSerializer, BillingSheetSerializer,
    ClientInvoiceSerializer,
    ClientReceiptSerializer, RecoveryActivitySerializer
)

logger = logging.getLogger(__name__)


class ServiceInvoiceViewSet(TenantModelViewSet):
    queryset = ServiceInvoice.objects.all()
    serializer_class = ServiceInvoiceSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    def get_queryset(self):
        qs = super().get_queryset()
        crm_entity_id = self.request.query_params.get('crm_entity')
        if crm_entity_id:
            qs = qs.filter(crm_entity_id=crm_entity_id)
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        return qs

    @action(detail=False, methods=['post'], url_path='generate')
    def generate(self, request):
        """
        POST /api/billing/service-invoices/generate/

        Body:
            service_contract_id: UUID
            period_start: date (YYYY-MM-DD)
            period_end: date (YYYY-MM-DD)
            tax_code_id: UUID (optional)
        """
        from billing.services.service_billing import generate_service_invoice, BillingError
        company_id = self._get_company_id(request)

        service_contract_id = request.data.get('service_contract_id')
        period_start = request.data.get('period_start')
        period_end = request.data.get('period_end')
        tax_code_id = request.data.get('tax_code_id')

        if not all([service_contract_id, period_start, period_end]):
            return Response(
                {'error': 'service_contract_id, period_start, and period_end are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            result = generate_service_invoice(
                company_id=company_id,
                service_contract_id=service_contract_id,
                period_start=period_start,
                period_end=period_end,
                tax_code_id=tax_code_id
            )
            http_status = status.HTTP_201_CREATED if result['created'] else status.HTTP_200_OK
            return Response(result, status=http_status)
        except BillingError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception(f"[BILLING] Unexpected error in generate: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='post')
    def post_invoice(self, request, pk=None):
        """
        POST /api/billing/service-invoices/{id}/post/
        """
        from billing.services.service_billing import post_service_invoice, BillingError
        company_id = self._get_company_id(request)

        try:
            result = post_service_invoice(
                company_id=company_id,
                invoice_id=pk,
                user=request.user
            )
            http_status = status.HTTP_200_OK if result['posted'] else status.HTTP_200_OK
            return Response(result, status=http_status)
        except BillingError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception(f"[BILLING] Unexpected error in post_invoice: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel_invoice(self, request, pk=None):
        """
        POST /api/billing/service-invoices/{id}/cancel/
        """
        from billing.services.service_billing import cancel_service_invoice, BillingError
        company_id = self._get_company_id(request)

        try:
            result = cancel_service_invoice(
                company_id=company_id,
                invoice_id=pk,
                user=request.user
            )
            http_status = status.HTTP_200_OK
            return Response(result, status=http_status)
        except BillingError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception(f"[BILLING] Unexpected error in cancel: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post'], url_path='record-payment')
    def record_payment(self, request, pk=None):
        """
        POST /api/billing/service-invoices/{id}/record-payment/
        """
        from billing.services.service_billing import record_invoice_payment, BillingError
        company_id = self._get_company_id(request)
        
        amount = request.data.get('amount')
        payment_date = request.data.get('payment_date')
        payment_method = request.data.get('payment_method', '')
        reference = request.data.get('reference', '')
        bank_account_id = request.data.get('bank_account_id', None)

        if not all([amount, payment_date]):
            return Response(
                {'error': 'amount and payment_date are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            result = record_invoice_payment(
                invoice_id=pk,
                amount=amount,
                payment_date=payment_date,
                payment_method=payment_method,
                reference=reference,
                company_id=company_id,
                bank_account_id=bank_account_id,
                user=request.user
            )
            http_status = status.HTTP_201_CREATED if result.get('recorded') else status.HTTP_200_OK
            return Response(result, status=http_status)
        except BillingError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.exception(f"[BILLING] Unexpected error in record_payment: {e}")
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    def _get_company_id(self, request):
        from erp_core.middleware import get_current_company
        from rest_framework.exceptions import ValidationError
        company_id = (
            get_current_company()
            or request.META.get('HTTP_X_COMPANY_ID')
            or getattr(request.user, 'company_id', None)
        )
        if not company_id:
            raise ValidationError({'detail': 'Company context is required.'})
        return company_id


class ServiceInvoiceLineViewSet(TenantModelViewSet):
    queryset = ServiceInvoiceLine.objects.all()
    serializer_class = ServiceInvoiceLineSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']


class ExtraDutyPayrollBridgeViewSet(TenantModelViewSet):
    queryset = ExtraDutyPayrollBridge.objects.all()
    serializer_class = ExtraDutyPayrollBridgeSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']


class BillingAccountingConfigurationViewSet(TenantModelViewSet):
    queryset = BillingAccountingConfiguration.objects.all()
    serializer_class = BillingAccountingConfigurationSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']


# ============================================================================
# OPERATIONS-SIDE EXTRA ACTIONS
# These live here but are exposed via operations URLs (mounted in operations/views.py)
# ============================================================================

def sync_attendance_action(request, duty_id):
    """
    POST /api/v1/operations/duty-assignments/{id}/sync-attendance/
    Called from operations views.
    """
    from operations.services.attendance_sync import sync_duty_assignment_attendance, AttendanceSyncError
    from erp_core.middleware import get_current_company
    company_id = (
        get_current_company()
        or request.META.get('HTTP_X_COMPANY_ID')
        or getattr(request.user, 'company_id', None)
    )
    try:
        result = sync_duty_assignment_attendance(duty_id, company_id)
        http_status = status.HTTP_201_CREATED if result['created'] else status.HTTP_200_OK
        return Response(result, status=http_status)
    except AttendanceSyncError as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


def process_extra_duty_payroll_action(request, extra_duty_id):
    """
    POST /api/v1/operations/extra-duties/{id}/process-payroll/
    Called from operations views.
    """
    from operations.services.payroll_bridge import process_extra_duty_payroll, PayrollBridgeError
    from erp_core.middleware import get_current_company
    company_id = (
        get_current_company()
        or request.META.get('HTTP_X_COMPANY_ID')
        or getattr(request.user, 'company_id', None)
    )
    payroll_run_id = request.data.get('payroll_run_id')
    if not payroll_run_id:
        return Response(
            {'error': 'payroll_run_id is required.'},
            status=status.HTTP_400_BAD_REQUEST
        )
    try:
        result = process_extra_duty_payroll(extra_duty_id, payroll_run_id, company_id)
        http_status = status.HTTP_201_CREATED if result['created'] else status.HTTP_200_OK
        return Response(result, status=http_status)
    except PayrollBridgeError as e:
        return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


# ============================================================================
# PHASE S-4B VIEWSETS
# ============================================================================

from .services.billing_sheet_service import (
    build_billing_sheet_from_contract, add_billing_adjustment,
    submit_for_review, approve_billing_sheet, cancel_billing_sheet
)
from .services.invoice_generator_service import (
    generate_client_invoice_from_sheet, issue_client_invoice,
    send_client_invoice_email, render_invoice_context
)


class BillingPeriodViewSet(TenantModelViewSet):
    queryset = BillingPeriod.objects.select_related('client', 'contract').all()
    serializer_class = BillingPeriodSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']


class BillingSheetViewSet(TenantModelViewSet):
    queryset = BillingSheet.objects.select_related(
        'client', 'contract', 'prepared_by', 'reviewed_by', 'approved_by', 'generated_invoice'
    ).prefetch_related(
        'lines', 'lines__site', 'lines__designation', 'lines__profit_center', 'lines__cost_center',
        'adjustments', 'adjustments__created_by', 'adjustments__site'
    ).all()
    serializer_class = BillingSheetSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    @action(detail=False, methods=['post'], url_path='build-from-contract')
    def build_from_contract(self, request):
        """
        POST /api/billing/billing-sheets/build-from-contract/
        Body: { contract_id, period_start, period_end, currency_id?, notes? }
        """
        from erp_core.middleware import get_current_company
        from companies.models import Company
        company_id = (
            get_current_company()
            or request.META.get('HTTP_X_COMPANY_ID')
            or getattr(request.user, 'company_id', None)
        )
        company = getattr(request.user, 'company', None)
        if not company and company_id:
            company = Company.objects.filter(id=company_id).first()

        contract_id = request.data.get('contract_id')
        period_start_str = request.data.get('period_start')
        period_end_str = request.data.get('period_end')
        currency_id = request.data.get('currency_id')
        notes = request.data.get('notes', '')

        if not all([contract_id, period_start_str, period_end_str]):
            return Response(
                {'error': 'contract_id, period_start, and period_end are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            period_start = datetime.strptime(str(period_start_str).strip(), '%Y-%m-%d').date()
            period_end = datetime.strptime(str(period_end_str).strip(), '%Y-%m-%d').date()
        except ValueError:
            return Response({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            sheet = build_billing_sheet_from_contract(
                company=company,
                contract_id=contract_id,
                period_start=period_start,
                period_end=period_end,
                user=request.user,
                currency_id=currency_id,
                notes=notes
            )
            serializer = self.get_serializer(sheet)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        except Exception as e:
            logger.exception(f"[BILLING_SHEET] Error building sheet: {e}")
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='add-adjustment')
    def add_adjustment(self, request, pk=None):
        """
        POST /api/billing/billing-sheets/{id}/add-adjustment/
        Body: { adjustment_type, reason, amount, site_id?, tax_rate? }
        """
        sheet = self.get_object()
        adj_type = request.data.get('adjustment_type')
        reason = request.data.get('reason')
        amount = request.data.get('amount')
        site_id = request.data.get('site_id')
        tax_rate = request.data.get('tax_rate')

        if not all([adj_type, reason, amount]):
            return Response({'error': 'adjustment_type, reason, and amount are required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            add_billing_adjustment(
                billing_sheet=sheet,
                adjustment_type=adj_type,
                reason=reason,
                amount=amount,
                user=request.user,
                site_id=site_id,
                tax_rate=tax_rate
            )
            serializer = self.get_serializer(sheet)
            return Response(serializer.data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='submit-for-review')
    def submit_review(self, request, pk=None):
        sheet = self.get_object()
        try:
            sheet = submit_for_review(sheet, user=request.user)
            return Response(self.get_serializer(sheet).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='approve')
    def approve(self, request, pk=None):
        sheet = self.get_object()
        try:
            sheet = approve_billing_sheet(sheet, user=request.user)
            return Response(self.get_serializer(sheet).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel(self, request, pk=None):
        sheet = self.get_object()
        reason = request.data.get('reason', '')
        try:
            sheet = cancel_billing_sheet(sheet, user=request.user, reason=reason)
            return Response(self.get_serializer(sheet).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='generate-invoice')
    def generate_invoice(self, request, pk=None):
        sheet = self.get_object()
        invoice_date_str = request.data.get('invoice_date')
        due_date_str = request.data.get('due_date')
        payment_terms = request.data.get('payment_terms')

        invoice_date = None
        if invoice_date_str:
            try:
                invoice_date = datetime.strptime(str(invoice_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                return Response({'error': 'Invalid invoice_date format. Use YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        due_date = None
        if due_date_str:
            try:
                due_date = datetime.strptime(str(due_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                return Response({'error': 'Invalid due_date format. Use YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            invoice = generate_client_invoice_from_sheet(
                billing_sheet=sheet,
                user=request.user,
                invoice_date=invoice_date,
                due_date=due_date,
                payment_terms=payment_terms
            )
            return Response(ClientInvoiceSerializer(invoice).data, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ClientInvoicePagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = 'page_size'
    max_page_size = 2000


class ClientInvoiceViewSet(TenantModelViewSet):
    queryset = ClientInvoice.objects.select_related(
        'client', 'contract', 'billing_sheet', 'issued_by', 'sent_by', 'currency'
    ).prefetch_related(
        'lines', 'lines__site', 'lines__designation', 'lines__profit_center', 'lines__cost_center'
    ).all()
    serializer_class = ClientInvoiceSerializer
    pagination_class = ClientInvoicePagination
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    def get_queryset(self):
        qs = super().get_queryset()
        params = self.request.query_params
        billing_month = params.get('billing_month')
        if billing_month and billing_month.upper() != 'ALL':
            qs = qs.filter(billing_month=billing_month)
        status_param = params.get('status')
        if status_param and status_param.upper() != 'ALL':
            qs = qs.filter(status=status_param.upper())
        client_id = params.get('client')
        if client_id:
            qs = qs.filter(client_id=client_id)
        search = (params.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(invoice_number__icontains=search) |
                Q(client__name__icontains=search) |
                Q(notes__icontains=search) |
                Q(contract__contract_code__icontains=search)
            )
        return qs.order_by('-billing_month', '-invoice_date', '-created_at')

    @staticmethod
    def _compute_crm_site_tax(
        sales_tax_basis: str,
        nominal_tax_rate,
        sales_tax_override,
        service_charges_per_guard,
        contract_heads: int,
        contract_subtotal,
        calc_mode: str = 'CONTRACT_RATE',
        subtotal_for_mode=None,
    ):
        """
        Mirrors CRM Fast Costing Grid tax rules (MANUAL | SERVICE_CHARGES | TOTAL_SALE)
        so Finance invoices match CRM Total Invoice Amount to the exact rupee.
        Returns (tax_amount, effective_tax_rate, total_service_charges).
        """
        from decimal import Decimal
        sub_base = Decimal(str(subtotal_for_mode if subtotal_for_mode is not None else contract_subtotal or 0)).quantize(Decimal('0.01'))
        contract_sub = Decimal(str(contract_subtotal or 0)).quantize(Decimal('0.01'))
        basis = str(sales_tax_basis or 'MANUAL').upper()
        nom_rate = Decimal(str(nominal_tax_rate or 0))
        sc_per_guard = Decimal(str(service_charges_per_guard or 0))
        total_sc = (
            (sc_per_guard * Decimal(str(contract_heads))).quantize(Decimal('0.01'))
            if (sc_per_guard > 0 and contract_heads > 0)
            else Decimal('0.00')
        )

        if basis == 'MANUAL':
            tax_amt = Decimal(str(sales_tax_override or 0)).quantize(Decimal('0.01'))
            if calc_mode == 'ATTENDANCE_RATE' and contract_sub > 0 and tax_amt > 0:
                tax_amt = (tax_amt * (sub_base / contract_sub)).quantize(Decimal('0.01'))
        elif basis == 'SERVICE_CHARGES':
            if calc_mode == 'ATTENDANCE_RATE' and contract_sub > 0:
                sc_base = (total_sc * (sub_base / contract_sub)).quantize(Decimal('0.01'))
            else:
                sc_base = total_sc
            tax_amt = (sc_base * (nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if sc_base > 0 and nom_rate > 0 else Decimal('0.00')
        else:
            # TOTAL_SALE / INVOICE_AMOUNT
            tax_amt = (sub_base * (nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if sub_base > 0 and nom_rate > 0 else Decimal('0.00')

        eff_rate = (
            ((tax_amt / sub_base) * Decimal('100.00')).quantize(Decimal('0.01'))
            if (sub_base > 0 and tax_amt > 0)
            else Decimal('0.00')
        )
        return tax_amt, eff_rate, total_sc

    @staticmethod
    def _write_permanent_invoice_lines(
        company,
        invoice,
        item: dict,
        calc_mode: str,
        billing_month: str,
        subtotal,
        tax_amt,
        tax_rate,
        grand_total,
    ):
        """
        Creates ClientInvoiceLine rows for either ATTENDANCE_RATE or CONTRACT_RATE,
        including guard staffing, location service charges (rate x strength),
        and food allowance.
        """
        from decimal import Decimal
        sid = item['site_id']
        site_name = item['site_name']
        heads = int(item.get('contract_heads') or 0)
        sc_rate = Decimal(str(item.get('service_charges_per_guard') or 0))
        total_sc = Decimal(str(item.get('total_service_charges') or (sc_rate * Decimal(str(heads))))).quantize(Decimal('0.01'))
        food_allowance = Decimal(str(item.get('food_allowance') or 0)).quantize(Decimal('0.01'))
        st_basis = str(item.get('sales_tax_basis') or 'MANUAL').upper()

        tax_amt_dec = Decimal(str(tax_amt or 0)).quantize(Decimal('0.01'))
        if st_basis == 'SERVICE_CHARGES':
            sc_tax = tax_amt_dec
            guard_tax = Decimal('0.00')
        else:
            sc_tax = Decimal('0.00')
            guard_tax = tax_amt_dec

        # 1. Guard Staffing Lines
        if calc_mode == 'ATTENDANCE_RATE':
            shifts = Decimal(str(item.get('fulfilled_shifts') or 0))
            daily_rate = Decimal(str(item.get('guard_daily_bill_rate') or 0))
            att_sub = Decimal(str(item.get('attendance_monthly_amount') or (shifts * daily_rate))).quantize(Decimal('0.01'))
            if att_sub <= Decimal('0.00') and subtotal > (total_sc + food_allowance):
                att_sub = subtotal - total_sc - food_allowance
            eff_rate = ((guard_tax / att_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (att_sub > 0 and guard_tax > 0) else Decimal('0.00')
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='REGULAR_SERVICE',
                description=f"Attendance-Delivered Security @ {site_name} ({int(shifts)} Shifts x Rs {daily_rate:,.2f}/shift)",
                site_id=sid,
                quantity=shifts if shifts > 0 else Decimal('1.00'),
                unit_rate=daily_rate,
                line_subtotal=att_sub,
                tax_rate=eff_rate,
                tax_amount=guard_tax,
                total_amount=att_sub + guard_tax
            )
        else:
            breakdown = item.get('line_breakdown') or []
            if breakdown:
                total_guards_sub = sum(Decimal(str(lb['monthly_subtotal'])).quantize(Decimal('0.01')) for lb in breakdown)
                remaining_guard_tax = guard_tax
                last_idx = len(breakdown) - 1
                for idx, lb in enumerate(breakdown):
                    l_sub = Decimal(str(lb['monthly_subtotal'])).quantize(Decimal('0.01'))
                    if idx == last_idx:
                        l_tax = remaining_guard_tax
                    elif total_guards_sub > 0:
                        l_tax = (guard_tax * (l_sub / total_guards_sub)).quantize(Decimal('0.01'))
                        remaining_guard_tax -= l_tax
                    else:
                        l_tax = Decimal('0.00')
                    l_rate = ((l_tax / l_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if l_sub > 0 and l_tax > 0 else Decimal('0.00')
                    ClientInvoiceLine.objects.create(
                        company=company,
                        invoice=invoice,
                        line_type='REGULAR_SERVICE',
                        description=f"{lb['service_type']}",
                        site_id=sid,
                        quantity=Decimal(str(lb['quantity'] or 1)),
                        unit_rate=Decimal(str(lb['client_rate'] or 0)),
                        line_subtotal=l_sub,
                        tax_rate=l_rate,
                        tax_amount=l_tax,
                        total_amount=l_sub + l_tax
                    )
            else:
                contract_sub = Decimal(str(item.get('contract_monthly_rate') or 0)).quantize(Decimal('0.01'))
                if contract_sub <= Decimal('0.00'):
                    contract_sub = subtotal - total_sc - food_allowance
                eff_rate = ((guard_tax / contract_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (contract_sub > 0 and guard_tax > 0) else Decimal('0.00')
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=invoice,
                    line_type='REGULAR_SERVICE',
                    description=f"CRM Retainer Security @ {site_name} ({billing_month})",
                    site_id=sid,
                    quantity=Decimal('1.00'),
                    unit_rate=contract_sub,
                    line_subtotal=contract_sub,
                    tax_rate=eff_rate,
                    tax_amount=guard_tax,
                    total_amount=contract_sub + guard_tax
                )

        # 2. Location Service Charges Line: Rate x Strength = Total
        if total_sc > 0:
            sc_qty = Decimal(str(heads if heads > 0 else 1))
            sc_unit_rate = sc_rate if heads > 0 else total_sc
            sc_eff_rate = ((sc_tax / total_sc) * Decimal('100.00')).quantize(Decimal('0.01')) if (total_sc > 0 and sc_tax > 0) else Decimal('0.00')
            desc = f"Service Charges: {heads} Guards @ Rs {sc_rate:,.0f} = Rs {total_sc:,.0f}" if heads > 0 else f"Service Charges @ {site_name}"
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='SERVICE_CHARGES',
                description=desc,
                site_id=sid,
                quantity=sc_qty,
                unit_rate=sc_unit_rate,
                line_subtotal=total_sc,
                tax_rate=sc_eff_rate,
                tax_amount=sc_tax,
                total_amount=total_sc + sc_tax
            )

        # 3. Location Food Allowance Line
        if food_allowance > 0:
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='FOOD_ALLOWANCE',
                description=f"Food Allowance ({site_name})",
                site_id=sid,
                quantity=Decimal('1.00'),
                unit_rate=food_allowance,
                line_subtotal=food_allowance,
                tax_rate=Decimal('0.00'),
                tax_amount=Decimal('0.00'),
                total_amount=food_allowance
            )

    @staticmethod
    def _write_temporary_invoice_lines(
        company,
        invoice,
        ts_obj,
        t_data: dict,
        site_obj,
        t_sub,
        t_tax,
        t_rate,
        t_total
    ):
        """
        Creates detailed ClientInvoiceLine rows for TemporaryServiceRequest,
        expanding into individual staff designations (Guard, Supervisor, etc.)
        with accurate headcounts, rates, and amounts.
        """
        import re
        from decimal import Decimal
        from collections import defaultdict

        raw_venue = (ts_obj.site_name if ts_obj else '') or t_data.get('venue', '')
        clean_venue = re.sub(r'--\s*temporary service.*$', '', raw_venue, flags=re.IGNORECASE).strip()
        ts_lines = list(ts_obj.lines.all().select_related('designation')) if ts_obj else []

        if ts_lines:
            rem_tax = Decimal(str(t_tax))
            total_ts_sub = sum(
                Decimal(str(tl.total_amount or (tl.required_headcount * tl.billing_rate * tl.days_count) or 0))
                for tl in ts_lines
            )
            for l_idx, tl in enumerate(ts_lines):
                desig_name = tl.designation.name if tl.designation else (tl.item_name or tl.get_line_type_display())
                days_str = f" ({tl.days_count} Days)" if (tl.days_count and tl.days_count > 1) else ""
                line_desc = f"{desig_name} @ {clean_venue}{days_str}" if clean_venue else f"{desig_name}{days_str}"

                headcount = Decimal(str(tl.required_headcount or 1))
                l_tot = Decimal(str(tl.total_amount or 0)).quantize(Decimal('0.01'))
                if l_tot <= 0:
                    l_tot = (headcount * Decimal(str(tl.billing_rate or 0)) * Decimal(str(tl.days_count or 1))).quantize(Decimal('0.01'))

                if l_idx == len(ts_lines) - 1:
                    l_tax = rem_tax
                elif total_ts_sub > 0:
                    l_tax = (Decimal(str(t_tax)) * (l_tot / total_ts_sub)).quantize(Decimal('0.01'))
                    rem_tax -= l_tax
                else:
                    l_tax = Decimal('0.00')

                u_rate = (l_tot / headcount).quantize(Decimal('0.01')) if headcount > 0 else l_tot
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=invoice,
                    line_type='TEMPORARY_SERVICE',
                    designation=tl.designation,
                    description=line_desc,
                    site=site_obj,
                    quantity=headcount,
                    unit_rate=u_rate,
                    line_subtotal=l_tot,
                    tax_rate=t_rate,
                    tax_amount=l_tax,
                    total_amount=l_tot + l_tax
                )
        elif ts_obj and ts_obj.assigned_guards.exists():
            guards_by_desig = defaultdict(int)
            for ag in ts_obj.assigned_guards.all():
                d_name = ag.post_designation or (ag.guard.designation.name if (ag.guard and ag.guard.designation) else 'Security Guard (Civil)')
                guards_by_desig[d_name] += 1
            total_g = sum(guards_by_desig.values())
            rem_tax = Decimal(str(t_tax))
            for g_idx, (d_name, d_cnt) in enumerate(guards_by_desig.items()):
                headcount = Decimal(str(d_cnt))
                l_tot = (Decimal(str(t_sub)) * headcount / Decimal(str(total_g))).quantize(Decimal('0.01')) if total_g > 0 else Decimal(str(t_sub))
                if g_idx == len(guards_by_desig) - 1:
                    l_tax = rem_tax
                elif Decimal(str(t_sub)) > 0:
                    l_tax = (Decimal(str(t_tax)) * (l_tot / Decimal(str(t_sub)))).quantize(Decimal('0.01'))
                    rem_tax -= l_tax
                else:
                    l_tax = Decimal('0.00')
                u_rate = (l_tot / headcount).quantize(Decimal('0.01')) if headcount > 0 else l_tot
                line_desc = f"{d_name} @ {clean_venue}" if clean_venue else d_name
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=invoice,
                    line_type='TEMPORARY_SERVICE',
                    description=line_desc,
                    site=site_obj,
                    quantity=headcount,
                    unit_rate=u_rate,
                    line_subtotal=l_tot,
                    tax_rate=t_rate,
                    tax_amount=l_tax,
                    total_amount=l_tot + l_tax
                )
        else:
            line_desc = f"Security Personnel (Temporary Service) @ {clean_venue}" if clean_venue else "Security Personnel (Temporary Service)"
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='TEMPORARY_SERVICE',
                description=line_desc,
                site=site_obj,
                quantity=Decimal('1.00'),
                unit_rate=t_sub,
                line_subtotal=t_sub,
                tax_rate=t_rate,
                tax_amount=t_tax,
                total_amount=t_total
            )

    @staticmethod
    def _parse_billing_month(company, billing_month_str=None):
        import calendar
        from datetime import date
        from django.utils import timezone
        from operations.models import DailyDutyPay, TemporaryServiceRequest

        today = timezone.now().date()
        current_month = f"{today.year}-{today.month:02d}"
        if today.month == 1:
            previous_month = f"{today.year - 1}-12"
        else:
            previous_month = f"{today.year}-{today.month - 1:02d}"

        # Collect distinct available months from live operations, temporary services & invoices
        month_set = {current_month, previous_month}
        try:
            for d in DailyDutyPay.objects.filter(company=company, is_deleted=False).dates('duty_date', 'month', order='DESC')[:12]:
                month_set.add(f"{d.year}-{d.month:02d}")
            for dt in TemporaryServiceRequest.objects.filter(company=company, is_deleted=False).dates('start_datetime', 'month', order='DESC')[:12]:
                month_set.add(f"{dt.year}-{dt.month:02d}")
            for bm in ClientInvoice.objects.filter(company=company, is_deleted=False).values_list('billing_month', flat=True).distinct()[:12]:
                if bm and len(str(bm)) == 7:
                    month_set.add(str(bm))
        except Exception:
            pass
        available_months = sorted(month_set, reverse=True)

        chosen = (billing_month_str or '').strip()
        if not chosen or chosen.upper() == 'AUTO':
            # Prefer previous month if it has DutyPay/Temp data and current month has none yet, else current month
            prev_yr, prev_mo = map(int, previous_month.split('-'))
            curr_yr, curr_mo = map(int, current_month.split('-'))
            has_curr = DailyDutyPay.objects.filter(
                company=company, duty_date__year=curr_yr, duty_date__month=curr_mo, is_deleted=False
            ).exists()
            has_prev = DailyDutyPay.objects.filter(
                company=company, duty_date__year=prev_yr, duty_date__month=prev_mo, is_deleted=False
            ).exists() or TemporaryServiceRequest.objects.filter(
                company=company, start_datetime__year=prev_yr, start_datetime__month=prev_mo, is_deleted=False
            ).exists()
            chosen = previous_month if (has_prev and not has_curr) else current_month

        try:
            year, month = map(int, chosen.split('-'))
            days_in_month = calendar.monthrange(year, month)[1]
        except Exception:
            year, month = today.year, today.month
            days_in_month = calendar.monthrange(year, month)[1]
            chosen = f"{year}-{month:02d}"

        period_start = date(year, month, 1)
        period_end = date(year, month, days_in_month)
        return year, month, days_in_month, period_start, period_end, chosen, current_month, previous_month, available_months

    @staticmethod
    def _build_crm_billing_preview(company, billing_month_str=None):
        import re
        from decimal import Decimal
        from collections import defaultdict
        from django.db.models import Q, Count
        from crm.models import CRMEntity
        from security_crm.models import SecurityProposal, ProposalServiceLine
        from operations.models import (
            OperationalSite, ServiceContract, SecurityPost,
            DailyDutyPay, DutyType, TemporaryServiceRequest
        )
        from hrm.models import AttendanceStatus

        (
            year, month, days_in_month, period_start, period_end,
            selected_month, current_month, previous_month, available_months
        ) = ClientInvoiceViewSet._parse_billing_month(company, billing_month_str)

        # Gather all CRM clients tied to sites, proposals, contracts, or temporary services
        sites = list(OperationalSite.objects.filter(
            company=company, is_active=True, is_deleted=False, crm_entity__isnull=False
        ).select_related('crm_entity').order_by('name'))

        proposals = list(SecurityProposal.objects.filter(
            company=company, is_deleted=False
        ).exclude(
            status__in=['REJECTED', 'CANCELLED']
        ).select_related('customer', 'contract', 'approved_version').prefetch_related('versions'))

        contracts = list(ServiceContract.objects.filter(
            company=company, is_deleted=False
        ).exclude(
            status__in=['TERMINATED', 'CANCELLED']
        ).select_related('crm_entity').prefetch_related('sites', 'rates', 'rates__designation'))

        temp_requests = list(TemporaryServiceRequest.objects.filter(
            company=company, is_deleted=False
        ).exclude(status='CANCELLED').filter(
            start_datetime__date__lte=period_end
        ).filter(
            Q(end_datetime__isnull=True, start_datetime__date__gte=period_start) |
            Q(end_datetime__date__gte=period_start)
        ).select_related('crm_entity', 'operational_site').order_by('start_datetime'))

        client_map = {}
        for s in sites:
            if s.crm_entity and not s.crm_entity.is_deleted and s.crm_entity.active:
                client_map[str(s.crm_entity_id)] = s.crm_entity
        for p in proposals:
            if p.customer and not p.customer.is_deleted and p.customer.active:
                client_map[str(p.customer_id)] = p.customer
        for c in contracts:
            if c.crm_entity and not c.crm_entity.is_deleted and c.crm_entity.active:
                client_map[str(c.crm_entity_id)] = c.crm_entity
        for t in temp_requests:
            if t.crm_entity and not t.crm_entity.is_deleted:
                client_map[str(t.crm_entity_id)] = t.crm_entity

        if not client_map:
            for c in CRMEntity.objects.filter(company=company, is_deleted=False, active=True, entity_type__in=['CUSTOMER', 'CLIENT', 'BOTH'])[:100]:
                client_map[str(c.id)] = c

        # Priority order for SecurityProposal
        status_rank = {
            'ACTIVE': 1, 'SIGNED': 2, 'SIGNING': 3, 'APPROVED': 4,
            'FINAL_PROPOSAL': 5, 'AWAITING_APPROVAL': 6, 'SENT': 7,
            'SITE_ASSESSMENT': 8, 'MEETING': 9, 'DRAFT': 10, 'ON_HOLD': 11,
        }
        proposals_by_client = defaultdict(list)
        for p in proposals:
            proposals_by_client[str(p.customer_id)].append(p)
        for cid in proposals_by_client:
            proposals_by_client[cid].sort(key=lambda p: (status_rank.get(p.status, 99), -p.created_at.timestamp()))

        # Map active proposal version per client (and version -> service_lines)
        active_version_ids = []
        primary_version_by_client = {}
        for cid, plist in proposals_by_client.items():
            for p in plist:
                ver = p.approved_version or p.versions.filter(is_deleted=False).order_by('-version_number').first()
                if ver:
                    active_version_ids.append(ver.id)
                    if cid not in primary_version_by_client:
                        primary_version_by_client[cid] = (p, ver)

        service_lines = list(ProposalServiceLine.objects.filter(
            company=company, is_deleted=False, proposal_version_id__in=active_version_ids
        ).exclude(location__is_deleted=True).select_related('service_type', 'location', 'proposal_version'))

        lines_by_client_loc = defaultdict(list)
        lines_by_client_unscoped = defaultdict(list)
        for sl in service_lines:
            if not getattr(sl, 'location_id', None) and (not getattr(sl, 'proposal_version', None) or not getattr(sl.proposal_version, 'proposal_id', None)):
                continue
            cid = str(sl.location.customer_id) if sl.location_id else str(sl.proposal_version.proposal.customer_id)
            if sl.location_id and sl.location.name:
                norm_name = ' '.join(sl.location.name.lower().split())
                lines_by_client_loc[(cid, norm_name)].append(sl)
            else:
                lines_by_client_unscoped[cid].append(sl)

        # SQL-level shift aggregation by site & designation (replaces slow full-month Muster Grid hydration)
        dp_shifts_by_site = defaultdict(int)
        dp_shifts_by_site_desig = defaultdict(lambda: defaultdict(int))
        active_att_statuses = {
            AttendanceStatus.PRESENT, 'PRESENT', 'P',
            AttendanceStatus.OVERTIME, 'OVERTIME', 'O',
            getattr(AttendanceStatus, 'OVERTIME_DOZING', 'OVERTIME_DOZING'), 'OVERTIME_DOZING', 'OD',
            AttendanceStatus.WORKED_WEEKLY_OFF, 'WORKED_WEEKLY_OFF', 'WP',
            'DOUBLE_SHIFT', 'PO', 'POD',
        }
        dp_aggs = DailyDutyPay.objects.filter(
            company=company, duty_date__gte=period_start, duty_date__lte=period_end,
            is_deleted=False, site_id__isnull=False
        ).filter(
            Q(attendance_status__in=active_att_statuses) | Q(duty_type=DutyType.OVERTIME)
        ).values(
            'site_id',
            'attendance_status',
            'duty_type',
            'post__required_designation__name',
            'employee__designation__name',
        ).annotate(shift_count=Count('id'))

        for row in dp_aggs:
            sid = str(row['site_id'])
            cnt = int(row['shift_count'] or 0)
            att_st = str(row['attendance_status'] or '').upper()
            if row['duty_type'] != DutyType.OVERTIME and att_st in ('DOUBLE_SHIFT', 'PO', 'POD'):
                cnt *= 2
            dp_shifts_by_site[sid] += cnt
            d_raw = row['post__required_designation__name'] or row['employee__designation__name'] or ''
            desig_name = d_raw.strip().lower()
            dp_shifts_by_site_desig[sid][desig_name] += cnt

        # Precompute contract -> site IDs & client lookup in memory (avoids M2M N+1 queries)
        contract_site_ids = {
            str(c.id): {str(s_obj.id) for s_obj in c.sites.all() if not s_obj.is_deleted}
            for c in contracts
        }
        contracts_by_client = defaultdict(list)
        for c in contracts:
            contracts_by_client[str(c.crm_entity_id)].append(c)

        # Existing non-cancelled ClientInvoices for this month
        existing_invs = list(ClientInvoice.objects.filter(
            company=company, billing_month=selected_month, is_deleted=False
        ).exclude(status=ClientInvoiceStatus.CANCELLED).prefetch_related('lines'))
        inv_by_site = {}
        inv_by_tsr = {}
        for inv in existing_invs:
            for ln in inv.lines.all():
                if not ln.is_deleted and ln.site_id and str(ln.site_id) not in inv_by_site:
                    inv_by_site[str(ln.site_id)] = inv
            notes_txt = inv.notes or ''
            for m in re.finditer(r'\[TSR:([^\]]+)\]', notes_txt):
                inv_by_tsr[m.group(1)] = inv
            for m in re.finditer(r'\[SITE:([^\]]+)\]', notes_txt):
                if m.group(1) not in inv_by_site:
                    inv_by_site[m.group(1)] = inv

        posts_by_site = defaultdict(list)
        for p in SecurityPost.objects.filter(company=company, is_active=True, is_deleted=False).select_related('required_designation'):
            posts_by_site[str(p.site_id)].append(p)

        site_count_by_client = defaultdict(int)
        for s_item in sites:
            site_count_by_client[str(s_item.crm_entity_id)] += 1

        permanent_items = []
        for site in sites:
            cid = str(site.crm_entity_id)
            sid = str(site.id)
            loc_key = (cid, ' '.join((site.name or '').lower().split()))
            site_lines = lines_by_client_loc.get(loc_key, [])

            # Find matching contract for site from prefetched M2M map
            contract = None
            for c in contracts_by_client.get(cid, ()):
                c_sids = contract_site_ids.get(str(c.id), set())
                if sid in c_sids or not c_sids:
                    contract = c
                    break

            prop_pair = primary_version_by_client.get(cid)
            prop_ver = prop_pair[1] if prop_pair else None
            if not site_lines and not lines_by_client_loc and prop_ver:
                site_lines = lines_by_client_unscoped.get(cid, [])
            elif not site_lines and cid in lines_by_client_unscoped and site_count_by_client.get(cid, 0) == 1:
                site_lines = lines_by_client_unscoped.get(cid, [])

            if site_lines:
                prop_ver = site_lines[0].proposal_version

            # Calculate Option 1: CRM Contract Rate
            contract_monthly_rate = Decimal('0.00')
            total_contract_heads = 0
            line_breakdown = []
            for sl in site_lines:
                if str(sl.billing_unit or 'MONTHLY').upper() in ['MONTHLY', 'MONTH']:
                    amt = (Decimal(str(sl.quantity or 0)) * Decimal(str(sl.client_rate or 0))).quantize(Decimal('0.01'))
                    contract_monthly_rate += amt
                    total_contract_heads += int(sl.quantity or 0)
                    daily_client_rate = (Decimal(str(sl.client_rate or 0)) / Decimal(str(days_in_month))).quantize(Decimal('0.01')) if days_in_month > 0 else Decimal('0.00')
                    weapon_str = (getattr(sl, 'weapon_type', '') or '').replace('_', ' ').strip().title()
                    shift_str = (getattr(sl, 'shift_hours', '') or '').replace('_', ' ').strip().title()
                    specs = []
                    if weapon_str and weapon_str.upper() not in ('NONE', ''):
                        specs.append(weapon_str)
                    if shift_str and shift_str.upper() not in ('NONE', ''):
                        specs.append(shift_str)
                    spec_sfx = f" ({', '.join(specs)})" if specs else ""
                    st_name = sl.service_type.name if sl.service_type else 'Security Personnel'
                    full_desc = f"{st_name}{spec_sfx}"
                    line_breakdown.append({
                        'service_type': full_desc,
                        'raw_service_type': st_name,
                        'weapon_type': sl.weapon_type,
                        'shift_hours': sl.shift_hours,
                        'quantity': int(sl.quantity or 0),
                        'client_rate': float(sl.client_rate or 0),
                        'daily_client_rate': float(daily_client_rate),
                        'monthly_subtotal': float(amt),
                    })

            # Fallback to ServiceContract -> ContractRate if no ProposalServiceLine (in-memory prefetch)
            if contract_monthly_rate <= Decimal('0.00') and contract:
                rates_map = {str(r.designation_id): Decimal(str(r.billing_rate or 0)) for r in contract.rates.all() if not r.is_deleted}
                for p in posts_by_site.get(sid, []):
                    b_rate = rates_map.get(str(p.required_designation_id), Decimal('0.00'))
                    if b_rate > 0 and p.required_headcount > 0:
                        amt = (b_rate * Decimal(str(p.required_headcount))).quantize(Decimal('0.01'))
                        contract_monthly_rate += amt
                        total_contract_heads += int(p.required_headcount)
                        daily_client_rate = (b_rate / Decimal(str(days_in_month))).quantize(Decimal('0.01')) if days_in_month > 0 else Decimal('0.00')
                        line_breakdown.append({
                            'service_type': p.required_designation.name if p.required_designation else p.post_name,
                            'quantity': int(p.required_headcount),
                            'client_rate': float(b_rate),
                            'daily_client_rate': float(daily_client_rate),
                            'monthly_subtotal': float(amt),
                        })

            # Exact fulfilled shifts from SQL DailyDutyPay aggregation
            fulfilled_shifts = dp_shifts_by_site.get(sid, 0)

            # Calculate Option 2: Attendance-Delivered Client Rate (NEVER guard salary)
            if total_contract_heads > 0 and contract_monthly_rate > 0 and days_in_month > 0:
                avg_daily_bill_rate = (contract_monthly_rate / Decimal(str(total_contract_heads)) / Decimal(str(days_in_month))).quantize(Decimal('0.01'))
            else:
                avg_daily_bill_rate = Decimal('0.00')

            # Try designation-accurate shift total if line_breakdown + DailyDutyPay designation counts exist
            attendance_amount = Decimal('0.00')
            site_desig_shifts = dp_shifts_by_site_desig.get(sid, {})
            if line_breakdown and sum(site_desig_shifts.values()) == fulfilled_shifts and fulfilled_shifts > 0 and len(line_breakdown) > 1:
                unmatched_shifts = fulfilled_shifts
                for lb in line_breakdown:
                    st_lower = lb['service_type'].lower()
                    matched_cnt = 0
                    for d_name, cnt in site_desig_shifts.items():
                        if d_name and (d_name in st_lower or st_lower in d_name):
                            matched_cnt += cnt
                    if matched_cnt > 0:
                        attendance_amount += (Decimal(str(lb['daily_client_rate'])) * Decimal(str(matched_cnt))).quantize(Decimal('0.01'))
                        unmatched_shifts -= matched_cnt
                if unmatched_shifts > 0:
                    attendance_amount += (avg_daily_bill_rate * Decimal(str(unmatched_shifts))).quantize(Decimal('0.01'))
            else:
                attendance_amount = (avg_daily_bill_rate * Decimal(str(fulfilled_shifts))).quantize(Decimal('0.01'))

            if fulfilled_shifts > 0 and avg_daily_bill_rate > 0:
                effective_daily_bill_rate = (attendance_amount / Decimal(str(fulfilled_shifts))).quantize(Decimal('0.01'))
            else:
                effective_daily_bill_rate = avg_daily_bill_rate

            st_basis = str(getattr(prop_ver, 'sales_tax_basis', 'MANUAL') or 'MANUAL').upper() if prop_ver else 'MANUAL'
            nominal_tax_rate = Decimal(str(getattr(prop_ver, 'tax_rate', 0) or 0)) if prop_ver else Decimal('0.00')
            st_override = getattr(prop_ver, 'sales_tax_override', None) if prop_ver else None
            sc_per_guard = Decimal(str(getattr(prop_ver, 'service_charges_per_guard', 0) or 0)) if prop_ver else Decimal('0.00')

            from security_crm.models import ClientLocation
            cloc = next((l.location for l in site_lines if l.location), None)
            if not cloc:
                cloc = ClientLocation.objects.filter(company=company, customer_id=cid, name__iexact=site.name, is_deleted=False).first()
            food_allowance = Decimal(str(getattr(cloc, 'food_allowance', 0) or 0))

            crm_tax_amt, eff_tax_rate, total_sc = ClientInvoiceViewSet._compute_crm_site_tax(
                sales_tax_basis=st_basis,
                nominal_tax_rate=nominal_tax_rate,
                sales_tax_override=st_override,
                service_charges_per_guard=sc_per_guard,
                contract_heads=total_contract_heads,
                contract_subtotal=contract_monthly_rate,
                calc_mode='CONTRACT_RATE',
                subtotal_for_mode=contract_monthly_rate,
            )
            att_tax_amt, _, _ = ClientInvoiceViewSet._compute_crm_site_tax(
                sales_tax_basis=st_basis,
                nominal_tax_rate=nominal_tax_rate,
                sales_tax_override=st_override,
                service_charges_per_guard=sc_per_guard,
                contract_heads=total_contract_heads,
                contract_subtotal=contract_monthly_rate,
                calc_mode='ATTENDANCE_RATE',
                subtotal_for_mode=attendance_amount,
            )

            crm_total_inv = (contract_monthly_rate + total_sc + food_allowance + crm_tax_amt).quantize(Decimal('0.01'))
            att_total_inv = (attendance_amount + total_sc + food_allowance + att_tax_amt).quantize(Decimal('0.01'))

            payment_terms = (getattr(prop_ver, 'payment_terms', None) if prop_ver else None) or 'NET_30'
            existing_inv = inv_by_site.get(sid)

            permanent_items.append({
                'client_id': cid,
                'client_name': site.crm_entity.name,
                'site_id': sid,
                'site_name': site.name,
                'contract_id': str(contract.id) if contract else None,
                'contract_code': contract.contract_code if contract else (prop_pair[0].proposal_number if prop_pair else 'CRM-CONTRACT'),
                'contract_heads': total_contract_heads,
                'contract_monthly_rate': float(contract_monthly_rate),
                'fulfilled_shifts': fulfilled_shifts,
                'guard_daily_bill_rate': float(effective_daily_bill_rate),
                'attendance_monthly_amount': float(attendance_amount),
                'tax_rate': float(eff_tax_rate),
                'nominal_tax_rate': float(nominal_tax_rate),
                'sales_tax_basis': st_basis,
                'sales_tax_override': float(st_override) if st_override is not None else None,
                'service_charges_per_guard': float(sc_per_guard),
                'total_service_charges': float(total_sc),
                'food_allowance': float(food_allowance),
                'sales_tax_amount': float(crm_tax_amt),
                'crm_total_invoice_amount': float(crm_total_inv),
                'attendance_tax_amount': float(att_tax_amt),
                'attendance_total_invoice_amount': float(att_total_inv),
                'payment_terms': payment_terms,
                'line_breakdown': line_breakdown,
                'existing_invoice_id': str(existing_inv.id) if existing_inv else None,
                'existing_invoice_number': existing_inv.invoice_number if existing_inv else None,
                'existing_invoice_status': existing_inv.status if existing_inv else None,
            })

        temporary_items = []
        for t in temp_requests:
            tid = str(t.id)
            existing_inv = inv_by_tsr.get(tid)
            raw_dt = t.start_datetime.date().isoformat() if t.start_datetime else selected_month
            sub_amt = Decimal(str(t.total_manpower_cost or 0)) + Decimal(str(t.total_equipment_cost or 0))
            if sub_amt <= 0 and Decimal(str(t.grand_total or 0)) > 0:
                sub_amt = Decimal(str(t.grand_total or 0)) - Decimal(str(t.tax_amount or 0))
            temporary_items.append({
                'temporary_service_id': tid,
                'client_id': str(t.crm_entity_id),
                'client_name': t.crm_entity.name if t.crm_entity else 'Unknown Client',
                'title': t.title,
                'reference_number': t.reference_number,
                'venue': t.site_name or (t.operational_site.name if t.operational_site else 'Temporary Event Venue'),
                'site_id': str(t.operational_site_id) if t.operational_site_id else None,
                'date_str': raw_dt,
                'status': t.status,
                'billing_type': t.billing_type,
                'subtotal': float(sub_amt),
                'tax_amount': float(t.tax_amount or 0),
                'amount': float(t.grand_total or sub_amt),
                'existing_invoice_id': str(existing_inv.id) if existing_inv else None,
                'existing_invoice_number': existing_inv.invoice_number if existing_inv else None,
                'existing_invoice_status': existing_inv.status if existing_inv else None,
            })

        clients_list = sorted(
            [{'id': str(c.id), 'name': c.name, 'email': getattr(c, 'email', '') or '', 'phone': getattr(c, 'phone', '') or ''} for c in client_map.values()],
            key=lambda x: x['name'].lower()
        )

        unbilled_perm = [p for p in permanent_items if not p['existing_invoice_id'] and (p['contract_monthly_rate'] > 0 or p['fulfilled_shifts'] > 0)]
        unbilled_temp = [t for t in temporary_items if not t['existing_invoice_id'] and t['status'] in ['APPROVED', 'CONFIRMED', 'IN_PROGRESS', 'COMPLETED'] and t['amount'] > 0]

        return {
            'billing_month': selected_month,
            'current_month': current_month,
            'previous_month': previous_month,
            'available_months': available_months,
            'days_in_month': days_in_month,
            'clients': clients_list,
            'permanent_services': permanent_items,
            'temporary_services': temporary_items,
            'summary': {
                'total_clients': len(clients_list),
                'total_locations': len(permanent_items),
                'total_temp_services': len(temporary_items),
                'unbilled_locations_count': len(unbilled_perm),
                'unbilled_temp_count': len(unbilled_temp),
                'total_crm_contract_value': sum(p['crm_total_invoice_amount'] for p in permanent_items),
                'total_attendance_value': sum(p['attendance_total_invoice_amount'] for p in permanent_items),
                'total_temp_value': sum(t['amount'] for t in temporary_items),
            }
        }

    @action(detail=True, methods=['post'], url_path='issue')
    def issue(self, request, pk=None):
        invoice = self.get_object()
        try:
            invoice = issue_client_invoice(invoice, user=request.user)
            return Response(self.get_serializer(invoice).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='crm-billing-preview')
    def crm_billing_preview(self, request):
        """
        GET /api/billing/client-invoices/crm-billing-preview/?month=YYYY-MM
        Returns live CRM contract rates, Attendance-Delivered rates, Temporary Services,
        and invoicing status per client location for the billing month.
        """
        from companies.models import Company
        try:
            company_id = self._get_company_id(request)
            company = Company.objects.get(id=company_id)
            billing_month = request.query_params.get('month') or request.query_params.get('billing_month')
            data = self._build_crm_billing_preview(company, billing_month)
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            logger.exception("Error generating CRM billing preview: %s", e)
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['post'], url_path='auto-sync-month')
    def auto_sync_month(self, request):
        """
        POST /api/billing/client-invoices/auto-sync-month/
        Idempotently drafts ClientInvoices from live CRM Proposals/Contracts,
        Operations Attendance, and Temporary Services for the given month(s)
        so Finance can review, switch rate mode (CRM vs Attendance), and Approve & Issue.
        """
        from datetime import date, timedelta
        from decimal import Decimal
        from django.db import transaction
        from django.utils import timezone
        from companies.models import Company
        from crm.models import CRMEntity
        from operations.models import OperationalSite, ServiceContract
        from finance.models import SecurityFinanceConfiguration
        from finance.services.period_service import ensure_open_period_and_foundation

        try:
            company_id = self._get_company_id(request)
            company = Company.objects.get(id=company_id)
            ensure_open_period_and_foundation(company, timezone.now().date())
        except Exception as e:
            logger.exception("Auto-sync company/period resolution failed: %s", e)
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        billing_month = request.data.get('billing_month')
        months_list = request.data.get('months')
        calc_mode = str(request.data.get('calculation_mode', 'CONTRACT_RATE')).upper()
        initial_status = str(request.data.get('initial_status', 'DRAFT')).upper()
        if initial_status not in [ClientInvoiceStatus.DRAFT, ClientInvoiceStatus.ISSUED]:
            initial_status = ClientInvoiceStatus.DRAFT

        _, _, _, _, _, _, current_month, previous_month, _ = self._parse_billing_month(company, billing_month)
        if months_list and isinstance(months_list, list):
            months_to_sync = [str(m) for m in months_list if m]
        elif billing_month:
            months_to_sync = [str(billing_month)]
        else:
            months_to_sync = [previous_month, current_month]

        fin_cfg = SecurityFinanceConfiguration.objects.filter(company=company, is_active=True).first()
        currency = fin_cfg.default_currency if fin_cfg else None
        inv_date = timezone.now().date()
        due_date = inv_date + timedelta(days=30)

        created_invoices = []
        updated_invoices = []
        skipped_count = 0

        try:
          client_lookup = {
              str(c.id): c
              for c in CRMEntity.objects.filter(company=company, is_deleted=False)
          }
          contract_lookup = {
              str(c.id): c
              for c in ServiceContract.objects.filter(company=company, is_deleted=False)
          }
          site_lookup = {
              str(s.id): s
              for s in OperationalSite.objects.filter(company=company, is_deleted=False)
          }
          existing_invoices = list(ClientInvoice.objects.filter(
              company=company, billing_month__in=months_to_sync, is_deleted=False
          ))
          existing_inv_lookup = {
              str(inv.id): inv
              for inv in existing_invoices
          }
          inv_by_tsr = {}
          for inv in existing_invoices:
              m = re.search(r'\[TSR:([^\]]+)\]', inv.notes or '')
              if m:
                  inv_by_tsr[m.group(1)] = inv

          with transaction.atomic():
            for bm in months_to_sync:
                preview = self._build_crm_billing_preview(company, bm)
                yr, mo = map(int, preview['billing_month'].split('-'))
                p_start = date(yr, mo, 1)
                import calendar
                p_end = date(yr, mo, calendar.monthrange(yr, mo)[1])

                # 1. Permanent locations
                for item in preview['permanent_services']:
                    existing_id = item.get('existing_invoice_id')
                    crm_val = Decimal(str(item.get('contract_monthly_rate') or 0))
                    att_val = Decimal(str(item.get('attendance_monthly_amount') or 0))
                    total_sc = Decimal(str(item.get('total_service_charges') or 0))
                    food_all = Decimal(str(item.get('food_allowance') or 0))

                    if existing_id:
                        existing_inv = existing_inv_lookup.get(str(existing_id))
                        if existing_inv and existing_inv.status == ClientInvoiceStatus.DRAFT:
                            inv_mode_match = re.search(r'\[MODE:(CONTRACT_RATE|ATTENDANCE_RATE)\]', existing_inv.notes or '', re.IGNORECASE)
                            inv_mode = inv_mode_match.group(1).upper() if inv_mode_match else 'CONTRACT_RATE'
                            base_sub = att_val.quantize(Decimal('0.01')) if (inv_mode == 'ATTENDANCE_RATE' and att_val > 0) else crm_val.quantize(Decimal('0.01'))
                            exp_sub = (base_sub + total_sc + food_all).quantize(Decimal('0.01'))
                            exp_tax = Decimal(str(
                                item.get('attendance_tax_amount' if inv_mode == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0
                            )).quantize(Decimal('0.01'))
                            exp_rate = ((exp_tax / exp_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (exp_sub > 0 and exp_tax > 0) else Decimal('0.00')
                            exp_total = (exp_sub + exp_tax).quantize(Decimal('0.01'))

                            if exp_sub > 0 and (
                                existing_inv.subtotal != exp_sub
                                or existing_inv.tax_amount != exp_tax
                                or existing_inv.grand_total != exp_total
                            ):
                                existing_inv.lines.filter(is_deleted=False).delete()
                                ClientInvoiceViewSet._write_permanent_invoice_lines(
                                    company=company,
                                    invoice=existing_inv,
                                    item=item,
                                    calc_mode=inv_mode,
                                    billing_month=preview['billing_month'],
                                    subtotal=exp_sub,
                                    tax_amt=exp_tax,
                                    tax_rate=exp_rate,
                                    grand_total=exp_total,
                                )
                                existing_inv.subtotal = exp_sub
                                existing_inv.tax_amount = exp_tax
                                existing_inv.grand_total = exp_total
                                existing_inv.save(update_fields=['subtotal', 'tax_amount', 'grand_total', 'updated_at'])
                                updated_invoices.append(existing_inv)
                                continue
                        skipped_count += 1
                        continue

                    if crm_val <= 0 and att_val <= 0 and (item.get('fulfilled_shifts') or 0) <= 0:
                        continue

                    use_mode = calc_mode
                    if use_mode == 'ATTENDANCE_RATE' and att_val > 0:
                        base_val = att_val.quantize(Decimal('0.01'))
                    elif use_mode == 'CONTRACT_RATE' and crm_val > 0:
                        base_val = crm_val.quantize(Decimal('0.01'))
                    elif crm_val > 0:
                        use_mode = 'CONTRACT_RATE'
                        base_val = crm_val.quantize(Decimal('0.01'))
                    else:
                        use_mode = 'ATTENDANCE_RATE'
                        base_val = att_val.quantize(Decimal('0.01'))

                    subtotal = (base_val + total_sc + food_all).quantize(Decimal('0.01'))
                    if subtotal <= 0:
                        continue

                    tax_amt = Decimal(str(
                        item.get('attendance_tax_amount' if use_mode == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0
                    )).quantize(Decimal('0.01'))
                    tax_rate = ((tax_amt / subtotal) * Decimal('100.00')).quantize(Decimal('0.01')) if (subtotal > 0 and tax_amt > 0) else Decimal('0.00')
                    grand_total = (subtotal + tax_amt).quantize(Decimal('0.01'))
                    client = client_lookup.get(str(item['client_id']))
                    site_obj = site_lookup.get(str(item['site_id']))
                    contract_obj = contract_lookup.get(str(item['contract_id'])) if item.get('contract_id') else None
                    if not client or not site_obj:
                        continue

                    fmt_tag = '[FMT:CHEQUE]' if tax_amt > 0 else '[FMT:CASH]'
                    mode_tag = f"[MODE:{use_mode}] [SITE:{site_obj.id}] {fmt_tag}"
                    inv = ClientInvoice.objects.create(
                        company=company,
                        invoice_number=ClientInvoice.generate_next_invoice_number(company),
                        client=client,
                        contract=contract_obj,
                        billing_month=preview['billing_month'],
                        period_start=p_start,
                        period_end=p_end,
                        invoice_date=inv_date,
                        due_date=due_date,
                        currency=currency,
                        payment_terms=item.get('payment_terms') or 'NET_30',
                        subtotal=subtotal,
                        tax_amount=tax_amt,
                        grand_total=grand_total,
                        paid_amount=Decimal('0.00'),
                        status=initial_status,
                        issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                        issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                        notes=f"Security Services - {site_obj.name} ({preview['billing_month']}) {mode_tag}"
                    )

                    ClientInvoiceViewSet._write_permanent_invoice_lines(
                        company=company,
                        invoice=inv,
                        item=item,
                        calc_mode=use_mode,
                        billing_month=preview['billing_month'],
                        subtotal=subtotal,
                        tax_amt=tax_amt,
                        tax_rate=tax_rate,
                        grand_total=grand_total,
                    )
                    created_invoices.append(inv)

                from operations.models import TemporaryServiceRequest

                # 2. Temporary Services
                for t in preview['temporary_services']:
                    ts_tid = t.get('temporary_service_id')
                    existing_inv = inv_by_tsr.get(ts_tid) if ts_tid else None
                    if not existing_inv and t.get('existing_invoice_id'):
                        existing_inv = existing_inv_lookup.get(str(t['existing_invoice_id']))

                    ts_obj = TemporaryServiceRequest.objects.filter(id=ts_tid).first() if ts_tid else None

                    if existing_inv:
                        if existing_inv.status == ClientInvoiceStatus.DRAFT:
                            # Auto-heal and refresh existing DRAFT invoice if dates or lines need expansion
                            if ts_obj and ts_obj.start_datetime:
                                ts_start_d = ts_obj.start_datetime.date()
                                ts_end_d = ts_obj.end_datetime.date() if ts_obj.end_datetime else ts_start_d
                                if existing_inv.period_start != ts_start_d or existing_inv.period_end != ts_end_d:
                                    existing_inv.period_start = ts_start_d
                                    existing_inv.period_end = ts_end_d
                                    existing_inv.save(update_fields=['period_start', 'period_end'])

                            curr_lines = list(existing_inv.lines.filter(is_deleted=False))
                            has_single_generic = (
                                len(curr_lines) <= 1 or
                                any('Temporary Security:' in (ln.description or '') for ln in curr_lines) or
                                any('-- temporary service' in (ln.description or '').lower() for ln in curr_lines)
                            )
                            if has_single_generic and ts_obj:
                                t_sub = Decimal(str(t.get('subtotal') or 0)).quantize(Decimal('0.01'))
                                t_tax = Decimal(str(t.get('tax_amount') or 0)).quantize(Decimal('0.01'))
                                t_total = Decimal(str(t.get('amount') or 0)).quantize(Decimal('0.01'))
                                if t_sub <= 0:
                                    t_sub = t_total - t_tax
                                t_rate = ((t_tax / t_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (t_sub > 0 and t_tax > 0) else Decimal('0.00')
                                site_obj = site_lookup.get(str(t['site_id'])) if t.get('site_id') else None

                                existing_inv.lines.filter(is_deleted=False).delete()
                                ClientInvoiceViewSet._write_temporary_invoice_lines(
                                    company=company,
                                    invoice=existing_inv,
                                    ts_obj=ts_obj,
                                    t_data=t,
                                    site_obj=site_obj,
                                    t_sub=t_sub,
                                    t_tax=t_tax,
                                    t_rate=t_rate,
                                    t_total=t_total
                                )
                                updated_invoices.append(existing_inv)
                                continue

                        skipped_count += 1
                        continue

                    if t.get('status') not in ['APPROVED', 'CONFIRMED', 'IN_PROGRESS', 'COMPLETED']:
                        continue
                    t_sub = Decimal(str(t.get('subtotal') or 0)).quantize(Decimal('0.01'))
                    t_tax = Decimal(str(t.get('tax_amount') or 0)).quantize(Decimal('0.01'))
                    t_total = Decimal(str(t.get('amount') or 0)).quantize(Decimal('0.01'))
                    if t_total <= 0:
                        continue
                    if t_sub <= 0:
                        t_sub = t_total - t_tax
                    client = client_lookup.get(str(t['client_id']))
                    if not client:
                        continue
                    site_obj = site_lookup.get(str(t['site_id'])) if t.get('site_id') else None
                    t_rate = ((t_tax / t_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (t_sub > 0 and t_tax > 0) else Decimal('0.00')
                    fmt_tag = '[FMT:CHEQUE]' if t_tax > 0 else '[FMT:CASH]'

                    if ts_obj and ts_obj.start_datetime:
                        ts_start_d = ts_obj.start_datetime.date()
                        ts_end_d = ts_obj.end_datetime.date() if ts_obj.end_datetime else ts_start_d
                    else:
                        ts_start_d = p_start
                        ts_end_d = p_end

                    clean_title = re.sub(r'--\s*temporary service.*$', '', t['title'], flags=re.IGNORECASE).strip()
                    clean_venue = re.sub(r'--\s*temporary service.*$', '', t['venue'], flags=re.IGNORECASE).strip()

                    inv = ClientInvoice.objects.create(
                        company=company,
                        invoice_number=ClientInvoice.generate_next_invoice_number(company),
                        client=client,
                        billing_month=preview['billing_month'],
                        period_start=ts_start_d,
                        period_end=ts_end_d,
                        invoice_date=inv_date,
                        due_date=due_date,
                        currency=currency,
                        payment_terms='NET_15',
                        subtotal=t_sub,
                        tax_amount=t_tax,
                        grand_total=t_total,
                        paid_amount=Decimal('0.00'),
                        status=initial_status,
                        issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                        issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                        notes=f"Temporary Event Service: {clean_title} ({clean_venue}) [TSR:{t['temporary_service_id']}] [TEMPORARY_SERVICE] {fmt_tag}"
                    )

                    ClientInvoiceViewSet._write_temporary_invoice_lines(
                        company=company,
                        invoice=inv,
                        ts_obj=ts_obj,
                        t_data=t,
                        site_obj=site_obj,
                        t_sub=t_sub,
                        t_tax=t_tax,
                        t_rate=t_rate,
                        t_total=t_total
                    )
                    created_invoices.append(inv)

          return Response({
              'success': True,
              'created_count': len(created_invoices),
              'updated_count': len(updated_invoices),
              'skipped_count': skipped_count,
              'months_synced': months_to_sync,
              'invoices': ClientInvoiceSerializer(created_invoices + updated_invoices, many=True).data
          }, status=status.HTTP_200_OK)
        except Exception as e:
          logger.exception("Error inside auto_sync_month: %s", e)
          return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='switch-calculation-mode')
    def switch_calculation_mode(self, request, pk=None):
        """
        POST /api/billing/client-invoices/{id}/switch-calculation-mode/
        Switches a DRAFT invoice between CONTRACT_RATE (CRM Rate) and ATTENDANCE_RATE
        (Fulfilled Attendance Shifts x Client Daily Billing Rate), recalculating lines live.
        """
        import re
        from decimal import Decimal
        from django.db import transaction

        invoice = self.get_object()
        if invoice.status != ClientInvoiceStatus.DRAFT:
            return Response(
                {'error': f'Calculation mode can only be switched on DRAFT invoices (current status: {invoice.status}).'},
                status=status.HTTP_400_BAD_REQUEST
            )

        calc_mode = str(request.data.get('calculation_mode', 'CONTRACT_RATE')).upper()
        if calc_mode not in ['CONTRACT_RATE', 'ATTENDANCE_RATE']:
            return Response({'error': 'Invalid calculation_mode.'}, status=status.HTTP_400_BAD_REQUEST)

        # Find associated site from lines or notes tag
        site_id = None
        first_line = invoice.lines.filter(is_deleted=False, site__isnull=False).first()
        if first_line and first_line.site_id:
            site_id = str(first_line.site_id)
        else:
            m = re.search(r'\[SITE:([^\]]+)\]', invoice.notes or '')
            if m:
                site_id = m.group(1)

        if not site_id:
            return Response({'error': 'Only location-based security invoices support switching between CRM Contract Rate and Attendance Rate.'}, status=status.HTTP_400_BAD_REQUEST)

        preview = self._build_crm_billing_preview(invoice.company, invoice.billing_month)
        matched = next((p for p in preview['permanent_services'] if p['site_id'] == site_id), None)
        if not matched:
            return Response({'error': 'Site commercial details could not be found in CRM/Operations.'}, status=status.HTTP_404_NOT_FOUND)

        total_sc = Decimal(str(matched.get('total_service_charges') or 0))
        food_all = Decimal(str(matched.get('food_allowance') or 0))

        if calc_mode == 'ATTENDANCE_RATE':
            shifts = Decimal(str(request.data.get('fulfilled_shifts', matched['fulfilled_shifts'] or 0)))
            daily_rate = Decimal(str(request.data.get('guard_daily_bill_rate', matched['guard_daily_bill_rate'] or 0)))
            if 'fulfilled_shifts' not in request.data and 'guard_daily_bill_rate' not in request.data and matched.get('attendance_monthly_amount'):
                base_sub = Decimal(str(matched['attendance_monthly_amount'])).quantize(Decimal('0.01'))
            else:
                base_sub = (shifts * daily_rate).quantize(Decimal('0.01'))
            matched_for_write = {**matched, 'fulfilled_shifts': int(shifts), 'guard_daily_bill_rate': float(daily_rate)}
        else:
            base_sub = Decimal(str(matched['contract_monthly_rate'] or 0)).quantize(Decimal('0.01'))
            matched_for_write = matched

        subtotal = (base_sub + total_sc + food_all).quantize(Decimal('0.01'))

        if 'tax_rate' in request.data:
            tax_rate = Decimal(str(request.data.get('tax_rate') or 0))
            tax_amt = (base_sub * (tax_rate / Decimal('100.00'))).quantize(Decimal('0.01'))
        else:
            tax_amt, tax_rate, _ = ClientInvoiceViewSet._compute_crm_site_tax(
                sales_tax_basis=matched.get('sales_tax_basis', 'MANUAL'),
                nominal_tax_rate=matched.get('nominal_tax_rate', 0),
                sales_tax_override=matched.get('sales_tax_override'),
                service_charges_per_guard=matched.get('service_charges_per_guard', 0),
                contract_heads=matched.get('contract_heads', 0),
                contract_subtotal=matched.get('contract_monthly_rate', 0),
                calc_mode=calc_mode,
                subtotal_for_mode=base_sub,
            )
        grand_total = (subtotal + tax_amt).quantize(Decimal('0.01'))

        with transaction.atomic():
            invoice.lines.filter(is_deleted=False).delete()
            ClientInvoiceViewSet._write_permanent_invoice_lines(
                company=invoice.company,
                invoice=invoice,
                item=matched_for_write,
                calc_mode=calc_mode,
                billing_month=invoice.billing_month,
                subtotal=subtotal,
                tax_amt=tax_amt,
                tax_rate=tax_rate,
                grand_total=grand_total,
            )

            clean_notes = re.sub(r'\[MODE:[^\]]+\]', '', invoice.notes or '').strip()
            invoice.notes = f"{clean_notes} [MODE:{calc_mode}]".strip()
            invoice.subtotal = subtotal
            invoice.tax_amount = tax_amt
            invoice.grand_total = grand_total
            invoice.save()

        invoice.refresh_from_db()
        return Response(self.get_serializer(invoice).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='approve-all-drafts')
    def approve_all_drafts(self, request):
        """
        POST /api/billing/client-invoices/approve-all-drafts/
        Approves & Issues all matching DRAFT invoices into Receivables.
        """
        company_id = self._get_company_id(request)
        billing_month = request.data.get('billing_month')
        invoice_ids = request.data.get('invoice_ids')

        qs = ClientInvoice.objects.filter(company_id=company_id, status=ClientInvoiceStatus.DRAFT, is_deleted=False)
        if billing_month:
            qs = qs.filter(billing_month=billing_month)
        if invoice_ids and isinstance(invoice_ids, list):
            qs = qs.filter(id__in=invoice_ids)

        issued = []
        for inv in qs:
            try:
                issued.append(issue_client_invoice(inv, user=request.user))
            except Exception as exc:
                logger.warning("Failed issuing invoice %s: %s", inv.invoice_number, exc)

        return Response({
            'success': True,
            'issued_count': len(issued),
            'invoices': ClientInvoiceSerializer(issued, many=True).data
        }, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='generate-from-crm')
    def generate_from_crm(self, request):
        """
        POST /api/billing/client-invoices/generate-from-crm/
        Generates official ClientInvoice(s) from CRM & Operations data.
        Supports both CONTRACT_RATE and ATTENDANCE_RATE calculations,
        for Permanent and Temporary services, either grouped per location
        or consolidated into a single invoice, as DRAFT or ISSUED.
        """
        from datetime import datetime, date, timedelta
        from decimal import Decimal
        from django.db import transaction
        from django.utils import timezone
        from crm.models import CRMEntity
        from operations.models import OperationalSite, ServiceContract
        from finance.models import SecurityFinanceConfiguration
        from finance.services.period_service import ensure_open_period_and_foundation

        company_id = self._get_company_id(request)
        client_id = request.data.get('client_id')
        billing_month = request.data.get('billing_month')  # 'YYYY-MM'
        invoice_date_str = request.data.get('invoice_date')
        due_date_str = request.data.get('due_date')
        payment_terms = request.data.get('payment_terms', 'NET_30')
        group_by = request.data.get('group_by', 'PER_LOCATION')  # 'PER_LOCATION' | 'CONSOLIDATED'
        tax_rate = Decimal(str(request.data.get('tax_rate') or '0.00'))
        template_mode = str(request.data.get('template_mode', '')).upper()
        services = request.data.get('services', [])
        initial_status = str(request.data.get('initial_status', ClientInvoiceStatus.ISSUED)).upper()
        if initial_status not in [ClientInvoiceStatus.DRAFT, ClientInvoiceStatus.ISSUED]:
            initial_status = ClientInvoiceStatus.ISSUED

        if not client_id:
            return Response({'error': 'client_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not billing_month:
            return Response({'error': 'billing_month is required (format YYYY-MM).'}, status=status.HTTP_400_BAD_REQUEST)
        if not services:
            return Response({'error': 'No services selected for invoicing.'}, status=status.HTTP_400_BAD_REQUEST)

        client = CRMEntity.objects.filter(id=client_id, company_id=company_id).first()
        if not client:
            return Response({'error': 'Client not found.'}, status=status.HTTP_404_NOT_FOUND)

        ensure_open_period_and_foundation(client.company, timezone.now().date())

        inv_date = datetime.strptime(str(invoice_date_str).strip(), '%Y-%m-%d').date() if invoice_date_str else timezone.now().date()
        due_date = datetime.strptime(str(due_date_str).strip(), '%Y-%m-%d').date() if due_date_str else (inv_date + timedelta(days=30))

        try:
            year, month = map(int, billing_month.split('-'))
            import calendar
            _, last_day = calendar.monthrange(year, month)
            period_start = date(year, month, 1)
            period_end = date(year, month, last_day)
        except Exception:
            period_start = inv_date
            period_end = inv_date

        fin_cfg = SecurityFinanceConfiguration.objects.filter(company_id=company_id, is_active=True).first()
        currency = fin_cfg.default_currency if fin_cfg else None

        def _parse_service_lines(s):
            s_type = str(s.get('type', 'PERMANENT')).upper()
            calc_mode = str(s.get('calculation_mode', 'CONTRACT_RATE')).upper()
            s_id = s.get('site_id')
            s_obj = OperationalSite.objects.filter(id=s_id, company_id=company_id).first() if s_id else None
            site_label = s.get('site_name') or (s_obj.name if s_obj else 'General Site')

            if s_type == 'TEMPORARY':
                qty = Decimal('1.00')
                rate = Decimal(str(s.get('temporary_amount', s.get('unit_rate', 0))))
                line_sub = (qty * rate).quantize(Decimal('0.01'))
                line_type = 'TEMPORARY_SERVICE'
                t_title = s.get('temporary_title') or 'Temporary Security Service'
                desc = s.get('description') or f"Temporary Security: {t_title}"
                tag = f"[TSR:{s.get('temporary_service_id')}]" if s.get('temporary_service_id') else ''
                line_tax = Decimal(str(s.get('sales_tax_amount') or 0)).quantize(Decimal('0.01')) if s.get('sales_tax_amount') is not None else (line_sub * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))
                eff_line_rate = ((line_tax / line_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (line_sub > 0 and line_tax > 0) else Decimal('0.00')
                return [{
                    'line_type': line_type,
                    'description': desc,
                    'site': s_obj,
                    'quantity': qty,
                    'unit_rate': rate,
                    'line_subtotal': line_sub,
                    'tax_rate': eff_line_rate,
                    'tax_amount': line_tax,
                    'total_amount': line_sub + line_tax,
                    'tag': tag,
                    'site_label': site_label,
                    'contract_id': s.get('contract_id'),
                    'has_explicit_tax': s.get('sales_tax_amount') is not None,
                }]
            elif calc_mode == 'ATTENDANCE_RATE':
                qty = Decimal(str(s.get('fulfilled_shifts', s.get('quantity', 0))))
                rate = Decimal(str(s.get('guard_daily_bill_rate', s.get('unit_rate', 0))))
                line_sub = (qty * rate).quantize(Decimal('0.01'))
                line_type = 'REGULAR_SERVICE'
                desc = s.get('description') or f"Attendance-Delivered Security @ {site_label} ({int(qty)} Shifts x Rs {rate:,.2f})"
                tag = f"[MODE:ATTENDANCE_RATE] [SITE:{s_id}]" if s_id else "[MODE:ATTENDANCE_RATE]"
                line_tax = Decimal(str(s.get('sales_tax_amount') or 0)).quantize(Decimal('0.01')) if s.get('sales_tax_amount') is not None else (line_sub * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))
                eff_line_rate = ((line_tax / line_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (line_sub > 0 and line_tax > 0) else Decimal('0.00')
                att_lines = [{
                    'line_type': line_type,
                    'description': desc,
                    'site': s_obj,
                    'quantity': qty,
                    'unit_rate': rate,
                    'line_subtotal': line_sub,
                    'tax_rate': eff_line_rate,
                    'tax_amount': line_tax,
                    'total_amount': line_sub + line_tax,
                    'tag': tag,
                    'site_label': site_label,
                    'contract_id': s.get('contract_id'),
                    'has_explicit_tax': s.get('sales_tax_amount') is not None,
                }]

                heads = int(s.get('contract_heads') or s.get('quantity') or 0)
                sc_rate = Decimal(str(s.get('service_charges_per_guard') or 0))
                total_sc = Decimal(str(s.get('total_service_charges') or (sc_rate * heads))).quantize(Decimal('0.01'))
                food_allowance = Decimal(str(s.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                if total_sc > 0:
                    att_lines.append({
                        'line_type': 'SERVICE_CHARGES',
                        'description': f"Service Charges: {heads} Guards @ Rs {sc_rate:,.0f} = Rs {total_sc:,.0f}" if heads > 0 else f"Service Charges @ {site_label}",
                        'site': s_obj,
                        'quantity': Decimal(str(heads if heads > 0 else 1)),
                        'unit_rate': sc_rate if heads > 0 else total_sc,
                        'line_subtotal': total_sc,
                        'tax_rate': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'total_amount': total_sc,
                        'tag': tag,
                        'site_label': site_label,
                        'contract_id': s.get('contract_id'),
                        'has_explicit_tax': False,
                    })
                if food_allowance > 0:
                    att_lines.append({
                        'line_type': 'FOOD_ALLOWANCE',
                        'description': f"Food Allowance ({site_label})",
                        'site': s_obj,
                        'quantity': Decimal('1.00'),
                        'unit_rate': food_allowance,
                        'line_subtotal': food_allowance,
                        'tax_rate': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'total_amount': food_allowance,
                        'tag': tag,
                        'site_label': site_label,
                        'contract_id': s.get('contract_id'),
                        'has_explicit_tax': False,
                    })
                return att_lines
            else:
                def _append_sc_and_food_lines(lines_list):
                    heads = int(s.get('contract_heads') or s.get('quantity') or sum(int(l.get('quantity') or 0) for l in lines_list if l.get('line_type') == 'REGULAR_SERVICE') or 0)
                    sc_rate = Decimal(str(s.get('service_charges_per_guard') or 0))
                    total_sc = Decimal(str(s.get('total_service_charges') or (sc_rate * Decimal(str(heads))))).quantize(Decimal('0.01'))
                    food_allowance = Decimal(str(s.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                    if total_sc > 0:
                        lines_list.append({
                            'line_type': 'SERVICE_CHARGES',
                            'description': f"Service Charges: {heads} Guards @ Rs {sc_rate:,.0f} = Rs {total_sc:,.0f}" if heads > 0 else f"Service Charges @ {site_label}",
                            'site': s_obj,
                            'quantity': Decimal(str(heads if heads > 0 else 1)),
                            'unit_rate': sc_rate if heads > 0 else total_sc,
                            'line_subtotal': total_sc,
                            'tax_rate': Decimal('0.00'),
                            'tax_amount': Decimal('0.00'),
                            'total_amount': total_sc,
                            'tag': f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]",
                            'site_label': site_label,
                            'contract_id': s.get('contract_id'),
                            'has_explicit_tax': False,
                        })
                    if food_allowance > 0:
                        lines_list.append({
                            'line_type': 'FOOD_ALLOWANCE',
                            'description': f"Food Allowance ({site_label})",
                            'site': s_obj,
                            'quantity': Decimal('1.00'),
                            'unit_rate': food_allowance,
                            'line_subtotal': food_allowance,
                            'tax_rate': Decimal('0.00'),
                            'tax_amount': Decimal('0.00'),
                            'total_amount': food_allowance,
                            'tag': f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]",
                            'site_label': site_label,
                            'contract_id': s.get('contract_id'),
                            'has_explicit_tax': False,
                        })
                    return lines_list

                # 1. First priority: Check if direct line_breakdown was passed from frontend/preview
                raw_breakdown = s.get('line_breakdown') or []
                if raw_breakdown and len(raw_breakdown) > 0:
                    total_p_sub = sum(Decimal(str(p.get('quantity') or 0)) * Decimal(str(p.get('client_rate') or 0)) for p in raw_breakdown)
                    s_tax_val = Decimal(str(s.get('sales_tax_amount', 0))) if s.get('sales_tax_amount') is not None else None
                    rem_tax = s_tax_val
                    res = []
                    for p_idx, pl in enumerate(raw_breakdown):
                        p_qty = Decimal(str(pl.get('quantity') or 1))
                        p_rate = Decimal(str(pl.get('client_rate') or 0))
                        p_sub = (p_qty * p_rate).quantize(Decimal('0.01'))
                        if s_tax_val is not None:
                            if p_idx == len(raw_breakdown) - 1:
                                p_tax = rem_tax
                            elif total_p_sub > 0:
                                p_tax = (s_tax_val * (p_sub / total_p_sub)).quantize(Decimal('0.01'))
                                rem_tax -= p_tax
                            else:
                                p_tax = Decimal('0.00')
                            p_eff_rate = ((p_tax / p_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if p_sub > 0 and p_tax > 0 else Decimal('0.00')
                        else:
                            p_eff_rate = tax_rate
                            p_tax = (p_sub * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))

                        p_desc = pl.get('service_type') or 'Security Personnel'
                        res.append({
                            'line_type': 'REGULAR_SERVICE',
                            'description': p_desc,
                            'site': s_obj,
                            'quantity': p_qty,
                            'unit_rate': p_rate,
                            'line_subtotal': p_sub,
                            'tax_rate': p_eff_rate,
                            'tax_amount': p_tax,
                            'total_amount': p_sub + p_tax,
                            'tag': f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]",
                            'site_label': site_label,
                            'contract_id': s.get('contract_id'),
                            'has_explicit_tax': s.get('sales_tax_amount') is not None,
                        })
                    if res:
                        return _append_sc_and_food_lines(res)

                # 2. CONTRACT_RATE: check if proposal has detailed ProposalServiceLines with normalized matching
                try:
                    from security_crm.models import ProposalServiceLine
                    norm_label = ' '.join(site_label.lower().split())
                    all_prop_lines = list(ProposalServiceLine.objects.filter(
                        company_id=company_id, is_deleted=False,
                        location__customer_id=client_id
                    ).select_related('service_type', 'location'))
                    prop_lines = [
                        pl for pl in all_prop_lines
                        if pl.location and ' '.join((pl.location.name or '').lower().split()) == norm_label
                    ]
                    if not prop_lines:
                        all_prop_lines2 = list(ProposalServiceLine.objects.filter(
                            company_id=company_id, is_deleted=False,
                            proposal_version__proposal__customer_id=client_id
                        ).select_related('service_type', 'location'))
                        prop_lines = [
                            pl for pl in all_prop_lines2
                            if pl.location and ' '.join((pl.location.name or '').lower().split()) == norm_label
                        ]
                    if not prop_lines:
                        prop_lines = list(ProposalServiceLine.objects.filter(
                            company_id=company_id, is_deleted=False,
                            location__customer_id=client_id, location__name__iexact=site_label
                        ).select_related('service_type'))
                    if len(prop_lines) > 0:
                        total_p_sub = sum(Decimal(str(p.quantity or 0)) * Decimal(str(p.client_rate or 0)) for p in prop_lines)
                        s_tax_val = Decimal(str(s.get('sales_tax_amount', 0))) if s.get('sales_tax_amount') is not None else None
                        rem_tax = s_tax_val
                        res = []
                        for p_idx, pl in enumerate(prop_lines):
                            p_qty = Decimal(str(pl.quantity or 1))
                            p_rate = Decimal(str(pl.client_rate or 0))
                            p_sub = (p_qty * p_rate).quantize(Decimal('0.01'))
                            if s_tax_val is not None:
                                if p_idx == len(prop_lines) - 1:
                                    p_tax = rem_tax
                                elif total_p_sub > 0:
                                    p_tax = (s_tax_val * (p_sub / total_p_sub)).quantize(Decimal('0.01'))
                                    rem_tax -= p_tax
                                else:
                                    p_tax = Decimal('0.00')
                                p_eff_rate = ((p_tax / p_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if p_sub > 0 and p_tax > 0 else Decimal('0.00')
                            else:
                                p_eff_rate = tax_rate
                                p_tax = (p_sub * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))

                            w_type = getattr(pl, 'weapon_type', '') or ''
                            s_hrs = getattr(pl, 'shift_hours', '') or ''
                            specs = []
                            if w_type and w_type.upper() not in ('NONE', ''):
                                specs.append(w_type.replace('_', ' ').title())
                            if s_hrs and s_hrs.upper() not in ('NONE', ''):
                                specs.append(s_hrs.replace('_', ' ').title())
                            spec_sfx = f" ({', '.join(specs)})" if specs else ""
                            s_name = pl.service_type.name if pl.service_type else 'Security Personnel'
                            p_desc = f"{s_name}{spec_sfx}"

                            res.append({
                                'line_type': 'REGULAR_SERVICE',
                                'description': p_desc,
                                'site': s_obj,
                                'quantity': p_qty,
                                'unit_rate': p_rate,
                                'line_subtotal': p_sub,
                                'tax_rate': p_eff_rate,
                                'tax_amount': p_tax,
                                'total_amount': p_sub + p_tax,
                                'tag': f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]",
                                'site_label': site_label,
                                'contract_id': s.get('contract_id'),
                                'has_explicit_tax': s.get('sales_tax_amount') is not None,
                            })
                        if res:
                            return _append_sc_and_food_lines(res)
                except Exception:
                    pass

                # Fallback to single line
                if 'contract_monthly_rate' in s:
                    qty = Decimal('1.00')
                    rate = Decimal(str(s.get('contract_monthly_rate', 0)))
                else:
                    qty = Decimal(str(s.get('quantity', 1)))
                    rate = Decimal(str(s.get('unit_rate', 0)))
                line_sub = (qty * rate).quantize(Decimal('0.01'))
                line_type = s.get('service_type', 'REGULAR_SERVICE')
                desc = s.get('description') or f"CRM Retainer Security @ {site_label} ({billing_month})"
                tag = f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]"
                if s.get('sales_tax_amount') is not None:
                    line_tax = Decimal(str(s.get('sales_tax_amount') or 0)).quantize(Decimal('0.01'))
                    eff_line_rate = ((line_tax / line_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (line_sub > 0 and line_tax > 0) else Decimal('0.00')
                else:
                    eff_line_rate = tax_rate
                    line_tax = (line_sub * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))
                fallback_res = [{
                    'line_type': line_type,
                    'description': desc,
                    'site': s_obj,
                    'quantity': qty,
                    'unit_rate': rate,
                    'line_subtotal': line_sub,
                    'tax_rate': eff_line_rate,
                    'tax_amount': line_tax,
                    'total_amount': line_sub + line_tax,
                    'tag': tag,
                    'site_label': site_label,
                    'contract_id': s.get('contract_id'),
                    'has_explicit_tax': s.get('sales_tax_amount') is not None,
                }]
                return _append_sc_and_food_lines(fallback_res)

        created_invoices = []

        with transaction.atomic():
            if group_by == 'PER_LOCATION':
                grouped_services = {}
                for svc in services:
                    key = str(svc.get('site_id') or svc.get('temporary_service_id') or svc.get('reference') or 'general')
                    grouped_services.setdefault(key, []).append(svc)

                for _grp_key, svc_list in grouped_services.items():
                    subtotal = Decimal('0.00')
                    explicit_tax_sum = Decimal('0.00')
                    any_explicit_tax = False
                    lines_data = []
                    site_obj = None
                    tags = []
                    contract_id_hint = None

                    for s in svc_list:
                        for parsed in _parse_service_lines(s):
                            subtotal += parsed['line_subtotal']
                            if parsed['has_explicit_tax']:
                                any_explicit_tax = True
                                explicit_tax_sum += parsed['tax_amount']
                            if parsed['site'] and not site_obj:
                                site_obj = parsed['site']
                            if parsed['contract_id'] and not contract_id_hint:
                                contract_id_hint = parsed['contract_id']
                            if parsed['tag']:
                                tags.append(parsed['tag'])
                            lines_data.append(parsed)

                    tax_amount = explicit_tax_sum.quantize(Decimal('0.01')) if any_explicit_tax else (subtotal * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))
                    grand_total = subtotal + tax_amount
                    fmt_tag = f"[FMT:{template_mode}]" if template_mode in ('CASH', 'CHEQUE') else ('[FMT:CHEQUE]' if tax_amount > 0 else '[FMT:CASH]')
                    tags.append(fmt_tag)
                    loc_name = site_obj.name if site_obj else (lines_data[0]['site_label'] if lines_data else 'General Services')
                    contract_obj = (
                        ServiceContract.objects.filter(id=contract_id_hint, company_id=company_id).first()
                        if contract_id_hint
                        else ServiceContract.objects.filter(crm_entity=client, company_id=company_id, status='ACTIVE').first()
                    )

                    inv = ClientInvoice.objects.create(
                        company_id=company_id,
                        invoice_number=ClientInvoice.generate_next_invoice_number(client.company),
                        client=client,
                        contract=contract_obj,
                        billing_month=billing_month,
                        period_start=period_start,
                        period_end=period_end,
                        invoice_date=inv_date,
                        due_date=due_date,
                        currency=currency,
                        payment_terms=payment_terms,
                        subtotal=subtotal,
                        tax_amount=tax_amount,
                        grand_total=grand_total,
                        paid_amount=Decimal('0.00'),
                        status=initial_status,
                        issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                        issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                        notes=f"Services for {loc_name} ({billing_month}) {' '.join(tags)}".strip()
                    )

                    for ld in lines_data:
                        ClientInvoiceLine.objects.create(
                            company_id=company_id,
                            invoice=inv,
                            line_type=ld['line_type'],
                            description=ld['description'],
                            site=ld['site'],
                            quantity=ld['quantity'],
                            unit_rate=ld['unit_rate'],
                            line_subtotal=ld['line_subtotal'],
                            tax_rate=ld['tax_rate'],
                            tax_amount=ld['tax_amount'],
                            total_amount=ld['total_amount']
                        )

                    created_invoices.append(inv)

            else:
                subtotal = Decimal('0.00')
                explicit_tax_sum = Decimal('0.00')
                any_explicit_tax = False
                lines_data = []
                tags = []
                contract_id_hint = None

                for s in services:
                    for parsed in _parse_service_lines(s):
                        subtotal += parsed['line_subtotal']
                        if parsed['has_explicit_tax']:
                            any_explicit_tax = True
                            explicit_tax_sum += parsed['tax_amount']
                        if parsed['contract_id'] and not contract_id_hint:
                            contract_id_hint = parsed['contract_id']
                        if parsed['tag']:
                            tags.append(parsed['tag'])
                        lines_data.append(parsed)

                tax_amount = explicit_tax_sum.quantize(Decimal('0.01')) if any_explicit_tax else (subtotal * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01'))
                grand_total = subtotal + tax_amount
                fmt_tag = f"[FMT:{template_mode}]" if template_mode in ('CASH', 'CHEQUE') else ('[FMT:CHEQUE]' if tax_amount > 0 else '[FMT:CASH]')
                tags.append(fmt_tag)
                contract_obj = (
                    ServiceContract.objects.filter(id=contract_id_hint, company_id=company_id).first()
                    if contract_id_hint
                    else ServiceContract.objects.filter(crm_entity=client, company_id=company_id, status='ACTIVE').first()
                )

                inv = ClientInvoice.objects.create(
                    company_id=company_id,
                    invoice_number=ClientInvoice.generate_next_invoice_number(client.company),
                    client=client,
                    contract=contract_obj,
                    billing_month=billing_month,
                    period_start=period_start,
                    period_end=period_end,
                    invoice_date=inv_date,
                    due_date=due_date,
                    currency=currency,
                    payment_terms=payment_terms,
                    subtotal=subtotal,
                    tax_amount=tax_amount,
                    grand_total=grand_total,
                    paid_amount=Decimal('0.00'),
                    status=initial_status,
                    issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                    issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                    notes=f"Consolidated Security Services ({billing_month}) {' '.join(tags)}".strip()
                )

                for ld in lines_data:
                    ClientInvoiceLine.objects.create(
                        company_id=company_id,
                        invoice=inv,
                        line_type=ld['line_type'],
                        description=ld['description'],
                        site=ld['site'],
                        quantity=ld['quantity'],
                        unit_rate=ld['unit_rate'],
                        line_subtotal=ld['line_subtotal'],
                        tax_rate=ld['tax_rate'],
                        tax_amount=ld['tax_amount'],
                        total_amount=ld['total_amount']
                    )

                created_invoices.append(inv)

        serialized = ClientInvoiceSerializer(created_invoices, many=True).data
        return Response({
            'success': True,
            'count': len(serialized),
            'invoices': serialized
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='record-payment')
    def record_payment(self, request, pk=None):
        """
        POST /api/billing/client-invoices/{id}/record-payment/
        Records client payment collection, updates invoice.paid_amount,
        marks status to PAID or PARTIALLY_PAID, updates BankAccount Treasury balance,
        and logs recovery activity.
        """
        from datetime import datetime
        from decimal import Decimal
        from django.db import transaction
        from django.utils import timezone
        from finance.models import BankAccount, TreasuryTransactionType
        from finance.services.treasury_service import TreasuryService
        from .models import ClientReceipt, ClientReceiptAllocation, ReceiptStatus, RecoveryStatus, RecoveryActivity

        invoice = self.get_object()
        amount_val = request.data.get('amount')
        payment_method = request.data.get('payment_method', 'BANK_TRANSFER')
        bank_account_id = request.data.get('bank_account_id')
        reference_number = request.data.get('reference_number', '')
        cheque_number = request.data.get('cheque_number', '')
        receipt_date_str = request.data.get('receipt_date')
        notes = request.data.get('notes', '')

        if not amount_val:
            return Response({'error': 'amount is required.'}, status=status.HTTP_400_BAD_REQUEST)

        amount = Decimal(str(amount_val)).quantize(Decimal('0.01'))
        if amount <= 0:
            return Response({'error': 'amount must be greater than zero.'}, status=status.HTTP_400_BAD_REQUEST)

        receipt_date = timezone.now().date()
        if receipt_date_str:
            try:
                receipt_date = datetime.strptime(str(receipt_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                pass

        bank_account = None
        if bank_account_id:
            bank_account = BankAccount.objects.filter(id=bank_account_id, company_id=invoice.company_id).first()
        if not bank_account:
            bank_account = BankAccount.objects.filter(company_id=invoice.company_id, is_active=True, is_deleted=False).first()

        with transaction.atomic():
            receipt = ClientReceipt.objects.create(
                company=invoice.company,
                client=invoice.client,
                receipt_date=receipt_date,
                amount=amount,
                payment_method=payment_method,
                bank_account=bank_account,
                reference_number=reference_number,
                cheque_number=cheque_number,
                notes=notes or f"Recovery against invoice {invoice.invoice_number}",
                received_by=request.user,
                status=ReceiptStatus.POSTED,
                posted_at=timezone.now(),
                posted_by=request.user
            )

            ClientReceiptAllocation.objects.create(
                company=invoice.company,
                receipt=receipt,
                invoice=invoice,
                allocated_amount=amount
            )

            invoice.paid_amount = (invoice.paid_amount or Decimal('0.00')) + amount
            if invoice.paid_amount >= invoice.grand_total:
                invoice.status = ClientInvoiceStatus.PAID
                invoice.recovery_status = RecoveryStatus.RECOVERED
            else:
                invoice.status = ClientInvoiceStatus.PARTIALLY_PAID
                invoice.recovery_status = RecoveryStatus.PARTIALLY_RECOVERED
            invoice.save()

            if bank_account:
                TreasuryService.record_treasury_movement(
                    bank_account=bank_account,
                    transaction_type=TreasuryTransactionType.MONEY_IN,
                    money_in=amount,
                    money_out=Decimal('0.0000'),
                    reference=receipt.receipt_number or reference_number or invoice.invoice_number,
                    description=f"Client Recovery ({invoice.client.name}) - Invoice {invoice.invoice_number}",
                    transaction_date=receipt_date,
                    user=request.user,
                )

            RecoveryActivity.objects.create(
                company=invoice.company,
                client=invoice.client,
                invoice=invoice,
                activity_type='PAYMENT_COLLECTION',
                activity_date=receipt_date,
                notes=f"Collected PKR {amount:,.2f} via {payment_method}. Ref: {reference_number or cheque_number}",
                recovery_status_outcome=invoice.recovery_status,
                created_by=request.user
            )

        return Response(self.get_serializer(invoice).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='send-email')
    def send_email(self, request, pk=None):
        invoice = self.get_object()
        sender_id = request.data.get('sender_identity_id')
        to_email = request.data.get('to_email')
        subject = request.data.get('subject')
        body_html = request.data.get('body_html')

        sender = None
        if sender_id:
            from communications.models import SenderIdentity
            sender = SenderIdentity.objects.filter(id=sender_id, company=invoice.company).first()

        try:
            res = send_client_invoice_email(
                invoice=invoice,
                user=request.user,
                sender_identity=sender,
                to_email=to_email,
                subject=subject,
                body_html=body_html
            )
            return Response({'success': True, 'detail': 'Invoice email dispatched successfully.', 'outbound_email_id': res.id, 'status': res.status}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['get'], url_path='preview-context')
    def preview_context(self, request, pk=None):
        invoice = self.get_object()
        try:
            data = render_invoice_context(invoice)
            return Response(data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='set-template-mode')
    def set_template_mode(self, request, pk=None):
        """
        POST /api/billing/client-invoices/{id}/set-template-mode/
        Switches invoice between CASH ('INVOICE') and CHEQUE ('SALES TAX INVOICE') format.
        """
        import re as _re
        invoice = self.get_object()
        mode = str(request.data.get('template_mode', 'CASH')).upper()
        if mode not in ('CASH', 'CHEQUE'):
            return Response({'error': 'template_mode must be CASH or CHEQUE.'}, status=status.HTTP_400_BAD_REQUEST)

        clean_notes = _re.sub(r'\[FMT:[^\]]+\]', '', invoice.notes or '').strip()
        invoice.notes = f"{clean_notes} [FMT:{mode}]".strip()
        invoice.save(update_fields=['notes', 'updated_at'])
        return Response(render_invoice_context(invoice), status=status.HTTP_200_OK)

    @action(detail=False, methods=['get', 'put', 'patch'], url_path='invoice-templates')
    def invoice_templates(self, request):
        """
        GET/PUT/PATCH /api/billing/client-invoices/invoice-templates/
        Per-tenant customizable Cash & Cheque invoice templates stored in CompanyModule.configuration.
        """
        from companies.models import Company
        from billing.services.invoice_template_service import get_invoice_templates, save_invoice_templates
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        if request.method == 'GET':
            return Response(get_invoice_templates(company), status=status.HTTP_200_OK)

        updated = save_invoice_templates(company, request.data or {})
        return Response(updated, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='send-reminder')
    def send_reminder(self, request, pk=None):
        invoice = self.get_object()
        sender_id = request.data.get('sender_identity_id')
        to_email = request.data.get('to_email')
        custom_notes = request.data.get('notes', '')

        sender = None
        if sender_id:
            from communications.models import SenderIdentity
            sender = SenderIdentity.objects.filter(id=sender_id, company=invoice.company).first()

        from billing.services.recovery_service import RecoveryService
        try:
            act = RecoveryService.send_payment_reminder_email(
                invoice=invoice,
                user=request.user,
                sender_identity=sender,
                to_email=to_email,
                custom_notes=custom_notes
            )
            return Response({'status': 'sent', 'activity_id': str(act.id)}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='ar-summary')
    def ar_summary(self, request):
        from companies.models import Company
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        from billing.services.ar_calculation_service import ARCalculationService
        try:
            summary = ARCalculationService.get_company_ar_summary(company)
            return Response(summary, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='aging-report')
    def aging_report(self, request):
        from companies.models import Company
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        from billing.services.ar_calculation_service import ARCalculationService
        try:
            report = ARCalculationService.get_ar_aging_report(company)
            return Response(report, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='recovery-worklist')
    def recovery_worklist(self, request):
        from companies.models import Company
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        from billing.services.recovery_service import RecoveryService
        try:
            worklist = RecoveryService.get_recovery_worklist(company)
            return Response(worklist, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='client-ar-summary')
    def client_ar_summary(self, request):
        from companies.models import Company
        from crm.models import CRMEntity
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        client_id = request.query_params.get('client_id')
        if not client_id:
            return Response({'error': 'client_id query parameter is required.'}, status=status.HTTP_400_BAD_REQUEST)

        client = CRMEntity.objects.filter(id=client_id, company=company).first()
        if not client:
            return Response({'error': 'Client not found.'}, status=status.HTTP_404_NOT_FOUND)

        from billing.services.ar_calculation_service import ARCalculationService
        try:
            summary = ARCalculationService.get_client_ar_summary(client, company)
            return Response(summary, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class ClientReceiptViewSet(TenantModelViewSet):
    queryset = ClientReceipt.objects.select_related(
        'client', 'currency', 'bank_account', 'received_by', 'posted_by', 'reversed_by'
    ).prefetch_related('allocations', 'allocations__invoice').all()
    serializer_class = ClientReceiptSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    @action(detail=True, methods=['post'], url_path='allocate')
    def allocate(self, request, pk=None):
        receipt = self.get_object()
        allocations_data = request.data.get('allocations', [])
        from billing.services.client_receipt_service import ClientReceiptService
        try:
            receipt = ClientReceiptService.allocate_receipt_to_invoices(
                receipt=receipt,
                allocations_data=allocations_data,
                user=request.user
            )
            return Response(self.get_serializer(receipt).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='post')
    def post_receipt(self, request, pk=None):
        receipt = self.get_object()
        from billing.services.client_receipt_service import ClientReceiptService
        try:
            receipt = ClientReceiptService.post_client_receipt(receipt=receipt, user=request.user)
            return Response(self.get_serializer(receipt).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='reverse')
    def reverse(self, request, pk=None):
        receipt = self.get_object()
        reason = request.data.get('reason', '')
        if not reason:
            return Response({'error': 'Reversal reason is required.'}, status=status.HTTP_400_BAD_REQUEST)

        from billing.services.client_receipt_service import ClientReceiptService
        try:
            receipt = ClientReceiptService.reverse_client_receipt(receipt=receipt, user=request.user, reason=reason)
            return Response(self.get_serializer(receipt).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)


class RecoveryActivityViewSet(TenantModelViewSet):
    queryset = RecoveryActivity.objects.select_related(
        'client', 'invoice', 'assigned_to', 'created_by'
    ).all()
    serializer_class = RecoveryActivitySerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    def create(self, request, *args, **kwargs):
        client_id = request.data.get('client')
        invoice_id = request.data.get('invoice')
        activity_type = request.data.get('activity_type', 'PHONE_CALL')
        activity_date_str = request.data.get('activity_date')
        notes = request.data.get('notes', '')
        promise_amount = request.data.get('promise_amount')
        promise_date_str = request.data.get('promise_date')
        next_followup_date_str = request.data.get('next_followup_date') or request.data.get('follow_up_date')
        recovery_status_outcome = request.data.get('recovery_status_outcome')

        from crm.models import CRMEntity
        from companies.models import Company
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        client = CRMEntity.objects.filter(id=client_id, company=company).first()
        if not client:
            return Response({'error': 'Valid client is required.'}, status=status.HTTP_400_BAD_REQUEST)

        invoice = None
        if invoice_id:
            invoice = ClientInvoice.objects.filter(id=invoice_id, company=company).first()

        from datetime import datetime
        activity_date = None
        if activity_date_str:
            try:
                activity_date = datetime.strptime(str(activity_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                pass

        promise_date = None
        if promise_date_str:
            try:
                promise_date = datetime.strptime(str(promise_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                pass

        next_followup_date = None
        if next_followup_date_str:
            try:
                next_followup_date = datetime.strptime(str(next_followup_date_str).strip(), '%Y-%m-%d').date()
            except ValueError:
                pass

        from billing.services.recovery_service import RecoveryService
        try:
            act = RecoveryService.record_recovery_activity(
                company=company,
                client=client,
                invoice=invoice,
                activity_type=activity_type,
                activity_date=activity_date,
                notes=notes,
                promise_amount=promise_amount,
                promise_date=promise_date,
                next_followup_date=next_followup_date,
                recovery_status_outcome=recovery_status_outcome,
                created_by=request.user
            )
            return Response(self.get_serializer(act).data, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
