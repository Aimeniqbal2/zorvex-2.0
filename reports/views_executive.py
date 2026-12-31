import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal
from django.db.models import Sum, Count, Q, Avg
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated

from companies.models import Company
from operations.models import ServiceContract, OperationalSite, Deployment, DailyDutyPay, IncidentReport, TemporaryServiceRequest
from billing.models import ClientInvoice, ClientReceipt
from hrm.models import Employee, WorkforceAttendance
from purchasing.models import ProcurementDocument

EXECUTIVE_ROLES = {'owner', 'ceo', 'coo', 'company_admin', 'super_admin', 'admin'}

def is_executive_user(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    user_role = str(getattr(user, 'role', '')).lower()
    if user_role in EXECUTIVE_ROLES:
        return True
    crole = getattr(user, 'company_role', None)
    if crole:
        code = str(getattr(crole, 'code', '') or '').strip().lower()
        name = str(getattr(crole, 'name', '') or '').strip().lower()
        if code in EXECUTIVE_ROLES or name in {'ceo', 'coo', 'company admin', 'owner', 'super admin'}:
            return True
    return False


def resolve_company(request):
    co_id = request.headers.get('X-Company-ID') or request.query_params.get('company_id')
    if co_id:
        c = Company.objects.filter(id=co_id).first()
        if c:
            return c
    if getattr(request.user, 'company', None):
        return request.user.company
    if getattr(request.user, 'company_id', None):
        c = Company.objects.filter(id=request.user.company_id).first()
        if c:
            return c
    return Company.objects.first()


class ExecutiveCommandAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        if not is_executive_user(request.user):
            return Response(
                {"error": "Access Denied. The Executive Command & BI Cockpit is strictly restricted to Company Admin, Owner, and CEO roles."},
                status=status.HTTP_403_FORBIDDEN
            )

        company = resolve_company(request)
        if not company:
            return Response({"error": "No active company found for executive reporting."}, status=status.HTTP_404_NOT_FOUND)

        today = timezone.now().date()
        year_str = request.query_params.get('year')
        month_str = request.query_params.get('month')
        view_mode = request.query_params.get('view_mode', 'monthly').lower()  # 'monthly' or 'yearly'

        year = int(year_str) if year_str and year_str.isdigit() else today.year
        month = int(month_str) if month_str and month_str.isdigit() else today.month

        days_in_month = calendar.monthrange(year, month)[1]
        m_start = date(year, month, 1)
        m_end = date(year, month, days_in_month)

        # -------------------------------------------------------------
        # 1. Financial Intelligence (Invoicing, Duty Pay, Margins)
        # -------------------------------------------------------------
        inv_filter = Q(company=company, is_deleted=False)
        if view_mode == 'yearly':
            inv_filter &= Q(period_start__year=year)
            duty_filter = Q(company=company, duty_date__year=year, is_deleted=False)
        else:
            inv_filter &= Q(period_start__year=year, period_start__month=month)
            duty_filter = Q(company=company, duty_date__year=year, duty_date__month=month, is_deleted=False)

        invoices_qs = ClientInvoice.objects.filter(inv_filter)
        total_billed = invoices_qs.aggregate(s=Sum('grand_total'))['s'] or Decimal('0.00')
        total_collected = invoices_qs.aggregate(s=Sum('paid_amount'))['s'] or Decimal('0.00')
        accounts_receivable = max(Decimal('0.00'), total_billed - total_collected)

        # Duty Pay / Payroll
        duty_pays_qs = DailyDutyPay.objects.filter(duty_filter)
        total_guard_payroll = duty_pays_qs.aggregate(s=Sum('payable_amount'))['s'] or Decimal('0.00')

        # Overtime Breakdown
        ot_wages = duty_pays_qs.filter(
            attendance_status__in=['OVERTIME', 'OVERTIME_DOZING', 'WORKED_WEEKLY_OFF']
        ).aggregate(s=Sum('payable_amount'))['s'] or Decimal('0.00')
        reg_wages = max(Decimal('0.00'), total_guard_payroll - ot_wages)

        gross_operating_profit = total_billed - total_guard_payroll
        gross_profit_margin_pct = float((gross_operating_profit / total_billed * 100)) if total_billed > 0 else 0.0
        ot_ratio_pct = float((ot_wages / total_guard_payroll * 100)) if total_guard_payroll > 0 else 0.0

        # Prior Month Comparison for KPIs
        prev_month = 12 if month == 1 else month - 1
        prev_year = year - 1 if month == 1 else year
        prev_invoices = ClientInvoice.objects.filter(company=company, period_start__year=prev_year, period_start__month=prev_month, is_deleted=False)
        prev_billed = prev_invoices.aggregate(s=Sum('grand_total'))['s'] or Decimal('0.00')
        revenue_growth_pct = float(((total_billed - prev_billed) / prev_billed * 100)) if prev_billed > 0 else 0.0

        # -------------------------------------------------------------
        # 1b. Fast Costing Grid Contracted Monthly Sale (Single Source of Truth)
        #     Formula: total_sale + (strength * service_charges) + (strength * food_allowance)
        # -------------------------------------------------------------
        try:
            from security_crm.services.costing_totals import get_company_costing_monthly_sale_totals
            costing_totals = get_company_costing_monthly_sale_totals(company)
        except Exception:
            costing_totals = {
                'monthly_sale': 0.0,
                'base_sale': 0.0,
                'service_charges': 0.0,
                'food_allowance': 0.0,
                'strength': 0,
                'locations_count': 0,
            }

        # -------------------------------------------------------------
        # 2. Operations & Workforce Intelligence
        # -------------------------------------------------------------
        active_sites_count = OperationalSite.objects.filter(company=company, is_active=True, is_deleted=False).count()
        active_deployments_count = Deployment.objects.filter(company=company, status='ACTIVE', is_deleted=False).count()
        active_workforce_count = Employee.objects.filter(company=company, is_active=True, is_deleted=False).count()
        restricted_guards_count = Employee.objects.filter(company=company, is_active=True, is_restricted=True, is_deleted=False).count()

        # Hiring & Attrition
        new_hires_month = Employee.objects.filter(company=company, hire_date__year=year, hire_date__month=month, is_deleted=False).count()
        relieved_month = Employee.objects.filter(company=company, is_deleted=False).filter(
            Q(termination_date__year=year, termination_date__month=month) |
            Q(resignation_date__year=year, resignation_date__month=month)
        ).count()
        attrition_rate_pct = float((relieved_month / active_workforce_count * 100)) if active_workforce_count > 0 else 0.0

        # Fulfillment metric across sites
        sites_qs = OperationalSite.objects.filter(company=company, is_active=True, is_deleted=False).prefetch_related('deployments')
        total_required_headcount = 0
        total_deployed_headcount = 0
        for s in sites_qs:
            req = s.required_guards_count if hasattr(s, 'required_guards_count') and s.required_guards_count else 0
            if req == 0:
                req = s.deployments.filter(status='ACTIVE', is_deleted=False).count()
            dep = s.deployments.filter(status='ACTIVE', is_deleted=False).count()
            total_required_headcount += req
            total_deployed_headcount += dep

        fulfillment_rate_pct = float((total_deployed_headcount / total_required_headcount * 100)) if total_required_headcount > 0 else 100.0
        vacancies_count = max(0, total_required_headcount - total_deployed_headcount)

        # Incidents
        incident_count = IncidentReport.objects.filter(company=company, occurred_at__year=year, occurred_at__month=month, is_deleted=False).count()

        # -------------------------------------------------------------
        # 3. Contract & Client + Site Profitability Matrix (ALL Clients & Sites, Bulk Aggregated)
        # -------------------------------------------------------------
        inv_period_q = Q(company=company, period_start__year=year, is_deleted=False)
        duty_period_q = Q(company=company, duty_date__year=year, is_deleted=False)
        if view_mode != 'yearly':
            inv_period_q &= Q(period_start__month=month)
            duty_period_q &= Q(duty_date__month=month)

        billed_by_contract = {
            row['contract_id']: row['total'] or Decimal('0.00')
            for row in ClientInvoice.objects.filter(inv_period_q, contract_id__isnull=False)
            .values('contract_id').annotate(total=Sum('grand_total'))
        }
        collected_by_contract = {
            row['contract_id']: row['total'] or Decimal('0.00')
            for row in ClientInvoice.objects.filter(inv_period_q, contract_id__isnull=False)
            .values('contract_id').annotate(total=Sum('paid_amount'))
        }
        payroll_by_contract = {
            row['contract_id']: row['total'] or Decimal('0.00')
            for row in DailyDutyPay.objects.filter(duty_period_q, contract_id__isnull=False)
            .values('contract_id').annotate(total=Sum('payable_amount'))
        }
        guards_by_contract = {
            row['service_contract_id']: row['cnt']
            for row in Deployment.objects.filter(company=company, status='ACTIVE', is_deleted=False, service_contract_id__isnull=False)
            .values('service_contract_id').annotate(cnt=Count('id'))
        }
        sites_count_by_contract = {
            row['service_contracts__id']: row['cnt']
            for row in OperationalSite.objects.filter(company=company, is_active=True, is_deleted=False, service_contracts__isnull=False)
            .values('service_contracts__id').annotate(cnt=Count('id', distinct=True))
        }

        contracts_list = []
        contracts_qs = ServiceContract.objects.filter(company=company, is_deleted=False).select_related('crm_entity')
        for c in contracts_qs:
            c_billed = billed_by_contract.get(c.id, Decimal('0.00'))
            c_collected = collected_by_contract.get(c.id, Decimal('0.00'))
            c_payroll = payroll_by_contract.get(c.id, Decimal('0.00'))
            c_guards = guards_by_contract.get(c.id, 0)
            c_sites_cnt = sites_count_by_contract.get(c.id, 0)
            c_margin = c_billed - c_payroll
            c_margin_pct = float((c_margin / c_billed * 100)) if c_billed > 0 else 0.0

            if c_margin_pct >= 30.0:
                h_badge = 'HIGH_MARGIN'
            elif c_margin_pct >= 20.0:
                h_badge = 'HEALTHY'
            elif c_margin_pct > 0:
                h_badge = 'THIN_MARGIN'
            else:
                h_badge = 'LOSS_MAKING' if (c_billed > 0 or c_payroll > 0) else 'UNBILLED'

            client_name = c.crm_entity.name if c.crm_entity else (getattr(c.crm_entity, 'legal_name', None) or 'Direct Client')

            contracts_list.append({
                'contract_id': str(c.id),
                'contract_code': c.contract_code or 'CTR-UNASSIGNED',
                'client_id': str(c.crm_entity_id) if c.crm_entity_id else '',
                'client_name': client_name,
                'status': c.status,
                'sites_count': c_sites_cnt,
                'deployed_guards': c_guards,
                'billed_amount': float(c_billed),
                'collected_amount': float(c_collected),
                'payroll_cost': float(c_payroll),
                'gross_profit': float(c_margin),
                'margin_pct': round(c_margin_pct, 1),
                'health_badge': h_badge
            })

        contracts_list.sort(key=lambda x: (x['billed_amount'], x['payroll_cost'], x['deployed_guards']), reverse=True)

        # Site / Location-level Profitability (ALL active operational sites)
        from billing.models import ClientInvoiceLine
        billed_by_site = {
            row['site_id']: row['total'] or Decimal('0.00')
            for row in ClientInvoiceLine.objects.filter(
                invoice__company=company,
                invoice__is_deleted=False,
                site_id__isnull=False,
                **({'invoice__period_start__year': year} if view_mode == 'yearly' else {'invoice__period_start__year': year, 'invoice__period_start__month': month})
            ).values('site_id').annotate(total=Sum('total_amount'))
        }
        payroll_by_site = {
            row['site_id']: row['total'] or Decimal('0.00')
            for row in DailyDutyPay.objects.filter(duty_period_q, site_id__isnull=False)
            .values('site_id').annotate(total=Sum('payable_amount'))
        }
        guards_by_site = {
            row['site_id']: row['cnt']
            for row in Deployment.objects.filter(company=company, status='ACTIVE', is_deleted=False, site_id__isnull=False)
            .values('site_id').annotate(cnt=Count('id'))
        }
        site_profitability = []
        for s in OperationalSite.objects.filter(company=company, is_deleted=False).select_related('crm_entity'):
            s_billed = billed_by_site.get(s.id, Decimal('0.00'))
            s_payroll = payroll_by_site.get(s.id, Decimal('0.00'))
            s_guards = guards_by_site.get(s.id, 0)
            s_margin = s_billed - s_payroll
            s_margin_pct = float((s_margin / s_billed * 100)) if s_billed > 0 else 0.0
            site_profitability.append({
                'site_id': str(s.id),
                'site_name': s.name,
                'client_name': s.crm_entity.name if s.crm_entity else 'Direct Client',
                'is_active': s.is_active,
                'deployed_guards': s_guards,
                'billed_amount': float(s_billed),
                'payroll_cost': float(s_payroll),
                'gross_profit': float(s_margin),
                'margin_pct': round(s_margin_pct, 1),
            })
        site_profitability.sort(key=lambda x: (x['billed_amount'], x['payroll_cost'], x['deployed_guards']), reverse=True)

        # Restricted Guards & Duty Verification Details for Workforce & Ops tab
        restricted_qs = Employee.objects.filter(
            company=company, is_active=True, is_restricted=True, is_deleted=False
        ).select_related('designation', 'department').order_by('first_name', 'last_name')[:100]
        restricted_guards_list = [
            {
                'id': str(e.id),
                'employee_code': e.previous_employee_code or e.employee_code or '',
                'full_name': f"{e.first_name} {e.last_name or ''}".strip(),
                'designation': e.designation.name if e.designation else '',
                'department': e.department.name if e.department else '',
                'status': e.employment_status,
            }
            for e in restricted_qs
        ]

        duty_counts = duty_pays_qs.values('attendance_status').annotate(cnt=Count('id'), total=Sum('payable_amount'))
        duty_verification_summary = {
            'total_records': sum(r['cnt'] for r in duty_counts),
            'by_status': [
                {
                    'status': r['attendance_status'],
                    'count': r['cnt'],
                    'amount': float(r['total'] or 0),
                }
                for r in duty_counts
            ],
            'regular_wages': float(reg_wages),
            'overtime_wages': float(ot_wages),
        }

        # -------------------------------------------------------------
        # 4. 12-Month Historical Trajectory
        # -------------------------------------------------------------
        trajectory_12m = []
        for offset in range(11, -1, -1):
            target_date = m_start - timedelta(days=offset * 30)
            t_year = target_date.year
            t_month = target_date.month
            m_name = calendar.month_abbr[t_month]
            label = f"{m_name} {str(t_year)[-2:]}"

            t_billed = ClientInvoice.objects.filter(
                company=company, period_start__year=t_year, period_start__month=t_month, is_deleted=False
            ).aggregate(s=Sum('grand_total'))['s'] or Decimal('0.00')

            t_payroll = DailyDutyPay.objects.filter(
                company=company, duty_date__year=t_year, duty_date__month=t_month, is_deleted=False
            ).aggregate(s=Sum('payable_amount'))['s'] or Decimal('0.00')

            t_margin = t_billed - t_payroll
            t_margin_pct = float((t_margin / t_billed * 100)) if t_billed > 0 else 0.0

            trajectory_12m.append({
                'month_label': label,
                'year': t_year,
                'month': t_month,
                'billed': float(t_billed),
                'payroll': float(t_payroll),
                'gross_margin': float(t_margin),
                'margin_pct': round(t_margin_pct, 1),
            })

        # -------------------------------------------------------------
        # 5. Unified Executive Approvals Queue
        # -------------------------------------------------------------
        approvals_queue = []
        # A. Procurement Orders
        pos = ProcurementDocument.objects.filter(
            company=company, status__in=['SUBMITTED', 'PENDING_APPROVAL', 'DRAFT'], is_deleted=False
        ).select_related('vendor', 'created_by')[:10]
        for po in pos:
            v_name = po.vendor.name if po.vendor else 'Direct Vendor'
            req_by = f"{po.created_by.first_name} {po.created_by.last_name or ''}".strip() if po.created_by else 'Procurement Officer'
            approvals_queue.append({
                'id': str(po.id),
                'category': 'PROCUREMENT',
                'category_label': 'Vendor Purchase Order',
                'icon': 'bx-cart-alt',
                'reference_number': po.number or po.reference_number or 'PO-PENDING',
                'title': f"Purchase Order: {v_name}",
                'amount': float(po.total_amount or 0),
                'requested_by': req_by,
                'date': po.document_date.strftime('%Y-%m-%d') if po.document_date else po.created_at.strftime('%Y-%m-%d'),
                'status': po.status,
                'urgency': 'HIGH' if (po.total_amount or 0) > 100000 else 'NORMAL',
                'description': f"PO awaiting CEO sign-off for {v_name}."
            })

        # Temporary Service Orders do not require CEO approval — removed from executive queue.

        # C. HR Leave Requests sent to CEO for Approval
        from hrm.models import LeaveRequest, LeaveRequestStatus
        from hrm.services.indirect_staff_service import IndirectStaffService
        pending_leaves = LeaveRequest.objects.filter(
            company=company, send_to_ceo=True, status=LeaveRequestStatus.PENDING, is_deleted=False
        ).select_related('employee', 'leave_type').order_by('-created_at')[:20]
        for lr in pending_leaves:
            emp_name = f"{lr.employee.first_name} {lr.employee.last_name}".strip() if lr.employee else 'Staff'
            quota = IndirectStaffService.sync_used_leaves_for_year(company, lr.employee, lr.start_date.year) if lr.employee else None
            rem_txt = f" • Remaining Balance: {int(quota.remaining_leaves)}/{int(quota.annual_allotment)} days" if quota else ''
            approvals_queue.append({
                'id': str(lr.id),
                'category': 'LEAVE_REQUEST',
                'category_label': 'Staff Leave Request',
                'icon': 'bx-calendar-check',
                'reference_number': f"{lr.start_date} → {lr.end_date}",
                'title': f"Leave Request: {emp_name} ({int(lr.requested_days)} Day{'s' if lr.requested_days != 1 else ''})",
                'amount': float(lr.requested_days or 0),
                'requested_by': 'HR Department',
                'date': lr.start_date.strftime('%Y-%m-%d'),
                'status': lr.status,
                'urgency': 'NORMAL',
                'description': f"{lr.leave_type.name if lr.leave_type else 'Leave'}: {lr.reason or 'No reason specified'}{rem_txt}"
            })

        # -------------------------------------------------------------
        # 6. Strategic Business Diagnostics & AI Growth Engine
        # -------------------------------------------------------------
        growth_recommendations = []

        # Rec 1: Overtime Leakage Elimination
        if ot_wages > Decimal('30000.00') or ot_ratio_pct > 10.0:
            potential_savings = float(ot_wages * Decimal('0.40'))
            growth_recommendations.append({
                'id': 'rec_ot_leakage',
                'pillar': 'COST_EFFICIENCY',
                'priority': 'HIGH',
                'title': 'Eliminate Overtime Shift Leakage & Deploy Relievers',
                'impact_headline': f"Unlock ~Rs {potential_savings:,.0f}/mo in recurring payroll savings",
                'estimated_impact_amount': potential_savings,
                'diagnostic': f"Overtime & dozing OT shifts accounted for {ot_ratio_pct:.1f}% of total guard payroll (Rs {float(ot_wages):,.0f}) in {calendar.month_name[month]}. Chronic OT indicates permanent post vacancies.",
                'recommended_action': "Recruit 3 dedicated permanent relief guards to replace costly overtime hours. This immediately cuts payroll costs while boosting guard alertness and client satisfaction.",
                'badge': 'High Financial Impact'
            })

        # Rec 2: Low-Margin Contract Escalation
        thin_margin_contracts = [c for c in contracts_list if c['margin_pct'] < 20.0 and c['billed_amount'] > 0]
        if thin_margin_contracts:
            uplift_estimate = sum(c['billed_amount'] * 0.15 for c in thin_margin_contracts)
            growth_recommendations.append({
                'id': 'rec_margin_escalation',
                'pillar': 'REVENUE_OPTIMIZATION',
                'priority': 'HIGH',
                'title': f'Renegotiate {len(thin_margin_contracts)} Sub-20% Margin Contracts',
                'impact_headline': f"Estimated +Rs {uplift_estimate:,.0f}/mo net margin expansion",
                'estimated_impact_amount': uplift_estimate,
                'diagnostic': f"{len(thin_margin_contracts)} client contracts are operating at under 20% gross margin. Example: {thin_margin_contracts[0]['client_name']} ({thin_margin_contracts[0]['margin_pct']}% margin).",
                'recommended_action': "Initiate annual contract price escalation clauses citing minimum wage revisions, inflation, and increased uniform/weapon overheads.",
                'badge': 'Strategic Margin Growth'
            })

        # Rec 3: Receivables & DSO Acceleration
        if accounts_receivable > Decimal('50000.00'):
            growth_recommendations.append({
                'id': 'rec_cash_recovery',
                'pillar': 'WORKING_CAPITAL',
                'priority': 'CRITICAL' if accounts_receivable > 300000 else 'NORMAL',
                'title': 'Accelerate Overdue Client Invoices Collection',
                'impact_headline': f"Recover Rs {float(accounts_receivable):,.0f} tied in uncollected billings",
                'estimated_impact_amount': float(accounts_receivable),
                'diagnostic': f"Rs {float(accounts_receivable):,.0f} remains uncollected for billed services in {calendar.month_name[month]} (Collection Rate: {float((total_collected/total_billed*100) if total_billed>0 else 0):.1f}%).",
                'recommended_action': "Send automated executive statement of accounts with payment receipts reconciliation. Offer a 2% prompt-payment discount for settlement within 5 banking days.",
                'badge': 'Cash Flow Runway'
            })

        # Rec 4: Revenue Per Guard (RPG) Optimization
        rpg = float(total_billed / active_workforce_count) if active_workforce_count > 0 else 0.0
        rpg_target = 55000.0
        if rpg < rpg_target:
            rpg_gap = (rpg_target - rpg) * active_workforce_count
            growth_recommendations.append({
                'id': 'rec_rpg_benchmark',
                'pillar': 'PRODUCTIVITY',
                'priority': 'MEDIUM',
                'title': 'Boost Revenue Per Guard (RPG) to Industry Benchmark',
                'impact_headline': f"Potential +Rs {rpg_gap:,.0f}/mo by expanding specialized security services",
                'estimated_impact_amount': rpg_gap,
                'diagnostic': f"Average revenue generated per active guard is Rs {rpg:,.0f}/mo vs Pakistan security industry premium benchmark of Rs {rpg_target:,.0f}/mo.",
                'recommended_action': "Upsell corporate clients on Armed Guards, CCTV surveillance operators, and Event Quick Response (QRF) teams which command 35-50% higher billing rates.",
                'badge': 'Workforce Monetization'
            })

        # Rec 5: Client Concentration Safeguard
        if contracts_list:
            top_contract = contracts_list[0]
            top_share = (top_contract['billed_amount'] / float(total_billed) * 100) if total_billed > 0 else 0.0
            if top_share > 35.0:
                growth_recommendations.append({
                    'id': 'rec_client_concentration',
                    'pillar': 'RISK_MANAGEMENT',
                    'priority': 'HIGH',
                    'title': 'Hedge Client Concentration Vulnerability',
                    'impact_headline': f"{top_contract['client_name']} accounts for {top_share:.1f}% of company revenue",
                    'estimated_impact_amount': 0.0,
                    'diagnostic': f"Over-reliance on {top_contract['client_name']} represents strategic revenue fragility if contract terms or tender renewals change.",
                    'recommended_action': "Direct business development team to target banking sector, multinational headquarters, and high-margin industrial warehousing clients to diversify revenue bases.",
                    'badge': 'Risk Mitigation'
                })

        # -------------------------------------------------------------
        # 7. Strategic Health Index (0 - 100)
        # -------------------------------------------------------------
        fin_health = min(100, max(20, int(gross_profit_margin_pct * 2.5)))
        ops_health = min(100, max(30, int(fulfillment_rate_pct)))
        cash_health = min(100, max(20, int((float(total_collected) / float(total_billed) * 100) if total_billed > 0 else 80)))
        retention_health = min(100, max(30, int(100 - (attrition_rate_pct * 5))))
        overall_health = int((fin_health * 0.35) + (ops_health * 0.25) + (cash_health * 0.25) + (retention_health * 0.15))

        # -------------------------------------------------------------
        # 8. Enterprise Blacklist Governance Summary & List
        # -------------------------------------------------------------
        from hrm.models import BlacklistedIndividual
        from hrm.serializers import BlacklistedIndividualSerializer
        from hrm.views import is_ceo_coo_or_admin

        bl_qs = BlacklistedIndividual.objects.filter(
            company=company, is_deleted=False
        ).select_related('employee', 'employee__designation', 'employee__department', 'blacklisted_by', 'removed_by').order_by('-is_active_blacklist', '-blacklisted_at')
        bl_active_count = bl_qs.filter(is_active_blacklist=True).count()
        bl_delisted_count = bl_qs.filter(is_active_blacklist=False).count()
        blacklisted_employees = BlacklistedIndividualSerializer(bl_qs[:300], many=True).data

        return Response({
            'company_profile': {
                'id': str(company.id),
                'name': company.name,
                'business_type': company.business_type or 'security',
                'currency': 'PKR',
                'active_period': {
                    'year': year,
                    'month': month,
                    'month_name': calendar.month_name[month],
                    'days_in_month': days_in_month,
                    'view_mode': view_mode
                }
            },
            'strategic_health': {
                'overall_score': overall_health,
                'status': 'EXCELLENT' if overall_health >= 85 else 'STRONG' if overall_health >= 70 else 'MODERATE' if overall_health >= 50 else 'VULNERABLE',
                'financial_health': fin_health,
                'operational_health': ops_health,
                'cash_flow_health': cash_health,
                'retention_health': retention_health
            },
            'kpis': {
                'total_billed_revenue': float(total_billed),
                'total_collected_revenue': float(total_collected),
                'accounts_receivable': float(accounts_receivable),
                'total_guard_payroll': float(total_guard_payroll),
                'gross_operating_profit': float(gross_operating_profit),
                'gross_profit_margin_pct': round(gross_profit_margin_pct, 1),
                'revenue_growth_pct': round(revenue_growth_pct, 1),
                'active_workforce_count': active_workforce_count,
                'restricted_guards_count': restricted_guards_count,
                'active_deployments_count': active_deployments_count,
                'active_sites_count': active_sites_count,
                'fulfillment_rate_pct': round(fulfillment_rate_pct, 1),
                'vacancies_count': vacancies_count,
                'overtime_cost': float(ot_wages),
                'overtime_ratio_pct': round(ot_ratio_pct, 1),
                'incident_count': incident_count,
                'pending_approvals_count': len(approvals_queue),
                'revenue_per_guard': round(rpg, 0),
                'costing_monthly_sale': costing_totals['monthly_sale'],
                'costing_base_sale': costing_totals['base_sale'],
                'costing_service_charges': costing_totals['service_charges'],
                'costing_food_allowance': costing_totals['food_allowance'],
                'costing_strength': costing_totals['strength'],
            },
            'growth_advisor': growth_recommendations,
            'contracts_profitability': contracts_list,
            'site_profitability': site_profitability,
            'restricted_guards_list': restricted_guards_list,
            'duty_verification_summary': duty_verification_summary,
            'trajectory_12m': trajectory_12m,
            'approvals_queue': approvals_queue,
            'blacklisted_employees': blacklisted_employees,
            'blacklist_summary': {
                'active_count': bl_active_count,
                'delisted_count': bl_delisted_count,
                'can_manage_blacklist': is_ceo_coo_or_admin(request.user),
            },
        })


class ExecutiveApprovalActionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not is_executive_user(request.user):
            return Response(
                {"error": "Unauthorized. Only CEO or Company Admin can execute executive approvals."},
                status=status.HTTP_403_FORBIDDEN
            )

        company = resolve_company(request)
        item_id = request.data.get('item_id')
        category = request.data.get('category')  # 'PROCUREMENT' or 'TEMPORARY_SERVICE'
        action = str(request.data.get('action', 'APPROVE')).upper()  # 'APPROVE' or 'REJECT'
        notes = request.data.get('notes', '')

        if not item_id or not category:
            return Response({"error": "item_id and category are required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            if category == 'PROCUREMENT':
                po = ProcurementDocument.objects.filter(id=item_id, company=company).first()
                if not po:
                    return Response({"error": "Purchase order not found."}, status=status.HTTP_404_NOT_FOUND)
                if action == 'APPROVE':
                    po.status = 'APPROVED'
                    po.approved_by = request.user
                    po.approved_at = timezone.now()
                    po.approval_notes = notes or 'Approved by CEO via Executive Command Cockpit'
                else:
                    po.status = 'REJECTED'
                    po.rejection_reason = notes or 'Rejected by CEO'
                po.save()
                return Response({
                    "status": "success",
                    "message": f"Procurement Order {po.number or po.reference_number} successfully {po.status.lower()}."
                })

            elif category == 'TEMPORARY_SERVICE':
                ts = TemporaryServiceRequest.objects.filter(id=item_id, company=company).first()
                if not ts:
                    return Response({"error": "Temporary service request not found."}, status=status.HTTP_404_NOT_FOUND)
                if action == 'APPROVE':
                    ts.status = 'APPROVED'
                else:
                    ts.status = 'CANCELLED'
                ts.save()
                return Response({
                    "status": "success",
                    "message": f"Temporary Service {ts.reference_number} successfully {ts.status.lower()}."
                })

            elif category == 'LEAVE_REQUEST':
                from hrm.models import LeaveRequest, LeaveRequestStatus
                lr = LeaveRequest.objects.select_related('employee').filter(
                    id=item_id, company=company, is_deleted=False
                ).first()
                if not lr:
                    return Response({"error": "Leave request not found."}, status=status.HTTP_404_NOT_FOUND)
                emp_name = f"{lr.employee.first_name} {lr.employee.last_name}".strip() if lr.employee else 'Employee'
                if action == 'APPROVE':
                    lr.status = LeaveRequestStatus.APPROVED
                    lr.approved_by = request.user
                    lr.approved_at = timezone.now()
                else:
                    lr.status = LeaveRequestStatus.REJECTED
                    lr.rejection_reason = notes or 'Rejected by CEO via Executive Command'
                lr.save(update_fields=['status', 'approved_by', 'approved_at', 'rejection_reason', 'updated_at'])
                return Response({
                    "status": "success",
                    "message": f"Leave Request for {emp_name} ({lr.start_date} to {lr.end_date}) {lr.status.lower()} by CEO."
                })

            elif category == 'BLACKLIST_DELIST':
                from hrm.views import is_ceo_coo_or_admin
                from hrm.models import BlacklistedIndividual
                from hrm.services.lifecycle_service import LifecycleService
                if not is_ceo_coo_or_admin(request.user):
                    return Response(
                        {"error": "Access denied. Only CEO, COO, or Admin can delist blacklisted individuals."},
                        status=status.HTTP_403_FORBIDDEN
                    )
                bl = BlacklistedIndividual.objects.filter(id=item_id, company=company, is_deleted=False).first()
                if not bl:
                    return Response({"error": "Blacklist entry not found."}, status=status.HTTP_404_NOT_FOUND)
                reason = (notes or request.data.get('removal_reason') or '').strip()
                if not reason:
                    return Response({"error": "A detailed reason for delisting is required."}, status=status.HTTP_400_BAD_REQUEST)
                LifecycleService.delist_from_blacklist(bl, user=request.user, removal_reason=reason)
                return Response({
                    "status": "success",
                    "message": f"'{bl.full_name}' has been delisted from the Blacklist and is now eligible for rehire."
                })

            else:
                return Response({"error": f"Unsupported category '{category}'."}, status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return Response({"error": f"Failed executing approval: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
