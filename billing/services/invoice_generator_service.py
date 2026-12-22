"""
Invoice Generator & Client Invoice Dispatch Service for Phase S-4B.

Handles:
1. Generation of ClientInvoice and snapshot ClientInvoiceLine items from an APPROVED BillingSheet.
2. Status transitions (DRAFT -> ISSUED -> SENT).
3. Outbound email dispatch with HTML invoice rendering via universal communications engine.
4. Rendering rich invoice context (branding, company profile, NTN/STRN, bank settlement details).
"""
import html as html_escape
import logging
import re
from decimal import Decimal
from datetime import date, timedelta
from typing import Dict, Any, Optional

from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from billing.models import (
    BillingSheet,
    BillingSheetStatus,
    ClientInvoice,
    ClientInvoiceLine,
    ClientInvoiceStatus,
    RecoveryStatus,
)
from billing.services.invoice_template_service import (
    amount_to_words_pkr,
    get_invoice_templates,
)
from communications.services import EmailDeliveryService
from communications.models import SenderIdentity, OutboundEmail
from finance.models import SecurityFinanceConfiguration

logger = logging.getLogger(__name__)


class InvoiceGeneratorService:
    """
    Authoritative service for generating and issuing Client Invoices from approved Billing Sheets.
    """

    @classmethod
    @transaction.atomic
    def generate_client_invoice_from_sheet(
        cls,
        billing_sheet: BillingSheet,
        user=None,
        invoice_date: Optional[date] = None,
        due_date: Optional[date] = None,
        payment_terms: str = "Net 30",
        notes: str = "",
    ) -> ClientInvoice:
        """
        Generates an immutable ClientInvoice from an APPROVED BillingSheet.
        Transitions BillingSheet to INVOICED.
        Snapshots all active billing sheet lines to ClientInvoiceLine records.
        """
        if billing_sheet.status != BillingSheetStatus.APPROVED:
            raise ValidationError(
                f"Cannot generate invoice from Billing Sheet '{billing_sheet.sheet_number}'. "
                f"Status must be APPROVED, current status is {billing_sheet.status}."
            )

        if hasattr(billing_sheet, 'invoice') and billing_sheet.invoice is not None:
            raise ValidationError(
                f"Billing Sheet '{billing_sheet.sheet_number}' is already linked to Invoice '{billing_sheet.invoice.invoice_number}'."
            )

        inv_date = invoice_date or timezone.now().date()
        if not due_date:
            due_date = inv_date + timedelta(days=30)

        invoice_number = ClientInvoice.generate_next_invoice_number(billing_sheet.company)

        # Create ClientInvoice
        invoice = ClientInvoice.objects.create(
            company=billing_sheet.company,
            invoice_number=invoice_number,
            client=billing_sheet.client,
            contract=billing_sheet.contract,
            billing_sheet=billing_sheet,
            invoice_date=inv_date,
            due_date=due_date,
            billing_month=billing_sheet.billing_month,
            period_start=billing_sheet.period_start,
            period_end=billing_sheet.period_end,
            currency=billing_sheet.currency,
            payment_terms=payment_terms or "Net 30",
            subtotal=billing_sheet.subtotal,
            tax_amount=billing_sheet.tax_amount,
            grand_total=billing_sheet.total_amount,
            paid_amount=Decimal('0.00'),
            status=ClientInvoiceStatus.DRAFT,
            notes=notes or f"Generated from Billing Sheet {billing_sheet.sheet_number}",
            terms_and_conditions="Payment is due within the specified payment terms. Direct wire or cross-cheque payable to company account.",
            issued_by=user,
        )

        # Snapshot all lines
        sheet_lines = billing_sheet.lines.filter(is_deleted=False).order_by('id')
        invoice_lines = []
        for line in sheet_lines:
            invoice_lines.append(
                ClientInvoiceLine(
                    company=billing_sheet.company,
                    invoice=invoice,
                    billing_sheet_line=line,
                    site=line.site,
                    line_type=line.line_type,
                    description=line.description,
                    designation=line.designation,
                    quantity=line.billable_quantity,
                    unit_rate=line.unit_rate,
                    line_subtotal=line.line_subtotal,
                    tax_rate=line.tax_rate,
                    tax_amount=line.tax_amount,
                    total_amount=line.total_amount,
                    profit_center=line.profit_center,
                    cost_center=line.cost_center,
                )
            )

        ClientInvoiceLine.objects.bulk_create(invoice_lines)

        # Transition BillingSheet status to INVOICED
        billing_sheet.status = BillingSheetStatus.INVOICED
        billing_sheet.save(update_fields=['status', 'updated_at'])

        logger.info("Generated ClientInvoice %s from BillingSheet %s", invoice.invoice_number, billing_sheet.sheet_number)
        return invoice

    @classmethod
    @transaction.atomic
    def issue_client_invoice(cls, invoice: ClientInvoice, user=None) -> ClientInvoice:
        """
        Transitions ClientInvoice from DRAFT to ISSUED.
        """
        if invoice.status != ClientInvoiceStatus.DRAFT:
            raise ValidationError(
                f"Invoice '{invoice.invoice_number}' cannot be issued because its status is {invoice.status}."
            )

        invoice.status = ClientInvoiceStatus.ISSUED
        invoice.issued_at = timezone.now()
        invoice.issued_by = user
        invoice.save(update_fields=['status', 'issued_at', 'issued_by', 'updated_at'])

        logger.info("Issued ClientInvoice %s by %s", invoice.invoice_number, user)
        return invoice

    @classmethod
    @transaction.atomic
    def revert_invoice_to_draft(cls, invoice: ClientInvoice, user=None) -> ClientInvoice:
        """
        Reverses an ISSUED or SENT unpaid ClientInvoice back to DRAFT, removing it
        from AR Recovery worklists and clearing issue/dispatch metadata.
        """
        if invoice.status == ClientInvoiceStatus.DRAFT:
            raise ValidationError(
                f"Invoice '{invoice.invoice_number}' is already in DRAFT status."
            )
        if invoice.status not in [ClientInvoiceStatus.ISSUED, ClientInvoiceStatus.SENT]:
            raise ValidationError(
                f"Cannot revert invoice '{invoice.invoice_number}' to Draft because its status is {invoice.status}."
            )
        if Decimal(str(invoice.paid_amount or 0)) > Decimal('0.00'):
            raise ValidationError(
                f"Cannot revert invoice '{invoice.invoice_number}' because payments totaling {invoice.paid_amount} have been recorded. Reverse receipts first."
            )
        if invoice.receipt_allocations.filter(
            is_deleted=False,
            receipt__is_deleted=False,
        ).exclude(receipt__status='REVERSED').exists():
            raise ValidationError(
                f"Cannot revert invoice '{invoice.invoice_number}' because receipt allocations exist. Reverse the client receipt first."
            )

        invoice.status = ClientInvoiceStatus.DRAFT
        invoice.recovery_status = RecoveryStatus.NOT_DUE
        invoice.issued_at = None
        invoice.issued_by = None
        invoice.sent_at = None
        invoice.sent_by = None
        invoice.save(
            update_fields=[
                'status',
                'recovery_status',
                'issued_at',
                'issued_by',
                'sent_at',
                'sent_by',
                'updated_at',
            ]
        )

        logger.info("Reverted ClientInvoice %s back to DRAFT by %s", invoice.invoice_number, user)
        return invoice

    @classmethod
    def render_invoice_context(cls, invoice: ClientInvoice) -> Dict[str, Any]:
        """
        Prepares rich multi-tenant data dictionary for PDF/Print preview, email rendering,
        supporting both CASH ('INVOICE') and CHEQUE ('SALES TAX INVOICE') formats.
        """
        company = invoice.company
        client = invoice.client
        contract = invoice.contract
        sheet = invoice.billing_sheet

        templates_bundle = get_invoice_templates(company)
        branding = templates_bundle['company_defaults']

        sec_cfg = SecurityFinanceConfiguration.objects.filter(company=company, is_deleted=False).first()

        lines = list(
            invoice.lines.filter(is_deleted=False)
            .select_related('site', 'designation')
            .order_by('site_id', 'id')
        )

        # Resolve template format flag from notes ([FMT:CASH] | [FMT:CHEQUE]), fallback by tax amount
        fmt_match = re.search(r'\[FMT:(CASH|CHEQUE)\]', invoice.notes or '', re.IGNORECASE)
        if fmt_match:
            template_mode = fmt_match.group(1).upper()
        else:
            template_mode = 'CHEQUE' if Decimal(str(invoice.tax_amount or 0)) > Decimal('0.00') else 'CASH'

        calc_match = re.search(r'\[MODE:(CONTRACT_RATE|ATTENDANCE_RATE)\]', invoice.notes or '', re.IGNORECASE)
        calculation_mode = calc_match.group(1).upper() if calc_match else 'CONTRACT_RATE'

        # Strip internal tracking tags for clean customer-facing notes
        clean_notes = re.sub(r'\[(?:MODE|SITE|TSR|FMT):[^\]]+\]', '', invoice.notes or '').strip()

        # Resolve client address, contact & tax number cleanly from CRMEntity + CRMAddress/CRMContact
        client_address = ''
        client_contact_person = ''
        client_email = ''
        client_phone = ''
        if client:
            try:
                addr_obj = (
                    client.addresses.filter(is_deleted=False, address_type='Billing').order_by('-is_default').first()
                    or client.addresses.filter(is_deleted=False).order_by('-is_default').first()
                )
                if addr_obj:
                    parts = [addr_obj.line1, addr_obj.line2, addr_obj.city, addr_obj.state]
                    client_address = ', '.join([p for p in parts if p])
            except Exception:
                client_address = ''
            try:
                contact_obj = client.contacts.filter(is_deleted=False).order_by('-is_primary', 'id').first()
                if contact_obj:
                    client_contact_person = f"{contact_obj.first_name} {contact_obj.last_name}".strip()
                    client_email = contact_obj.email or ''
                    client_phone = contact_obj.phone or contact_obj.mobile or ''
            except Exception:
                pass

        # Group lines by site & collect flat serialized lines
        site_breakdown = {}
        flat_lines = []
        primary_site = None
        total_guard_qty = Decimal('0.00')

        for line in lines:
            if line.site and not primary_site:
                primary_site = line.site
            site_name = line.site.name if line.site else "Contract General Services"
            site_code = str(line.site.id)[:8] if line.site else "GEN"
            if site_name not in site_breakdown:
                site_breakdown[site_name] = {
                    'site_code': site_code,
                    'site_name': site_name,
                    'lines': [],
                    'site_subtotal': Decimal('0.00'),
                    'site_tax': Decimal('0.00'),
                    'site_total': Decimal('0.00'),
                }
            clean_desc = re.sub(r'\s*\(CRM Rate[^)]*\)', '', line.description or '').strip()
            line_dict = {
                'id': str(line.id),
                'line_type': line.line_type,
                'line_type_display': line.line_type.replace('_', ' ').title() if line.line_type else 'Security Service',
                'description': clean_desc,
                'site_name': site_name,
                'designation': line.designation.name if line.designation else None,
                'billing_unit': 'MONTHLY',
                'quantity': float(line.quantity),
                'unit_price': float(line.unit_rate),
                'unit_rate': float(line.unit_rate),
                'line_subtotal': float(line.line_subtotal),
                'subtotal': float(line.line_subtotal),
                'tax_rate': float(line.tax_rate),
                'tax_amount': float(line.tax_amount),
                'total_amount': float(line.total_amount),
            }
            flat_lines.append(line_dict)
            site_breakdown[site_name]['lines'].append(line_dict)
            site_breakdown[site_name]['site_subtotal'] += line.line_subtotal
            site_breakdown[site_name]['site_tax'] += line.tax_amount
            site_breakdown[site_name]['site_total'] += line.total_amount
            if str(line.line_type or '').upper() not in ('SERVICE_CHARGES', 'FOOD_ALLOWANCE', 'ALLOWANCE', 'EQUIPMENT_RENTAL'):
                total_guard_qty += Decimal(str(line.quantity or 0))

        # Check site tag in notes if line.site wasn't linked
        if not primary_site:
            m_site = re.search(r'\[SITE:([^\]]+)\]', invoice.notes or '')
            if m_site:
                try:
                    from operations.models import OperationalSite
                    primary_site = OperationalSite.objects.filter(id=m_site.group(1), company=company).first()
                except Exception:
                    primary_site = None

        # Lookup CRM ProposalVersion details for Service Charges & Sales Tax breakdown
        sc_per_guard = Decimal('0.00')
        total_service_charges = Decimal('0.00')
        sales_tax_basis = 'MANUAL'
        nominal_tax_rate = Decimal('0.00')
        prop_ver = None

        # Check if this invoice is for Temporary Security Services
        is_temporary_service = False
        m_tsr = re.search(r'\[TSR:([^\]]+)\]', invoice.notes or '')
        if m_tsr:
            is_temporary_service = True
        elif any(getattr(l, 'line_type', None) == 'TEMPORARY_SERVICE' for l in lines):
            is_temporary_service = True
        elif invoice.contract is None and (
            'temporary' in (invoice.notes or '').lower() or
            'temporary' in (getattr(client, 'name', '') or '').lower()
        ):
            is_temporary_service = True

        ts_obj = None
        if is_temporary_service:
            try:
                from operations.models import TemporaryServiceRequest
                if m_tsr:
                    ts_obj = TemporaryServiceRequest.objects.filter(id=m_tsr.group(1), company=company).first()
                if not ts_obj and client:
                    ts_obj = TemporaryServiceRequest.objects.filter(company=company, crm_entity=client).order_by('-created_at').first()
            except Exception:
                ts_obj = None

        # Calculate exact Invoice Period display string
        period_display = ""
        if is_temporary_service:
            if ts_obj and ts_obj.start_datetime:
                ts_start = ts_obj.start_datetime.date()
                ts_end = ts_obj.end_datetime.date() if ts_obj.end_datetime else ts_start
                # Sync invoice period in database if it was previously set to full month
                if invoice.period_start != ts_start or invoice.period_end != ts_end:
                    invoice.period_start = ts_start
                    invoice.period_end = ts_end
                    try:
                        invoice.save(update_fields=['period_start', 'period_end'])
                    except Exception:
                        pass
                if ts_start == ts_end:
                    period_display = f"From {ts_start.strftime('%B %d, %Y')}"
                else:
                    period_display = f"From {ts_start.strftime('%B %d, %Y')} To {ts_end.strftime('%B %d, %Y')}"
            elif invoice.period_start and invoice.period_end:
                if invoice.period_start == invoice.period_end:
                    period_display = f"From {invoice.period_start.strftime('%B %d, %Y')}"
                else:
                    period_display = f"From {invoice.period_start.strftime('%B %d, %Y')} To {invoice.period_end.strftime('%B %d, %Y')}"
        elif invoice.period_start and invoice.period_end:
            if invoice.period_start == invoice.period_end:
                period_display = f"From {invoice.period_start.strftime('%B %d, %Y')}"
            else:
                period_display = f"From {invoice.period_start.strftime('%B %d, %Y')} To {invoice.period_end.strftime('%B %d, %Y')}"

        # 1. Expand Temporary Service lines into individual staff designations
        if is_temporary_service:
            from collections import defaultdict
            clean_venue = re.sub(r'--\s*temporary service.*$', '', ts_obj.site_name or (ts_obj.operational_site.name if (ts_obj and ts_obj.operational_site) else (ts_obj.title if ts_obj else '')), flags=re.IGNORECASE).strip()
            if not clean_venue and client:
                clean_venue = re.sub(r'--\s*temporary service.*$', '', client.name, flags=re.IGNORECASE).strip()

            has_single_generic_line = (
                len(flat_lines) <= 1 or
                any('Temporary Security:' in (l.get('description') or '') for l in flat_lines) or
                any('-- temporary service' in (l.get('description') or '').lower() for l in flat_lines)
            )

            ts_lines = list(ts_obj.lines.all().select_related('designation')) if ts_obj else []
            if ts_lines and has_single_generic_line:
                tax_amt_curr = Decimal(str(invoice.tax_amount or 0))
                total_temp_sub = sum(
                    Decimal(str(tl.total_amount or (tl.required_headcount * tl.billing_rate * tl.days_count) or 0))
                    for tl in ts_lines
                )
                rem_tax = tax_amt_curr
                expanded_temp_lines = []
                running_qty = Decimal('0.00')

                for t_idx, tl in enumerate(ts_lines):
                    desig_name = tl.designation.name if tl.designation else (tl.item_name or tl.get_line_type_display())
                    days_str = f" ({tl.days_count} Days)" if (tl.days_count and tl.days_count > 1) else ""
                    line_desc = f"{desig_name} (at) {clean_venue}{days_str}" if clean_venue else f"{desig_name}{days_str}"

                    headcount = Decimal(str(tl.required_headcount or 1))
                    running_qty += headcount
                    l_tot = Decimal(str(tl.total_amount or 0)).quantize(Decimal('0.01'))
                    if l_tot <= 0:
                        l_tot = (headcount * Decimal(str(tl.billing_rate or 0)) * Decimal(str(tl.days_count or 1))).quantize(Decimal('0.01'))

                    if t_idx == len(ts_lines) - 1:
                        l_tax = rem_tax
                    elif total_temp_sub > 0:
                        l_tax = (tax_amt_curr * (l_tot / total_temp_sub)).quantize(Decimal('0.01'))
                        rem_tax -= l_tax
                    else:
                        l_tax = Decimal('0.00')

                    u_rate = (l_tot / headcount).quantize(Decimal('0.01')) if headcount > 0 else l_tot
                    eff_rate = ((l_tax / l_tot) * Decimal('100.00')).quantize(Decimal('0.01')) if l_tot > 0 and l_tax > 0 else Decimal('0.00')

                    expanded_temp_lines.append({
                        'id': f"tsl-{tl.id}",
                        'line_type': 'TEMPORARY_SERVICE',
                        'line_type_display': tl.get_line_type_display() if hasattr(tl, 'get_line_type_display') else 'Temporary Service',
                        'description': line_desc,
                        'site_name': clean_venue or 'Temporary Event Venue',
                        'designation': tl.designation.name if tl.designation else None,
                        'billing_unit': 'DAILY' if (tl.days_count and tl.days_count > 0) else 'EVENT',
                        'quantity': float(headcount),
                        'unit_price': float(u_rate),
                        'unit_rate': float(u_rate),
                        'line_subtotal': float(l_tot),
                        'subtotal': float(l_tot),
                        'tax_rate': float(eff_rate),
                        'tax_amount': float(l_tax),
                        'total_amount': float(l_tot + l_tax),
                    })

                if expanded_temp_lines:
                    flat_lines = expanded_temp_lines
                    total_guard_qty = running_qty

                    # If invoice had only 1 dummy line, sync into DB for DRAFT invoices
                    if invoice.lines.filter(is_deleted=False).count() <= 1 and invoice.status == ClientInvoiceStatus.DRAFT:
                        try:
                            invoice.lines.filter(is_deleted=False).delete()
                            for el in expanded_temp_lines:
                                ClientInvoiceLine.objects.create(
                                    company=company,
                                    invoice=invoice,
                                    line_type='TEMPORARY_SERVICE',
                                    description=el['description'],
                                    quantity=Decimal(str(el['quantity'])),
                                    unit_rate=Decimal(str(el['unit_rate'])),
                                    line_subtotal=Decimal(str(el['line_subtotal'])),
                                    tax_rate=Decimal(str(el['tax_rate'])),
                                    tax_amount=Decimal(str(el['tax_amount'])),
                                    total_amount=Decimal(str(el['total_amount'])),
                                )
                        except Exception as sync_e:
                            logger.warning("Could not sync ClientInvoiceLine for TSR in DB: %s", sync_e)

            elif not ts_lines and ts_obj and ts_obj.assigned_guards.exists() and has_single_generic_line:
                guards_by_desig = defaultdict(int)
                for ag in ts_obj.assigned_guards.all():
                    d_name = ag.post_designation or (ag.guard.designation.name if (ag.guard and ag.guard.designation) else 'Security Guard (Civil)')
                    guards_by_desig[d_name] += 1

                total_sub = Decimal(str(invoice.subtotal or ts_obj.grand_total or 0))
                total_guards = sum(guards_by_desig.values())
                tax_amt_curr = Decimal(str(invoice.tax_amount or 0))
                rem_tax = tax_amt_curr
                expanded_temp_lines = []
                running_qty = Decimal('0.00')

                for g_idx, (d_name, d_cnt) in enumerate(guards_by_desig.items()):
                    headcount = Decimal(str(d_cnt))
                    running_qty += headcount
                    l_tot = (total_sub * headcount / Decimal(str(total_guards))).quantize(Decimal('0.01')) if total_guards > 0 else total_sub
                    if g_idx == len(guards_by_desig) - 1:
                        l_tax = rem_tax
                    elif total_sub > 0:
                        l_tax = (tax_amt_curr * (l_tot / total_sub)).quantize(Decimal('0.01'))
                        rem_tax -= l_tax
                    else:
                        l_tax = Decimal('0.00')
                    u_rate = (l_tot / headcount).quantize(Decimal('0.01')) if headcount > 0 else l_tot
                    eff_rate = ((l_tax / l_tot) * Decimal('100.00')).quantize(Decimal('0.01')) if l_tot > 0 and l_tax > 0 else Decimal('0.00')

                    line_desc = f"{d_name} @ {clean_venue}" if clean_venue else d_name
                    expanded_temp_lines.append({
                        'id': f"guard-{d_name}",
                        'line_type': 'TEMPORARY_SERVICE',
                        'line_type_display': 'Temporary Security Guard',
                        'description': line_desc,
                        'site_name': clean_venue or 'Temporary Event Venue',
                        'designation': d_name,
                        'billing_unit': 'EVENT',
                        'quantity': float(headcount),
                        'unit_price': float(u_rate),
                        'unit_rate': float(u_rate),
                        'line_subtotal': float(l_tot),
                        'subtotal': float(l_tot),
                        'tax_rate': float(eff_rate),
                        'tax_amount': float(l_tax),
                        'total_amount': float(l_tot + l_tax),
                    })
                if expanded_temp_lines:
                    flat_lines = expanded_temp_lines
                    total_guard_qty = running_qty

            elif has_single_generic_line and flat_lines:
                for fl in flat_lines:
                    orig_desc = fl.get('description') or ''
                    if 'temporary security:' in orig_desc.lower() or 'temporary service @' in orig_desc.lower():
                        fl['description'] = f"Security Personnel (Temporary Event Service) @ {clean_venue}" if clean_venue else "Security Personnel (Temporary Event Service)"

        # 2. Permanent Invoices: Lookup CRM ProposalVersion details for Service Charges & Sales Tax breakdown
        try:
            from security_crm.models import ProposalServiceLine, SecurityProposal
            if client and primary_site:
                norm_ps = ' '.join((primary_site.name or '').lower().replace('-', ' ').split())
                psl_list = list(
                    ProposalServiceLine.objects.filter(
                        company=company, is_deleted=False,
                        location__customer=client
                    )
                    .select_related('proposal_version', 'location')
                    .order_by('-proposal_version__version_number')
                )
                for cand in psl_list:
                    if cand.location and ' '.join((cand.location.name or '').lower().replace('-', ' ').split()) == norm_ps:
                        prop_ver = cand.proposal_version
                        break
                if not prop_ver and psl_list:
                    prop_ver = psl_list[0].proposal_version
            if not prop_ver and client:
                prop = (
                    SecurityProposal.objects.filter(company=company, customer=client, is_deleted=False)
                    .exclude(status__in=['REJECTED', 'CANCELLED'])
                    .select_related('approved_version')
                    .order_by('-created_at')
                    .first()
                )
                if prop:
                    prop_ver = prop.approved_version or prop.versions.filter(is_deleted=False).order_by('-version_number').first()
            if prop_ver:
                sales_tax_basis = str(getattr(prop_ver, 'sales_tax_basis', 'MANUAL') or 'MANUAL').upper()
                nominal_tax_rate = Decimal(str(getattr(prop_ver, 'tax_rate', 0) or 0))
                sc_per_guard = Decimal(str(getattr(prop_ver, 'service_charges_per_guard', 0) or 0))
            if client and primary_site:
                try:
                    from security_crm.models import LocationEffectiveRevision
                    eff_target = invoice.period_end or invoice.period_start
                    if eff_target:
                        norm_ps = ' '.join((primary_site.name or '').lower().replace('-', ' ').split())
                        revs = LocationEffectiveRevision.objects.filter(
                            company=company, customer=client, is_deleted=False, effective_from__lte=eff_target
                        ).select_related('location').order_by('-effective_from', '-revision_number', '-created_at')
                        for r_item in revs:
                            if r_item.location and ' '.join((r_item.location.name or '').lower().replace('-', ' ').split()) == norm_ps:
                                sales_tax_basis = str(getattr(r_item, 'sales_tax_basis', sales_tax_basis) or sales_tax_basis).upper()
                                nominal_tax_rate = Decimal(str(getattr(r_item, 'tax_rate', nominal_tax_rate) or nominal_tax_rate))
                                sc_per_guard = Decimal(str(getattr(r_item, 'service_charges_per_guard', sc_per_guard) or sc_per_guard))
                                break
                except Exception:
                    pass
            if prop_ver:

                # If invoice only has a single generic retainer line, expand into detailed CRM proposal service lines
                if len(flat_lines) <= 1 or any(kw in (flat_lines[0].get('description') or '') for kw in ['Retainer', 'Security Services', 'Security Staff', 'Security Guards']):
                    ps_qs = ProposalServiceLine.objects.filter(
                        proposal_version=prop_ver, company=company, is_deleted=False
                    ).select_related('service_type', 'location')
                    if primary_site:
                        norm_ps = ' '.join((primary_site.name or '').lower().replace('-', ' ').split())
                        site_ps = [p for p in ps_qs if p.location and p.location.name and ' '.join(p.location.name.lower().replace('-', ' ').split()) == norm_ps]
                        if site_ps:
                            ps_qs = site_ps
                    ps_list = list(ps_qs)
                    if len(ps_list) > 1:
                        total_p_sub = sum(Decimal(str(p.quantity or 0)) * Decimal(str(p.client_rate or 0)) for p in ps_list)
                        tax_amt_curr = Decimal(str(invoice.tax_amount or 0))
                        rem_tax = tax_amt_curr
                        expanded_lines = []
                        running_guard_qty = Decimal('0.00')
                        for p_idx, psl_item in enumerate(ps_list):
                            p_qty = Decimal(str(psl_item.quantity or 1))
                            p_rate = Decimal(str(psl_item.client_rate or 0))
                            p_sub = (p_qty * p_rate).quantize(Decimal('0.01'))
                            running_guard_qty += p_qty
                            if p_idx == len(ps_list) - 1:
                                p_tax = rem_tax
                            elif total_p_sub > 0:
                                p_tax = (tax_amt_curr * (p_sub / total_p_sub)).quantize(Decimal('0.01'))
                                rem_tax -= p_tax
                            else:
                                p_tax = Decimal('0.00')
                            p_eff_rate = ((p_tax / p_sub) * Decimal('100.00')).quantize(Decimal('0.01')) if p_sub > 0 and p_tax > 0 else Decimal('0.00')

                            w_type = getattr(psl_item, 'weapon_type', '') or ''
                            s_hrs = getattr(psl_item, 'shift_hours', '') or ''
                            specs = []
                            if w_type and w_type.upper() not in ('NONE', ''):
                                specs.append(w_type.replace('_', ' ').title())
                            if s_hrs and s_hrs.upper() not in ('NONE', ''):
                                specs.append(s_hrs.replace('_', ' ').title())
                            spec_sfx = f" ({', '.join(specs)})" if specs else ""
                            s_name = psl_item.service_type.name if psl_item.service_type else 'Security Personnel'
                            p_desc = f"{s_name}{spec_sfx}"

                            expanded_lines.append({
                                'id': f"crm-{psl_item.id}",
                                'line_type': 'REGULAR_SERVICE',
                                'line_type_display': 'Regular Service',
                                'description': p_desc,
                                'site_name': primary_site.name if primary_site else 'General Site',
                                'designation': None,
                                'billing_unit': 'MONTHLY',
                                'quantity': float(p_qty),
                                'unit_price': float(p_rate),
                                'unit_rate': float(p_rate),
                                'line_subtotal': float(p_sub),
                                'subtotal': float(p_sub),
                                'tax_rate': float(p_eff_rate),
                                'tax_amount': float(p_tax),
                                'total_amount': float(p_sub + p_tax),
                            })
                        if expanded_lines:
                            flat_lines = expanded_lines
                            total_guard_qty = running_guard_qty
        except Exception:
            pass

        if is_temporary_service and ts_obj:
            sales_tax_basis = str(getattr(ts_obj, 'sales_tax_basis', 'TOTAL_SALE') or 'TOTAL_SALE').upper()
            nominal_tax_rate = Decimal(str(getattr(ts_obj, 'sales_tax_rate', 0) or 0))
            sc_per_guard = Decimal(str(getattr(ts_obj, 'service_charges_per_guard', 0) or 0))
            total_service_charges = Decimal(str(getattr(ts_obj, 'total_service_charges', 0) or 0))

        subtotal_dec = Decimal(str(invoice.subtotal or 0)).quantize(Decimal('0.01'))
        tax_amt_dec = Decimal(str(invoice.tax_amount or 0)).quantize(Decimal('0.01'))
        grand_total_dec = Decimal(str(invoice.grand_total or 0)).quantize(Decimal('0.01'))

        # Effective tax rate resolution
        if nominal_tax_rate > 0 and tax_amt_dec > 0:
            effective_tax_rate = nominal_tax_rate
        elif sheet and hasattr(sheet, 'tax_rate') and Decimal(str(sheet.tax_rate or 0)) > 0:
            effective_tax_rate = Decimal(str(sheet.tax_rate))
        elif lines and any(Decimal(str(ln.tax_rate or 0)) > 0 for ln in lines):
            effective_tax_rate = next(Decimal(str(ln.tax_rate)) for ln in lines if Decimal(str(ln.tax_rate or 0)) > 0)
        elif subtotal_dec > 0 and tax_amt_dec > 0:
            effective_tax_rate = ((tax_amt_dec / subtotal_dec) * Decimal('100.00')).quantize(Decimal('0.01'))
        else:
            effective_tax_rate = Decimal('0.00')

        is_cash_mode = (template_mode == 'CASH')
        food_per_guard = Decimal('0.00')
        food_allowance = Decimal('0.00')
        try:
            from security_crm.models import ClientLocation
            cloc = None
            if client and primary_site:
                norm_ps = ' '.join((primary_site.name or '').lower().replace('-', ' ').split())
                cloc = ClientLocation.objects.filter(company=company, customer=client, is_deleted=False).filter(name__iexact=primary_site.name).first()
                if not cloc:
                    for cand in ClientLocation.objects.filter(company=company, customer=client, is_deleted=False):
                        if ' '.join((cand.name or '').lower().replace('-', ' ').split()) == norm_ps:
                            cloc = cand
                            break
            if cloc:
                food_per_guard = Decimal(str(cloc.food_allowance or 0)).quantize(Decimal('0.01'))
        except Exception:
            pass

        if is_temporary_service and ts_obj:
            sales_tax_basis = str(getattr(ts_obj, 'sales_tax_basis', 'TOTAL_SALE') or 'TOTAL_SALE').upper()
            nominal_tax_rate = Decimal(str(getattr(ts_obj, 'sales_tax_rate', 0) or 0))
            sc_per_guard = Decimal(str(getattr(ts_obj, 'service_charges_per_guard', 0) or 0))
            total_service_charges = Decimal(str(getattr(ts_obj, 'total_service_charges', 0) or 0))

        if food_per_guard > 0 and total_guard_qty > 0:
            food_allowance = (food_per_guard * total_guard_qty).quantize(Decimal('0.01'))

        if is_cash_mode:
            sc_per_guard = Decimal('0.00')
            total_service_charges = Decimal('0.00')
            sc_tax_rate = Decimal('0.00')
            final_display_tax_rate = Decimal('0.00')
            # Exclude service charges and tax in CASH format
            flat_lines = [
                l for l in flat_lines
                if l.get('line_type') != 'SERVICE_CHARGES' and 'service charges' not in (l.get('description') or '').lower()
            ]
            for l in flat_lines:
                l['tax_rate'] = 0.0
                l['tax_amount'] = 0.0
                l['total_amount'] = l['line_subtotal']
            if invoice.status == ClientInvoiceStatus.DRAFT:
                try:
                    invoice.lines.filter(is_deleted=False, line_type='SERVICE_CHARGES').delete()
                except Exception:
                    pass
        else:
            if sc_per_guard > 0 and total_guard_qty > 0:
                total_service_charges = (sc_per_guard * total_guard_qty).quantize(Decimal('0.01'))
            elif Decimal(str(getattr(invoice, 'service_charges_amount', 0) or 0)) > Decimal('0.00'):
                total_service_charges = Decimal(str(invoice.service_charges_amount)).quantize(Decimal('0.01'))

            # Calculate exact tax rate applied to Service Charges (e.g. 8.00% nominal SRB/PRA)
            sc_tax_rate = nominal_tax_rate
            if total_service_charges > 0 and tax_amt_dec > 0 and (nominal_tax_rate <= 0 or sc_tax_rate < 1):
                sc_tax_rate = ((tax_amt_dec / total_service_charges) * Decimal('100.00')).quantize(Decimal('0.01'))
            elif sc_tax_rate <= 0:
                sc_tax_rate = effective_tax_rate

            final_display_tax_rate = sc_tax_rate if (total_service_charges > 0) else (nominal_tax_rate if nominal_tax_rate > 0 else effective_tax_rate)

            # Service Charges are display-only in context.service_charges and MUST NOT be added into invoice subtotal/grand_total.

        # Ensure Food Allowance (strength * food_per_guard) is accurately represented in flat_lines
        existing_food_line = next(
            (l for l in flat_lines if l.get('line_type') in ('FOOD_ALLOWANCE', 'ALLOWANCE') or 'food allowance' in (l.get('description') or '').lower()),
            None
        )
        site_label_disp = primary_site.name if primary_site else 'Location'
        fa_desc_full = (
            f"Food Allowance ({site_label_disp}): {int(total_guard_qty)} Guards @ Rs {food_per_guard:,.0f} = Rs {food_allowance:,.0f}"
            if (food_per_guard > 0 and total_guard_qty > 0)
            else f"Food Allowance ({site_label_disp})"
        )

        if existing_food_line and food_allowance > 0 and Decimal(str(existing_food_line.get('line_subtotal') or 0)).quantize(Decimal('0.01')) != food_allowance:
            # Update stale single-unit Food Allowance line in-memory & DRAFT DB to strength * food_per_guard
            existing_food_line['description'] = fa_desc_full
            existing_food_line['quantity'] = float(total_guard_qty)
            existing_food_line['unit_price'] = float(food_per_guard)
            existing_food_line['unit_rate'] = float(food_per_guard)
            existing_food_line['line_subtotal'] = float(food_allowance)
            existing_food_line['subtotal'] = float(food_allowance)
            existing_food_line['total_amount'] = float(food_allowance)
            if invoice.status == ClientInvoiceStatus.DRAFT:
                try:
                    db_fa = invoice.lines.filter(is_deleted=False, line_type='FOOD_ALLOWANCE').first()
                    if db_fa:
                        db_fa.description = fa_desc_full
                        db_fa.quantity = total_guard_qty
                        db_fa.unit_rate = food_per_guard
                        db_fa.line_subtotal = food_allowance
                        db_fa.tax_rate = Decimal('0.00')
                        db_fa.tax_amount = Decimal('0.00')
                        db_fa.total_amount = food_allowance
                        db_fa.save(update_fields=['description', 'quantity', 'unit_rate', 'line_subtotal', 'tax_rate', 'tax_amount', 'total_amount', 'updated_at'])
                except Exception:
                    pass
        elif not existing_food_line and food_allowance > 0:
            food_dict = {
                'id': f"food-{invoice.id}",
                'line_type': 'FOOD_ALLOWANCE',
                'line_type_display': 'Food Allowance',
                'description': fa_desc_full,
                'site_name': primary_site.name if primary_site else 'General Site',
                'designation': None,
                'billing_unit': 'MONTHLY',
                'quantity': float(total_guard_qty),
                'unit_price': float(food_per_guard),
                'unit_rate': float(food_per_guard),
                'line_subtotal': float(food_allowance),
                'subtotal': float(food_allowance),
                'tax_rate': 0.0,
                'tax_amount': 0.0,
                'total_amount': float(food_allowance),
            }
            flat_lines.append(food_dict)
            if invoice.status == ClientInvoiceStatus.DRAFT:
                try:
                    ClientInvoiceLine.objects.create(
                        company=company,
                        invoice=invoice,
                        line_type='FOOD_ALLOWANCE',
                        description=food_dict['description'],
                        site=primary_site,
                        quantity=total_guard_qty,
                        unit_rate=food_per_guard,
                        line_subtotal=food_allowance,
                        tax_rate=Decimal('0.00'),
                        tax_amount=Decimal('0.00'),
                        total_amount=food_allowance,
                    )
                except Exception:
                    pass

        if food_allowance <= 0 and existing_food_line:
            food_allowance = Decimal(str(existing_food_line.get('line_subtotal') or 0)).quantize(Decimal('0.01'))

        calc_subtotal = sum(
            Decimal(str(l['line_subtotal'])) for l in flat_lines
            if l.get('line_type') != 'SERVICE_CHARGES' and 'service charges' not in (l.get('description') or '').lower()
        ).quantize(Decimal('0.01'))
        calc_tax = Decimal('0.00') if is_cash_mode else Decimal(str(invoice.tax_amount or 0)).quantize(Decimal('0.01'))
        calc_grand = (calc_subtotal + calc_tax).quantize(Decimal('0.01'))

        if invoice.status == ClientInvoiceStatus.DRAFT and (
            invoice.subtotal != calc_subtotal or invoice.tax_amount != calc_tax or invoice.grand_total != calc_grand
        ):
            invoice.subtotal = calc_subtotal
            invoice.tax_amount = calc_tax
            invoice.grand_total = calc_grand
            try:
                invoice.save(update_fields=['subtotal', 'tax_amount', 'grand_total', 'updated_at'])
            except Exception:
                pass

        subtotal_dec = calc_subtotal
        tax_amt_dec = calc_tax
        grand_total_dec = calc_grand
        guards_subtotal = (subtotal_dec - food_allowance).quantize(Decimal('0.01'))

        site_groups = []
        for s_name, data in site_breakdown.items():
            site_groups.append({
                'site_name': s_name,
                'site_code': data['site_code'],
                'lines': data['lines'],
                'site_subtotal': float(data['site_subtotal']),
                'site_tax': float(data['site_tax']),
                'site_total': float(data['site_total']),
            })

        bank_details = {
            'bank_name': branding['bank_name'],
            'account_title': branding['bank_account_title'],
            'account_number': branding['bank_account_number'],
            'iban': branding['bank_iban'],
            'branch_code': getattr(sec_cfg, 'branch_code', '') if sec_cfg else '',
        }

        contract_code = ''
        if contract:
            contract_code = getattr(contract, 'contract_code', '') or getattr(contract, 'contract_number', '') or ''

        invoice_payload = {
            'id': str(invoice.id),
            'invoice_number': invoice.invoice_number,
            'invoice_date': invoice.invoice_date.isoformat() if invoice.invoice_date else '',
            'due_date': invoice.due_date.isoformat() if invoice.due_date else '',
            'billing_month': invoice.billing_month or '',
            'period_start': invoice.period_start.isoformat() if invoice.period_start else '',
            'period_end': invoice.period_end.isoformat() if invoice.period_end else '',
            'currency': invoice.currency.code if invoice.currency else 'PKR',
            'payment_terms': invoice.payment_terms or '',
            'status': invoice.status,
            'status_display': invoice.get_status_display(),
            'notes': clean_notes,
            'raw_notes': invoice.notes or '',
            'terms_and_conditions': invoice.terms_and_conditions or '',
            'subtotal': float(subtotal_dec),
            'tax_rate': float(final_display_tax_rate),
            'tax_amount': float(tax_amt_dec),
            'grand_total': float(grand_total_dec),
            'paid_amount': float(invoice.paid_amount or 0),
            'balance_due': float(grand_total_dec - Decimal(str(invoice.paid_amount or 0))),
            'template_mode': template_mode,
            'calculation_mode': calculation_mode,
            'grouping_mode': getattr(invoice, 'grouping_mode', 'PER_LOCATION') or 'PER_LOCATION',
        }

        raw_client_name = client.name if client else (getattr(contract, 'client_name', '') or 'Unknown Client')
        clean_client_name = re.sub(r'--\s*temporary service.*$', '', raw_client_name, flags=re.IGNORECASE).strip() if is_temporary_service else raw_client_name

        client_payload = {
            'id': str(client.id) if client else None,
            'name': clean_client_name,
            'trade_name': getattr(client, 'display_name', '') if client else '',
            'ntn': (getattr(client, 'tax_number', '') or getattr(client, 'registration_number', '') or '') if client else '',
            'strn': getattr(client, 'registration_number', '') if client else '',
            'billing_address': client_address or (primary_site.name if primary_site else ''),
            'contact_person': client_contact_person,
            'contact_email': client_email,
            'contact_phone': client_phone,
        }

        company_payload = {
            'id': branding['company_id'],
            'name': branding['company_name'],
            'logo_url': branding['logo_url'],
            'ntn': branding['ntn'],
            'strn': branding['strn'],
            'address': branding['address'],
            'email': branding['email'],
            'phone': branding['phone'],
            'website': branding['website'],
        }

        return {
            'invoice_id': str(invoice.id),
            'invoice_number': invoice.invoice_number,
            'invoice_date': invoice_payload['invoice_date'],
            'due_date': invoice_payload['due_date'],
            'billing_month': invoice_payload['billing_month'],
            'period_start': invoice_payload['period_start'],
            'period_end': invoice_payload['period_end'],
            'period_display': period_display,
            'is_temporary_service': is_temporary_service,
            'service_nature': 'Temporary Security Service' if is_temporary_service else 'Permanent Monthly Security Service',
            'currency': invoice_payload['currency'],
            'payment_terms': invoice_payload['payment_terms'],
            'status': invoice.status,
            'status_display': invoice_payload['status_display'],
            'notes': clean_notes,
            'terms_and_conditions': invoice_payload['terms_and_conditions'],
            'subtotal': invoice_payload['subtotal'],
            'tax_rate': invoice_payload['tax_rate'],
            'tax_amount': invoice_payload['tax_amount'],
            'grand_total': invoice_payload['grand_total'],
            'paid_amount': invoice_payload['paid_amount'],
            'balance_due': invoice_payload['balance_due'],
            'template_mode': template_mode,
            'calculation_mode': calculation_mode,
            'amount_in_words': amount_to_words_pkr(grand_total_dec),
            'service_charges': {
                'has_breakdown': total_service_charges > Decimal('0.00'),
                'per_guard': float(sc_per_guard),
                'quantity': float(total_guard_qty),
                'amount': float(total_service_charges),
                'guards_subtotal': float(guards_subtotal),
                'sales_tax_basis': sales_tax_basis,
                'sales_tax_rate': float(sc_tax_rate),
                'sales_tax_amount': float(tax_amt_dec),
            },
            'invoice': invoice_payload,
            'lines': flat_lines,
            'company': company_payload,
            'client': client_payload,
            'contract': {
                'id': str(contract.id) if contract else None,
                'contract_number': contract_code,
                'title': getattr(contract, 'title', contract_code) if contract else '',
                'client_name': client_payload['name'],
            } if contract else None,
            'billing_sheet': {
                'id': str(sheet.id) if sheet else None,
                'sheet_number': sheet.sheet_number if sheet else '',
            } if sheet else None,
            'sites_breakdown': site_groups,
            'food_allowance_per_guard': float(food_per_guard),
            'food_allowance': float(food_allowance),
            'bank_details': bank_details,
            'templates': {
                'cash': templates_bundle['cash'],
                'cheque': templates_bundle['cheque'],
                'company_defaults': branding,
            },
        }

    @classmethod
    def generate_invoice_html(cls, invoice: ClientInvoice) -> str:
        """
        Generates multi-tenant branded HTML invoice body matching the tenant's
        editable CASH ('INVOICE') or CHEQUE ('SALES TAX INVOICE') template.
        """
        context = cls.render_invoice_context(invoice)
        mode = context.get('template_mode', 'CASH')
        tpl = context['templates']['cheque'] if mode == 'CHEQUE' else context['templates']['cash']
        comp = context['company']
        client = context['client']
        sc = context['service_charges']
        curr = tpl.get('currency_label') or context['currency'] or 'PKR'

        raw_esc = html_escape.escape

        def esc(val):
            s = raw_esc(str(val or ''))
            return re.sub(
                r'(\d[\d,./:%-]*\d|\d+)',
                r'<span style="font-family: Arial, \'Segoe UI\', sans-serif; font-variant-numeric: lining-nums tabular-nums;">\1</span>',
                s,
            )

        logo_src = tpl.get('custom_logo_url') or comp.get('logo_url') or ''

        # Format date dd-mm-yyyy and month label like "September - 2026"
        inv_date_str = context['invoice_date']
        inv_month_str = context['billing_month']
        is_temp = context.get('is_temporary_service', False)
        period_str = context.get('period_display') or (f"{context['period_start']} to {context['period_end']}" if context['period_start'] else '')

        header_html = ""
        if tpl.get('show_header'):
            logo_block = (
                f'<img src="{raw_esc(logo_src)}" alt="Logo" style="max-height: 76px; max-width: 140px; object-fit: contain;" />'
                if (tpl.get('show_logo') and logo_src)
                else f'<div style="font-size: 16px; font-weight: 800; color: #0f172a;">{esc(tpl.get("company_name") or comp["name"])}</div>'
            )
            header_html = f"""
            <div style="display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #7f1d1d; padding-bottom: 10px; margin-bottom: 14px;">
                <div>{logo_block}</div>
                <div style="text-align: right; max-width: 65%;">
                    <div style="font-size: 20px; font-weight: 800; color: #0f172a; letter-spacing: 0.3px;">{esc(tpl.get('company_name') or comp['name'])}</div>
                    <div style="font-size: 12px; color: #334155; margin-top: 2px;">{esc(tpl.get('address') or comp.get('address', ''))}</div>
                    <div style="font-size: 12px; color: #334155;">{esc(tpl.get('phone') or comp.get('phone', ''))}</div>
                    <div style="font-size: 12px; color: #1e293b;">
                        {esc(tpl.get('website') or comp.get('website', ''))}
                        {(" &nbsp;|&nbsp; " + esc(tpl.get('email') or comp.get('email', ''))) if (tpl.get('email') or comp.get('email')) else ""}
                    </div>
                </div>
            </div>
            """

        rows_html = ""
        display_lines = context.get('lines') or []

        def _is_sc_line(ln):
            return ln.get('line_type') == 'SERVICE_CHARGES' or 'service charges' in (ln.get('description') or '').lower()

        def _is_food_line(ln):
            return ln.get('line_type') in ('FOOD_ALLOWANCE', 'ALLOWANCE') or 'food allowance' in (ln.get('description') or '').lower()

        staff_lines = [l for l in display_lines if not _is_sc_line(l) and not _is_food_line(l)]
        food_lines = [l for l in display_lines if _is_food_line(l)]
        sc_lines = [l for l in display_lines if _is_sc_line(l)] if mode == 'CHEQUE' else []

        if not staff_lines:
            rows_html = f"""
            <tr>
                <td style="border: 1px solid #0f172a; padding: 8px; text-align: center;">{esc('1')}</td>
                <td style="border: 1px solid #0f172a; padding: 8px;">Security Services</td>
                <td style="border: 1px solid #0f172a; padding: 8px; text-align: center;">{esc('1')}</td>
                <td style="border: 1px solid #0f172a; padding: 8px; text-align: right;">{esc(f"{context['subtotal']:,.0f}")}</td>
                <td style="border: 1px solid #0f172a; padding: 8px; text-align: right;">{esc(f"{context['subtotal']:,.0f}")}</td>
            </tr>
            """
        else:
            for idx, ln in enumerate(staff_lines, 1):
                desc = re.sub(r'\s*\(CRM Rate[^)]*\)', '', ln.get('description') or '').strip()
                rows_html += f"""
                <tr>
                    <td style="border: 1px solid #0f172a; padding: 6px 8px; text-align: center;">{esc(idx)}</td>
                    <td style="border: 1px solid #0f172a; padding: 6px 8px;">{esc(desc)}</td>
                    <td style="border: 1px solid #0f172a; padding: 6px 8px; text-align: center;">{esc(f"{ln['quantity']:g}")}</td>
                    <td style="border: 1px solid #0f172a; padding: 6px 8px; text-align: right;">{esc(f"{ln['unit_rate']:,.0f}")}</td>
                    <td style="border: 1px solid #0f172a; padding: 6px 8px; text-align: right;">{esc(f"{ln['line_subtotal']:,.0f}")}</td>
                </tr>
                """

        # Separate Summary / Add-on Rows after service descriptions (without S/No, all bordered)
        summary_rows = []
        food_allowance_val = float(context.get('food_allowance') or 0)
        food_rate_val = float(context.get('food_allowance_per_guard') or 0)
        total_guard_cnt = float(sc.get('quantity') or sum(float(l.get('quantity') or 0) for l in staff_lines) or 1)

        if food_lines:
            for fl in food_lines:
                desc = re.sub(r'\s*\(CRM Rate[^)]*\)', '', fl.get('description') or '').strip()
                summary_rows.append((desc, f"{fl['quantity']:g}", f"{fl['unit_rate']:,.0f}", f"{fl['line_subtotal']:,.0f}"))
        elif food_allowance_val > 0:
            fa_q = total_guard_cnt if food_rate_val > 0 else 1
            fa_r = food_rate_val if food_rate_val > 0 else food_allowance_val
            summary_rows.append(("Food Allowance", f"{fa_q:g}", f"{fa_r:,.0f}", f"{food_allowance_val:,.0f}"))

        if mode == 'CHEQUE':
            if sc_lines:
                for sl in sc_lines:
                    desc = re.sub(r'\s*\(CRM Rate[^)]*\)', '', sl.get('description') or '').strip()
                    summary_rows.append((desc, f"{sl['quantity']:g}", f"{sl['unit_rate']:,.0f}", f"{sl['line_subtotal']:,.0f}"))
            elif sc.get('has_breakdown') and sc.get('amount', 0) > 0:
                sc_desc = f"{tpl.get('service_charges_label', 'Service Charges')}: {sc['quantity']:g} Guards @ Rs {sc['per_guard']:,.0f} = Rs {sc['amount']:,.0f}"
                summary_rows.append((sc_desc, f"{sc['quantity']:g}", f"{sc['per_guard']:,.0f}", f"{sc['amount']:,.0f}"))

            if context['tax_amount'] > 0 or context['tax_rate'] > 0:
                display_tax_rate = sc.get('sales_tax_rate') if (sc.get('has_breakdown') and sc.get('sales_tax_rate', 0) > 0) else context['tax_rate']
                tax_desc = f"{tpl.get('sales_tax_label', 'Add: Sales Tax on Service')} {display_tax_rate:g}%"
                summary_rows.append((tax_desc, "", f"{display_tax_rate:g}%", f"{context['tax_amount']:,.0f}"))

        extra_rows_html = ""
        for s_idx, (s_desc, s_qty, s_rate, s_amt) in enumerate(summary_rows):
            top_b = "border-top: 2px solid #0f172a; " if s_idx == 0 else ""
            extra_rows_html += f"""
            <tr style="background: #f8fafc;">
                <td style="border: 1px solid #0f172a; {top_b}padding: 6px 8px; text-align: center;"></td>
                <td style="border: 1px solid #0f172a; {top_b}padding: 6px 8px; font-weight: 600;">{esc(s_desc)}</td>
                <td style="border: 1px solid #0f172a; {top_b}padding: 6px 8px; text-align: center;">{esc(s_qty)}</td>
                <td style="border: 1px solid #0f172a; {top_b}padding: 6px 8px; text-align: right;">{esc(s_rate)}</td>
                <td style="border: 1px solid #0f172a; {top_b}padding: 6px 8px; text-align: right; font-weight: 600;">{esc(s_amt)}</td>
            </tr>
            """

        bank_html = ""
        if tpl.get('show_bank_details'):
            b_title = tpl.get('bank_account_title') or context['bank_details'].get('account_title', '')
            b_no = tpl.get('bank_account_number') or context['bank_details'].get('account_number', '')
            b_name = tpl.get('bank_name') or context['bank_details'].get('bank_name', '')
            b_iban = tpl.get('bank_iban') or context['bank_details'].get('iban', '')
            bank_html = f"""
            <div style="margin-top: 18px; width: 420px; font-size: 13px;">
                <div style="font-weight: 700; text-decoration: underline; margin-bottom: 6px;">{esc(tpl.get('bank_section_title', 'Bank Detail'))}</div>
                <table style="width: 100%; border-collapse: collapse;">
                    <tr><td style="border-top: 1px solid #0f172a; border-bottom: 1px solid #0f172a; padding: 3px 6px; font-weight: 700; width: 130px;">Bank A/C Title</td><td style="border-top: 1px solid #0f172a; border-bottom: 1px solid #0f172a; padding: 3px 6px;">: &nbsp;{esc(b_title)}</td></tr>
                    <tr><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px; font-weight: 700;">Bank A/C No</td><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px;">: &nbsp;{esc(b_no)}</td></tr>
                    <tr><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px; font-weight: 700;">Bank Name</td><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px;">: &nbsp;{esc(b_name)}</td></tr>
                    <tr><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px; font-weight: 700;">IBAN No</td><td style="border-bottom: 1px solid #0f172a; padding: 3px 6px;">: &nbsp;{esc(b_iban)}</td></tr>
                </table>
            </div>
            """

        default_title = tpl.get('title')
        if not default_title or default_title in ('SALES TAX INVOICE', 'INVOICE'):
            display_title = ("SALES TAX INVOICE (TEMPORARY SERVICES)" if mode == 'CHEQUE' else "INVOICE (TEMPORARY SERVICES)") if is_temp else ("SALES TAX INVOICE" if mode == 'CHEQUE' else "INVOICE")
        else:
            display_title = f"{default_title} (TEMPORARY SERVICES)" if is_temp and '(TEMPORARY' not in default_title.upper() else default_title

        service_type_row = (
            '<tr><td style="padding: 2px 6px; font-weight: 600;">Service Type</td><td>: &nbsp;<strong style="color: #1e40af;">Temporary Security Service</strong></td></tr>'
            if is_temp else ''
        )

        title_style = (
            "font-size: 20px; font-weight: 800; font-style: italic; text-decoration: underline; text-align: center; margin: 8px 0 14px 0;"
            if mode == 'CHEQUE'
            else "font-size: 26px; font-weight: 800; text-decoration: underline; text-align: center; border: 2px solid #0f172a; padding: 10px; margin-bottom: 16px;"
        )

        if is_temp:
            title_block = f"""
            <div style="{title_style}">{esc(display_title)}</div>
            <div style="text-align: center; margin-top: -8px; margin-bottom: 14px;">
                <span style="display: inline-block; padding: 2px 10px; background: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; border-radius: 4px; font-size: 11px; font-weight: 700; letter-spacing: 0.6px; text-transform: uppercase;">
                    Temporary Security Services
                </span>
            </div>
            """
        else:
            title_block = f'<div style="{title_style}">{esc(display_title)}</div>'

        ntn_box = ""
        if tpl.get('show_tax_numbers'):
            ntn_box = f"""
            <td style="vertical-align: top; text-align: right; font-size: 13px;">
                <div><strong>NTN No:</strong> &nbsp;{esc(tpl.get('ntn') or comp.get('ntn', ''))}</div>
                <div><strong>S. Tax No:</strong> &nbsp;{esc(tpl.get('strn') or comp.get('strn', ''))}</div>
            </td>
            """

        cust_ntn_row = (
            f'<tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get("customer_ntn_label", "Customer NTN #"))}</td><td>: &nbsp;<strong>{esc(client.get("ntn", ""))}</strong></td></tr>'
            if tpl.get('show_customer_ntn') else ''
        )

        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8"/>
            <title>{raw_esc(display_title)} {raw_esc(invoice.invoice_number)}</title>
        </head>
        <body style="font-family: Georgia, 'Times New Roman', serif; background: #ffffff; color: #0f172a; margin: 0; padding: 24px;">
            <div style="max-width: 780px; margin: 0 auto;">
                {header_html}
                {title_block}

                <table style="width: 100%; margin-bottom: 16px; font-size: 13px;">
                    <tr>
                        <td style="vertical-align: top;">
                            <table style="border-collapse: collapse;">
                                <tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get('date_label', 'Date'))}</td><td>: &nbsp;<strong>{esc(inv_date_str)}</strong></td></tr>
                                <tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get('invoice_no_label', 'Invoice #'))}</td><td>: &nbsp;<strong>{esc(invoice.invoice_number)}</strong></td></tr>
                                <tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get('customer_label', 'Customer Name'))}</td><td>: &nbsp;<strong>{esc(client['name'])}</strong></td></tr>
                                {cust_ntn_row}
                                {service_type_row}
                                <tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get('month_label', 'Invoice Month'))}</td><td>: &nbsp;<strong>{esc(inv_month_str)}</strong></td></tr>
                                <tr><td style="padding: 2px 6px; font-weight: 600;">{esc(tpl.get('period_label', 'Invoice Period'))}</td><td>: &nbsp;<strong>{esc(period_str)}</strong></td></tr>
                            </table>
                        </td>
                        {ntn_box}
                    </tr>
                </table>

                <table style="width: 100%; border-collapse: collapse; border: 1.5px solid #0f172a; font-size: 13px;">
                    <thead>
                        <tr>
                            <th style="border: 1.5px solid #0f172a; padding: 6px 8px; width: 48px;">{esc(tpl.get('col_sno_label', 'S/No'))}</th>
                            <th style="border: 1.5px solid #0f172a; padding: 6px 8px;">{esc(tpl.get('col_description_label', 'Detail of Security Staff Provided'))}</th>
                            <th style="border: 1.5px solid #0f172a; padding: 6px 8px; width: 64px;">{esc(tpl.get('col_qty_label', 'Qty'))}</th>
                            <th style="border: 1.5px solid #0f172a; padding: 6px 8px; width: 110px;">{esc(tpl.get('col_rate_label', 'Rate'))}<br/><span style="font-size: 11px; font-weight: 400;">Per Head</span></th>
                            <th style="border: 1.5px solid #0f172a; padding: 6px 8px; width: 120px;">{esc(tpl.get('col_amount_label', 'Amount'))}<br/><span style="font-size: 11px; font-weight: 400;">{esc(tpl.get('col_amount_sublabel', 'PKR Rupees'))}</span></th>
                        </tr>
                    </thead>
                    <tbody>
                        {rows_html}
                        {extra_rows_html}
                        <tr>
                            <td colspan="4" style="border: 1px solid #0f172a; border-top: 2px solid #0f172a; border-left: 1.5px solid #0f172a; padding: 6px 8px; font-weight: 800;">TOTAL:</td>
                            <td style="border: 1px solid #0f172a; border-top: 2px solid #0f172a; border-right: 1.5px solid #0f172a; padding: 6px 8px; font-weight: 800;">{esc(curr)}</td>
                        </tr>
                        <tr>
                            <td colspan="4" style="border: 1px solid #0f172a; border-bottom: 1.5px solid #0f172a; border-left: 1.5px solid #0f172a; padding: 4px 8px 8px 8px; font-weight: 700;">(Rupees: {esc(context['amount_in_words'])})</td>
                            <td style="border: 1px solid #0f172a; border-bottom: 1.5px solid #0f172a; border-right: 1.5px solid #0f172a; padding: 4px 8px 8px 8px; text-align: right; font-weight: 800; font-size: 15px;">{esc(f"{context['grand_total']:,.0f}")}</td>
                        </tr>
                    </tbody>
                </table>

                <div style="display: flex; justify-content: space-between; margin-top: 64px; font-weight: 700; font-size: 13px;">
                    <div style="border-top: 1px solid #0f172a; width: 180px; padding-top: 4px;">{esc(tpl.get('left_signature_label', 'ACCOUNTS OFFICER'))}</div>
                    <div style="border-top: 1px solid #0f172a; width: 140px; text-align: center; padding-top: 4px;">{esc(tpl.get('right_signature_label', 'G.M'))}</div>
                </div>

                {('<hr style="border: none; border-top: 2px dashed #0f172a; margin: 16px 0;" />' if mode == 'CHEQUE' else '<div style="margin-top: 18px;"></div>')}
                <div style="font-weight: 700; font-size: 13px;">{esc(tpl.get('footer_note', 'Note: Please make the payment by 5th of each month.'))}</div>

                {bank_html}
            </div>
        </body>
        </html>
        """

    @classmethod
    @transaction.atomic
    def send_client_invoice_email(
        cls,
        invoice: ClientInvoice,
        user=None,
        sender_identity: Optional[SenderIdentity] = None,
        to_email: Optional[str] = None,
        subject: Optional[str] = None,
        body_html: Optional[str] = None,
    ) -> OutboundEmail:
        """
        Dispatches ClientInvoice to client via universal communications engine.
        Transitions invoice status to SENT.
        """
        if invoice.status == ClientInvoiceStatus.DRAFT:
            # Auto-issue if currently DRAFT
            cls.issue_client_invoice(invoice, user=user)

        target_email = to_email
        if not target_email:
            target_email = getattr(invoice.client, 'email', '') if invoice.client else ''
        if not target_email and invoice.contract:
            target_email = getattr(invoice.contract, 'client_email', '')

        if not target_email:
            raise ValidationError(
                f"Cannot send invoice '{invoice.invoice_number}'. No recipient email address found."
            )

        if not sender_identity:
            sender_identity = (
                SenderIdentity.objects.filter(company=invoice.company, is_active=True, is_default=True).first()
                or SenderIdentity.objects.filter(company=invoice.company, is_active=True).first()
            )

        if not sender_identity and invoice.company:
            # Auto-provision system default sender identity for tenant if none exists
            from django.conf import settings
            comp_name = invoice.company.name or "Company Communications"
            comp_email = (
                getattr(invoice.company, 'email', None)
                or getattr(invoice.company, 'contact_email', None)
                or getattr(settings, 'DEFAULT_FROM_EMAIL', 'billing@zorvex.com')
            )
            if not comp_email or '@' not in str(comp_email):
                comp_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'billing@zorvex.com')
            sender_identity, _ = SenderIdentity.objects.get_or_create(
                company=invoice.company,
                email_address=comp_email,
                defaults={
                    'name': f"{comp_name} Accounts",
                    'provider_type': 'SYSTEM_DEFAULT',
                    'verification_status': 'USABLE',
                    'is_active': True,
                    'is_default': True,
                }
            )
            if not sender_identity.is_active or sender_identity.verification_status == 'DISABLED':
                sender_identity.is_active = True
                sender_identity.verification_status = 'USABLE'
                sender_identity.save(update_fields=['is_active', 'verification_status'])

        if not sender_identity:
            raise ValidationError(
                "Cannot send invoice email: No active SenderIdentity configured for this tenant. "
                "Please configure an email sender under Settings > Sender Identities & SMTP."
            )

        mail_subject = subject or f"Security Services Invoice {invoice.invoice_number} - {invoice.company.name}"
        mail_html = body_html or cls.generate_invoice_html(invoice)

        # Dispatch through universal communications EmailDeliveryService
        outbound = OutboundEmail.objects.create(
            company=invoice.company,
            sender_identity=sender_identity,
            to=target_email,
            subject=mail_subject,
            body_html=mail_html,
            body_text=f"Client Invoice {invoice.invoice_number} from {invoice.company.name}",
            status='QUEUED',
            context_type='client_invoice',
            context_id=str(invoice.id),
            created_by=user,
        )
        success, send_err = EmailDeliveryService.send_outbound_email(outbound)
        if not success:
            logger.warning("Email delivery warning for invoice %s: %s", invoice.invoice_number, send_err)

        invoice.status = ClientInvoiceStatus.SENT
        invoice.sent_at = timezone.now()
        invoice.sent_by = user
        invoice.outbound_email = outbound
        invoice.save(update_fields=['status', 'sent_at', 'sent_by', 'outbound_email', 'updated_at'])

        logger.info("Sent ClientInvoice %s to %s via OutboundEmail %s", invoice.invoice_number, target_email, outbound.id)
        return outbound

    @classmethod
    @transaction.atomic
    def ensure_temporary_service_invoice(cls, ts, user=None) -> Optional[ClientInvoice]:
        """
        Idempotently auto-generates a ClientInvoice (DRAFT) in Finance for a
        COMPLETED TemporaryServiceRequest in the billing month of its service dates.
        Never creates a duplicate if a non-cancelled/non-credited invoice already exists.
        """
        if not ts or getattr(ts, 'is_deleted', False):
            return None
        if getattr(ts, 'status', None) != 'COMPLETED' or not getattr(ts, 'crm_entity_id', None):
            return None

        existing_inv = (
            ClientInvoice.objects.filter(
                company=ts.company,
                is_deleted=False,
                notes__contains=f"[TSR:{ts.id}]",
            )
            .exclude(status__in=[ClientInvoiceStatus.CANCELLED, ClientInvoiceStatus.CREDITED])
            .order_by('-created_at')
            .first()
        )
        if existing_inv:
            return existing_inv

        t_sub = (
            Decimal(str(getattr(ts, 'total_manpower_cost', 0) or 0))
            + Decimal(str(getattr(ts, 'total_equipment_cost', 0) or 0))
        ).quantize(Decimal('0.01'))
        t_tax = Decimal(str(getattr(ts, 'tax_amount', 0) or 0)).quantize(Decimal('0.01'))
        t_total = Decimal(str(getattr(ts, 'grand_total', 0) or 0)).quantize(Decimal('0.01'))

        if t_sub <= Decimal('0.00') and t_total > Decimal('0.00'):
            t_sub = (t_total - t_tax).quantize(Decimal('0.01'))
        if t_total <= Decimal('0.00'):
            t_total = (t_sub + t_tax).quantize(Decimal('0.01'))
        if t_total <= Decimal('0.00'):
            return None

        t_sc_total = Decimal(str(getattr(ts, 'total_service_charges', 0) or 0)).quantize(Decimal('0.01'))
        t_wht_rate = Decimal(str(getattr(ts, 'withholding_tax_rate', 0) or 0)).quantize(Decimal('0.01'))
        t_wht_basis = str(getattr(ts, 'withholding_tax_basis', 'INVOICE_AMOUNT') or 'INVOICE_AMOUNT').upper()
        t_wht_amt = Decimal(str(getattr(ts, 'wht_amount', 0) or 0)).quantize(Decimal('0.01'))
        st_basis_val = str(getattr(ts, 'sales_tax_basis', 'TOTAL_SALE') or 'TOTAL_SALE').upper()
        st_rate_val = Decimal(str(getattr(ts, 'sales_tax_rate', 0) or 0)).quantize(Decimal('0.01'))
        t_rate = (
            st_rate_val
            if (st_basis_val != 'MANUAL' and st_rate_val > Decimal('0.00'))
            else (
                ((t_tax / t_sub) * Decimal('100.00')).quantize(Decimal('0.01'))
                if (t_sub > Decimal('0.00') and t_tax > Decimal('0.00'))
                else Decimal('0.00')
            )
        )

        inv_date = timezone.now().date()
        due_date = inv_date + timedelta(days=15)
        ts_start_d = ts.start_datetime.date() if getattr(ts, 'start_datetime', None) else inv_date
        ts_end_d = ts.end_datetime.date() if getattr(ts, 'end_datetime', None) else ts_start_d
        billing_month = ts_start_d.strftime('%Y-%m')

        from finance.services.period_service import ensure_open_period_and_foundation
        ensure_open_period_and_foundation(ts.company, inv_date)

        fin_cfg = SecurityFinanceConfiguration.objects.filter(
            company=ts.company, is_active=True, is_deleted=False
        ).first()
        currency = fin_cfg.default_currency if fin_cfg else None

        raw_venue = getattr(ts, 'site_name', '') or (
            ts.operational_site.name if getattr(ts, 'operational_site', None) else 'Temporary Event Venue'
        )
        clean_title = re.sub(r'--\s*temporary service.*$', '', getattr(ts, 'title', '') or '', flags=re.IGNORECASE).strip()
        clean_venue = re.sub(r'--\s*temporary service.*$', '', raw_venue, flags=re.IGNORECASE).strip()
        fmt_mode = 'CHEQUE' if t_tax > Decimal('0.00') else 'CASH'
        fmt_tag = f"[FMT:{fmt_mode}]"

        inv = ClientInvoice.objects.create(
            company=ts.company,
            invoice_number=ClientInvoice.generate_next_invoice_number(ts.company),
            client=ts.crm_entity,
            billing_month=billing_month,
            period_start=ts_start_d,
            period_end=ts_end_d,
            invoice_date=inv_date,
            due_date=due_date,
            currency=currency,
            payment_terms='NET_15',
            invoice_mode=fmt_mode,
            billing_method='TEMPORARY',
            base_service_amount=t_sub,
            service_charges_amount=t_sc_total,
            crm_wht_rate=t_wht_rate,
            crm_wht_basis=t_wht_basis,
            crm_wht_amount=t_wht_amt,
            subtotal=t_sub,
            tax_amount=t_tax,
            grand_total=t_total,
            paid_amount=Decimal('0.00'),
            status=ClientInvoiceStatus.DRAFT,
            notes=f"Temporary Event Service: {clean_title} ({clean_venue}) [TSR:{ts.id}] [TEMPORARY_SERVICE] {fmt_tag}",
        )

        from billing.views import ClientInvoiceViewSet
        ClientInvoiceViewSet._write_temporary_invoice_lines(
            company=ts.company,
            invoice=inv,
            ts_obj=ts,
            t_data={'venue': clean_venue},
            site_obj=getattr(ts, 'operational_site', None),
            t_sub=t_sub,
            t_tax=t_tax,
            t_rate=t_rate,
            t_total=t_total,
        )
        logger.info("Auto-generated ClientInvoice %s for completed TemporaryService %s (%s)", inv.invoice_number, ts.reference_number, billing_month)
        return inv


generate_client_invoice_from_sheet = InvoiceGeneratorService.generate_client_invoice_from_sheet
issue_client_invoice = InvoiceGeneratorService.issue_client_invoice
revert_invoice_to_draft = InvoiceGeneratorService.revert_invoice_to_draft
render_invoice_context = InvoiceGeneratorService.render_invoice_context
send_client_invoice_email = InvoiceGeneratorService.send_client_invoice_email
ensure_temporary_service_invoice = InvoiceGeneratorService.ensure_temporary_service_invoice
