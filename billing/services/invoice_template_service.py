"""
Multi-tenant Invoice Template & PKR Amount-in-Words service.

Stores per-company editable CASH ("INVOICE") and CHEQUE ("SALES TAX INVOICE")
template configurations in platform_core.CompanyModule.configuration so every
tenant company manages its own branding, headers, columns, notes, signatures,
and bank remittance details without any hardcoded tenant identity.
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict


_ONES = [
    '', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine',
    'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen',
    'Seventeen', 'Eighteen', 'Nineteen',
]
_TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety']
_SCALES = ['', 'Thousand', 'Million', 'Billion', 'Trillion']


def _under_thousand(n: int) -> str:
    parts = []
    hundreds, rem = divmod(n, 100)
    if hundreds:
        parts.append(f"{_ONES[hundreds]} Hundred")
        if rem:
            parts.append("and")
    if rem:
        if rem < 20:
            parts.append(_ONES[rem])
        else:
            t, o = divmod(rem, 10)
            if o:
                parts.append(f"{_TENS[t]} {_ONES[o]}")
            else:
                parts.append(_TENS[t])
    return " ".join(parts)


def amount_to_words_pkr(amount: Any) -> str:
    """
    Converts a numeric amount into clean English currency words ending with 'Only.'.
    """
    try:
        dec = Decimal(str(amount or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    except Exception:
        return "Zero Only."

    if dec < 0:
        dec = abs(dec)

    whole = int(dec)
    paisa = int((dec - Decimal(whole)) * 100)

    if whole == 0 and paisa == 0:
        return "Zero Only."

    if whole == 0:
        words = "Zero"
    else:
        chunks = []
        scale_idx = 0
        rem = whole
        while rem > 0 and scale_idx < len(_SCALES):
            rem, chunk = divmod(rem, 1000)
            if chunk:
                chunk_words = _under_thousand(chunk)
                scale_label = _SCALES[scale_idx]
                chunks.append(f"{chunk_words} {scale_label}".strip())
            scale_idx += 1
        words = " ".join(reversed(chunks))

    if paisa > 0:
        paisa_words = _under_thousand(paisa)
        return f"{words} and {paisa_words} Paisa Only."
    return f"{words} Only."


TEMPLATE_FIELDS_BOOL = {
    'show_header',
    'show_logo',
    'show_tax_numbers',
    'show_contract_id',
    'show_customer_ntn',
    'show_customer_address',
    'show_po_number',
    'show_service_charges_row',
    'show_bank_details',
}

TEMPLATE_FIELDS_STR = {
    'title',
    'company_name',
    'address',
    'phone',
    'website',
    'email',
    'custom_logo_url',
    'ntn',
    'strn',
    'date_label',
    'invoice_no_label',
    'contract_label',
    'customer_label',
    'customer_ntn_label',
    'month_label',
    'period_label',
    'col_sno_label',
    'col_description_label',
    'col_qty_label',
    'col_rate_label',
    'col_amount_label',
    'col_amount_sublabel',
    'service_charges_label',
    'sales_tax_label',
    'currency_label',
    'footer_note',
    'left_signature_label',
    'right_signature_label',
    'left_signature_id',
    'right_signature_id',
    'selected_bank_account_id',
    'bank_section_title',
    'bank_account_title',
    'bank_account_number',
    'bank_name',
    'bank_iban',
    'bank_swift_code',
    'po_label',
    'po_number_default',
    'secondary_footer_note',
    'summary_title',
    'summary_left_signature_label',
    'summary_right_signature_label',
    'page2_col_description_label',
    'page2_service_line_prefix',
    'page2_salary_allowance_label',
    'page2_nb_label',
    'page2_nb_text',
    'breakdown_min_wage_label',
    'breakdown_min_wage_rate',
    'breakdown_eobi_label',
    'breakdown_eobi_rate',
    'breakdown_sessi_label',
    'breakdown_sessi_rate',
    'sst_service_desc',
    'sst_reimbursement_desc',
    'sst_col_excl_label',
    'sst_col_rate_label',
    'sst_col_tax_label',
    'sst_col_incl_label',
    'corp_account_code_default',
    'corp_for_company_label',
    'corp_eobi_rate',
    'corp_pessi_rate',
    'corp_gli_rate',
    'corp_page1_title',
    'corp_page2_title',
}


INVOICE_FORMAT_CATALOG = [
    {'code': 'CASH', 'label': 'Cash (INVOICE)', 'description': 'Standard single-page Cash Invoice'},
    {'code': 'CHEQUE', 'label': 'Cheque (SALES TAX)', 'description': 'Standard single-page Sales Tax Invoice'},
    {'code': 'TWO_PAGE_SUMMARY', 'label': '2-Page Summary + Sales Tax', 'description': 'Page 1 Location Summary + Page 2 Sales Tax Invoice'},
    {'code': 'COMPACT_SERVICES_PO', 'label': 'Services + P.O # (Compact)', 'description': '3-column Services invoice with Customer Address, P.O # & Swift Code'},
    {'code': 'COST_BREAKDOWN_MIN_WAGE', 'label': 'Cost Breakdown (Min Wage / EOBI / SESSI)', 'description': 'Sales Tax invoice with Min Wage, EOBI, SESSI & Service Charges breakdown'},
    {'code': 'TWO_PAGE_SST_REIMBURSEMENT', 'label': '2-Page SST Reimbursement Invoice', 'description': 'Page 1 Summary + Page 2 Sindh Sales Tax (9818.1000) & Reimbursement invoice'},
    {'code': 'TWO_PAGE_CORPORATE_REIMBURSABLE', 'label': '2-Page Corporate Service + Reimbursable', 'description': 'Page 1 Sales Tax Invoice (Service Charges) + Page 2 Reimbursable Invoice with manual deductions & Others'},
]


def get_company_bank_accounts(company):
    """
    Returns all active, non-deleted treasury/bank accounts for the tenant company,
    ordered with BANK accounts first so invoice bank selectors show them cleanly.
    """
    from finance.models import BankAccount
    qs = BankAccount.objects.filter(
        company=company, is_active=True, is_deleted=False
    ).order_by('account_title')
    accounts = list(qs)
    accounts.sort(key=lambda a: (0 if a.account_type == 'BANK' else 1, (a.account_title or '').lower()))
    return [
        {
            'id': str(acc.id),
            'account_type': acc.account_type,
            'account_type_display': acc.get_account_type_display(),
            'account_title': acc.account_title or '',
            'bank_name': acc.bank_name or '',
            'branch_name': acc.branch_name or '',
            'account_number': acc.account_number or '',
            'iban': acc.iban or '',
        }
        for acc in accounts
    ]


def _sanitize_digital_signatures(raw_list: Any):
    """
    Validates and normalizes the reusable per-company digital signatures library.
    Accepts up to 30 entries with base64 PNG/JPEG/WebP data URIs or safe HTTP(S)/relative paths.
    """
    import uuid
    if not isinstance(raw_list, list):
        return []
    cleaned = []
    seen_ids = set()
    allowed_prefixes = (
        'data:image/png;base64,',
        'data:image/jpeg;base64,',
        'data:image/jpg;base64,',
        'data:image/webp;base64,',
        'https://',
        'http://',
        '/',
    )
    for item in raw_list[:30]:
        if not isinstance(item, dict):
            continue
        img = str(item.get('image_data') or '').strip()
        if not img or not img.lower().startswith(allowed_prefixes):
            continue
        # Guard against excessively large JSONB payloads (~1.5 MB base64 cap)
        if len(img) > 1_500_000:
            continue
        sig_id = str(item.get('id') or '').strip() or str(uuid.uuid4())
        if sig_id in seen_ids:
            sig_id = str(uuid.uuid4())
        seen_ids.add(sig_id)
        name = str(item.get('name') or '').strip()[:120] or 'Authorized Signature'
        designation = str(item.get('designation') or '').strip()[:120]
        cleaned.append({
            'id': sig_id,
            'name': name,
            'designation': designation,
            'image_data': img,
        })
    return cleaned


def resolve_bank_account_details(company, bank_account_id: Any = None, fallback: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Resolves bank remittance details from a specific tenant BankAccount ID,
    falling back safely to template/default fields if missing or deleted.
    """
    base = dict(fallback or {})
    if bank_account_id:
        from finance.models import BankAccount
        try:
            acc = BankAccount.objects.filter(
                company=company, id=bank_account_id, is_deleted=False
            ).first()
            if acc:
                return {
                    'bank_account_id': str(acc.id),
                    'bank_name': acc.bank_name or '',
                    'account_title': acc.account_title or '',
                    'account_number': acc.account_number or '',
                    'iban': acc.iban or '',
                    'branch_name': acc.branch_name or '',
                }
        except Exception:
            pass
    return base


def resolve_signature_by_id(signatures: Any, sig_id: Any):
    if not sig_id or not isinstance(signatures, list):
        return None
    target = str(sig_id).strip()
    for s in signatures:
        if isinstance(s, dict) and str(s.get('id') or '') == target:
            return s
    return None


def get_company_branding_defaults(company) -> Dict[str, Any]:
    """
    Dynamically builds branding & bank remittance defaults for the active tenant company.
    Never hardcodes another tenant's identity.
    """
    from finance.models import SecurityFinanceConfiguration, BankAccount

    sec_cfg = SecurityFinanceConfiguration.objects.filter(
        company=company, is_deleted=False
    ).order_by('-is_active', '-created_at').first()

    active_bank = (
        BankAccount.objects.filter(company=company, is_active=True, is_deleted=False, account_type='BANK').first()
        or BankAccount.objects.filter(company=company, is_active=True, is_deleted=False).first()
    )

    sender_email = ''
    try:
        from communications.models import SenderIdentity
        sender = SenderIdentity.objects.filter(company=company, is_active=True).first()
        if sender:
            sender_email = getattr(sender, 'from_email', '') or getattr(sender, 'email', '') or ''
    except Exception:
        sender_email = ''

    logo_url = ''
    try:
        if getattr(company, 'logo', None) and getattr(company.logo, 'name', ''):
            logo_url = company.logo.url
    except Exception:
        logo_url = ''

    domain = (getattr(company, 'domain', '') or '').strip()
    website = f"www.{domain}" if (domain and '.' in domain and not domain.startswith('http')) else domain

    ntn = (
        getattr(company, 'tax_id', '')
        or getattr(company, 'tax_number', '')
        or getattr(company, 'ntn', '')
        or ''
    )
    strn = (
        getattr(company, 'strn', '')
        or (getattr(sec_cfg, 'pra_sales_tax_registration', '') if sec_cfg else '')
        or ''
    )

    bank_name = (getattr(sec_cfg, 'bank_name', '') if sec_cfg else '') or (active_bank.bank_name if active_bank else '') or ''
    bank_title = (getattr(sec_cfg, 'account_title', '') if sec_cfg else '') or (active_bank.account_title if active_bank else '') or (company.name if company else '')
    bank_no = (getattr(sec_cfg, 'account_number', '') if sec_cfg else '') or (active_bank.account_number if active_bank else '') or ''
    bank_iban = (getattr(sec_cfg, 'iban', '') if sec_cfg else '') or (active_bank.iban if active_bank else '') or ''

    return {
        'company_id': str(company.id) if company else '',
        'company_name': company.name if company else '',
        'logo_url': logo_url,
        'address': getattr(company, 'address', '') or '',
        'phone': getattr(company, 'phone', '') or '',
        'email': getattr(company, 'email', '') or sender_email or '',
        'website': website,
        'ntn': ntn,
        'strn': strn,
        'bank_name': bank_name,
        'bank_account_title': bank_title,
        'bank_account_number': bank_no,
        'bank_iban': bank_iban,
    }


def _default_cash_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'title': 'INVOICE',
        'show_header': False,
        'show_logo': False,
        'company_name': defaults['company_name'],
        'address': defaults['address'],
        'phone': defaults['phone'],
        'website': defaults['website'],
        'email': defaults['email'],
        'custom_logo_url': '',
        'show_tax_numbers': False,
        'ntn': defaults['ntn'],
        'strn': defaults['strn'],
        'date_label': 'Date',
        'invoice_no_label': 'Invoice #',
        'show_contract_id': False,
        'contract_label': 'Contract ID No',
        'customer_label': 'Customer Name',
        'show_customer_ntn': False,
        'customer_ntn_label': 'Customer NTN #',
        'month_label': 'Invoice Month',
        'period_label': 'Invoice Period',
        'col_sno_label': 'S/No',
        'col_description_label': 'Detail of Security Staff Provided',
        'col_qty_label': 'Qty',
        'col_rate_label': 'Rate Per Head',
        'col_amount_label': 'Amount',
        'col_amount_sublabel': 'PKR Rupees',
        'show_service_charges_row': False,
        'service_charges_label': 'Service Charges',
        'sales_tax_label': 'Add: Sales Tax on Service',
        'currency_label': 'PKR',
        'footer_note': 'Note: Please make the payment by 5th of each month.',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'left_signature_id': '',
        'right_signature_id': '',
        'selected_bank_account_id': '',
        'show_bank_details': False,
        'bank_section_title': 'Bank Detail',
        'bank_account_title': defaults['bank_account_title'],
        'bank_account_number': defaults['bank_account_number'],
        'bank_name': defaults['bank_name'],
        'bank_iban': defaults['bank_iban'],
    }


def _default_cheque_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    return {
        'title': 'SALES TAX INVOICE',
        'show_header': True,
        'show_logo': True,
        'company_name': defaults['company_name'],
        'address': defaults['address'],
        'phone': defaults['phone'],
        'website': defaults['website'],
        'email': defaults['email'],
        'custom_logo_url': '',
        'show_tax_numbers': True,
        'ntn': defaults['ntn'],
        'strn': defaults['strn'],
        'date_label': 'S. Tax Invoice Date',
        'invoice_no_label': 'S. Tax Invoice #',
        'show_contract_id': False,
        'contract_label': 'Contract ID No',
        'customer_label': 'Customer Name',
        'show_customer_ntn': True,
        'customer_ntn_label': 'Customer NTN #',
        'month_label': 'Invoice Month',
        'period_label': 'Invoice Period',
        'col_sno_label': 'S/No',
        'col_description_label': 'Detail of Security Staff Provided',
        'col_qty_label': 'Qty',
        'col_rate_label': 'Rate Per Head',
        'col_amount_label': 'Amount',
        'col_amount_sublabel': 'PKR Rupees',
        'show_service_charges_row': True,
        'service_charges_label': 'Service Charges',
        'sales_tax_label': 'Add: Sales Tax on Service',
        'currency_label': 'PKR',
        'footer_note': 'Note: Please make the payment by 5th of each month.',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'left_signature_id': '',
        'right_signature_id': '',
        'selected_bank_account_id': '',
        'show_bank_details': True,
        'bank_section_title': 'Bank Detail',
        'bank_account_title': defaults['bank_account_title'],
        'bank_account_number': defaults['bank_account_number'],
        'bank_name': defaults['bank_name'],
        'bank_iban': defaults['bank_iban'],
    }


def _default_two_page_summary_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format #1 multi-page layout:
      - Page 1: Location-grouped SUMMARY with S/No, Location, Staff Detail, Qty, Rate, Amount, Total + Accounts/Ops Officer signatures.
      - Page 2: SALES TAX INVOICE with per-location summary, Salary+Allowance & Service Charges split, Sales Tax, Note, N.B., Accounts/G.M signatures, and Bank Detail.
    """
    base = _default_cheque_template(defaults)
    base.update({
        'title': 'SALES TAX INVOICE',
        'show_header': True,
        'show_logo': True,
        'show_tax_numbers': True,
        'show_contract_id': True,
        'contract_label': 'Contract ID No',
        'show_customer_ntn': False,
        'show_service_charges_row': True,
        'service_charges_label': 'Service Charges',
        'sales_tax_label': 'Add:Sales Tax on Service',
        'footer_note': 'Note: With Holding Tax will be deducted on services charges',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'show_bank_details': True,
        'summary_title': 'SUMMARY',
        'summary_left_signature_label': 'ACCOUNTS OFFICER',
        'summary_right_signature_label': 'OPS OFFICER',
        'page2_col_description_label': 'Description of Services',
        'page2_service_line_prefix': 'Security Guarding Service',
        'page2_salary_allowance_label': 'Salary+Allowance',
        'page2_nb_label': 'N.B:',
        'page2_nb_text': 'Details are attached.',
    })
    return base


def _default_compact_services_po_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    """
    Compact 3-column Sales Tax Invoice format (S/No | Services | Total-PKR)
    with Customer Address, P.O #, optional Website/Email hidden by default,
    and Bank Detail including Swift Code.
    """
    base = _default_cheque_template(defaults)
    base.update({
        'title': 'SALES TAX INVOICE',
        'show_header': True,
        'show_logo': True,
        'show_tax_numbers': True,
        'show_contract_id': False,
        'show_customer_ntn': False,
        'show_customer_address': True,
        'show_po_number': True,
        'po_label': 'P.O #',
        'po_number_default': '',
        'col_sno_label': 'S/No',
        'col_description_label': 'Services',
        'col_amount_label': 'Total-PKR',
        'sales_tax_label': 'Add:Sales Tax on Service',
        'footer_note': '',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'show_bank_details': True,
        'bank_section_title': 'Bank Detail',
        'bank_swift_code': '',
    })
    return base


def _default_cost_breakdown_min_wage_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    """
    5-column Sales Tax Invoice format breaking down Salary-Minimum Wage, Eobi, Sessi,
    Service Charges, and Sales Tax with two footer notes (WHT note + payment due note).
    """
    base = _default_cheque_template(defaults)
    base.update({
        'title': 'SALES TAX INVOICE',
        'show_header': True,
        'show_logo': True,
        'show_tax_numbers': True,
        'show_contract_id': False,
        'show_customer_ntn': True,
        'customer_ntn_label': 'Customer NTN #',
        'col_sno_label': 'S/No',
        'col_description_label': 'Detail of Security Staff Provided',
        'col_qty_label': 'Qty',
        'col_rate_label': 'Rate',
        'col_amount_label': 'Amount',
        'col_amount_sublabel': 'PKR Rupees',
        'service_charges_label': 'Service Charges',
        'sales_tax_label': 'Sales Tax',
        'footer_note': 'Note: Withholding Tax will be deducted on services charges',
        'secondary_footer_note': 'Note: Please make the payment by 5th of each month.',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'show_bank_details': True,
        'bank_section_title': 'Bank Detail',
        'breakdown_min_wage_label': 'Salary-Minimum Wage',
        'breakdown_min_wage_rate': '',
        'breakdown_eobi_label': 'Eobi',
        'breakdown_eobi_rate': '',
        'breakdown_sessi_label': 'Sessi',
        'breakdown_sessi_rate': '',
    })
    return base


def _default_two_page_sst_reimbursement_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format #4 multi-page layout:
      - Page 1: 5-column SUMMARY (S/No | Detail of Security Staff Provided | Qty | Rate Per Head | Amount PKR Rupees) + Accounts/Ops signatures.
      - Page 2: 6-column SALES TAX INVOICE splitting Security Agency Services (9818.1000) + SST from Reimbursement of salary & allowances at actual, double-underlined totals, Accounts/G.M signatures, Note, and Bank Detail.
    """
    base = _default_cheque_template(defaults)
    base.update({
        'title': 'SALES TAX INVOICE',
        'show_header': True,
        'show_logo': True,
        'show_tax_numbers': True,
        'show_contract_id': True,
        'contract_label': 'Contract ID No',
        'show_customer_ntn': True,
        'customer_ntn_label': 'Customer NTN #',
        'col_sno_label': 'S/No',
        'col_description_label': 'Detail of Security Staff Provided',
        'col_qty_label': 'Qty',
        'col_rate_label': 'Rate',
        'col_amount_label': 'Amount',
        'col_amount_sublabel': 'PKR Rupees',
        'summary_title': 'SUMMARY',
        'summary_left_signature_label': 'ACCOUNTS OFFICER',
        'summary_right_signature_label': 'OPS OFFICER',
        'left_signature_label': 'ACCOUNTS OFFICER',
        'right_signature_label': 'G.M',
        'footer_note': 'Note: Please make the payment by 5th of each month.',
        'show_bank_details': True,
        'bank_section_title': 'Bank Detail',
        'sst_service_desc': 'Security Agency Services (9818.1000)',
        'sst_reimbursement_desc': 'Reimbursement of salary & allowances at actual\n(Details attached)',
        'sst_col_excl_label': 'Value Exclusive of sindh sales Tax (PKRs)',
        'sst_col_rate_label': 'Rate of Sales Tax (PKRs)',
        'sst_col_tax_label': 'Amount of Sales Tax Payable (PKRs)',
        'sst_col_incl_label': 'Value Inclusive of Sindh Sales Tax',
    })
    return base


def _default_two_page_corporate_reimbursable_template(defaults: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format #5 multi-page corporate format (full boxed layout):
      - Page 1: Sales Tax Invoice (Service Charges @ Rs:X + Sales Tax @ Y% = Net) + For Official Use Only box.
      - Page 2: Reimbursable Invoice (Gross Wages, Overtime, Arrears, Allowances, EOBI, PESSI, GLI, manual Canteen/Conveyance Deductions, Grand Total, 9 manual Others items, Net Wages) + For Official Use Only box.
    """
    base = _default_cheque_template(defaults)
    base.update({
        'title': 'Sales Tax Invoice',
        'corp_page1_title': 'Sales Tax Invoice',
        'corp_page2_title': 'Reimbursable Invoice',
        'show_header': True,
        'show_logo': True,
        'show_tax_numbers': True,
        'show_bank_details': True,
        'corp_account_code_default': "Workers' Wages",
        'corp_for_company_label': defaults.get('company_name') or '',
        'corp_eobi_rate': '',
        'corp_pessi_rate': '',
        'corp_gli_rate': '',
        'service_charges_label': 'Service Charges',
        'sales_tax_label': 'Sales Tax',
    })
    return base


def _merge_template(base: Dict[str, Any], saved: Any) -> Dict[str, Any]:
    if not isinstance(saved, dict):
        return dict(base)
    merged = dict(base)
    for k in TEMPLATE_FIELDS_BOOL:
        if k in saved and isinstance(saved[k], bool):
            merged[k] = saved[k]
    for k in TEMPLATE_FIELDS_STR:
        if k in saved and saved[k] is not None:
            val = str(saved[k])
            # For key identity/bank fields, keep dynamic company default if saved value was left empty
            if val == '' and k in {'company_name', 'bank_account_title'} and base.get(k):
                continue
            merged[k] = val
    return merged


def _find_company_module(company, create_if_missing: bool = False):
    from platform_core.models import CompanyModule, ModuleDefinition

    for code in ('billing', 'security_finance', 'finance'):
        cm = CompanyModule.objects.filter(
            company=company, module__code=code
        ).select_related('module').first()
        if cm:
            cfg = cm.configuration if isinstance(cm.configuration, dict) else {}
            if 'invoice_templates' in cfg or code == 'billing':
                return cm

    any_cm = CompanyModule.objects.filter(company=company).select_related('module').order_by('created_at').first()
    if any_cm and isinstance(any_cm.configuration, dict) and 'invoice_templates' in any_cm.configuration:
        return any_cm

    if not create_if_missing:
        return any_cm

    mod_def, _ = ModuleDefinition.objects.get_or_create(
        code='billing',
        defaults={
            'name': 'Billing & Invoicing',
            'description': 'Client invoicing and customizable tenant invoice templates.',
            'category': 'finance',
            'is_active': True,
        }
    )
    cm, _ = CompanyModule.objects.get_or_create(
        company=company,
        module=mod_def,
        defaults={'enabled': True, 'configuration': {}}
    )
    return cm


def _sanitize_rate_decimal(raw_val: Any) -> float:
    try:
        dec = Decimal(str(raw_val if raw_val not in (None, '') else '0')).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
        if dec < Decimal('0.00'):
            return 0.0
        return float(dec)
    except Exception:
        return 0.0


def get_client_statutory_rates(company) -> Dict[str, Any]:
    """
    Returns per-company one-time client invoice rates for EOBI, SESSI/PESSI, and GLI (GFL).
    Stored in platform_core.CompanyModule.configuration['client_statutory_rates'] with strict tenant isolation.
    """
    cm = _find_company_module(company, create_if_missing=False)
    stored = {}
    if cm and isinstance(cm.configuration, dict):
        raw = cm.configuration.get('client_statutory_rates')
        if isinstance(raw, dict):
            stored = raw
    return {
        'eobi_rate': _sanitize_rate_decimal(stored.get('eobi_rate', 0)),
        'sessi_rate': _sanitize_rate_decimal(stored.get('sessi_rate', 0)),
        'gli_rate': _sanitize_rate_decimal(stored.get('gli_rate', 0)),
        'configured': bool(stored.get('configured', False)),
        'updated_at': stored.get('updated_at') or '',
        'updated_by': stored.get('updated_by') or '',
    }


def save_client_statutory_rates(company, payload: Dict[str, Any], user=None) -> Dict[str, Any]:
    """
    Saves per-company global client invoice statutory rates (EOBI, SESSI/PESSI, GLI/GFL).
    Applies to all client invoices using formats containing those statutory rows (until approved/locked).
    """
    from django.utils import timezone

    cm = _find_company_module(company, create_if_missing=True)
    cfg = dict(cm.configuration) if isinstance(cm.configuration, dict) else {}

    updated_by = ''
    if user is not None:
        full_name = ''
        try:
            full_name = user.get_full_name()
        except Exception:
            full_name = ''
        updated_by = (full_name or getattr(user, 'email', '') or getattr(user, 'username', '') or '').strip()[:120]

    data = {
        'eobi_rate': _sanitize_rate_decimal(payload.get('eobi_rate', 0)),
        'sessi_rate': _sanitize_rate_decimal(payload.get('sessi_rate', 0)),
        'gli_rate': _sanitize_rate_decimal(payload.get('gli_rate', 0)),
        'configured': True,
        'updated_at': timezone.now().isoformat(),
        'updated_by': updated_by,
    }
    cfg['client_statutory_rates'] = data
    cm.configuration = cfg
    cm.save(update_fields=['configuration', 'updated_at'])
    return get_client_statutory_rates(company)


def get_invoice_templates(company) -> Dict[str, Any]:
    """
    Returns all invoice templates, format catalog, company defaults, bank accounts, digital signatures,
    and global client statutory rates (EOBI, SESSI, GLI) for the given tenant company.
    """
    defaults = get_company_branding_defaults(company)
    cash_base = _default_cash_template(defaults)
    cheque_base = _default_cheque_template(defaults)
    two_page_base = _default_two_page_summary_template(defaults)
    compact_po_base = _default_compact_services_po_template(defaults)
    min_wage_base = _default_cost_breakdown_min_wage_template(defaults)
    sst_reimb_base = _default_two_page_sst_reimbursement_template(defaults)
    corp_reimb_base = _default_two_page_corporate_reimbursable_template(defaults)

    cm = _find_company_module(company, create_if_missing=False)
    stored = {}
    if cm and isinstance(cm.configuration, dict):
        stored = cm.configuration.get('invoice_templates') or {}

    return {
        'cash': _merge_template(cash_base, stored.get('cash')),
        'cheque': _merge_template(cheque_base, stored.get('cheque')),
        'two_page_summary': _merge_template(two_page_base, stored.get('two_page_summary')),
        'compact_services_po': _merge_template(compact_po_base, stored.get('compact_services_po')),
        'cost_breakdown_min_wage': _merge_template(min_wage_base, stored.get('cost_breakdown_min_wage')),
        'two_page_sst_reimbursement': _merge_template(sst_reimb_base, stored.get('two_page_sst_reimbursement')),
        'two_page_corporate_reimbursable': _merge_template(corp_reimb_base, stored.get('two_page_corporate_reimbursable')),
        'available_formats': list(INVOICE_FORMAT_CATALOG),
        'company_defaults': defaults,
        'bank_accounts': get_company_bank_accounts(company),
        'digital_signatures': _sanitize_digital_signatures(stored.get('digital_signatures') or []),
        'client_statutory_rates': get_client_statutory_rates(company),
    }


def save_invoice_templates(company, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Saves edited invoice templates and the reusable digital signatures library
    into the tenant's CompanyModule.configuration.
    """
    defaults = get_company_branding_defaults(company)
    cm = _find_company_module(company, create_if_missing=True)

    cfg = dict(cm.configuration) if isinstance(cm.configuration, dict) else {}
    existing = dict(cfg.get('invoice_templates') or {})

    if isinstance(payload.get('cash'), dict):
        existing['cash'] = _merge_template(_default_cash_template(defaults), payload['cash'])
    elif 'cash' not in existing:
        existing['cash'] = _default_cash_template(defaults)

    if isinstance(payload.get('cheque'), dict):
        existing['cheque'] = _merge_template(_default_cheque_template(defaults), payload['cheque'])
    elif 'cheque' not in existing:
        existing['cheque'] = _default_cheque_template(defaults)

    if isinstance(payload.get('two_page_summary'), dict):
        existing['two_page_summary'] = _merge_template(_default_two_page_summary_template(defaults), payload['two_page_summary'])
    elif 'two_page_summary' not in existing:
        existing['two_page_summary'] = _default_two_page_summary_template(defaults)

    if isinstance(payload.get('compact_services_po'), dict):
        existing['compact_services_po'] = _merge_template(_default_compact_services_po_template(defaults), payload['compact_services_po'])
    elif 'compact_services_po' not in existing:
        existing['compact_services_po'] = _default_compact_services_po_template(defaults)

    if isinstance(payload.get('cost_breakdown_min_wage'), dict):
        existing['cost_breakdown_min_wage'] = _merge_template(_default_cost_breakdown_min_wage_template(defaults), payload['cost_breakdown_min_wage'])
    elif 'cost_breakdown_min_wage' not in existing:
        existing['cost_breakdown_min_wage'] = _default_cost_breakdown_min_wage_template(defaults)

    if isinstance(payload.get('two_page_sst_reimbursement'), dict):
        existing['two_page_sst_reimbursement'] = _merge_template(_default_two_page_sst_reimbursement_template(defaults), payload['two_page_sst_reimbursement'])
    elif 'two_page_sst_reimbursement' not in existing:
        existing['two_page_sst_reimbursement'] = _default_two_page_sst_reimbursement_template(defaults)

    if isinstance(payload.get('two_page_corporate_reimbursable'), dict):
        existing['two_page_corporate_reimbursable'] = _merge_template(_default_two_page_corporate_reimbursable_template(defaults), payload['two_page_corporate_reimbursable'])
    elif 'two_page_corporate_reimbursable' not in existing:
        existing['two_page_corporate_reimbursable'] = _default_two_page_corporate_reimbursable_template(defaults)

    if 'digital_signatures' in payload and isinstance(payload.get('digital_signatures'), list):
        existing['digital_signatures'] = _sanitize_digital_signatures(payload.get('digital_signatures'))

    cfg['invoice_templates'] = existing
    cm.configuration = cfg
    cm.save(update_fields=['configuration', 'updated_at'])

    return get_invoice_templates(company)
