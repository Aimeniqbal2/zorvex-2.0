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
    ClientReceipt, RecoveryActivity,
    ClientBillingConfiguration, ClientLocationGroup, ClientLocationGroupMember
)
from .serializers import (
    ServiceInvoiceSerializer, ServiceInvoiceLineSerializer,
    ExtraDutyPayrollBridgeSerializer, BillingAccountingConfigurationSerializer,
    BillingPeriodSerializer, BillingSheetSerializer,
    ClientInvoiceSerializer,
    ClientReceiptSerializer, RecoveryActivitySerializer,
    ClientBillingConfigurationSerializer, ClientLocationGroupSerializer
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
    revert_invoice_to_draft, send_client_invoice_email, render_invoice_context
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

    @classmethod
    def _hydrate_invoice_crm_metadata(cls, invoices):
        """
        Safety-net hydration for non-CASH invoices missing CRM WHT snapshot or ST split
        (e.g., created by older sync runs or endpoints before CRM WHT fields were populated).
        Does NOT alter subtotal, tax_amount, grand_total, or already-recorded WHT/ST settlements.
        """
        import re
        from decimal import Decimal
        from django.core.cache import cache

        inv_list = list(invoices) if hasattr(invoices, '__iter__') and not isinstance(invoices, ClientInvoice) else [invoices]
        if not inv_list:
            return

        needs = []
        for inv in inv_list:
            if not inv or not getattr(inv, 'id', None):
                continue
            is_cash = (
                inv.invoice_mode == 'CASH'
                or bool(re.search(r'\[FMT:CASH\]', inv.notes or '', re.IGNORECASE))
                or Decimal(str(inv.tax_amount or 0)) <= Decimal('0.00')
            )
            if is_cash:
                continue
            missing_wht = Decimal(str(inv.crm_wht_amount or 0)) <= Decimal('0.00') and not inv.wht_deducted
            if missing_wht:
                upd_ts = int(inv.updated_at.timestamp()) if getattr(inv, 'updated_at', None) else 0
                if cache.get(f"crm_wht_noop_{inv.id}_{upd_ts}"):
                    missing_wht = False
            missing_st_split = (
                Decimal(str(inv.tax_amount or 0)) > Decimal('0.00')
                and Decimal(str(inv.client_st_amount or 0)) <= Decimal('0.00')
                and Decimal(str(inv.company_st_amount or 0)) <= Decimal('0.00')
            )
            if missing_wht or missing_st_split:
                needs.append((inv, missing_wht, missing_st_split))

        if not needs:
            return

        # Group previews by (company_id, billing_month)
        preview_cache = {}
        st_split_cache = {}
        for inv, missing_wht, _ in needs:
            comp = inv.company
            cid = str(inv.company_id)
            if cid not in st_split_cache:
                st_split_cache[cid] = cls._get_company_st_split(comp)
            bm = inv.billing_month or (inv.invoice_date.strftime('%Y-%m') if inv.invoice_date else '')
            pkey = (cid, bm)
            if missing_wht and pkey not in preview_cache and bm:
                cache_key = f"crm_wht_hydr_preview_{cid}_{bm}"
                cached_map = cache.get(cache_key)
                if cached_map is not None:
                    preview_cache[pkey] = cached_map
                else:
                    try:
                        preview = cls._build_crm_billing_preview(comp, bm)
                        by_site = {str(p['site_id']): p for p in preview.get('permanent_services', []) if p.get('site_id')}
                        by_contract = {str(p['contract_id']): p for p in preview.get('permanent_services', []) if p.get('contract_id')}
                        by_client = {}
                        for p in preview.get('permanent_services', []):
                            by_client.setdefault(str(p.get('client_id')), []).append(p)
                        packed = (by_site, by_contract, by_client)
                        preview_cache[pkey] = packed
                        cache.set(cache_key, packed, 15)
                    except Exception as exc:
                        logger.warning("CRM WHT hydration failed for %s (%s): %s", inv.invoice_number, bm, exc)
                        preview_cache[pkey] = None

        for inv, missing_wht, missing_st_split in needs:
            update_fields = []
            cid = str(inv.company_id)
            c_pct, co_pct = st_split_cache.get(cid, (Decimal('20.00'), Decimal('80.00')))
            if missing_st_split:
                c_amt, co_amt = cls._compute_st_split_amounts(inv.tax_amount, c_pct, co_pct)
                inv.client_st_share_pct = c_pct
                inv.company_st_share_pct = co_pct
                inv.client_st_amount = c_amt
                inv.company_st_amount = co_amt
                update_fields.extend(['client_st_share_pct', 'company_st_share_pct', 'client_st_amount', 'company_st_amount'])

            bm = inv.billing_month or (inv.invoice_date.strftime('%Y-%m') if inv.invoice_date else '')
            pkey = (cid, bm)
            cached = preview_cache.get(pkey)
            if missing_wht and cached:
                by_site, by_contract, by_client = cached
                matched = None
                m = re.search(r'\[SITE:([^\]]+)\]', inv.notes or '')
                if m:
                    matched = by_site.get(m.group(1))
                if not matched:
                    for ln in inv.lines.all():
                        if not ln.is_deleted and ln.site_id and str(ln.site_id) in by_site:
                            matched = by_site.get(str(ln.site_id))
                            break
                if not matched and inv.contract_id:
                    matched = by_contract.get(str(inv.contract_id))
                if not matched and str(inv.client_id) in by_client and len(by_client[str(inv.client_id)]) == 1:
                    matched = by_client[str(inv.client_id)][0]

                if matched:
                    w_basis = str(matched.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                    w_rate = Decimal(str(matched.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                    w_ovr = matched.get('wht_override')
                    sc_amt = Decimal(str(inv.service_charges_amount or 0)).quantize(Decimal('0.01'))
                    if sc_amt <= Decimal('0.00'):
                        sc_amt = sum(
                            (Decimal(str(ln.line_subtotal or 0)) for ln in inv.lines.all() if not ln.is_deleted and ln.line_type == 'SERVICE_CHARGES'),
                            Decimal('0.00')
                        ).quantize(Decimal('0.01'))
                    w_amt = cls._compute_crm_site_wht(
                        wht_basis=w_basis,
                        nominal_wht_rate=w_rate,
                        wht_override=w_ovr,
                        total_service_charges=sc_amt,
                        invoice_total_for_wht=inv.grand_total,
                        is_cash=False,
                    )
                    if w_rate > Decimal('0.00') or w_amt > Decimal('0.00'):
                        inv.crm_wht_rate = w_rate
                        inv.crm_wht_basis = w_basis
                        inv.crm_wht_amount = w_amt
                        if inv.invoice_mode != 'CHEQUE':
                            inv.invoice_mode = 'CHEQUE'
                            update_fields.append('invoice_mode')
                        if sc_amt > Decimal('0.00') and Decimal(str(inv.service_charges_amount or 0)) <= Decimal('0.00'):
                            inv.service_charges_amount = sc_amt
                            update_fields.append('service_charges_amount')
                        update_fields.extend(['crm_wht_rate', 'crm_wht_basis', 'crm_wht_amount'])

            if update_fields:
                update_fields.append('updated_at')
                inv.save(update_fields=list(dict.fromkeys(update_fields)))

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            self._hydrate_invoice_crm_metadata(page)
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        items = list(queryset)
        self._hydrate_invoice_crm_metadata(items)
        serializer = self.get_serializer(items, many=True)
        return Response(serializer.data)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        self._hydrate_invoice_crm_metadata([instance])
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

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
    def _get_company_st_split(company):
        from decimal import Decimal
        from finance.models import SecurityFinanceConfiguration
        cfg = SecurityFinanceConfiguration.objects.filter(company=company, is_active=True, is_deleted=False).first()
        if cfg:
            c_pct = Decimal(str(cfg.client_sales_tax_share_pct if cfg.client_sales_tax_share_pct is not None else '20.00')).quantize(Decimal('0.01'))
            co_pct = Decimal(str(cfg.company_sales_tax_share_pct if cfg.company_sales_tax_share_pct is not None else '80.00')).quantize(Decimal('0.01'))
            if (c_pct + co_pct).quantize(Decimal('0.01')) == Decimal('100.00'):
                return c_pct, co_pct
        return Decimal('20.00'), Decimal('80.00')

    @staticmethod
    def _compute_st_split_amounts(tax_amount, client_pct, company_pct):
        from decimal import Decimal
        tax_dec = Decimal(str(tax_amount or 0)).quantize(Decimal('0.01'))
        if tax_dec <= Decimal('0.00'):
            return Decimal('0.00'), Decimal('0.00')
        c_amt = (tax_dec * (Decimal(str(client_pct)) / Decimal('100.00'))).quantize(Decimal('0.01'))
        co_amt = (tax_dec - c_amt).quantize(Decimal('0.01'))
        return c_amt, co_amt

    @staticmethod
    def _compute_crm_site_wht(
        wht_basis: str,
        nominal_wht_rate,
        wht_override,
        total_service_charges,
        invoice_total_for_wht,
        is_cash: bool = False,
    ):
        """
        Mirrors FastCostingGridTab.tsx live WHT calculation exactly:
        - Cash mode: 0.00
        - MANUAL: wht_override
        - SERVICE_CHARGES: total_service_charges * rate / 100
        - INVOICE_AMOUNT: (Base + SC + Food + SalesTax) * rate / 100
        """
        from decimal import Decimal
        if is_cash:
            return Decimal('0.00')
        basis = str(wht_basis or 'INVOICE_AMOUNT').upper()
        if basis == 'MANUAL':
            return Decimal(str(wht_override or 0)).quantize(Decimal('0.01'))
        rate = Decimal(str(nominal_wht_rate or 0)) / Decimal('100.00')
        if rate <= Decimal('0.00'):
            return Decimal('0.00')
        if basis == 'SERVICE_CHARGES':
            sc_base = Decimal(str(total_service_charges or 0)).quantize(Decimal('0.01'))
            return (sc_base * rate).quantize(Decimal('0.01')) if sc_base > 0 else Decimal('0.00')
        inv_base = Decimal(str(invoice_total_for_wht or 0)).quantize(Decimal('0.01'))
        return (inv_base * rate).quantize(Decimal('0.01')) if inv_base > 0 else Decimal('0.00')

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
        template_mode: str = None,
    ):
        """
        Creates ClientInvoiceLine rows for either ATTENDANCE_RATE or CONTRACT_RATE,
        including guard staffing, location service charges (rate x strength, CHEQUE only),
        and food allowance (rate x strength).
        """
        from decimal import Decimal
        sid = item['site_id']
        site_name = item['site_name']
        heads = int(item.get('contract_heads') or 0)
        is_cash = (
            (str(template_mode or '').upper() == 'CASH')
            or bool(re.search(r'\[FMT:CASH\]', invoice.notes or '', re.IGNORECASE))
        )

        sc_rate = Decimal('0.00') if is_cash else Decimal(str(item.get('service_charges_per_guard') or 0))
        total_sc = Decimal('0.00') if is_cash else Decimal(str(item.get('total_service_charges') or (sc_rate * Decimal(str(heads))))).quantize(Decimal('0.01'))

        food_per_guard = Decimal(str(item.get('food_allowance_per_guard') or 0)).quantize(Decimal('0.01'))
        total_food = Decimal(str(item.get('food_allowance') or 0)).quantize(Decimal('0.01'))
        if food_per_guard > 0 and heads > 0:
            total_food = (food_per_guard * Decimal(str(heads))).quantize(Decimal('0.01'))
        elif food_per_guard <= 0 and total_food > 0 and heads > 0:
            food_per_guard = (total_food / Decimal(str(heads))).quantize(Decimal('0.01'))

        st_basis = str(item.get('sales_tax_basis') or 'MANUAL').upper()

        tax_amt_dec = Decimal('0.00') if is_cash else Decimal(str(tax_amt or 0)).quantize(Decimal('0.01'))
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
            if att_sub <= Decimal('0.00') and subtotal > (total_sc + total_food):
                att_sub = subtotal - total_sc - total_food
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
                    contract_sub = (subtotal - total_sc - total_food).quantize(Decimal('0.01'))
                if contract_sub > Decimal('0.00'):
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

        # 2. Location Food Allowance Line(s): Strength x Food Allowance Per Guard (or prorated segments)
        food_breakdown = item.get('food_breakdown') or []
        if food_breakdown:
            for fb in food_breakdown:
                fb_sub = Decimal(str(fb.get('line_subtotal') or 0)).quantize(Decimal('0.01'))
                if fb_sub <= 0:
                    continue
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=invoice,
                    line_type='FOOD_ALLOWANCE',
                    description=fb.get('description') or f"Food Allowance ({site_name})",
                    site_id=sid,
                    quantity=Decimal(str(fb.get('quantity') or 1)),
                    unit_rate=Decimal(str(fb.get('unit_rate') or fb_sub)),
                    line_subtotal=fb_sub,
                    tax_rate=Decimal('0.00'),
                    tax_amount=Decimal('0.00'),
                    total_amount=fb_sub,
                )
        elif total_food > 0:
            fa_qty = Decimal(str(heads if heads > 0 else 1))
            fa_rate = food_per_guard if (heads > 0 and food_per_guard > 0) else total_food
            fa_desc = (
                f"Food Allowance ({site_name}): {heads} Guards (at) Rs {fa_rate:,.0f} = Rs {total_food:,.0f}"
                if (heads > 0 and fa_rate > 0)
                else f"Food Allowance ({site_name})"
            )
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='FOOD_ALLOWANCE',
                description=fa_desc,
                site_id=sid,
                quantity=fa_qty,
                unit_rate=fa_rate,
                line_subtotal=total_food,
                tax_rate=Decimal('0.00'),
                tax_amount=Decimal('0.00'),
                total_amount=total_food
            )

        # 3. Location Service Charges Line(s): Strength x Service Charges Per Guard (CHEQUE only)
        if not is_cash:
            sc_breakdown = item.get('sc_breakdown') or []
            if sc_breakdown:
                rem_sc_tax = sc_tax
                total_sc_parts = sum(Decimal(str(sb.get('line_subtotal') or 0)).quantize(Decimal('0.01')) for sb in sc_breakdown)
                for sb_idx, sb in enumerate(sc_breakdown):
                    sb_sub = Decimal(str(sb.get('line_subtotal') or 0)).quantize(Decimal('0.01'))
                    if sb_sub <= 0:
                        continue
                    if sb_idx == len(sc_breakdown) - 1:
                        sb_tax = rem_sc_tax
                    elif total_sc_parts > 0:
                        sb_tax = (sc_tax * (sb_sub / total_sc_parts)).quantize(Decimal('0.01'))
                        rem_sc_tax -= sb_tax
                    else:
                        sb_tax = Decimal('0.00')
                    sb_eff_rate = ((sb_tax / sb_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if (sb_sub > 0 and sb_tax > 0) else Decimal('0.00')
                    ClientInvoiceLine.objects.create(
                        company=company,
                        invoice=invoice,
                        line_type='SERVICE_CHARGES',
                        description=sb.get('description') or f"Service Charges ({site_name})",
                        site_id=sid,
                        quantity=Decimal(str(sb.get('quantity') or 1)),
                        unit_rate=Decimal(str(sb.get('unit_rate') or sb_sub)),
                        line_subtotal=sb_sub,
                        tax_rate=sb_eff_rate,
                        tax_amount=sb_tax,
                        total_amount=sb_sub + sb_tax,
                    )
            elif total_sc > 0:
                sc_qty = Decimal(str(heads if heads > 0 else 1))
                sc_unit = sc_rate if (heads > 0 and sc_rate > 0) else total_sc
                eff_sc_rate = ((sc_tax / total_sc) * Decimal('100.00')).quantize(Decimal('0.01')) if (total_sc > 0 and sc_tax > 0) else Decimal('0.00')
                sc_desc = (
                    f"Service Charges ({site_name}): {heads} Guards (at) Rs {sc_unit:,.0f} = Rs {total_sc:,.0f}"
                    if (heads > 0 and sc_unit > 0)
                    else f"Service Charges ({site_name})"
                )
                ClientInvoiceLine.objects.create(
                    company=company,
                    invoice=invoice,
                    line_type='SERVICE_CHARGES',
                    description=sc_desc,
                    site_id=sid,
                    quantity=sc_qty,
                    unit_rate=sc_unit,
                    line_subtotal=total_sc,
                    tax_rate=eff_sc_rate,
                    tax_amount=sc_tax,
                    total_amount=total_sc + sc_tax,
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

        # Append Service Charges line for Temporary Services on Cheque invoices
        is_cash_ts = (
            str(getattr(invoice, 'invoice_mode', '') or '').upper() == 'CASH'
            or bool(re.search(r'\[FMT:CASH\]', invoice.notes or '', re.IGNORECASE))
        )
        ts_sc_total = Decimal(str(getattr(ts_obj, 'total_service_charges', 0) or t_data.get('total_service_charges') or 0)).quantize(Decimal('0.01')) if (ts_obj or t_data) else Decimal('0.00')
        base_ts_sub = (Decimal(str(t_sub)) - ts_sc_total).quantize(Decimal('0.01')) if (not is_cash_ts and ts_sc_total > Decimal('0.00') and Decimal(str(t_sub)) > ts_sc_total) else Decimal(str(t_sub)).quantize(Decimal('0.01'))

        if ts_lines:
            rem_tax = Decimal(str(t_tax))
            total_ts_sub = sum(
                Decimal(str(tl.total_amount or (tl.required_headcount * tl.billing_rate * tl.days_count) or 0))
                for tl in ts_lines
            )
            for l_idx, tl in enumerate(ts_lines):
                desig_name = tl.designation.name if tl.designation else (tl.item_name or tl.get_line_type_display())
                days_str = f" ({tl.days_count} Days)" if (tl.days_count and tl.days_count > 1) else ""
                line_desc = f"{desig_name} (at) {clean_venue}{days_str}" if clean_venue else f"{desig_name}{days_str}"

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
                l_tot = (base_ts_sub * headcount / Decimal(str(total_g))).quantize(Decimal('0.01')) if total_g > 0 else base_ts_sub
                if g_idx == len(guards_by_desig) - 1:
                    l_tax = rem_tax
                elif base_ts_sub > 0:
                    l_tax = (Decimal(str(t_tax)) * (l_tot / base_ts_sub)).quantize(Decimal('0.01'))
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
                unit_rate=base_ts_sub,
                line_subtotal=base_ts_sub,
                tax_rate=t_rate,
                tax_amount=t_tax,
                total_amount=base_ts_sub + t_tax
            )

        if not is_cash_ts and ts_sc_total > Decimal('0.00'):
            ts_sc_per_guard = Decimal(str(getattr(ts_obj, 'service_charges_per_guard', 0) or t_data.get('service_charges_per_guard') or 0)).quantize(Decimal('0.01')) if (ts_obj or t_data) else Decimal('0.00')
            ts_mp_qty = sum(int(tl.required_headcount or 0) for tl in ts_lines if tl.line_type == 'MANPOWER') if ts_lines else 0
            if ts_mp_qty <= 0 and ts_sc_per_guard > 0:
                ts_mp_qty = int((ts_sc_total / ts_sc_per_guard).to_integral_value()) or 1
            sc_qty = Decimal(str(ts_mp_qty if ts_mp_qty > 0 else 1))
            sc_unit = ts_sc_per_guard if (ts_sc_per_guard > 0 and ts_mp_qty > 0) else ts_sc_total
            sc_desc = (
                f"Service Charges ({clean_venue}): {int(sc_qty)} Guards (at) Rs {sc_unit:,.0f} = Rs {ts_sc_total:,.0f}"
                if (clean_venue and sc_unit > 0 and ts_mp_qty > 0)
                else (f"Service Charges ({clean_venue})" if clean_venue else "Service Charges")
            )
            ClientInvoiceLine.objects.create(
                company=company,
                invoice=invoice,
                line_type='SERVICE_CHARGES',
                description=sc_desc,
                site=site_obj,
                quantity=sc_qty,
                unit_rate=sc_unit,
                line_subtotal=ts_sc_total,
                tax_rate=Decimal('0.00'),
                tax_amount=Decimal('0.00'),
                total_amount=ts_sc_total,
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
    def _build_crm_billing_preview(company, billing_month_str=None, period_start_override=None, period_end_override=None):
        import re
        import calendar
        from datetime import timedelta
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

        has_custom_range = bool(period_start_override and period_end_override)
        if has_custom_range:
            period_start = period_start_override
            period_end = period_end_override
            days_in_range = max(1, (period_end - period_start).days + 1)
            if not billing_month_str or billing_month_str.upper() == 'AUTO':
                selected_month = period_end.strftime('%Y-%m')
                year, month = period_end.year, period_end.month
                days_in_month = calendar.monthrange(year, month)[1]
        else:
            days_in_range = days_in_month

        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations
        sync_scheduled_location_inactivations(company)

        # Gather all CRM clients tied to sites, proposals, contracts, or temporary services
        sites = list(OperationalSite.objects.filter(
            company=company, is_deleted=False, crm_entity__isnull=False
        ).filter(
            Q(is_active=True) | Q(inactive_effective_date__gte=period_start)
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

        # SQL-level shift aggregation by site, duty_date & designation (supports mid-month rate splits)
        dp_shifts_by_site = defaultdict(int)
        dp_shifts_by_site_desig = defaultdict(lambda: defaultdict(int))
        dp_shifts_by_site_date = defaultdict(list)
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
            'duty_date',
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
            dp_shifts_by_site_date[sid].append((row['duty_date'], desig_name, cnt))

        from security_crm.models import ClientLocation, LocationEffectiveRevision
        from security_crm.services.location_revisions import get_month_segments, get_date_range_segments

        cloc_by_pair = {
            (str(cl.customer_id), ' '.join((cl.name or '').lower().split())): cl
            for cl in ClientLocation.objects.filter(company=company, is_deleted=False)
            if cl.customer_id and cl.name
        }
        revs_by_pair = defaultdict(list)
        for rev in LocationEffectiveRevision.objects.filter(
            company=company, is_deleted=False
        ).select_related('location').order_by('effective_from', 'revision_number', 'created_at'):
            if rev.customer_id and rev.location and rev.location.name:
                revs_by_pair[(str(rev.customer_id), ' '.join(rev.location.name.lower().split()))].append(rev)

        # Precompute contract -> site IDs & client lookup in memory (avoids M2M N+1 queries)
        contract_site_ids = {
            str(c.id): {str(s_obj.id) for s_obj in c.sites.all() if not s_obj.is_deleted}
            for c in contracts
        }
        contracts_by_client = defaultdict(list)
        for c in contracts:
            contracts_by_client[str(c.crm_entity_id)].append(c)

        # Existing non-cancelled ClientInvoices for this period / month
        if has_custom_range:
            existing_invs = list(ClientInvoice.objects.filter(
                company=company, is_deleted=False,
                period_start__lte=period_end,
                period_end__gte=period_start,
            ).exclude(status=ClientInvoiceStatus.CANCELLED).prefetch_related('lines'))
        else:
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

        # Cross-month duplicate guard for Temporary Services: if a TSR was already invoiced in any month,
        # never treat it as unbilled in another month.
        missing_tsr_ids = {str(t.id) for t in temp_requests if str(t.id) not in inv_by_tsr}
        if missing_tsr_ids:
            for inv in ClientInvoice.objects.filter(
                company=company, is_deleted=False, notes__contains='[TSR:'
            ).exclude(status__in=[ClientInvoiceStatus.CANCELLED, ClientInvoiceStatus.CREDITED]).order_by('-created_at'):
                for m in re.finditer(r'\[TSR:([^\]]+)\]', inv.notes or ''):
                    tid = m.group(1)
                    if tid in missing_tsr_ids and tid not in inv_by_tsr:
                        inv_by_tsr[tid] = inv

        posts_by_site = defaultdict(list)
        for p in SecurityPost.objects.filter(company=company, is_active=True, is_deleted=False).select_related('required_designation'):
            posts_by_site[str(p.site_id)].append(p)

        site_count_by_client = defaultdict(int)
        for s_item in sites:
            site_count_by_client[str(s_item.crm_entity_id)] += 1

        # Load per-client billing configurations & custom location groups
        client_billing_configs = {}
        site_group_map = {}  # site_id -> {group_id, group_name, invoice_mode_override}
        for cfg in ClientBillingConfiguration.objects.filter(
            company=company, is_deleted=False
        ).prefetch_related('location_groups__members__site'):
            groups_data = []
            for grp in cfg.location_groups.filter(is_deleted=False, is_active=True):
                member_sites = [
                    {'site_id': str(m.site_id), 'site_name': m.site.name}
                    for m in grp.members.filter(is_deleted=False).select_related('site')
                    if m.site and not m.site.is_deleted
                ]
                groups_data.append({
                    'id': str(grp.id),
                    'group_name': grp.group_name,
                    'invoice_mode_override': grp.invoice_mode_override or '',
                    'members': member_sites,
                })
                for ms in member_sites:
                    site_group_map[ms['site_id']] = {
                        'group_id': str(grp.id),
                        'group_name': grp.group_name,
                        'invoice_mode_override': grp.invoice_mode_override or '',
                    }
            client_billing_configs[str(cfg.client_id)] = {
                'id': str(cfg.id),
                'billing_method': cfg.billing_method,
                'invoice_mode': cfg.invoice_mode,
                'grouping_mode': cfg.grouping_mode,
                'ungrouped_locations_policy': cfg.ungrouped_locations_policy,
                'payment_terms': cfg.payment_terms,
                'payment_terms_days': cfg.payment_terms_days,
                'location_groups': groups_data,
            }

        client_st_pct, company_st_pct = ClientInvoiceViewSet._get_company_st_split(company)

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

            cloc = cloc_by_pair.get(loc_key) or next((l.location for l in site_lines if l.location), None)
            site_revs = revs_by_pair.get(loc_key, [])
            fulfilled_shifts = dp_shifts_by_site.get(sid, 0)

            sc_breakdown = []
            food_breakdown = []
            has_mid_month_revisions = False

            def _build_line_desc(st_name_val, weapon_val, shift_val, suffix=''):
                weapon_str = (weapon_val or '').replace('_', ' ').strip().title()
                shift_str = (shift_val or '').replace('_', ' ').strip().title()
                specs = []
                if weapon_str and weapon_str.upper() not in ('NONE', ''):
                    specs.append(weapon_str)
                if shift_str and shift_str.upper() not in ('NONE', ''):
                    specs.append(shift_str)
                spec_sfx = f" ({', '.join(specs)})" if specs else ""
                base = f"{st_name_val or 'Security Personnel'}{spec_sfx}"
                return f"{base} ({suffix})" if suffix else base

            if site_revs:
                if has_custom_range:
                    segments = get_date_range_segments(cloc, period_start, period_end, prop_ver=prop_ver, live_lines=site_lines, prefetched_revs=site_revs)
                    eff_dates_in_window = {
                        r.effective_from for r in site_revs
                        if period_start < r.effective_from <= period_end
                    }
                    has_mid_month_revisions = len(eff_dates_in_window) > 0
                else:
                    segments = get_month_segments(cloc, year, month, prop_ver=prop_ver, live_lines=site_lines, prefetched_revs=site_revs)
                    has_mid_month_revisions = len(segments) > 1
                contract_monthly_rate = Decimal('0.00')
                total_contract_heads = 0
                line_breakdown = []
                attendance_amount = Decimal('0.00')
                food_allowance = Decimal('0.00')
                total_sc = Decimal('0.00')
                crm_tax_amt = Decimal('0.00')
                att_tax_amt = Decimal('0.00')

                latest_snap = segments[-1]['snapshot']
                st_basis = str(latest_snap.get('sales_tax_basis') or 'MANUAL').upper()
                nominal_tax_rate = Decimal(str(latest_snap.get('tax_rate') or 0))
                st_override = latest_snap.get('sales_tax_override')
                wht_basis = str(latest_snap.get('withholding_tax_basis') or 'INVOICE_AMOUNT').upper()
                nominal_wht_rate = Decimal(str(latest_snap.get('withholding_tax_rate') or 0))
                wht_override = latest_snap.get('withholding_tax_override')
                sc_per_guard = Decimal(str(latest_snap.get('service_charges_per_guard') or 0)).quantize(Decimal('0.01'))
                food_per_guard = Decimal(str(latest_snap.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                payment_terms = latest_snap.get('payment_terms') or 'NET_30'

                site_date_rows = dp_shifts_by_site_date.get(sid, [])
                month_crossing_only = (has_custom_range and not has_mid_month_revisions and len(segments) > 1)
                total_range_days_dec = Decimal(str(days_in_range))

                for seg_idx, seg in enumerate(segments):
                    s_start = seg['start_date']
                    s_end = seg['end_date']
                    s_days = seg['days']
                    seg_month_days = seg['days_in_month']
                    prorate = (Decimal(str(s_days)) / total_range_days_dec) if month_crossing_only else seg['prorate_fraction']
                    snap = seg['snapshot']
                    date_sfx = f"{s_start.strftime('%d %b')}–{s_end.strftime('%d %b')}: {s_days}/{seg_month_days}d" if has_mid_month_revisions else ''

                    seg_heads = 0
                    seg_sub = Decimal('0.00')
                    seg_full_monthly = Decimal('0.00')
                    seg_lbs = []

                    for rl in (snap.get('service_lines') or []):
                        if str(rl.get('billing_unit') or 'MONTHLY').upper() not in ['MONTHLY', 'MONTH']:
                            continue
                        qty = int(rl.get('quantity') or 0)
                        if qty <= 0:
                            continue
                        c_rate = Decimal(str(rl.get('client_rate') or 0))
                        full_amt = (Decimal(str(qty)) * c_rate).quantize(Decimal('0.01'))
                        prorated_amt = (full_amt * prorate).quantize(Decimal('0.01')) if (has_mid_month_revisions or month_crossing_only) else full_amt
                        prorated_unit = (c_rate * prorate).quantize(Decimal('0.01')) if has_mid_month_revisions else c_rate
                        daily_client_rate = (c_rate / Decimal(str(seg_month_days))).quantize(Decimal('0.01')) if seg_month_days > 0 else Decimal('0.00')
                        full_desc = _build_line_desc(
                            rl.get('service_type_name'), rl.get('weapon_type'), rl.get('shift_hours'), suffix=date_sfx
                        )
                        lb_entry = {
                            'service_type': full_desc,
                            'raw_service_type': rl.get('service_type_name') or 'Security Personnel',
                            'weapon_type': rl.get('weapon_type', 'UNARMED'),
                            'shift_hours': rl.get('shift_hours', '12_HOURS'),
                            'quantity': qty,
                            'client_rate': float(prorated_unit),
                            'full_monthly_rate': float(c_rate),
                            'daily_client_rate': float(daily_client_rate),
                            'monthly_subtotal': float(prorated_amt),
                        }
                        if has_mid_month_revisions:
                            lb_entry['segment_start'] = s_start.isoformat()
                            lb_entry['segment_end'] = s_end.isoformat()
                            lb_entry['segment_days'] = s_days
                        seg_lbs.append(lb_entry)
                        if has_mid_month_revisions or not month_crossing_only or seg_idx == 0:
                            if month_crossing_only and seg_idx == 0:
                                lb_clean = dict(lb_entry)
                                lb_clean['monthly_subtotal'] = float(full_amt)
                                lb_clean['client_rate'] = float(c_rate)
                                line_breakdown.append(lb_clean)
                            elif not month_crossing_only:
                                line_breakdown.append(lb_entry)
                        seg_heads += qty
                        seg_sub += prorated_amt
                        seg_full_monthly += full_amt

                    contract_monthly_rate += seg_sub
                    total_contract_heads = seg_heads

                    # Attendance-mode calculation scoped cleanly to this segment's dates (Option A month-days divisor)
                    seg_avg_daily = (seg_full_monthly / Decimal(str(seg_heads)) / Decimal(str(seg_month_days))).quantize(Decimal('0.01')) if (seg_heads > 0 and seg_full_monthly > 0 and seg_month_days > 0) else Decimal('0.00')
                    seg_shifts = 0
                    seg_desig_shifts = defaultdict(int)
                    for d_dt, d_name, cnt in site_date_rows:
                        if s_start <= d_dt <= s_end:
                            seg_shifts += cnt
                            seg_desig_shifts[d_name] += cnt

                    seg_att_amt = Decimal('0.00')
                    if seg_lbs and sum(seg_desig_shifts.values()) == seg_shifts and seg_shifts > 0 and len(seg_lbs) > 1:
                        unmatched = seg_shifts
                        for lb in seg_lbs:
                            st_low = lb['raw_service_type'].lower()
                            m_cnt = sum(c_val for dn, c_val in seg_desig_shifts.items() if dn and (dn in st_low or st_low in dn))
                            if m_cnt > 0:
                                seg_att_amt += (Decimal(str(lb['daily_client_rate'])) * Decimal(str(m_cnt))).quantize(Decimal('0.01'))
                                unmatched -= m_cnt
                        if unmatched > 0:
                            seg_att_amt += (seg_avg_daily * Decimal(str(unmatched))).quantize(Decimal('0.01'))
                    else:
                        seg_att_amt = (seg_avg_daily * Decimal(str(seg_shifts))).quantize(Decimal('0.01'))
                    attendance_amount += seg_att_amt

                    # Food allowance for this segment
                    seg_fa_pg = Decimal(str(snap.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                    seg_fa_total = (seg_fa_pg * Decimal(str(seg_heads)) * prorate).quantize(Decimal('0.01')) if (seg_fa_pg > 0 and seg_heads > 0) else Decimal('0.00')
                    food_allowance += seg_fa_total
                    if has_mid_month_revisions and seg_fa_total > 0:
                        prorated_fa_rate = (seg_fa_pg * prorate).quantize(Decimal('0.01'))
                        food_breakdown.append({
                            'description': f"Food Allowance ({site.name} | {date_sfx}): {seg_heads} Guards @ Rs {seg_fa_pg:,.0f}/mo = Rs {seg_fa_total:,.2f}",
                            'quantity': seg_heads,
                            'unit_rate': float(prorated_fa_rate),
                            'line_subtotal': float(seg_fa_total),
                        })

                    # Service charges & sales tax for this segment
                    seg_sc_pg = Decimal(str(snap.get('service_charges_per_guard') or 0)).quantize(Decimal('0.01'))
                    seg_sc_total = (seg_sc_pg * Decimal(str(seg_heads)) * prorate).quantize(Decimal('0.01')) if (seg_sc_pg > 0 and seg_heads > 0) else Decimal('0.00')
                    total_sc += seg_sc_total

                    seg_st_basis = str(snap.get('sales_tax_basis') or 'MANUAL').upper()
                    seg_nom_rate = Decimal(str(snap.get('tax_rate') or 0))
                    seg_st_ovr = snap.get('sales_tax_override')
                    if seg_st_basis == 'MANUAL':
                        ovr_dec = Decimal(str(seg_st_ovr or 0))
                        seg_crm_tax = (ovr_dec * prorate).quantize(Decimal('0.01'))
                        seg_att_tax = (seg_crm_tax * (seg_att_amt / seg_sub)).quantize(Decimal('0.01')) if (seg_sub > 0 and seg_crm_tax > 0) else Decimal('0.00')
                    elif seg_st_basis == 'SERVICE_CHARGES':
                        seg_crm_tax = (seg_sc_total * (seg_nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if (seg_sc_total > 0 and seg_nom_rate > 0) else Decimal('0.00')
                        sc_att_base = (seg_sc_total * (seg_att_amt / seg_sub)).quantize(Decimal('0.01')) if seg_sub > 0 else Decimal('0.00')
                        seg_att_tax = (sc_att_base * (seg_nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if (sc_att_base > 0 and seg_nom_rate > 0) else Decimal('0.00')
                    else:
                        seg_crm_tax = (seg_sub * (seg_nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if (seg_sub > 0 and seg_nom_rate > 0) else Decimal('0.00')
                        seg_att_tax = (seg_att_amt * (seg_nom_rate / Decimal('100.00'))).quantize(Decimal('0.01')) if (seg_att_amt > 0 and seg_nom_rate > 0) else Decimal('0.00')

                    crm_tax_amt += seg_crm_tax
                    att_tax_amt += seg_att_tax
                    if has_mid_month_revisions and seg_sc_total > 0:
                        sc_breakdown.append({
                            'description': f"Service Charges ({date_sfx}): {seg_heads} Guards @ Rs {seg_sc_pg:,.0f}/mo = Rs {seg_sc_total:,.2f}",
                            'quantity': seg_heads,
                            'unit_rate': float((seg_sc_pg * prorate).quantize(Decimal('0.01'))),
                            'line_subtotal': float(seg_sc_total),
                            'tax_amount': float(seg_crm_tax),
                        })

                effective_daily_bill_rate = (attendance_amount / Decimal(str(fulfilled_shifts))).quantize(Decimal('0.01')) if fulfilled_shifts > 0 else Decimal('0.00')
                eff_tax_rate = ((crm_tax_amt / contract_monthly_rate) * Decimal('100.00')).quantize(Decimal('0.01')) if (contract_monthly_rate > 0 and crm_tax_amt > 0) else Decimal('0.00')

            else:
                # Legacy fallback when no LocationEffectiveRevision exists yet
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

                if has_custom_range and dp_shifts_by_site_date.get(sid):
                    # Option A: Prorate each duty date by its own calendar month's days
                    attendance_amount = Decimal('0.00')
                    for d_dt, d_name, cnt in dp_shifts_by_site_date.get(sid, []):
                        d_month_days = calendar.monthrange(d_dt.year, d_dt.month)[1]
                        matched_rate = None
                        if line_breakdown and d_name and len(line_breakdown) > 1:
                            for lb in line_breakdown:
                                st_lower = lb['service_type'].lower()
                                if d_name in st_lower or st_lower in d_name:
                                    matched_rate = Decimal(str(lb['client_rate'] or 0))
                                    break
                        if matched_rate is not None:
                            d_daily = (matched_rate / Decimal(str(d_month_days))).quantize(Decimal('0.01'))
                        else:
                            d_daily = (contract_monthly_rate / Decimal(str(total_contract_heads)) / Decimal(str(d_month_days))).quantize(Decimal('0.01')) if (total_contract_heads > 0 and contract_monthly_rate > 0 and d_month_days > 0) else Decimal('0.00')
                        attendance_amount += (d_daily * Decimal(str(cnt))).quantize(Decimal('0.01'))
                    effective_daily_bill_rate = (attendance_amount / Decimal(str(fulfilled_shifts))).quantize(Decimal('0.01')) if fulfilled_shifts > 0 else Decimal('0.00')
                else:
                    if total_contract_heads > 0 and contract_monthly_rate > 0 and days_in_month > 0:
                        avg_daily_bill_rate = (contract_monthly_rate / Decimal(str(total_contract_heads)) / Decimal(str(days_in_month))).quantize(Decimal('0.01'))
                    else:
                        avg_daily_bill_rate = Decimal('0.00')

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
                wht_basis = str(getattr(prop_ver, 'withholding_tax_basis', 'INVOICE_AMOUNT') or 'INVOICE_AMOUNT').upper() if prop_ver else 'INVOICE_AMOUNT'
                nominal_wht_rate = Decimal(str(getattr(prop_ver, 'withholding_tax_rate', 0) or 0)) if prop_ver else Decimal('0.00')
                wht_override = getattr(prop_ver, 'withholding_tax_override', None) if prop_ver else None
                sc_per_guard = Decimal(str(getattr(prop_ver, 'service_charges_per_guard', 0) or 0)) if prop_ver else Decimal('0.00')

                food_per_guard = Decimal(str(getattr(cloc, 'food_allowance', 0) or 0)).quantize(Decimal('0.01'))
                food_allowance = (
                    (food_per_guard * Decimal(str(total_contract_heads))).quantize(Decimal('0.01'))
                    if (food_per_guard > 0 and total_contract_heads > 0)
                    else Decimal('0.00')
                )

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

                payment_terms = (getattr(prop_ver, 'payment_terms', None) if prop_ver else None) or 'NET_30'

            crm_total_inv = (contract_monthly_rate + total_sc + food_allowance + crm_tax_amt).quantize(Decimal('0.01'))
            att_total_inv = (attendance_amount + total_sc + food_allowance + att_tax_amt).quantize(Decimal('0.01'))
            cash_crm_total_inv = (contract_monthly_rate + food_allowance).quantize(Decimal('0.01'))
            cash_att_total_inv = (attendance_amount + food_allowance).quantize(Decimal('0.01'))

            crm_wht_amt = ClientInvoiceViewSet._compute_crm_site_wht(
                wht_basis=wht_basis,
                nominal_wht_rate=nominal_wht_rate,
                wht_override=wht_override,
                total_service_charges=total_sc,
                invoice_total_for_wht=crm_total_inv,
                is_cash=False,
            )
            att_wht_amt = ClientInvoiceViewSet._compute_crm_site_wht(
                wht_basis=wht_basis,
                nominal_wht_rate=nominal_wht_rate,
                wht_override=wht_override,
                total_service_charges=total_sc,
                invoice_total_for_wht=att_total_inv,
                is_cash=False,
            )
            crm_client_st, crm_company_st = ClientInvoiceViewSet._compute_st_split_amounts(crm_tax_amt, client_st_pct, company_st_pct)
            att_client_st, att_company_st = ClientInvoiceViewSet._compute_st_split_amounts(att_tax_amt, client_st_pct, company_st_pct)
            c_cfg = client_billing_configs.get(cid, {})
            loc_grp = site_group_map.get(sid)

            existing_inv = inv_by_site.get(sid)

            permanent_items.append({
                'client_id': cid,
                'client_name': site.crm_entity.name,
                'site_id': sid,
                'site_name': site.name,
                'is_active': bool(site.is_active),
                'inactive_effective_date': site.inactive_effective_date.isoformat() if site.inactive_effective_date else None,
                'has_mid_month_revisions': has_mid_month_revisions,
                'sc_breakdown': sc_breakdown,
                'food_breakdown': food_breakdown,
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
                'wht_rate': float(nominal_wht_rate),
                'wht_basis': wht_basis,
                'wht_override': float(wht_override) if wht_override is not None else None,
                'crm_wht_amount': float(crm_wht_amt),
                'attendance_wht_amount': float(att_wht_amt),
                'client_st_amount': float(crm_client_st),
                'company_st_amount': float(crm_company_st),
                'attendance_client_st_amount': float(att_client_st),
                'attendance_company_st_amount': float(att_company_st),
                'configured_billing_method': c_cfg.get('billing_method', 'CONTRACT_RATE'),
                'configured_invoice_mode': (loc_grp.get('invoice_mode_override') if loc_grp and loc_grp.get('invoice_mode_override') else c_cfg.get('invoice_mode', 'CHEQUE')),
                'configured_grouping_mode': c_cfg.get('grouping_mode', 'PER_LOCATION'),
                'location_group_id': loc_grp['group_id'] if loc_grp else None,
                'location_group_name': loc_grp['group_name'] if loc_grp else None,
                'service_charges_per_guard': float(sc_per_guard),
                'total_service_charges': float(total_sc),
                'food_allowance_per_guard': float(food_per_guard),
                'food_allowance': float(food_allowance),
                'sales_tax_amount': float(crm_tax_amt),
                'crm_total_invoice_amount': float(crm_total_inv),
                'attendance_tax_amount': float(att_tax_amt),
                'attendance_total_invoice_amount': float(att_total_inv),
                'cash_crm_total_invoice_amount': float(cash_crm_total_inv),
                'cash_attendance_total_invoice_amount': float(cash_att_total_inv),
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
            base_amt = Decimal(str(t.total_manpower_cost or 0)) + Decimal(str(t.total_equipment_cost or 0))
            sc_amt_t = Decimal(str(getattr(t, 'total_service_charges', 0) or 0)) if Decimal(str(t.tax_amount or 0)) > 0 else Decimal('0.00')
            sub_amt = (base_amt + sc_amt_t).quantize(Decimal('0.01'))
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
                'service_charges_per_guard': float(getattr(t, 'service_charges_per_guard', 0) or 0),
                'total_service_charges': float(getattr(t, 'total_service_charges', 0) or 0),
                'sales_tax_basis': getattr(t, 'sales_tax_basis', 'TOTAL_SALE') or 'TOTAL_SALE',
                'sales_tax_rate': float(getattr(t, 'sales_tax_rate', 0) or 0),
                'wht_basis': getattr(t, 'withholding_tax_basis', 'INVOICE_AMOUNT') or 'INVOICE_AMOUNT',
                'wht_rate': float(getattr(t, 'withholding_tax_rate', 0) or 0),
                'wht_amount': float(getattr(t, 'wht_amount', 0) or 0),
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
            'period_start': period_start.isoformat(),
            'period_end': period_end.isoformat(),
            'days_in_range': days_in_range,
            'current_month': current_month,
            'previous_month': previous_month,
            'available_months': available_months,
            'days_in_month': days_in_month,
            'sales_tax_split': {
                'client_pct': float(client_st_pct),
                'company_pct': float(company_st_pct),
            },
            'client_billing_configs': client_billing_configs,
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

    def destroy(self, request, *args, **kwargs):
        """
        DELETE /api/billing/client-invoices/{id}/
        Deletes a DRAFT invoice (soft-deletes lines/invoice and releases BillingSheet if linked).
        """
        from decimal import Decimal
        from django.db import transaction
        from billing.models import BillingSheetStatus, ReceiptStatus

        instance = self.get_object()
        if instance.status != ClientInvoiceStatus.DRAFT:
            return Response(
                {
                    'error': f"Cannot delete invoice '{instance.invoice_number}' because its status is {instance.status}. Only DRAFT invoices can be deleted; revert approved invoices to Draft first."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        if Decimal(str(instance.paid_amount or 0)) > Decimal('0.00') or instance.receipt_allocations.filter(
            is_deleted=False, receipt__is_deleted=False
        ).exclude(receipt__status=ReceiptStatus.REVERSED).exists():
            return Response(
                {'error': f"Cannot delete invoice '{instance.invoice_number}' because payment receipts are linked to it."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            if instance.billing_sheet_id:
                bs = instance.billing_sheet
                instance.billing_sheet = None
                if bs and bs.status == BillingSheetStatus.INVOICED:
                    bs.status = BillingSheetStatus.APPROVED
                    bs.save(update_fields=['status', 'updated_at'])

            instance.lines.filter(is_deleted=False).update(is_deleted=True)
            instance.is_deleted = True
            instance.save(update_fields=['is_deleted', 'billing_sheet', 'updated_at'])

        return Response({'status': 'deleted', 'id': str(instance.id)}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='issue')
    def issue(self, request, pk=None):
        invoice = self.get_object()
        try:
            invoice = issue_client_invoice(invoice, user=request.user)
            return Response(self.get_serializer(invoice).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=['post'], url_path='revert-to-draft')
    def revert_to_draft(self, request, pk=None):
        """
        POST /api/billing/client-invoices/{id}/revert-to-draft/
        Reverses an approved/issued unpaid invoice out of Recovery & back to DRAFT.
        """
        invoice = self.get_object()
        try:
            invoice = revert_invoice_to_draft(invoice, user=request.user)
            return Response(self.get_serializer(invoice).data, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=False, methods=['get'], url_path='crm-billing-preview')
    def crm_billing_preview(self, request):
        """
        GET /api/billing/client-invoices/crm-billing-preview/?month=YYYY-MM&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
        Returns live CRM contract rates, Attendance-Delivered rates (for custom or monthly ranges),
        Temporary Services, CRM WHT snapshot, ST split, and client billing configurations.
        """
        from datetime import date
        from companies.models import Company
        try:
            company_id = self._get_company_id(request)
            company = Company.objects.get(id=company_id)
            billing_month = request.query_params.get('month') or request.query_params.get('billing_month')
            start_str = request.query_params.get('start_date')
            end_str = request.query_params.get('end_date')
            p_start = date.fromisoformat(start_str.strip()[:10]) if start_str else None
            p_end = date.fromisoformat(end_str.strip()[:10]) if end_str else None
            if p_start and p_end and p_end < p_start:
                return Response({'error': 'end_date cannot be before start_date.'}, status=status.HTTP_400_BAD_REQUEST)
            data = self._build_crm_billing_preview(
                company,
                billing_month,
                period_start_override=p_start,
                period_end_override=p_end,
            )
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
        client_st_pct, company_st_pct = self._get_company_st_split(company)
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
                            is_cash = bool(re.search(r'\[FMT:CASH\]', existing_inv.notes or '', re.IGNORECASE))
                            base_sub = att_val.quantize(Decimal('0.01')) if (inv_mode == 'ATTENDANCE_RATE' and att_val > 0) else crm_val.quantize(Decimal('0.01'))
                            if is_cash:
                                exp_sc = Decimal('0.00')
                                exp_sub = (base_sub + food_all).quantize(Decimal('0.01'))
                                exp_tax = Decimal('0.00')
                                exp_rate = Decimal('0.00')
                                exp_c_st = Decimal('0.00')
                                exp_co_st = Decimal('0.00')
                                exp_wht_rate = Decimal('0.00')
                                exp_wht_basis = str(item.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                                exp_wht_amt = Decimal('0.00')
                            else:
                                exp_sc = total_sc.quantize(Decimal('0.01'))
                                exp_sub = (base_sub + exp_sc + food_all).quantize(Decimal('0.01'))
                                exp_tax = Decimal(str(
                                    item.get('attendance_tax_amount' if inv_mode == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0
                                )).quantize(Decimal('0.01'))
                                exp_rate = Decimal(str(item.get('nominal_tax_rate') or item.get('tax_rate') or 0)).quantize(Decimal('0.01')) if exp_tax > 0 else Decimal('0.00')
                                exp_c_st, exp_co_st = self._compute_st_split_amounts(exp_tax, client_st_pct, company_st_pct)
                                exp_wht_rate = Decimal(str(item.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                                exp_wht_basis = str(item.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                                exp_wht_amt = Decimal(str(
                                    item.get('attendance_wht_amount' if inv_mode == 'ATTENDANCE_RATE' else 'crm_wht_amount') or 0
                                )).quantize(Decimal('0.01'))
                            exp_total = (exp_sub + exp_tax).quantize(Decimal('0.01'))
                            heads = int(item.get('contract_heads') or 0)
                            has_stale_food_qty = (heads > 1 and food_all > 0 and existing_inv.lines.filter(is_deleted=False, line_type='FOOD_ALLOWANCE', quantity=1).exists())
                            has_mid_month_diff = bool(
                                item.get('has_mid_month_revisions')
                                and existing_inv.lines.filter(is_deleted=False, line_type='REGULAR_SERVICE').count() != len(item.get('line_breakdown') or [])
                            )
                            needs_meta_sync = (
                                existing_inv.crm_wht_amount != exp_wht_amt
                                or existing_inv.crm_wht_rate != exp_wht_rate
                                or existing_inv.crm_wht_basis != exp_wht_basis
                                or existing_inv.client_st_amount != exp_c_st
                                or existing_inv.company_st_amount != exp_co_st
                                or existing_inv.base_service_amount != base_sub
                                or existing_inv.service_charges_amount != exp_sc
                                or existing_inv.food_allowance_amount != food_all
                            )

                            has_sc_mismatch = (
                                existing_inv.lines.filter(is_deleted=False, line_type='SERVICE_CHARGES').exists()
                                if is_cash
                                else (exp_sc > 0 and not existing_inv.lines.filter(is_deleted=False, line_type='SERVICE_CHARGES').exists())
                            )
                            if exp_sub > 0 and (
                                existing_inv.subtotal != exp_sub
                                or existing_inv.tax_amount != exp_tax
                                or existing_inv.grand_total != exp_total
                                or has_stale_food_qty
                                or has_sc_mismatch
                                or has_mid_month_diff
                                or needs_meta_sync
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
                                    template_mode='CASH' if is_cash else 'CHEQUE',
                                )
                                existing_inv.subtotal = exp_sub
                                existing_inv.tax_amount = exp_tax
                                existing_inv.grand_total = exp_total
                                existing_inv.invoice_mode = 'CASH' if is_cash else 'CHEQUE'
                                existing_inv.billing_method = inv_mode
                                existing_inv.base_service_amount = base_sub
                                existing_inv.service_charges_amount = exp_sc
                                existing_inv.food_allowance_amount = food_all
                                existing_inv.crm_wht_rate = exp_wht_rate
                                existing_inv.crm_wht_basis = exp_wht_basis
                                existing_inv.crm_wht_amount = exp_wht_amt
                                existing_inv.client_st_share_pct = client_st_pct
                                existing_inv.company_st_share_pct = company_st_pct
                                existing_inv.client_st_amount = exp_c_st
                                existing_inv.company_st_amount = exp_co_st
                                existing_inv.save(update_fields=[
                                    'subtotal', 'tax_amount', 'grand_total',
                                    'invoice_mode', 'billing_method',
                                    'base_service_amount', 'service_charges_amount', 'food_allowance_amount',
                                    'crm_wht_rate', 'crm_wht_basis', 'crm_wht_amount',
                                    'client_st_share_pct', 'company_st_share_pct', 'client_st_amount', 'company_st_amount',
                                    'updated_at'
                                ])
                                updated_invoices.append(existing_inv)
                                continue
                        elif existing_inv:
                            self._hydrate_invoice_crm_metadata([existing_inv])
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

                    tax_amt = Decimal(str(
                        item.get('attendance_tax_amount' if use_mode == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0
                    )).quantize(Decimal('0.01'))
                    is_cash_new = (tax_amt <= Decimal('0.00'))
                    subtotal = (base_val + (Decimal('0.00') if is_cash_new else total_sc) + food_all).quantize(Decimal('0.01'))
                    if subtotal <= 0:
                        continue

                    tax_rate = Decimal(str(item.get('nominal_tax_rate') or item.get('tax_rate') or 0)).quantize(Decimal('0.01')) if tax_amt > 0 else Decimal('0.00')
                    grand_total = (subtotal + tax_amt).quantize(Decimal('0.01'))
                    client = client_lookup.get(str(item['client_id']))
                    site_obj = site_lookup.get(str(item['site_id']))
                    contract_obj = contract_lookup.get(str(item['contract_id'])) if item.get('contract_id') else None
                    if not client or not site_obj:
                        continue

                    fmt_tag = '[FMT:CASH]' if is_cash_new else '[FMT:CHEQUE]'
                    mode_tag = f"[MODE:{use_mode}] [SITE:{site_obj.id}] {fmt_tag}"
                    new_wht_rate = Decimal('0.00') if is_cash_new else Decimal(str(item.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                    new_wht_basis = str(item.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                    new_wht_amt = Decimal('0.00') if is_cash_new else Decimal(str(
                        item.get('attendance_wht_amount' if use_mode == 'ATTENDANCE_RATE' else 'crm_wht_amount') or 0
                    )).quantize(Decimal('0.01'))
                    new_c_st, new_co_st = (Decimal('0.00'), Decimal('0.00')) if is_cash_new else self._compute_st_split_amounts(tax_amt, client_st_pct, company_st_pct)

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
                        invoice_mode='CASH' if is_cash_new else 'CHEQUE',
                        billing_method=use_mode,
                        grouping_mode='PER_LOCATION',
                        location_group_name=site_obj.name,
                        base_service_amount=base_val,
                        service_charges_amount=Decimal('0.00') if is_cash_new else total_sc.quantize(Decimal('0.01')),
                        food_allowance_amount=food_all.quantize(Decimal('0.01')),
                        crm_wht_rate=new_wht_rate,
                        crm_wht_basis=new_wht_basis,
                        crm_wht_amount=new_wht_amt,
                        client_st_share_pct=client_st_pct,
                        company_st_share_pct=company_st_pct,
                        client_st_amount=new_c_st,
                        company_st_amount=new_co_st,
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

                    ts_sc_val = Decimal(str(t.get('total_service_charges') or 0)).quantize(Decimal('0.01')) if t_tax > 0 else Decimal('0.00')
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
                        invoice_mode='CHEQUE' if t_tax > 0 else 'CASH',
                        billing_method='TEMPORARY',
                        base_service_amount=(t_sub - ts_sc_val).quantize(Decimal('0.01')) if t_sub >= ts_sc_val else t_sub,
                        service_charges_amount=ts_sc_val,
                        crm_wht_rate=Decimal(str(t.get('wht_rate') or 0)).quantize(Decimal('0.01')),
                        crm_wht_basis=str(t.get('wht_basis') or 'INVOICE_AMOUNT').upper(),
                        crm_wht_amount=Decimal(str(t.get('wht_amount') or 0)).quantize(Decimal('0.01')),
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

        is_cash = bool(re.search(r'\[FMT:CASH\]', invoice.notes or '', re.IGNORECASE))
        total_sc = Decimal('0.00') if is_cash else Decimal(str(matched.get('total_service_charges') or 0))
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

        if is_cash:
            tax_rate = Decimal('0.00')
            tax_amt = Decimal('0.00')
        elif 'tax_rate' in request.data:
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
                template_mode='CASH' if is_cash else 'CHEQUE',
            )

            c_st_pct, co_st_pct = ClientInvoiceViewSet._get_company_st_split(invoice.company)
            c_st_amt, co_st_amt = (Decimal('0.00'), Decimal('0.00')) if is_cash else ClientInvoiceViewSet._compute_st_split_amounts(tax_amt, c_st_pct, co_st_pct)
            w_basis = str(matched.get('wht_basis') or 'INVOICE_AMOUNT').upper()
            w_rate = Decimal('0.00') if is_cash else Decimal(str(matched.get('wht_rate') or 0)).quantize(Decimal('0.01'))
            w_amt = Decimal('0.00') if is_cash else ClientInvoiceViewSet._compute_crm_site_wht(
                wht_basis=w_basis,
                nominal_wht_rate=w_rate,
                wht_override=matched.get('wht_override'),
                total_service_charges=total_sc,
                invoice_total_for_wht=grand_total,
                is_cash=False,
            )

            clean_notes = re.sub(r'\[MODE:[^\]]+\]', '', invoice.notes or '').strip()
            invoice.notes = f"{clean_notes} [MODE:{calc_mode}]".strip()
            invoice.subtotal = subtotal
            invoice.tax_amount = tax_amt
            invoice.grand_total = grand_total
            invoice.invoice_mode = 'CASH' if is_cash else 'CHEQUE'
            invoice.billing_method = calc_mode
            invoice.base_service_amount = base_sub
            invoice.service_charges_amount = total_sc
            invoice.food_allowance_amount = food_all
            invoice.crm_wht_rate = w_rate
            invoice.crm_wht_basis = w_basis
            invoice.crm_wht_amount = w_amt
            invoice.client_st_share_pct = c_st_pct
            invoice.company_st_share_pct = co_st_pct
            invoice.client_st_amount = c_st_amt
            invoice.company_st_amount = co_st_amt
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

    @action(detail=False, methods=['post'], url_path='bulk-delete-drafts')
    def bulk_delete_drafts(self, request):
        """
        POST /api/billing/client-invoices/bulk-delete-drafts/
        Deletes selected DRAFT invoices (soft-deletes lines/invoices and releases linked BillingSheets).
        """
        from decimal import Decimal
        from django.db import transaction
        from billing.models import BillingSheetStatus, ReceiptStatus

        company_id = self._get_company_id(request)
        invoice_ids = request.data.get('invoice_ids')
        if not invoice_ids or not isinstance(invoice_ids, list):
            return Response({'error': 'invoice_ids list is required.'}, status=status.HTTP_400_BAD_REQUEST)

        qs = ClientInvoice.objects.filter(
            company_id=company_id,
            id__in=invoice_ids,
            status=ClientInvoiceStatus.DRAFT,
            is_deleted=False,
        ).select_related('billing_sheet')

        deleted_ids = []
        skipped_count = 0
        with transaction.atomic():
            for inv in qs:
                has_receipt = Decimal(str(inv.paid_amount or 0)) > Decimal('0.00') or inv.receipt_allocations.filter(
                    is_deleted=False, receipt__is_deleted=False
                ).exclude(receipt__status=ReceiptStatus.REVERSED).exists()
                if has_receipt:
                    skipped_count += 1
                    continue

                if inv.billing_sheet_id:
                    bs = inv.billing_sheet
                    inv.billing_sheet = None
                    if bs and bs.status == BillingSheetStatus.INVOICED:
                        bs.status = BillingSheetStatus.APPROVED
                        bs.save(update_fields=['status', 'updated_at'])

                inv.lines.filter(is_deleted=False).update(is_deleted=True)
                inv.is_deleted = True
                inv.save(update_fields=['is_deleted', 'billing_sheet', 'updated_at'])
                deleted_ids.append(str(inv.id))

        return Response({
            'success': True,
            'deleted_count': len(deleted_ids),
            'skipped_count': skipped_count,
            'deleted_ids': deleted_ids,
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
        period_start_str = request.data.get('period_start')
        period_end_str = request.data.get('period_end')
        invoice_date_str = request.data.get('invoice_date')
        due_date_str = request.data.get('due_date')
        payment_terms = request.data.get('payment_terms', 'NET_30')
        group_by = request.data.get('group_by', 'PER_LOCATION')  # 'PER_LOCATION' | 'CONSOLIDATED' | 'CUSTOM_GROUPS'
        location_group_name = (request.data.get('location_group_name') or '').strip()
        tax_rate = Decimal(str(request.data.get('tax_rate') or '0.00'))
        template_mode = str(request.data.get('template_mode', '')).upper()
        services = request.data.get('services', [])
        initial_status = str(request.data.get('initial_status', ClientInvoiceStatus.ISSUED)).upper()
        if initial_status not in [ClientInvoiceStatus.DRAFT, ClientInvoiceStatus.ISSUED]:
            initial_status = ClientInvoiceStatus.ISSUED

        if not client_id:
            return Response({'error': 'client_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not billing_month and not (period_start_str and period_end_str):
            return Response({'error': 'billing_month or (period_start, period_end) is required.'}, status=status.HTTP_400_BAD_REQUEST)
        if not services:
            return Response({'error': 'No services selected for invoicing.'}, status=status.HTTP_400_BAD_REQUEST)

        client = CRMEntity.objects.filter(id=client_id, company_id=company_id).first()
        if not client:
            return Response({'error': 'Client not found.'}, status=status.HTTP_404_NOT_FOUND)

        ensure_open_period_and_foundation(client.company, timezone.now().date())

        inv_date = datetime.strptime(str(invoice_date_str).strip(), '%Y-%m-%d').date() if invoice_date_str else timezone.now().date()
        due_date = datetime.strptime(str(due_date_str).strip(), '%Y-%m-%d').date() if due_date_str else (inv_date + timedelta(days=30))

        if period_start_str and period_end_str:
            try:
                period_start = datetime.strptime(str(period_start_str).strip()[:10], '%Y-%m-%d').date()
                period_end = datetime.strptime(str(period_end_str).strip()[:10], '%Y-%m-%d').date()
            except ValueError:
                return Response({'error': 'Invalid period_start / period_end format. Use YYYY-MM-DD.'}, status=status.HTTP_400_BAD_REQUEST)
            if period_end < period_start:
                return Response({'error': 'period_end cannot be before period_start.'}, status=status.HTTP_400_BAD_REQUEST)
            if not billing_month:
                billing_month = period_end.strftime('%Y-%m')
        else:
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
        client_st_pct, company_st_pct = self._get_company_st_split(client.company)

        is_cash_mode = (template_mode == 'CASH')

        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations, is_site_visible_for_month
        sync_scheduled_location_inactivations(client.company)
        for svc in services:
            if str(svc.get('type', 'PERMANENT')).upper() == 'TEMPORARY':
                tsr_id = svc.get('temporary_service_id')
                if tsr_id:
                    dup_tsr_inv = ClientInvoice.objects.filter(
                        company_id=company_id,
                        is_deleted=False,
                        notes__contains=f"[TSR:{tsr_id}]",
                    ).exclude(status__in=[ClientInvoiceStatus.CANCELLED, ClientInvoiceStatus.CREDITED]).first()
                    if dup_tsr_inv:
                        return Response(
                            {'error': f"Temporary Service is already invoiced ({dup_tsr_inv.invoice_number} — {dup_tsr_inv.status}). Duplicate invoices cannot be generated."},
                            status=status.HTTP_400_BAD_REQUEST
                        )
                continue
            s_id = svc.get('site_id')
            if s_id:
                chk_site = OperationalSite.objects.filter(id=s_id, company_id=company_id, is_deleted=False).first()
                if chk_site and not is_site_visible_for_month(
                    chk_site.is_active, chk_site.inactive_effective_date, period_start.year, period_start.month
                ):
                    eff_str = chk_site.inactive_effective_date.strftime('%Y-%m-%d') if chk_site.inactive_effective_date else 'earlier'
                    return Response(
                        {'error': f"Location '{chk_site.name}' became inactive ({eff_str}) and cannot be invoiced for {billing_month}."},
                        status=status.HTTP_400_BAD_REQUEST
                    )

        def _append_sc_and_food(s_item, lines_list, s_obj, site_label, tag, calc_mode_label):
            food_breakdown = s_item.get('food_breakdown') or []
            sc_breakdown = s_item.get('sc_breakdown') or []
            heads = int(
                s_item.get('contract_heads')
                or s_item.get('quantity')
                or sum(int(l.get('quantity') or 0) for l in lines_list if l.get('line_type') == 'REGULAR_SERVICE')
                or 0
            )
            food_per_guard = Decimal(str(s_item.get('food_allowance_per_guard') or 0)).quantize(Decimal('0.01'))
            total_food = Decimal(str(s_item.get('food_allowance') or 0)).quantize(Decimal('0.01'))
            if not food_breakdown:
                if food_per_guard <= 0 and s_obj:
                    try:
                        from security_crm.models import ClientLocation
                        cloc = ClientLocation.objects.filter(
                            company_id=company_id, customer=client, name__iexact=s_obj.name, is_deleted=False
                        ).first()
                        if cloc and getattr(cloc, 'food_allowance', None):
                            food_per_guard = Decimal(str(cloc.food_allowance)).quantize(Decimal('0.01'))
                    except Exception:
                        pass
                if food_per_guard > 0 and heads > 0:
                    total_food = (food_per_guard * Decimal(str(heads))).quantize(Decimal('0.01'))
                elif food_per_guard <= 0 and total_food > 0 and heads > 0:
                    food_per_guard = (total_food / Decimal(str(heads))).quantize(Decimal('0.01'))

            if food_breakdown:
                for fb in food_breakdown:
                    fb_sub = Decimal(str(fb.get('line_subtotal') or 0)).quantize(Decimal('0.01'))
                    if fb_sub <= 0:
                        continue
                    lines_list.append({
                        'line_type': 'FOOD_ALLOWANCE',
                        'description': fb.get('description') or f"Food Allowance ({site_label})",
                        'site': s_obj,
                        'quantity': Decimal(str(fb.get('quantity') or 1)),
                        'unit_rate': Decimal(str(fb.get('unit_rate') or fb_sub)),
                        'line_subtotal': fb_sub,
                        'tax_rate': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'total_amount': fb_sub,
                        'tag': tag,
                        'site_label': site_label,
                        'contract_id': s_item.get('contract_id'),
                        'has_explicit_tax': False,
                    })
            elif total_food > 0:
                fa_qty = Decimal(str(heads if heads > 0 else 1))
                fa_rate = food_per_guard if (heads > 0 and food_per_guard > 0) else total_food
                fa_desc = (
                    f"Food Allowance ({site_label}): {heads} Guards (at) Rs {fa_rate:,.0f} = Rs {total_food:,.0f}"
                    if (heads > 0 and fa_rate > 0)
                    else f"Food Allowance ({site_label})"
                )
                lines_list.append({
                    'line_type': 'FOOD_ALLOWANCE',
                    'description': fa_desc,
                    'site': s_obj,
                    'quantity': fa_qty,
                    'unit_rate': fa_rate,
                    'line_subtotal': total_food,
                    'tax_rate': Decimal('0.00'),
                    'tax_amount': Decimal('0.00'),
                    'total_amount': total_food,
                    'tag': tag,
                    'site_label': site_label,
                    'contract_id': s_item.get('contract_id'),
                    'has_explicit_tax': False,
                })

            # Append Location Service Charges Line(s) for Cheque Invoices
            if not is_cash_mode:
                sc_rate = Decimal(str(s_item.get('service_charges_per_guard') or 0)).quantize(Decimal('0.01'))
                total_sc_val = Decimal(str(s_item.get('total_service_charges') or (sc_rate * Decimal(str(heads))))).quantize(Decimal('0.01'))
                if sc_breakdown:
                    for sb in sc_breakdown:
                        sb_sub = Decimal(str(sb.get('line_subtotal') or 0)).quantize(Decimal('0.01'))
                        if sb_sub <= 0:
                            continue
                        lines_list.append({
                            'line_type': 'SERVICE_CHARGES',
                            'description': sb.get('description') or f"Service Charges ({site_label})",
                            'site': s_obj,
                            'quantity': Decimal(str(sb.get('quantity') or 1)),
                            'unit_rate': Decimal(str(sb.get('unit_rate') or sb_sub)),
                            'line_subtotal': sb_sub,
                            'tax_rate': Decimal('0.00'),
                            'tax_amount': Decimal('0.00'),
                            'total_amount': sb_sub,
                            'tag': tag,
                            'site_label': site_label,
                            'contract_id': s_item.get('contract_id'),
                            'has_explicit_tax': False,
                        })
                elif total_sc_val > 0:
                    sc_qty = Decimal(str(heads if heads > 0 else 1))
                    sc_unit = sc_rate if (heads > 0 and sc_rate > 0) else total_sc_val
                    sc_desc = (
                        f"Service Charges ({site_label}): {heads} Guards (at) Rs {sc_unit:,.0f} = Rs {total_sc_val:,.0f}"
                        if (heads > 0 and sc_unit > 0)
                        else f"Service Charges ({site_label})"
                    )
                    lines_list.append({
                        'line_type': 'SERVICE_CHARGES',
                        'description': sc_desc,
                        'site': s_obj,
                        'quantity': sc_qty,
                        'unit_rate': sc_unit,
                        'line_subtotal': total_sc_val,
                        'tax_rate': Decimal('0.00'),
                        'tax_amount': Decimal('0.00'),
                        'total_amount': total_sc_val,
                        'tag': tag,
                        'site_label': site_label,
                        'contract_id': s_item.get('contract_id'),
                        'has_explicit_tax': False,
                    })
            return lines_list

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
                if is_cash_mode:
                    line_tax = Decimal('0.00')
                    eff_line_rate = Decimal('0.00')
                else:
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
                    'has_explicit_tax': False if is_cash_mode else (s.get('sales_tax_amount') is not None),
                }]
            elif calc_mode == 'ATTENDANCE_RATE':
                qty = Decimal(str(s.get('fulfilled_shifts', s.get('quantity', 0))))
                rate = Decimal(str(s.get('guard_daily_bill_rate', s.get('unit_rate', 0))))
                line_sub = (qty * rate).quantize(Decimal('0.01'))
                line_type = 'REGULAR_SERVICE'
                desc = s.get('description') or f"Attendance-Delivered Security @ {site_label} ({int(qty)} Shifts x Rs {rate:,.2f})"
                tag = f"[MODE:ATTENDANCE_RATE] [SITE:{s_id}]" if s_id else "[MODE:ATTENDANCE_RATE]"
                if is_cash_mode:
                    line_tax = Decimal('0.00')
                    eff_line_rate = Decimal('0.00')
                else:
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
                    'has_explicit_tax': False if is_cash_mode else (s.get('sales_tax_amount') is not None),
                }]
                return _append_sc_and_food(s, att_lines, s_obj, site_label, tag, 'ATTENDANCE_RATE')
            else:
                contract_tag = f"[MODE:CONTRACT_RATE] [SITE:{s_id}]" if s_id else "[MODE:CONTRACT_RATE]"
                def _append_sc_and_food_lines(lines_list):
                    return _append_sc_and_food(s, lines_list, s_obj, site_label, contract_tag, 'CONTRACT_RATE')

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

                    tax_amount = Decimal('0.00') if is_cash_mode else (explicit_tax_sum.quantize(Decimal('0.01')) if any_explicit_tax else (subtotal * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01')))
                    grand_total = subtotal + tax_amount
                    fmt_mode = 'CASH' if is_cash_mode else ('CHEQUE' if (template_mode == 'CHEQUE' or tax_amount > 0) else 'CASH')
                    fmt_tag = f"[FMT:{fmt_mode}]"
                    tags.append(fmt_tag)

                    base_amt = sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] not in ('SERVICE_CHARGES', 'FOOD_ALLOWANCE')), Decimal('0.00')).quantize(Decimal('0.01'))
                    sc_amt = Decimal('0.00') if fmt_mode == 'CASH' else sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] == 'SERVICE_CHARGES'), Decimal('0.00')).quantize(Decimal('0.01'))
                    food_amt = sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] == 'FOOD_ALLOWANCE'), Decimal('0.00')).quantize(Decimal('0.01'))
                    c_st_amt, co_st_amt = (Decimal('0.00'), Decimal('0.00')) if fmt_mode == 'CASH' else self._compute_st_split_amounts(tax_amount, client_st_pct, company_st_pct)

                    svc0 = svc_list[0]
                    calc_m = str(svc0.get('calculation_mode') or ('TEMPORARY' if str(svc0.get('type')).upper() == 'TEMPORARY' else 'CONTRACT_RATE')).upper()
                    if fmt_mode != 'CASH' and svc0.get('crm_wht_amount') is None and svc0.get('attendance_wht_amount') is None and svc0.get('wht_rate') is None and site_obj:
                        try:
                            _prev = self._build_crm_billing_preview(client.company, billing_month)
                            _m = next((p for p in _prev.get('permanent_services', []) if str(p.get('site_id')) == str(site_obj.id)), None)
                            if _m:
                                svc0 = {
                                    **svc0,
                                    'wht_basis': _m.get('wht_basis'),
                                    'wht_rate': _m.get('wht_rate'),
                                    'wht_override': _m.get('wht_override'),
                                    'crm_wht_amount': _m.get('crm_wht_amount'),
                                    'attendance_wht_amount': _m.get('attendance_wht_amount'),
                                }
                        except Exception:
                            pass
                    wht_basis_val = str(svc0.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                    wht_rate_val = Decimal(str(svc0.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                    wht_ovr_val = svc0.get('wht_override')
                    if fmt_mode == 'CASH':
                        wht_amt_val = Decimal('0.00')
                    elif svc0.get('crm_wht_amount') is not None and calc_m == 'CONTRACT_RATE':
                        wht_amt_val = Decimal(str(svc0.get('crm_wht_amount'))).quantize(Decimal('0.01'))
                    elif svc0.get('attendance_wht_amount') is not None and calc_m == 'ATTENDANCE_RATE':
                        wht_amt_val = Decimal(str(svc0.get('attendance_wht_amount'))).quantize(Decimal('0.01'))
                    else:
                        wht_amt_val = self._compute_crm_site_wht(
                            wht_basis=wht_basis_val,
                            nominal_wht_rate=wht_rate_val,
                            wht_override=wht_ovr_val,
                            total_service_charges=sc_amt,
                            invoice_total_for_wht=grand_total,
                            is_cash=(fmt_mode == 'CASH'),
                        )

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
                        invoice_mode=fmt_mode,
                        billing_method=calc_m,
                        grouping_mode=group_by,
                        location_group_name=loc_name,
                        base_service_amount=base_amt,
                        service_charges_amount=sc_amt,
                        food_allowance_amount=food_amt,
                        crm_wht_rate=wht_rate_val,
                        crm_wht_basis=wht_basis_val,
                        crm_wht_amount=wht_amt_val,
                        client_st_share_pct=client_st_pct,
                        company_st_share_pct=company_st_pct,
                        client_st_amount=c_st_amt,
                        company_st_amount=co_st_amt,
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

                tax_amount = Decimal('0.00') if is_cash_mode else (explicit_tax_sum.quantize(Decimal('0.01')) if any_explicit_tax else (subtotal * (tax_rate / Decimal('100.0'))).quantize(Decimal('0.01')))
                grand_total = subtotal + tax_amount
                fmt_mode = 'CASH' if is_cash_mode else ('CHEQUE' if (template_mode == 'CHEQUE' or tax_amount > 0) else 'CASH')
                fmt_tag = f"[FMT:{fmt_mode}]"
                tags.append(fmt_tag)

                base_amt = sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] not in ('SERVICE_CHARGES', 'FOOD_ALLOWANCE')), Decimal('0.00')).quantize(Decimal('0.01'))
                sc_amt = Decimal('0.00') if fmt_mode == 'CASH' else sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] == 'SERVICE_CHARGES'), Decimal('0.00')).quantize(Decimal('0.01'))
                food_amt = sum((ld['line_subtotal'] for ld in lines_data if ld['line_type'] == 'FOOD_ALLOWANCE'), Decimal('0.00')).quantize(Decimal('0.01'))
                c_st_amt, co_st_amt = (Decimal('0.00'), Decimal('0.00')) if fmt_mode == 'CASH' else self._compute_st_split_amounts(tax_amount, client_st_pct, company_st_pct)

                first_svc = services[0]
                calc_m = str(first_svc.get('calculation_mode') or ('TEMPORARY' if str(first_svc.get('type')).upper() == 'TEMPORARY' else 'CONTRACT_RATE')).upper()
                if fmt_mode != 'CASH' and all(s.get('wht_rate') is None and s.get('crm_wht_amount') is None and s.get('attendance_wht_amount') is None for s in services):
                    try:
                        _prev = self._build_crm_billing_preview(client.company, billing_month)
                        _by_site = {str(p.get('site_id')): p for p in _prev.get('permanent_services', []) if p.get('site_id')}
                        enriched = []
                        for s in services:
                            _m = _by_site.get(str(s.get('site_id') or ''))
                            if _m:
                                enriched.append({
                                    **s,
                                    'wht_basis': _m.get('wht_basis'),
                                    'wht_rate': _m.get('wht_rate'),
                                    'wht_override': _m.get('wht_override'),
                                    'crm_wht_amount': _m.get('crm_wht_amount'),
                                    'attendance_wht_amount': _m.get('attendance_wht_amount'),
                                })
                            else:
                                enriched.append(s)
                        services = enriched
                        first_svc = services[0]
                    except Exception:
                        pass
                wht_basis_val = str(first_svc.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                wht_rate_val = Decimal(str(first_svc.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                wht_ovr_val = first_svc.get('wht_override')
                if fmt_mode == 'CASH':
                    wht_amt_val = Decimal('0.00')
                elif any(s.get('crm_wht_amount') is not None or s.get('attendance_wht_amount') is not None for s in services):
                    if str(wht_basis_val) == 'MANUAL':
                        wht_amt_val = sum(
                            Decimal(str((s.get('attendance_wht_amount') if str(s.get('calculation_mode')).upper() == 'ATTENDANCE_RATE' else s.get('crm_wht_amount')) or 0))
                            for s in services
                        ).quantize(Decimal('0.01'))
                    else:
                        wht_amt_val = self._compute_crm_site_wht(
                            wht_basis=wht_basis_val,
                            nominal_wht_rate=wht_rate_val,
                            wht_override=wht_ovr_val,
                            total_service_charges=sc_amt,
                            invoice_total_for_wht=grand_total,
                            is_cash=False,
                        )
                else:
                    wht_amt_val = Decimal('0.00')

                contract_obj = (
                    ServiceContract.objects.filter(id=contract_id_hint, company_id=company_id).first()
                    if contract_id_hint
                    else ServiceContract.objects.filter(crm_entity=client, company_id=company_id, status='ACTIVE').first()
                )
                grp_label = location_group_name or ("Consolidated Security Services" if group_by == 'CONSOLIDATED' else "Location Group")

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
                    invoice_mode=fmt_mode,
                    billing_method=calc_m,
                    grouping_mode=group_by,
                    location_group_name=grp_label,
                    base_service_amount=base_amt,
                    service_charges_amount=sc_amt,
                    food_allowance_amount=food_amt,
                    crm_wht_rate=wht_rate_val,
                    crm_wht_basis=wht_basis_val,
                    crm_wht_amount=wht_amt_val,
                    client_st_share_pct=client_st_pct,
                    company_st_share_pct=company_st_pct,
                    client_st_amount=c_st_amt,
                    company_st_amount=co_st_amt,
                    status=initial_status,
                    issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                    issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                    notes=f"{grp_label} ({billing_month}) {' '.join(tags)}".strip()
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

    @action(detail=False, methods=['post'], url_path='generate-configured-invoices')
    def generate_configured_invoices(self, request):
        """
        POST /api/billing/client-invoices/generate-configured-invoices/
        Manual, Finance-triggered batch generator respecting ClientBillingConfiguration
        (CRM Rate-Based vs Attendance-Based with custom [period_start, period_end],
        Cheque vs Cash, Per Location / Consolidated / Custom Location Groups) and duplicate overlap guards.
        """
        from datetime import datetime, date, timedelta
        from decimal import Decimal
        import calendar
        from django.db import transaction
        from django.utils import timezone
        from companies.models import Company
        from crm.models import CRMEntity
        from operations.models import OperationalSite, ServiceContract
        from finance.models import SecurityFinanceConfiguration
        from finance.services.period_service import ensure_open_period_and_foundation
        from security_crm.services.location_lifecycle import sync_scheduled_location_inactivations, is_site_visible_for_month

        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)
        batches = request.data.get('batches') or []
        if not isinstance(batches, list) or len(batches) == 0:
            return Response({'error': 'batches list is required and cannot be empty.'}, status=status.HTTP_400_BAD_REQUEST)

        ensure_open_period_and_foundation(company, timezone.now().date())
        sync_scheduled_location_inactivations(company)

        fin_cfg = SecurityFinanceConfiguration.objects.filter(company=company, is_active=True, is_deleted=False).first()
        currency = fin_cfg.default_currency if fin_cfg else None
        client_st_pct, company_st_pct = self._get_company_st_split(company)

        preview_cache = {}
        site_cache = {
            str(s.id): s
            for s in OperationalSite.objects.filter(company=company, is_deleted=False)
        }
        client_cache = {
            str(c.id): c
            for c in CRMEntity.objects.filter(company=company, is_deleted=False)
        }
        contract_cache = {
            str(c.id): c
            for c in ServiceContract.objects.filter(company=company, is_deleted=False)
        }

        created_invoices = []
        skipped = []

        with transaction.atomic():
            for batch in batches:
                cid = str(batch.get('client_id') or '')
                client = client_cache.get(cid)
                if not client:
                    skipped.append({'batch': batch, 'reason': 'Client not found.'})
                    continue

                billing_method = str(batch.get('billing_method') or 'CONTRACT_RATE').upper()
                invoice_mode = str(batch.get('invoice_mode') or 'CHEQUE').upper()
                grouping_mode = str(batch.get('grouping_mode') or 'PER_LOCATION').upper()
                group_name = (batch.get('location_group_name') or '').strip()
                site_ids = [str(x) for x in (batch.get('site_ids') or []) if x]
                initial_status = str(batch.get('initial_status') or ClientInvoiceStatus.DRAFT).upper()
                if initial_status not in [ClientInvoiceStatus.DRAFT, ClientInvoiceStatus.ISSUED]:
                    initial_status = ClientInvoiceStatus.DRAFT
                allow_duplicate = bool(batch.get('allow_duplicate', False))

                inv_date_str = batch.get('invoice_date') or request.data.get('invoice_date')
                inv_date = datetime.strptime(str(inv_date_str).strip()[:10], '%Y-%m-%d').date() if inv_date_str else timezone.now().date()
                terms_days = int(batch.get('payment_terms_days') or 30)
                due_date_str = batch.get('due_date') or request.data.get('due_date')
                due_date = datetime.strptime(str(due_date_str).strip()[:10], '%Y-%m-%d').date() if due_date_str else (inv_date + timedelta(days=terms_days))
                payment_terms = batch.get('payment_terms') or f'NET_{terms_days}'

                bm_str = (batch.get('billing_month') or request.data.get('billing_month') or '').strip()
                ps_str = batch.get('period_start')
                pe_str = batch.get('period_end')

                if ps_str and pe_str:
                    p_start = datetime.strptime(str(ps_str).strip()[:10], '%Y-%m-%d').date()
                    p_end = datetime.strptime(str(pe_str).strip()[:10], '%Y-%m-%d').date()
                    if p_end < p_start:
                        return Response({'error': 'End Date cannot be before Start Date.'}, status=status.HTTP_400_BAD_REQUEST)
                    if not bm_str:
                        bm_str = p_end.strftime('%Y-%m')
                    cache_key = (bm_str, p_start.isoformat(), p_end.isoformat())
                    if cache_key not in preview_cache:
                        preview_cache[cache_key] = self._build_crm_billing_preview(
                            company, bm_str, period_start_override=p_start, period_end_override=p_end
                        )
                else:
                    cache_key = (bm_str or 'AUTO', '', '')
                    if cache_key not in preview_cache:
                        preview_cache[cache_key] = self._build_crm_billing_preview(company, bm_str or None)
                    bm_str = preview_cache[cache_key]['billing_month']
                    p_start = datetime.strptime(preview_cache[cache_key]['period_start'], '%Y-%m-%d').date()
                    p_end = datetime.strptime(preview_cache[cache_key]['period_end'], '%Y-%m-%d').date()

                preview = preview_cache[cache_key]
                perm_items = [
                    it for it in preview['permanent_services']
                    if str(it['client_id']) == cid and (not site_ids or str(it['site_id']) in site_ids)
                ]
                if not perm_items:
                    skipped.append({'client_id': cid, 'group_name': group_name, 'reason': 'No billable locations in selected period.'})
                    continue

                # Check site inactive visibility
                visible_items = []
                for it in perm_items:
                    s_obj = site_cache.get(str(it['site_id']))
                    if s_obj and not is_site_visible_for_month(s_obj.is_active, s_obj.inactive_effective_date, p_start.year, p_start.month):
                        continue
                    visible_items.append(it)
                if not visible_items:
                    skipped.append({'client_id': cid, 'group_name': group_name, 'reason': 'Selected location(s) inactive in this period.'})
                    continue

                # Duplicate overlap guard for same client/site/period
                target_sids = {str(it['site_id']) for it in visible_items}
                if not allow_duplicate:
                    overlapping = ClientInvoice.objects.filter(
                        company=company, client=client, is_deleted=False,
                        period_start__lte=p_end, period_end__gte=p_start,
                    ).exclude(status=ClientInvoiceStatus.CANCELLED).prefetch_related('lines')
                    dup_found = False
                    for oinv in overlapping:
                        oinv_sids = {str(ln.site_id) for ln in oinv.lines.all() if not ln.is_deleted and ln.site_id}
                        for m in re.finditer(r'\[SITE:([^\]]+)\]', oinv.notes or ''):
                            oinv_sids.add(m.group(1))
                        if oinv_sids & target_sids:
                            dup_found = oinv
                            break
                    if dup_found:
                        skipped.append({
                            'client_id': cid,
                            'group_name': group_name or ', '.join(it['site_name'] for it in visible_items),
                            'reason': f"Overlaps with existing invoice {dup_found.invoice_number} ({dup_found.period_start} to {dup_found.period_end}).",
                        })
                        continue

                # Partition according to PER_LOCATION vs consolidated/group batch
                sub_batches = [[it] for it in visible_items] if grouping_mode == 'PER_LOCATION' else [visible_items]
                for items_grp in sub_batches:
                    is_cash = (invoice_mode == 'CASH')
                    base_amt = Decimal('0.00')
                    sc_amt = Decimal('0.00')
                    food_amt = Decimal('0.00')
                    tax_amt = Decimal('0.00')
                    wht_amt = Decimal('0.00')
                    tags = []
                    contract_id_hint = None

                    for it in items_grp:
                        if billing_method == 'ATTENDANCE_RATE':
                            b_part = Decimal(str(it.get('attendance_monthly_amount') or 0)).quantize(Decimal('0.01'))
                            t_part = Decimal('0.00') if is_cash else Decimal(str(it.get('attendance_tax_amount') or 0)).quantize(Decimal('0.01'))
                            w_part = Decimal('0.00') if is_cash else Decimal(str(it.get('attendance_wht_amount') or 0)).quantize(Decimal('0.01'))
                        else:
                            b_part = Decimal(str(it.get('contract_monthly_rate') or 0)).quantize(Decimal('0.01'))
                            t_part = Decimal('0.00') if is_cash else Decimal(str(it.get('sales_tax_amount') or 0)).quantize(Decimal('0.01'))
                            w_part = Decimal('0.00') if is_cash else Decimal(str(it.get('crm_wht_amount') or 0)).quantize(Decimal('0.01'))

                        base_amt += b_part
                        sc_part = Decimal('0.00') if is_cash else Decimal(str(it.get('total_service_charges') or 0)).quantize(Decimal('0.01'))
                        sc_amt += sc_part
                        food_amt += Decimal(str(it.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                        tax_amt += t_part
                        wht_amt += w_part
                        tags.append(f"[MODE:{billing_method}] [SITE:{it['site_id']}]")
                        if it.get('contract_id') and not contract_id_hint:
                            contract_id_hint = it['contract_id']

                    subtotal = (base_amt + sc_amt + food_amt).quantize(Decimal('0.01'))
                    if subtotal <= Decimal('0.00'):
                        continue

                    grand_total = (subtotal + tax_amt).quantize(Decimal('0.01'))
                    c_st_amt, co_st_amt = (Decimal('0.00'), Decimal('0.00')) if is_cash else self._compute_st_split_amounts(tax_amt, client_st_pct, company_st_pct)

                    it0 = items_grp[0]
                    wht_basis = str(it0.get('wht_basis') or 'INVOICE_AMOUNT').upper()
                    wht_rate = Decimal(str(it0.get('wht_rate') or 0)).quantize(Decimal('0.01'))
                    if not is_cash and len(items_grp) > 1 and wht_basis != 'MANUAL':
                        wht_amt = self._compute_crm_site_wht(
                            wht_basis=wht_basis,
                            nominal_wht_rate=wht_rate,
                            wht_override=None,
                            total_service_charges=sc_amt,
                            invoice_total_for_wht=grand_total,
                            is_cash=False,
                        )

                    fmt_tag = '[FMT:CASH]' if is_cash else '[FMT:CHEQUE]'
                    tags.append(fmt_tag)
                    label = (
                        it0['site_name'] if grouping_mode == 'PER_LOCATION'
                        else (group_name or (f"Consolidated ({len(items_grp)} Locations)" if grouping_mode == 'CONSOLIDATED' else "Location Group"))
                    )
                    contract_obj = contract_cache.get(str(contract_id_hint)) if contract_id_hint else ServiceContract.objects.filter(
                        crm_entity=client, company=company, status='ACTIVE', is_deleted=False
                    ).first()

                    inv = ClientInvoice.objects.create(
                        company=company,
                        invoice_number=ClientInvoice.generate_next_invoice_number(company),
                        client=client,
                        contract=contract_obj,
                        billing_month=bm_str,
                        period_start=p_start,
                        period_end=p_end,
                        invoice_date=inv_date,
                        due_date=due_date,
                        currency=currency,
                        payment_terms=payment_terms,
                        subtotal=subtotal,
                        tax_amount=tax_amt,
                        grand_total=grand_total,
                        paid_amount=Decimal('0.00'),
                        invoice_mode=invoice_mode,
                        billing_method=billing_method,
                        grouping_mode=grouping_mode,
                        location_group_name=label,
                        base_service_amount=base_amt,
                        service_charges_amount=sc_amt,
                        food_allowance_amount=food_amt,
                        crm_wht_rate=Decimal('0.00') if is_cash else wht_rate,
                        crm_wht_basis=wht_basis,
                        crm_wht_amount=wht_amt,
                        client_st_share_pct=client_st_pct,
                        company_st_share_pct=company_st_pct,
                        client_st_amount=c_st_amt,
                        company_st_amount=co_st_amt,
                        status=initial_status,
                        issued_at=timezone.now() if initial_status == ClientInvoiceStatus.ISSUED else None,
                        issued_by=request.user if initial_status == ClientInvoiceStatus.ISSUED else None,
                        notes=f"{label} ({p_start.strftime('%d %b %Y')} - {p_end.strftime('%d %b %Y')}) {' '.join(tags)}".strip(),
                    )

                    for it in items_grp:
                        it_base = Decimal(str(it.get('attendance_monthly_amount' if billing_method == 'ATTENDANCE_RATE' else 'contract_monthly_rate') or 0)).quantize(Decimal('0.01'))
                        it_sc = Decimal('0.00') if is_cash else Decimal(str(it.get('total_service_charges') or 0)).quantize(Decimal('0.01'))
                        it_food = Decimal(str(it.get('food_allowance') or 0)).quantize(Decimal('0.01'))
                        it_sub = (it_base + it_sc + it_food).quantize(Decimal('0.01'))
                        if it_sub <= Decimal('0.00'):
                            continue
                        it_tax = Decimal('0.00') if is_cash else Decimal(str(it.get('attendance_tax_amount' if billing_method == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0)).quantize(Decimal('0.01'))
                        it_rate = Decimal(str(it.get('nominal_tax_rate') or it.get('tax_rate') or 0)).quantize(Decimal('0.01')) if it_tax > 0 else Decimal('0.00')
                        ClientInvoiceViewSet._write_permanent_invoice_lines(
                            company=company,
                            invoice=inv,
                            item=it,
                            calc_mode=billing_method,
                            billing_month=bm_str,
                            subtotal=it_sub,
                            tax_amt=it_tax,
                            tax_rate=it_rate,
                            grand_total=it_sub + it_tax,
                            template_mode=invoice_mode,
                        )
                    created_invoices.append(inv)

        serialized = ClientInvoiceSerializer(created_invoices, many=True).data
        return Response({
            'success': True,
            'count': len(serialized),
            'skipped_count': len(skipped),
            'skipped': skipped,
            'invoices': serialized,
        }, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='record-payment')
    def record_payment(self, request, pk=None):
        """
        POST /api/billing/client-invoices/{id}/record-payment/
        Records client payment collection with Cheque-invoice Tax workflows:
        - WHT Deducted toggle (strictly uses frozen CRM WHT snapshot, locks against double deduction)
        - Client 20% Sales Tax toggle (marks Paid + Pending Challan Confirmation, locks against double settlement)
        - Company 80% Sales Tax auto-created as Pending at recovery (Option B)
        - Cash invoices strictly ignore/zero out all tax workflows
        """
        from datetime import datetime
        from decimal import Decimal
        from django.db import transaction
        from django.utils import timezone
        from finance.models import (
            BankAccount, TreasuryTransactionType, TaxCode, TaxAuthority, TaxCategory,
            CompanyTaxProfile, ClientWithholdingCertificate, WithholdingVerificationStatus,
            SalesTaxSplitRecord, SalesTaxSplitPortionType,
        )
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

        wht_deducted_req = str(request.data.get('wht_deducted', False)).lower() in ('true', '1', 'yes')
        wht_challan_no = (request.data.get('wht_challan_no') or '').strip()
        client_st_deposited_req = str(request.data.get('client_st_deposited', False)).lower() in ('true', '1', 'yes')
        client_st_challan_no = (request.data.get('client_st_challan_no') or '').strip()
        client_st_challan_date_str = request.data.get('client_st_challan_date')
        client_st_bank_name = (request.data.get('client_st_bank_name') or '').strip()
        company_st_deposited_req = str(request.data.get('company_st_deposited', False)).lower() in ('true', '1', 'yes')
        company_st_challan_no = (request.data.get('company_st_challan_no') or '').strip()
        company_st_challan_date_str = request.data.get('company_st_challan_date')
        company_st_bank_name = (request.data.get('company_st_bank_name') or '').strip()

        is_cash_inv = (
            invoice.invoice_mode == 'CASH'
            or bool(re.search(r'\[FMT:CASH\]', invoice.notes or '', re.IGNORECASE))
            or Decimal(str(invoice.tax_amount or 0)) <= Decimal('0.00')
        )
        if is_cash_inv:
            wht_deducted_req = False
            client_st_deposited_req = False
            company_st_deposited_req = False

        amount = Decimal(str(amount_val or '0.00')).quantize(Decimal('0.01'))
        if amount < Decimal('0.00'):
            return Response({'error': 'amount cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
        if amount == Decimal('0.00') and not wht_deducted_req and not client_st_deposited_req and not company_st_deposited_req:
            return Response({'error': 'amount must be greater than zero.'}, status=status.HTTP_400_BAD_REQUEST)

        receipt_date = timezone.now().date()
        if receipt_date_str:
            try:
                receipt_date = datetime.strptime(str(receipt_date_str).strip()[:10], '%Y-%m-%d').date()
            except ValueError:
                pass

        client_st_challan_date = None
        if client_st_challan_date_str:
            try:
                client_st_challan_date = datetime.strptime(str(client_st_challan_date_str).strip()[:10], '%Y-%m-%d').date()
            except ValueError:
                pass

        company_st_challan_date = None
        if company_st_challan_date_str:
            try:
                company_st_challan_date = datetime.strptime(str(company_st_challan_date_str).strip()[:10], '%Y-%m-%d').date()
            except ValueError:
                pass

        bank_account = None
        if bank_account_id:
            bank_account = BankAccount.objects.filter(id=bank_account_id, company_id=invoice.company_id).first()
        if not bank_account:
            bank_account = BankAccount.objects.filter(company_id=invoice.company_id, is_active=True, is_deleted=False).first()

        with transaction.atomic():
            locked_inv = ClientInvoice.objects.select_for_update().get(id=invoice.id)
            self._hydrate_invoice_crm_metadata([locked_inv])
            grand_total = Decimal(str(locked_inv.grand_total or 0)).quantize(Decimal('0.01'))
            tax_amt = Decimal(str(locked_inv.tax_amount or 0)).quantize(Decimal('0.01'))

            # Ensure ST split amounts are populated on legacy Cheque invoices if missing
            c_st_pct, co_st_pct = self._get_company_st_split(locked_inv.company)
            if not is_cash_inv and tax_amt > Decimal('0.00') and Decimal(str(locked_inv.client_st_amount or 0)) == Decimal('0.00') and Decimal(str(locked_inv.company_st_amount or 0)) == Decimal('0.00'):
                c_st_amt, co_st_amt = self._compute_st_split_amounts(tax_amt, c_st_pct, co_st_pct)
                locked_inv.client_st_share_pct = c_st_pct
                locked_inv.company_st_share_pct = co_st_pct
                locked_inv.client_st_amount = c_st_amt
                locked_inv.company_st_amount = co_st_amt
            else:
                c_st_amt = Decimal(str(locked_inv.client_st_amount or 0)).quantize(Decimal('0.01'))
                co_st_amt = Decimal(str(locked_inv.company_st_amount or 0)).quantize(Decimal('0.01'))

            wht_amt = Decimal('0.00')
            if wht_deducted_req:
                if locked_inv.wht_deducted:
                    return Response(
                        {'error': f"Withholding tax was already recorded for invoice {locked_inv.invoice_number} and cannot be deducted twice."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                wht_amt = Decimal(str(locked_inv.crm_wht_amount or 0)).quantize(Decimal('0.01'))
                if wht_amt <= Decimal('0.00') and request.data.get('wht_amount'):
                    wht_amt = Decimal(str(request.data.get('wht_amount'))).quantize(Decimal('0.01'))
                if wht_amt <= Decimal('0.00'):
                    return Response(
                        {'error': 'No WHT amount is configured for this invoice in CRM Fast Costing Grid.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )

            client_st_settled = Decimal('0.00')
            if client_st_deposited_req:
                if locked_inv.client_st_deposited:
                    return Response(
                        {'error': f"Client Sales Tax portion was already marked paid for invoice {locked_inv.invoice_number}."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                client_st_settled = c_st_amt

            company_st_settled = Decimal('0.00')
            if company_st_deposited_req:
                if locked_inv.company_st_deposited:
                    return Response(
                        {'error': f"Company Sales Tax portion was already settled/removed for invoice {locked_inv.invoice_number}."},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                company_st_settled = co_st_amt

            current_outstanding = max(
                Decimal('0.00'),
                grand_total - (
                    Decimal(str(locked_inv.paid_amount or 0))
                    + Decimal(str(locked_inv.withheld_amount or 0))
                    + Decimal(str(locked_inv.client_st_settled_amount or 0))
                    + Decimal(str(locked_inv.company_st_settled_amount or 0))
                )
            )
            total_this_settlement = amount + wht_amt + client_st_settled + company_st_settled
            if total_this_settlement > current_outstanding + Decimal('0.05'):
                return Response(
                    {
                        'error': (
                            f"Settlement total PKR {total_this_settlement:,.2f} (Cash {amount:,.2f} + WHT {wht_amt:,.2f} + "
                            f"Client ST {client_st_settled:,.2f} + Co ST {company_st_settled:,.2f}) "
                            f"exceeds invoice outstanding balance of PKR {current_outstanding:,.2f}."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST
                )

            receipt = ClientReceipt.objects.create(
                company=locked_inv.company,
                client=locked_inv.client,
                receipt_date=receipt_date,
                amount=amount,
                withheld_amount=wht_amt,
                client_st_settled_amount=client_st_settled,
                company_st_settled_amount=company_st_settled,
                wht_deducted=wht_deducted_req,
                client_st_deposited=client_st_deposited_req,
                company_st_deposited=company_st_deposited_req,
                payment_method=payment_method,
                bank_account=bank_account,
                reference_number=reference_number,
                cheque_number=cheque_number,
                notes=notes or f"Recovery against invoice {locked_inv.invoice_number}",
                received_by=request.user,
                status=ReceiptStatus.POSTED,
                posted_at=timezone.now(),
                posted_by=request.user
            )

            if amount > Decimal('0.00'):
                ClientReceiptAllocation.objects.create(
                    company=locked_inv.company,
                    receipt=receipt,
                    invoice=locked_inv,
                    allocated_amount=amount
                )

            locked_inv.paid_amount = (Decimal(str(locked_inv.paid_amount or 0)) + amount).quantize(Decimal('0.01'))
            if wht_deducted_req:
                locked_inv.wht_deducted = True
                locked_inv.withheld_amount = (Decimal(str(locked_inv.withheld_amount or 0)) + wht_amt).quantize(Decimal('0.01'))
            if client_st_deposited_req:
                locked_inv.client_st_deposited = True
                locked_inv.client_st_settled_amount = (Decimal(str(locked_inv.client_st_settled_amount or 0)) + client_st_settled).quantize(Decimal('0.01'))
            if company_st_deposited_req:
                locked_inv.company_st_deposited = True
                locked_inv.company_st_settled_amount = (Decimal(str(locked_inv.company_st_settled_amount or 0)) + company_st_settled).quantize(Decimal('0.01'))

            new_settled_total = (
                locked_inv.paid_amount
                + locked_inv.withheld_amount
                + locked_inv.client_st_settled_amount
                + locked_inv.company_st_settled_amount
            )
            if new_settled_total >= grand_total:
                locked_inv.status = ClientInvoiceStatus.PAID
                locked_inv.recovery_status = RecoveryStatus.RECOVERED
            else:
                locked_inv.status = ClientInvoiceStatus.PARTIALLY_PAID
                locked_inv.recovery_status = RecoveryStatus.PARTIALLY_RECOVERED
            locked_inv.save()

            # 1. Record Withholding Tax Certificate (only if Recovery toggled WHT ON)
            if wht_deducted_req and wht_amt > Decimal('0.00'):
                tax_profile = CompanyTaxProfile.objects.filter(company=locked_inv.company, is_deleted=False).first()
                wht_code = (
                    (tax_profile.default_client_wht_code if tax_profile else None)
                    or TaxCode.objects.filter(
                        company=locked_inv.company,
                        tax_category=TaxCategory.WITHHOLDING_RECEIVABLE,
                        is_active=True, is_deleted=False
                    ).first()
                )
                if not wht_code:
                    auth, _ = TaxAuthority.objects.get_or_create(
                        company=locked_inv.company,
                        code='FBR',
                        defaults={'name': 'Federal Board of Revenue (FBR)', 'jurisdiction': 'Federal', 'is_active': True}
                    )
                    wht_code, _ = TaxCode.objects.get_or_create(
                        company=locked_inv.company,
                        code='WHT-CLIENT',
                        defaults={
                            'name': 'Client Withholding Tax',
                            'tax_category': TaxCategory.WITHHOLDING_RECEIVABLE,
                            'tax_authority': auth,
                            'rate': locked_inv.crm_wht_rate or Decimal('7.00'),
                            'is_active': True,
                        }
                    )
                ClientWithholdingCertificate.objects.update_or_create(
                    company=locked_inv.company,
                    client=locked_inv.client,
                    certificate_number=f"WHT-{locked_inv.invoice_number}",
                    defaults={
                        'client_invoice': locked_inv,
                        'receipt': receipt,
                        'tax_code': wht_code,
                        'withheld_amount': wht_amt,
                        'gross_taxable_amount': locked_inv.subtotal,
                        'wht_rate_snapshot': locked_inv.crm_wht_rate,
                        'wht_basis_snapshot': locked_inv.crm_wht_basis,
                        'certificate_date': receipt_date,
                        'cpr_challan_no': wht_challan_no,
                        'payment_status': 'PENDING',
                        'challan_status': 'PENDING_CHALLAN',
                        'verification_status': WithholdingVerificationStatus.PENDING_VERIFICATION,
                        'notes': f"Recorded in Recovery on receipt {receipt.receipt_number}",
                    }
                )

            # 2. Record Sales Tax Split Records (Cheque invoices only)
            if not is_cash_inv and tax_amt > Decimal('0.00'):
                if c_st_amt > Decimal('0.00') and (client_st_deposited_req or not locked_inv.client_st_deposited):
                    st_client_defaults = {
                        'client': locked_inv.client,
                        'receipt': receipt,
                        'taxable_amount': locked_inv.subtotal,
                        'total_invoice_sales_tax': tax_amt,
                        'share_percentage': locked_inv.client_st_share_pct or c_st_pct,
                        'tax_amount': c_st_amt,
                        'payment_status': 'PAID' if client_st_deposited_req else 'PENDING',
                        'challan_status': 'PENDING_CHALLAN',
                        'recorded_by': request.user,
                    }
                    if client_st_deposited_req:
                        st_client_defaults['challan_number'] = client_st_challan_no
                        st_client_defaults['challan_date'] = client_st_challan_date or receipt_date
                        st_client_defaults['bank_name'] = client_st_bank_name
                    SalesTaxSplitRecord.objects.update_or_create(
                        company=locked_inv.company,
                        invoice=locked_inv,
                        portion_type=SalesTaxSplitPortionType.CLIENT,
                        defaults=st_client_defaults,
                    )

                if co_st_amt > Decimal('0.00'):
                    co_defaults = {
                        'client': locked_inv.client,
                        'receipt': receipt,
                        'taxable_amount': locked_inv.subtotal,
                        'total_invoice_sales_tax': tax_amt,
                        'share_percentage': locked_inv.company_st_share_pct or co_st_pct,
                        'tax_amount': co_st_amt,
                        'payment_status': 'PAID' if (company_st_deposited_req and company_st_challan_no) else 'PENDING',
                        'challan_status': 'CHALLAN_RECEIVED' if (company_st_deposited_req and company_st_challan_no) else 'PENDING_CHALLAN',
                        'recorded_by': request.user,
                        'notes': (
                            f"Company {locked_inv.company_st_share_pct or co_st_pct}% ST settled from AR in Recovery of {locked_inv.invoice_number}"
                            if company_st_deposited_req
                            else f"Company {locked_inv.company_st_share_pct or co_st_pct}% ST liability from Recovery of {locked_inv.invoice_number}"
                        ),
                    }
                    if company_st_deposited_req and company_st_challan_no:
                        co_defaults['challan_number'] = company_st_challan_no
                        co_defaults['challan_date'] = company_st_challan_date or receipt_date
                        co_defaults['bank_name'] = company_st_bank_name
                        co_defaults['confirmed_by'] = request.user
                        co_defaults['confirmed_at'] = timezone.now()
                    SalesTaxSplitRecord.objects.update_or_create(
                        company=locked_inv.company,
                        invoice=locked_inv,
                        portion_type=SalesTaxSplitPortionType.COMPANY,
                        defaults=co_defaults,
                    )

            if bank_account and amount > Decimal('0.00'):
                TreasuryService.record_treasury_movement(
                    bank_account=bank_account,
                    transaction_type=TreasuryTransactionType.MONEY_IN,
                    money_in=amount,
                    money_out=Decimal('0.0000'),
                    reference=receipt.receipt_number or reference_number or locked_inv.invoice_number,
                    description=f"Client Recovery ({locked_inv.client.name}) - Invoice {locked_inv.invoice_number}",
                    transaction_date=receipt_date,
                    user=request.user,
                )

            act_parts = [f"Collected Cash PKR {amount:,.2f} via {payment_method}"]
            if wht_amt > 0:
                act_parts.append(f"WHT Deducted PKR {wht_amt:,.2f} (Pending Confirmation)")
            if client_st_settled > 0:
                act_parts.append(f"Client ST Deposit Marked Paid PKR {client_st_settled:,.2f} (Pending Challan)")
            if company_st_settled > 0:
                act_parts.append(f"Company ST Portion Settled from AR PKR {company_st_settled:,.2f}")
            if reference_number or cheque_number:
                act_parts.append(f"Ref: {reference_number or cheque_number}")

            RecoveryActivity.objects.create(
                company=locked_inv.company,
                client=locked_inv.client,
                invoice=locked_inv,
                activity_type='PAYMENT_COLLECTION',
                activity_date=receipt_date,
                notes=" | ".join(act_parts),
                recovery_status_outcome=locked_inv.recovery_status,
                created_by=request.user
            )

        locked_inv.refresh_from_db()
        return Response(self.get_serializer(locked_inv).data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'], url_path='send-email')
    def send_email(self, request, pk=None):
        invoice = self.get_object()
        sender_id = request.data.get('sender_identity_id')
        to_email = request.data.get('to_email')
        subject = request.data.get('subject')
        body_html = request.data.get('body_html')
        bank_account_id = request.data.get('bank_account_id')
        left_signature_id = request.data.get('left_signature_id')
        right_signature_id = request.data.get('right_signature_id')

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
                body_html=body_html,
                bank_account_id=bank_account_id,
                left_signature_id=left_signature_id,
                right_signature_id=right_signature_id,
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
        Switches invoice between supported template formats:
          - CASH ('INVOICE')
          - CHEQUE ('SALES TAX INVOICE')
          - TWO_PAGE_SUMMARY (2-Page Summary + Sales Tax Invoice; keeps tax/service charges like CHEQUE)
        """
        from decimal import Decimal
        from django.db import transaction

        invoice = self.get_object()
        if invoice.status != ClientInvoiceStatus.DRAFT:
            return Response(
                {
                    'error': (
                        f"Invoice '{invoice.invoice_number}' is already approved/finalized ({invoice.status}). "
                        "Its selected format and amounts are locked for Recovery. Revert to Draft first to make changes."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        mode = str(request.data.get('template_mode', 'CASH')).upper()
        allowed_modes = (
            'CASH', 'CHEQUE', 'TWO_PAGE_SUMMARY',
            'COMPACT_SERVICES_PO', 'COST_BREAKDOWN_MIN_WAGE',
            'TWO_PAGE_SST_REIMBURSEMENT', 'TWO_PAGE_CORPORATE_REIMBURSABLE',
        )
        if mode not in allowed_modes:
            return Response(
                {'error': f"template_mode must be one of: {', '.join(allowed_modes)}."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        prev_fmt_match = re.search(
            r'\[FMT:(CASH|CHEQUE|TWO_PAGE_SUMMARY|COMPACT_SERVICES_PO|COST_BREAKDOWN_MIN_WAGE|TWO_PAGE_SST_REIMBURSEMENT|TWO_PAGE_CORPORATE_REIMBURSABLE)\]',
            invoice.notes or '',
            re.IGNORECASE,
        )
        prev_mode = prev_fmt_match.group(1).upper() if prev_fmt_match else ('CHEQUE' if Decimal(str(invoice.tax_amount or 0)) > Decimal('0.00') else 'CASH')
        prev_financial_mode = 'CASH' if prev_mode == 'CASH' else 'CHEQUE'

        financial_mode = 'CASH' if mode == 'CASH' else 'CHEQUE'
        clean_notes = re.sub(r'\[FMT:[^\]]+\]', '', invoice.notes or '').strip()
        if 'po_number' in request.data:
            po_val = str(request.data.get('po_number') or '').strip()
            clean_notes = re.sub(r'\[PO:[^\]]*\]', '', clean_notes).strip()
            if po_val:
                clean_notes = f"{clean_notes} [PO:{po_val}]".strip()
        if 'format_data' in request.data and isinstance(request.data.get('format_data'), dict):
            import base64
            import json as _json
            allowed_fd_keys = {
                'account_code', 'gross_wages_override', 'service_charges_override',
                'overtime', 'arrears_wages', 'arrears_ot', 'allowances',
                'eobi', 'pessi', 'gli', 'canteen_deduction', 'conveyance_deduction',
                'workers_conveyance', 'workers_gratuity', 'workers_uniforms',
                'medical_screening', 'hygienic_checkup', 'education_cess',
                'workers_canteen', 'drivers_charges', 'workers_handbook_charges',
                'reimb_sales_tax_rate',
            }
            raw_fd = request.data.get('format_data') or {}
            sanitized_fd = {
                k: str(v).strip()[:64]
                for k, v in raw_fd.items()
                if k in allowed_fd_keys and v is not None and str(v).strip() != ''
            }
            clean_notes = re.sub(r'\[CORP5:[^\]]*\]', '', clean_notes).strip()
            if sanitized_fd:
                encoded = base64.urlsafe_b64encode(_json.dumps(sanitized_fd).encode('utf-8')).decode('ascii').rstrip('=')
                clean_notes = f"{clean_notes} [CORP5:{encoded}]".strip()
        invoice.notes = f"{clean_notes} [FMT:{mode}]".strip()

        distinct_site_ids = set(
            str(s_id) for s_id in invoice.lines.filter(is_deleted=False, site__isnull=False).values_list('site_id', flat=True)
        )
        is_multi_location = (
            len(distinct_site_ids) > 1
            or (getattr(invoice, 'grouping_mode', 'PER_LOCATION') or 'PER_LOCATION').upper() in ('CONSOLIDATED', 'CUSTOM_GROUPS')
        )

        # Pure visual switch between CHEQUE and TWO_PAGE_SUMMARY (or multi-location invoices): never overwrite consolidated lines
        if invoice.status != ClientInvoiceStatus.DRAFT or financial_mode == prev_financial_mode or (is_multi_location and mode != 'CASH'):
            invoice.save(update_fields=['notes', 'updated_at'])
        elif invoice.status == ClientInvoiceStatus.DRAFT:
            site_id = None
            first_line = invoice.lines.filter(is_deleted=False, site__isnull=False).first()
            if first_line and first_line.site_id:
                site_id = str(first_line.site_id)
            else:
                m_site = re.search(r'\[SITE:([^\]]+)\]', invoice.notes or '')
                if m_site:
                    site_id = m_site.group(1)

            matched = None
            if site_id and not is_multi_location:
                try:
                    preview = self._build_crm_billing_preview(invoice.company, invoice.billing_month)
                    matched = next((p for p in preview['permanent_services'] if p['site_id'] == site_id), None)
                except Exception:
                    matched = None

            with transaction.atomic():
                if matched:
                    inv_mode_match = re.search(r'\[MODE:(CONTRACT_RATE|ATTENDANCE_RATE)\]', invoice.notes or '', re.IGNORECASE)
                    calc_mode = inv_mode_match.group(1).upper() if inv_mode_match else 'CONTRACT_RATE'
                    att_val = Decimal(str(matched.get('attendance_monthly_amount') or 0))
                    crm_val = Decimal(str(matched.get('contract_monthly_rate') or 0))
                    base_sub = att_val.quantize(Decimal('0.01')) if (calc_mode == 'ATTENDANCE_RATE' and att_val > 0) else crm_val.quantize(Decimal('0.01'))
                    food_all = Decimal(str(matched.get('food_allowance') or 0)).quantize(Decimal('0.01'))

                    if financial_mode == 'CASH':
                        total_sc = Decimal('0.00')
                        tax_amt = Decimal('0.00')
                        tax_rate = Decimal('0.00')
                    else:
                        total_sc = Decimal(str(matched.get('total_service_charges') or 0)).quantize(Decimal('0.01'))
                        tax_amt = Decimal(str(
                            matched.get('attendance_tax_amount' if calc_mode == 'ATTENDANCE_RATE' else 'sales_tax_amount') or 0
                        )).quantize(Decimal('0.01'))
                        tax_rate = Decimal(str(matched.get('nominal_tax_rate') or matched.get('tax_rate') or 0)).quantize(Decimal('0.01')) if tax_amt > 0 else Decimal('0.00')

                    subtotal = (base_sub + total_sc + food_all).quantize(Decimal('0.01'))
                    grand_total = (subtotal + tax_amt).quantize(Decimal('0.01'))

                    invoice.lines.filter(is_deleted=False).delete()
                    ClientInvoiceViewSet._write_permanent_invoice_lines(
                        company=invoice.company,
                        invoice=invoice,
                        item=matched,
                        calc_mode=calc_mode,
                        billing_month=invoice.billing_month,
                        subtotal=subtotal,
                        tax_amt=tax_amt,
                        tax_rate=tax_rate,
                        grand_total=grand_total,
                        template_mode=financial_mode,
                    )
                    invoice.subtotal = subtotal
                    invoice.tax_amount = tax_amt
                    invoice.grand_total = grand_total
                    invoice.save(update_fields=['notes', 'subtotal', 'tax_amount', 'grand_total', 'updated_at'])
                elif financial_mode == 'CASH':
                    invoice.lines.filter(is_deleted=False, line_type='SERVICE_CHARGES').delete()
                    active_lines = list(invoice.lines.filter(is_deleted=False))
                    new_sub = Decimal('0.00')
                    for ln in active_lines:
                        ln.tax_rate = Decimal('0.00')
                        ln.tax_amount = Decimal('0.00')
                        ln.total_amount = ln.line_subtotal
                        ln.save(update_fields=['tax_rate', 'tax_amount', 'total_amount', 'updated_at'])
                        new_sub += Decimal(str(ln.line_subtotal or 0))
                    invoice.subtotal = new_sub.quantize(Decimal('0.01'))
                    invoice.tax_amount = Decimal('0.00')
                    invoice.grand_total = invoice.subtotal
                    invoice.save(update_fields=['notes', 'subtotal', 'tax_amount', 'grand_total', 'updated_at'])
                else:
                    # Restoring CHEQUE tax for TSR or BillingSheet invoices if previously cleared
                    invoice.save(update_fields=['notes', 'updated_at'])
                    m_tsr = re.search(r'\[TSR:([^\]]+)\]', invoice.notes or '')
                    if m_tsr and Decimal(str(invoice.tax_amount or 0)) == Decimal('0.00'):
                        try:
                            from operations.models import TemporaryServiceRequest
                            ts_obj = TemporaryServiceRequest.objects.filter(id=m_tsr.group(1), company=invoice.company).first()
                            if ts_obj and Decimal(str(ts_obj.tax_amount or 0)) > 0:
                                invoice.tax_amount = Decimal(str(ts_obj.tax_amount)).quantize(Decimal('0.01'))
                                invoice.grand_total = (Decimal(str(invoice.subtotal or 0)) + invoice.tax_amount).quantize(Decimal('0.01'))
                                invoice.save(update_fields=['tax_amount', 'grand_total', 'updated_at'])
                        except Exception:
                            pass
                    elif invoice.billing_sheet_id and Decimal(str(invoice.tax_amount or 0)) == Decimal('0.00'):
                        bs = invoice.billing_sheet
                        if bs and Decimal(str(bs.tax_amount or 0)) > 0:
                            invoice.subtotal = bs.subtotal
                            invoice.tax_amount = bs.tax_amount
                            invoice.grand_total = bs.total_amount
                            invoice.save(update_fields=['subtotal', 'tax_amount', 'grand_total', 'updated_at'])
        else:
            invoice.save(update_fields=['notes', 'updated_at'])

        invoice.refresh_from_db()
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

    @action(detail=False, methods=['get', 'put', 'patch', 'post'], url_path='client-statutory-rates')
    def client_statutory_rates(self, request):
        """
        GET/PUT/PATCH/POST /api/billing/client-invoices/client-statutory-rates/
        One-time per-company client invoice rates for EOBI, SESSI/PESSI, and GLI (GFL).
        """
        from companies.models import Company
        from billing.services.invoice_template_service import (
            get_client_statutory_rates,
            save_client_statutory_rates,
        )
        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        if request.method == 'GET':
            return Response(get_client_statutory_rates(company), status=status.HTTP_200_OK)

        updated = save_client_statutory_rates(company, request.data or {}, user=request.user)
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


class ClientBillingConfigurationViewSet(TenantModelViewSet):
    """
    Manages per-client billing method (CRM Rate-Based / Attendance-Based),
    invoice mode (Cheque / Cash), and location grouping (Per Location / Consolidated / Custom Groups).
    """
    queryset = ClientBillingConfiguration.objects.select_related('client').prefetch_related(
        'location_groups__members__site'
    ).all()
    serializer_class = ClientBillingConfigurationSerializer
    permission_classes = [IsAuthenticated, RolePermission, ModulePermission]
    required_module = 'billing'
    allowed_roles = ['admin', 'manager']
    allowed_reads = ['admin', 'manager', 'staff']
    required_read_permissions = ['billing.read', 'finance.read', 'security_finance.read', 'operations.read']
    required_write_permissions = ['billing.write', 'finance.write', 'security_finance.write']

    @action(detail=False, methods=['get'], url_path='matrix')
    def matrix(self, request):
        from companies.models import Company
        from operations.models import OperationalSite
        from security_crm.models import SecurityProposal
        from collections import defaultdict

        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)

        sites = list(
            OperationalSite.objects.filter(company=company, is_deleted=False, crm_entity__isnull=False)
            .select_related('crm_entity')
            .order_by('name')
        )
        sites_by_client = defaultdict(list)
        clients_by_id = {}
        for s in sites:
            if s.crm_entity and not s.crm_entity.is_deleted and s.crm_entity.active:
                cid = str(s.crm_entity_id)
                clients_by_id[cid] = s.crm_entity
                sites_by_client[cid].append({
                    'id': str(s.id),
                    'name': s.name,
                    'is_active': bool(s.is_active),
                    'inactive_effective_date': s.inactive_effective_date.isoformat() if s.inactive_effective_date else None,
                })

        for p in SecurityProposal.objects.filter(company=company, is_deleted=False).exclude(status__in=['REJECTED', 'CANCELLED']).select_related('customer'):
            if p.customer and not p.customer.is_deleted and p.customer.active:
                clients_by_id.setdefault(str(p.customer_id), p.customer)

        configs_by_client = {
            str(c.client_id): c
            for c in ClientBillingConfiguration.objects.filter(company=company, is_deleted=False).prefetch_related('location_groups__members__site')
        }

        items = []
        for cid, cl in sorted(clients_by_id.items(), key=lambda x: x[1].name.lower()):
            cfg = configs_by_client.get(cid)
            groups = []
            if cfg:
                for g in cfg.location_groups.filter(is_deleted=False, is_active=True):
                    groups.append({
                        'id': str(g.id),
                        'group_name': g.group_name,
                        'invoice_mode_override': g.invoice_mode_override or '',
                        'site_ids': [str(m.site_id) for m in g.members.filter(is_deleted=False)],
                        'sites': [
                            {'site_id': str(m.site_id), 'site_name': m.site.name}
                            for m in g.members.filter(is_deleted=False).select_related('site')
                            if m.site and not m.site.is_deleted
                        ],
                    })
            items.append({
                'client_id': cid,
                'client_name': cl.name,
                'config_id': str(cfg.id) if cfg else None,
                'billing_method': cfg.billing_method if cfg else 'CONTRACT_RATE',
                'invoice_mode': cfg.invoice_mode if cfg else 'CHEQUE',
                'grouping_mode': cfg.grouping_mode if cfg else 'PER_LOCATION',
                'ungrouped_locations_policy': cfg.ungrouped_locations_policy if cfg else 'SEPARATE_PER_LOCATION',
                'payment_terms': cfg.payment_terms if cfg else 'NET_30',
                'payment_terms_days': cfg.payment_terms_days if cfg else 30,
                'notes': cfg.notes if cfg else '',
                'location_groups': groups,
                'locations': sites_by_client.get(cid, []),
            })
        return Response({'clients': items}, status=status.HTTP_200_OK)

    @action(detail=False, methods=['post'], url_path='save-client-config')
    def save_client_config(self, request):
        from django.db import transaction
        from django.core.exceptions import ValidationError as DjangoValidationError
        from companies.models import Company
        from crm.models import CRMEntity
        from operations.models import OperationalSite

        company_id = self._get_company_id(request)
        company = Company.objects.get(id=company_id)
        client_id = request.data.get('client_id')
        if not client_id:
            return Response({'error': 'client_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        client = CRMEntity.objects.filter(id=client_id, company=company, is_deleted=False).first()
        if not client:
            return Response({'error': 'Client not found.'}, status=status.HTTP_404_NOT_FOUND)

        billing_method = str(request.data.get('billing_method') or 'CONTRACT_RATE').upper()
        invoice_mode = str(request.data.get('invoice_mode') or 'CHEQUE').upper()
        grouping_mode = str(request.data.get('grouping_mode') or 'PER_LOCATION').upper()
        ungrouped_policy = str(request.data.get('ungrouped_locations_policy') or 'SEPARATE_PER_LOCATION').upper()
        payment_terms_days = int(request.data.get('payment_terms_days') or 30)
        payment_terms = (request.data.get('payment_terms') or f'NET_{payment_terms_days}').strip()
        notes = request.data.get('notes', '')
        groups_payload = request.data.get('location_groups') or []

        # Validate unique locations across groups before mutating DB
        seen_site_ids = set()
        for g in groups_payload:
            for sid in (g.get('site_ids') or []):
                sid_str = str(sid)
                if sid_str in seen_site_ids:
                    return Response(
                        {'error': 'A location cannot belong to more than one custom location group.'},
                        status=status.HTTP_400_BAD_REQUEST
                    )
                seen_site_ids.add(sid_str)

        with transaction.atomic():
            cfg, _ = ClientBillingConfiguration.objects.update_or_create(
                company=company,
                client=client,
                is_deleted=False,
                defaults={
                    'billing_method': billing_method,
                    'invoice_mode': invoice_mode,
                    'grouping_mode': grouping_mode,
                    'ungrouped_locations_policy': ungrouped_policy,
                    'payment_terms': payment_terms,
                    'payment_terms_days': payment_terms_days,
                    'notes': notes,
                    'updated_by': request.user,
                }
            )

            ClientLocationGroupMember.objects.filter(
                company=company, group__client=client, is_deleted=False
            ).delete()
            ClientLocationGroup.objects.filter(
                company=company, client=client, is_deleted=False
            ).delete()

            valid_sites = {
                str(s.id): s
                for s in OperationalSite.objects.filter(company=company, crm_entity=client, is_deleted=False)
            }
            for g in groups_payload:
                g_name = (g.get('group_name') or '').strip()
                if not g_name:
                    continue
                g_mode_ovr = str(g.get('invoice_mode_override') or '').upper()
                if g_mode_ovr not in ('CHEQUE', 'CASH', ''):
                    g_mode_ovr = ''
                grp = ClientLocationGroup.objects.create(
                    company=company,
                    billing_config=cfg,
                    client=client,
                    group_name=g_name,
                    invoice_mode_override=g_mode_ovr,
                    is_active=True,
                )
                for sid in (g.get('site_ids') or []):
                    s_obj = valid_sites.get(str(sid))
                    if not s_obj:
                        continue
                    ClientLocationGroupMember.objects.create(
                        company=company,
                        group=grp,
                        site=s_obj,
                    )

        return Response(ClientBillingConfigurationSerializer(cfg).data, status=status.HTTP_200_OK)
