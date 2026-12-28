import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceTemplateMode,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
  CorporateFormatData,
} from '../api';
import { TwoPageSummaryInvoiceSheet } from './TwoPageSummaryInvoiceSheet';
import { CompactServicesPoInvoiceSheet } from './CompactServicesPoInvoiceSheet';
import { CostBreakdownInvoiceSheet } from './CostBreakdownInvoiceSheet';
import { TwoPageSstReimbursementInvoiceSheet } from './TwoPageSstReimbursementInvoiceSheet';
import { TwoPageCorporateReimbursableSheet } from './TwoPageCorporateReimbursableSheet';

interface InvoiceDocumentSheetProps {
  context: InvoicePreviewContext;
  modeOverride?: InvoiceTemplateMode;
  templateOverride?: InvoiceTemplateConfig;
  bankAccountOverride?: InvoiceBankAccountOption | null;
  leftSignatureIdOverride?: string;
  rightSignatureIdOverride?: string;
  digitalSignaturesOverride?: DigitalSignatureItem[];
  poNumberOverride?: string;
  formatDataOverride?: CorporateFormatData;
}

const ONES = [
  '', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine',
  'Ten', 'Eleven', 'Twelve', 'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen',
  'Seventeen', 'Eighteen', 'Nineteen',
];
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];
const SCALES = ['', 'Thousand', 'Million', 'Billion', 'Trillion'];

function underThousand(n: number): string {
  const parts: string[] = [];
  const hundreds = Math.floor(n / 100);
  const rem = n % 100;
  if (hundreds > 0) {
    parts.push(`${ONES[hundreds]} Hundred`);
    if (rem > 0) parts.push('and');
  }
  if (rem > 0) {
    if (rem < 20) {
      parts.push(ONES[rem]);
    } else {
      const t = Math.floor(rem / 10);
      const o = rem % 10;
      parts.push(o > 0 ? `${TENS[t]} ${ONES[o]}` : TENS[t]);
    }
  }
  return parts.join(' ');
}

function amountToWordsPkr(amount: number): string {
  const safe = Number.isFinite(amount) ? Math.abs(amount) : 0;
  const rounded = Math.round(safe * 100) / 100;
  const whole = Math.floor(rounded);
  const paisa = Math.round((rounded - whole) * 100);

  if (whole === 0 && paisa === 0) return 'Zero Only.';

  let words = '';
  if (whole === 0) {
    words = 'Zero';
  } else {
    const chunks: string[] = [];
    let rem = whole;
    let scaleIdx = 0;
    while (rem > 0 && scaleIdx < SCALES.length) {
      const chunk = rem % 1000;
      rem = Math.floor(rem / 1000);
      if (chunk > 0) {
        const cw = underThousand(chunk);
        const sl = SCALES[scaleIdx];
        chunks.push(sl ? `${cw} ${sl}` : cw);
      }
      scaleIdx += 1;
    }
    words = chunks.reverse().join(' ');
  }

  if (paisa > 0) {
    return `${words} and ${underThousand(paisa)} Paisa Only.`;
  }
  return `${words} Only.`;
}

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

function formatDisplayDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  return `${parts[2]}-${parts[1]}-${parts[0]}`;
}

function formatMonthTitle(ym?: string): string {
  if (!ym) return '-';
  const parts = ym.split('-');
  if (parts.length !== 2) return ym;
  const idx = Number(parts[1]) - 1;
  const name = MONTH_NAMES[idx] || parts[1];
  return `${name}- ${parts[0]}`;
}

function formatLongDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const idx = Number(parts[1]) - 1;
  const name = MONTH_NAMES[idx] || parts[1];
  return `${name} ${Number(parts[2])}, ${parts[0]}`;
}

const NUM_FONT_STYLE: React.CSSProperties = {
  fontFamily: "'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
  fontVariantNumeric: 'lining-nums tabular-nums',
};

function renderCleanNumbers(value: string | number | undefined | null): React.ReactNode {
  const text = String(value ?? '');
  if (!text) return text;
  const parts = text.split(/(\d[\d,./:%-]*\d|\d+)/g);
  return parts.map((part, idx) =>
    /^\d[\d,./:%-]*$/.test(part) ? (
      <span key={idx} style={NUM_FONT_STYLE}>
        {part}
      </span>
    ) : (
      part
    )
  );
}

function fmtMoney(n?: number): string {
  const num = Number(n || 0);
  const hasDecimals = Math.abs(num - Math.round(num)) > 0.004;
  return num.toLocaleString(undefined, {
    minimumFractionDigits: hasDecimals ? 2 : 0,
    maximumFractionDigits: hasDecimals ? 2 : 0,
  });
}

export const InvoiceDocumentSheet: React.FC<InvoiceDocumentSheetProps> = ({
  context,
  modeOverride,
  templateOverride,
  bankAccountOverride,
  leftSignatureIdOverride,
  rightSignatureIdOverride,
  digitalSignaturesOverride,
  poNumberOverride,
  formatDataOverride,
}) => {
  const mode: InvoiceTemplateMode = modeOverride || context.template_mode || 'CASH';

  if (mode === 'TWO_PAGE_SUMMARY') {
    return (
      <TwoPageSummaryInvoiceSheet
        context={context}
        templateOverride={templateOverride || context.templates?.two_page_summary || context.templates?.cheque}
        bankAccountOverride={bankAccountOverride}
        leftSignatureIdOverride={leftSignatureIdOverride}
        rightSignatureIdOverride={rightSignatureIdOverride}
        digitalSignaturesOverride={digitalSignaturesOverride}
        amountToWordsPkr={amountToWordsPkr}
        renderCleanNumbers={renderCleanNumbers}
        fmtMoney={fmtMoney}
      />
    );
  }

  if (mode === 'COMPACT_SERVICES_PO') {
    return (
      <CompactServicesPoInvoiceSheet
        context={context}
        templateOverride={templateOverride || context.templates?.compact_services_po || context.templates?.cheque}
        bankAccountOverride={bankAccountOverride}
        leftSignatureIdOverride={leftSignatureIdOverride}
        rightSignatureIdOverride={rightSignatureIdOverride}
        digitalSignaturesOverride={digitalSignaturesOverride}
        poNumberOverride={poNumberOverride}
        amountToWordsPkr={amountToWordsPkr}
        renderCleanNumbers={renderCleanNumbers}
        fmtMoney={fmtMoney}
      />
    );
  }

  if (mode === 'COST_BREAKDOWN_MIN_WAGE') {
    return (
      <CostBreakdownInvoiceSheet
        context={context}
        templateOverride={templateOverride || context.templates?.cost_breakdown_min_wage || context.templates?.cheque}
        bankAccountOverride={bankAccountOverride}
        leftSignatureIdOverride={leftSignatureIdOverride}
        rightSignatureIdOverride={rightSignatureIdOverride}
        digitalSignaturesOverride={digitalSignaturesOverride}
        amountToWordsPkr={amountToWordsPkr}
        renderCleanNumbers={renderCleanNumbers}
        fmtMoney={fmtMoney}
      />
    );
  }

  if (mode === 'TWO_PAGE_SST_REIMBURSEMENT') {
    return (
      <TwoPageSstReimbursementInvoiceSheet
        context={context}
        templateOverride={templateOverride || context.templates?.two_page_sst_reimbursement || context.templates?.cheque}
        bankAccountOverride={bankAccountOverride}
        leftSignatureIdOverride={leftSignatureIdOverride}
        rightSignatureIdOverride={rightSignatureIdOverride}
        digitalSignaturesOverride={digitalSignaturesOverride}
        amountToWordsPkr={amountToWordsPkr}
        renderCleanNumbers={renderCleanNumbers}
        fmtMoney={fmtMoney}
      />
    );
  }

  if (mode === 'TWO_PAGE_CORPORATE_REIMBURSABLE') {
    return (
      <TwoPageCorporateReimbursableSheet
        context={context}
        templateOverride={templateOverride || context.templates?.two_page_corporate_reimbursable || context.templates?.cheque}
        bankAccountOverride={bankAccountOverride}
        leftSignatureIdOverride={leftSignatureIdOverride}
        rightSignatureIdOverride={rightSignatureIdOverride}
        digitalSignaturesOverride={digitalSignaturesOverride}
        formatDataOverride={formatDataOverride}
        amountToWordsPkr={amountToWordsPkr}
        fmtMoney={fmtMoney}
      />
    );
  }

  const tpl: InvoiceTemplateConfig =
    templateOverride ||
    (mode === 'CHEQUE' ? context.templates?.cheque : context.templates?.cash) ||
    ({} as InvoiceTemplateConfig);

  const comp = context.company || { id: '', name: '', address: '', phone: '', email: '' };
  const client = context.client || { id: null, name: 'Unknown Client', billing_address: '' };
  const inv = context.invoice || ({} as InvoicePreviewContext['invoice']);
  const lines = context.lines || [];
  const sc = context.service_charges || {
    has_breakdown: false,
    per_guard: 0,
    quantity: 0,
    amount: 0,
    guards_subtotal: Number(inv.subtotal || context.subtotal || 0),
    sales_tax_basis: 'MANUAL',
    sales_tax_rate: Number(context.tax_rate || 0),
    sales_tax_amount: Number(inv.tax_amount || context.tax_amount || 0),
  };

  const subtotal = Number(inv.subtotal ?? context.subtotal ?? 0);
  const taxAmount = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const taxRate = Number(inv.tax_rate ?? context.tax_rate ?? 0);
  const grandTotal = Number(inv.grand_total ?? context.grand_total ?? 0);
  const currLabel = tpl.currency_label || inv.currency || context.currency || 'PKR';

  const logoSrc = tpl.custom_logo_url || comp.logo_url || '';
  const companyDisplayName = tpl.company_name || comp.name || 'Company';
  const companyAddress = tpl.address || comp.address || '';
  const companyPhone = tpl.phone || comp.phone || '';
  const companyWebsite = tpl.website || comp.website || '';
  const companyEmail = tpl.email || comp.email || '';
  const companyNtn = tpl.ntn || comp.ntn || '';
  const companyStrn = tpl.strn || comp.strn || '';

  const companyBanks = context.bank_accounts || context.templates?.bank_accounts || [];
  const selectedTplBank =
    !bankAccountOverride && tpl.selected_bank_account_id
      ? companyBanks.find((b) => String(b.id) === String(tpl.selected_bank_account_id)) || null
      : null;
  const effectiveBank = bankAccountOverride || selectedTplBank;

  const bankTitle = effectiveBank
    ? effectiveBank.account_title || companyDisplayName
    : tpl.bank_account_title || context.bank_details?.account_title || companyDisplayName;
  const bankNo = effectiveBank
    ? effectiveBank.account_number || ''
    : tpl.bank_account_number || context.bank_details?.account_number || '';
  const bankName = effectiveBank
    ? effectiveBank.bank_name || ''
    : tpl.bank_name || context.bank_details?.bank_name || '';
  const bankIban = effectiveBank
    ? effectiveBank.iban || ''
    : tpl.bank_iban || context.bank_details?.iban || '';

  const signaturesLibrary =
    digitalSignaturesOverride ?? context.digital_signatures ?? context.templates?.digital_signatures ?? [];
  const effectiveLeftSigId =
    leftSignatureIdOverride !== undefined ? leftSignatureIdOverride : tpl.left_signature_id || '';
  const effectiveRightSigId =
    rightSignatureIdOverride !== undefined ? rightSignatureIdOverride : tpl.right_signature_id || '';
  const leftSignature = effectiveLeftSigId
    ? signaturesLibrary.find((s) => String(s.id) === String(effectiveLeftSigId)) || null
    : null;
  const rightSignature = effectiveRightSigId
    ? signaturesLibrary.find((s) => String(s.id) === String(effectiveRightSigId)) || null
    : null;

  const isTemporary =
    Boolean(context.is_temporary_service) ||
    (inv.notes || '').includes('[TSR:') ||
    (inv.notes || '').includes('[TEMPORARY_SERVICE]') ||
    (inv.notes || '').toLowerCase().includes('temporary event service') ||
    (inv.notes || '').toLowerCase().includes('temporary security') ||
    (client.name || '').toLowerCase().includes('temporary service') ||
    lines.some((l) => l.line_type === 'TEMPORARY_SERVICE');

  const periodText =
    context.period_display ||
    (inv.period_start && inv.period_end
      ? inv.period_start === inv.period_end
        ? `From ${formatLongDate(inv.period_start)}`
        : `From ${formatLongDate(inv.period_start)} To ${formatLongDate(inv.period_end)}`
      : '-');

  const displayCustomerName = isTemporary && client.name
    ? client.name.replace(/--\s*temporary service.*$/i, '').trim()
    : client.name;

  const isScLine = (l: any) =>
    l.line_type === 'SERVICE_CHARGES' || (l.description || '').toLowerCase().includes('service charges');
  const isFoodLine = (l: any) =>
    l.line_type === 'FOOD_ALLOWANCE' || l.line_type === 'ALLOWANCE' || (l.description || '').toLowerCase().includes('food allowance');

  const isZeroRetainerPlaceholder = (l: any) =>
    /^CRM Retainer Security/i.test((l.description || '').trim()) &&
    Number(l.unit_rate || 0) === 0 &&
    Number(l.line_subtotal || 0) === 0;

  const staffLines = lines.filter((l) => !isScLine(l) && !isFoodLine(l) && !isZeroRetainerPlaceholder(l));
  const foodLines = lines.filter((l) => isFoodLine(l));
  const foodAllowanceVal = Number(context.food_allowance || 0);
  const foodPerGuardVal = Number(context.food_allowance_per_guard || 0);
  const showExtraFood = foodLines.length === 0 && foodAllowanceVal > 0;

  const distinctStaffSites = new Set(
    staffLines
      .map((l) => String(l.site_name || '').trim())
      .filter((s) => s && s.toLowerCase() !== 'general site')
  );
  const groupingMode = String((inv as any).grouping_mode || '').toUpperCase();
  const isCombinedInvoice =
    groupingMode === 'CONSOLIDATED' ||
    groupingMode === 'CUSTOM_GROUPS' ||
    distinctStaffSites.size > 1 ||
    (context.sites_breakdown?.length || 0) > 1;

  const totalQty =
    sc.quantity > 0
      ? sc.quantity
      : staffLines.reduce((acc, l) => acc + Number(l.quantity || 0), 0) || 1;

  const effectiveTaxAmount = mode === 'CASH' ? 0 : taxAmount;
  const scLinesSum = lines.filter((l) => isScLine(l)).reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0);
  const effectiveGrandTotal =
    mode === 'CASH' && modeOverride === 'CASH' && lines.length > 0
      ? [...staffLines, ...foodLines].reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0) + (showExtraFood ? foodAllowanceVal : 0)
      : Math.max(0, grandTotal - scLinesSum);

  const displayTaxRate =
    sc.sales_tax_rate > 0
      ? sc.sales_tax_rate
      : (taxRate > 0 ? taxRate : 0);

  // Ordered post-description rows rendered WITHOUT S/No in Box 2 (Food Allowance, Sales Tax)
  const summaryRows: Array<{ desc: string; qty: string; rate: string; amount: string }> = [];
  if (foodLines.length > 0) {
    foodLines.forEach((fl) => {
      const desc = (fl.description || 'Food Allowance')
        .replace(/\s*\(CRM Rate[^)]*\)/gi, '')
        .replace(/\s*@\s*/g, ' (at) ')
        .trim();
      summaryRows.push({
        desc,
        qty: String(fl.quantity ?? 1),
        rate: fmtMoney(fl.unit_rate),
        amount: fmtMoney(fl.line_subtotal),
      });
    });
  } else if (showExtraFood) {
    const faQty = foodPerGuardVal > 0 ? totalQty : 1;
    const faRate = foodPerGuardVal > 0 ? foodPerGuardVal : foodAllowanceVal;
    summaryRows.push({
      desc: 'Food Allowance',
      qty: String(faQty),
      rate: fmtMoney(faRate),
      amount: fmtMoney(foodAllowanceVal),
    });
  }

  if (mode === 'CHEQUE') {
    const scLineItems = lines.filter((l) => isScLine(l));
    const scDisplayAmt = Number(sc.amount || 0) > 0 ? Number(sc.amount) : scLinesSum;
    if (scDisplayAmt > 0) {
      const scQtyVal = sc.quantity > 0 ? sc.quantity : (scLineItems[0]?.quantity || totalQty);
      const scPerHeadVal =
        Number(sc.per_guard || 0) > 0
          ? Number(sc.per_guard)
          : (scLineItems[0]?.unit_rate ? Number(scLineItems[0].unit_rate) : (scQtyVal > 0 ? scDisplayAmt / scQtyVal : scDisplayAmt));
      summaryRows.push({
        desc: tpl.service_charges_label || 'Service Charges',
        qty: String(scQtyVal),
        rate: fmtMoney(scPerHeadVal),
        amount: fmtMoney(scDisplayAmt),
      });
    }
    if (effectiveTaxAmount > 0 || displayTaxRate > 0) {
      const rateLbl = displayTaxRate > 0 ? `${displayTaxRate % 1 === 0 ? displayTaxRate.toFixed(0) : displayTaxRate.toFixed(2)}%` : '';
      summaryRows.push({
        desc: `${tpl.sales_tax_label || 'Add: Sales Tax on Service'} ${rateLbl}`.trim(),
        qty: '',
        rate: rateLbl || '-',
        amount: fmtMoney(effectiveTaxAmount),
      });
    }
  }

  return (
    <div
      className="invoice-doc-sheet"
      style={{
        background: '#ffffff',
        color: '#0f172a',
        fontFamily: "Georgia, 'Times New Roman', serif",
        padding: '28px 34px',
        maxWidth: '780px',
        margin: '0 auto',
        fontSize: '13.5px',
        lineHeight: 1.45,
      }}
    >
      <style>{`
        .invoice-doc-sheet table.invoice-doc-table {
          width: 100%;
          border-collapse: collapse !important;
          border-radius: 0 !important;
          overflow: visible !important;
          border: 1.5px solid #0f172a !important;
          background-color: #ffffff !important;
        }
        .invoice-doc-sheet table.invoice-doc-table th,
        .invoice-doc-sheet table.invoice-doc-table td {
          border: 1px solid #0f172a !important;
          color: #0f172a;
          font-size: 13.5px;
        }
        .invoice-doc-sheet table.invoice-doc-table thead th {
          border: 1.5px solid #0f172a !important;
          background-color: #ffffff !important;
          color: #0f172a !important;
          text-transform: none !important;
          font-weight: 700 !important;
        }
        .invoice-doc-sheet table.invoice-doc-table tbody tr:hover td {
          background-color: transparent !important;
        }
        .invoice-doc-sheet table.invoice-doc-table tbody tr.invoice-summary-row td {
          background-color: #f8fafc !important;
        }
        .invoice-doc-sheet table.invoice-doc-table tbody tr.invoice-total-top td {
          border-top: 2px solid #0f172a !important;
          border-bottom: none !important;
        }
        .invoice-doc-sheet table.invoice-doc-table tbody tr.invoice-total-bottom td {
          border-top: none !important;
          border-bottom: 1.5px solid #0f172a !important;
        }
        .invoice-doc-sheet table.invoice-doc-meta,
        .invoice-doc-sheet table.invoice-doc-meta td {
          border-radius: 0 !important;
          overflow: visible !important;
          background: transparent !important;
          border: none !important;
        }
        .invoice-doc-sheet table.invoice-doc-meta tr:hover td {
          background: transparent !important;
        }
        .invoice-doc-sheet table.invoice-doc-bank {
          border-radius: 0 !important;
          overflow: visible !important;
          border-collapse: collapse !important;
          background: #ffffff !important;
        }
      `}</style>
      {/* Dynamic Multi-Tenant Header (Enabled by default on Cheque / Sales Tax Invoice) */}
      {tpl.show_header && (
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            borderBottom: '3px solid #7f1d1d',
            paddingBottom: '10px',
            marginBottom: '14px',
            gap: '16px',
          }}
        >
          <div style={{ minWidth: '120px', display: 'flex', alignItems: 'center' }}>
            {tpl.show_logo && logoSrc ? (
              <img
                src={logoSrc}
                alt={companyDisplayName}
                style={{ maxHeight: '78px', maxWidth: '140px', objectFit: 'contain' }}
              />
            ) : (
              <div
                style={{
                  width: '72px',
                  height: '72px',
                  borderRadius: '12px',
                  border: '2px solid #0f172a',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: 'system-ui, sans-serif',
                  fontWeight: 800,
                  fontSize: '20px',
                  letterSpacing: '1px',
                  color: '#0f172a',
                  background: '#f8fafc',
                }}
              >
                {companyDisplayName
                  .split(/\s+/)
                  .filter(Boolean)
                  .slice(0, 2)
                  .map((w) => w[0]?.toUpperCase() || '')
                  .join('')}
              </div>
            )}
          </div>

          <div style={{ textAlign: 'right', fontFamily: 'system-ui, -apple-system, sans-serif' }}>
            <div style={{ fontSize: '21px', fontWeight: 800, color: '#0f172a', letterSpacing: '0.3px' }}>
              {companyDisplayName}
            </div>
            {companyAddress && (
              <div style={{ fontSize: '11.5px', color: '#334155', marginTop: '2px', whiteSpace: 'pre-line' }}>
                {renderCleanNumbers(companyAddress)}
              </div>
            )}
            {companyPhone && (
              <div style={{ fontSize: '11.5px', color: '#334155', marginTop: '2px' }}>
                Ph: {renderCleanNumbers(companyPhone)}
              </div>
            )}
            {(companyWebsite || companyEmail) && (
              <div style={{ fontSize: '11.5px', color: '#1e293b', marginTop: '2px' }}>
                {[companyWebsite, companyEmail].filter(Boolean).join('  |  ')}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Title Box (Image 3 = Boxed Bold Underlined INVOICE; Image 4 = Bold Italic Underlined SALES TAX INVOICE) */}
      {mode === 'CHEQUE' ? (
        <div style={{ textAlign: 'center', margin: '6px 0 14px 0' }}>
          <div
            style={{
              fontSize: '20px',
              fontWeight: 800,
              fontStyle: 'italic',
              textDecoration: 'underline',
              letterSpacing: '0.5px',
            }}
          >
            {isTemporary
              ? (tpl.title ? `${tpl.title} (TEMPORARY SERVICES)` : 'SALES TAX INVOICE (TEMPORARY SERVICES)')
              : (tpl.title || 'SALES TAX INVOICE')}
          </div>
          {isTemporary && (
            <div style={{ marginTop: '4px' }}>
              <span
                style={{
                  display: 'inline-block',
                  background: '#eff6ff',
                  color: '#1d4ed8',
                  border: '1px solid #bfdbfe',
                  borderRadius: '4px',
                  padding: '2px 10px',
                  fontSize: '11px',
                  fontWeight: 700,
                  letterSpacing: '0.6px',
                  textTransform: 'uppercase',
                  fontFamily: 'system-ui, -apple-system, sans-serif',
                }}
              >
                Temporary Security Services
              </span>
            </div>
          )}
        </div>
      ) : (
        <div
          style={{
            textAlign: 'center',
            border: '2px solid #0f172a',
            padding: '10px 16px',
            marginBottom: '16px',
          }}
        >
          <span
            style={{
              fontFamily: 'system-ui, sans-serif',
              fontSize: '28px',
              fontWeight: 800,
              textDecoration: 'underline',
              letterSpacing: '1px',
            }}
          >
            {isTemporary
              ? (tpl.title ? `${tpl.title} (TEMPORARY SERVICES)` : 'INVOICE (TEMPORARY SERVICES)')
              : (tpl.title || 'INVOICE')}
          </span>
          {isTemporary && (
            <div
              style={{
                marginTop: '6px',
                fontSize: '12px',
                fontWeight: 700,
                color: '#1d4ed8',
                letterSpacing: '0.6px',
                textTransform: 'uppercase',
              }}
            >
              Temporary Security Services
            </div>
          )}
        </div>
      )}

      {/* Metadata Section */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          gap: '16px',
          marginBottom: '16px',
        }}
      >
        <table className="invoice-doc-meta" style={{ borderCollapse: 'collapse', fontSize: '13.5px' }}>
          <tbody>
            <tr>
              <td style={{ padding: '2px 10px 2px 0', minWidth: '155px' }}>
                {tpl.date_label || (mode === 'CHEQUE' ? 'S. Tax Invoice Date' : 'Date')}
              </td>
              <td style={{ padding: '2px 8px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(formatDisplayDate(inv.invoice_date || context.invoice_date))}</td>
            </tr>
            <tr>
              <td style={{ padding: '2px 10px 2px 0' }}>
                {tpl.invoice_no_label || (mode === 'CHEQUE' ? 'S. Tax Invoice #' : 'Invoice #')}
              </td>
              <td style={{ padding: '2px 8px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(inv.invoice_number || context.invoice_number)}</td>
            </tr>
            <tr>
              <td style={{ padding: '2px 10px 2px 0' }}>{tpl.customer_label || 'Customer Name'}</td>
              <td style={{ padding: '2px 8px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{displayCustomerName}</td>
            </tr>
            {tpl.show_customer_ntn && (
              <tr>
                <td style={{ padding: '2px 10px 2px 0' }}>{tpl.customer_ntn_label || 'Customer NTN #'}</td>
                <td style={{ padding: '2px 8px' }}>:</td>
                <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(client.ntn || '-')}</td>
              </tr>
            )}
            {isTemporary && (
              <tr>
                <td style={{ padding: '2px 10px 2px 0' }}>Service Type</td>
                <td style={{ padding: '2px 8px' }}>:</td>
                <td style={{ padding: '2px 0', fontWeight: 700, color: '#1e40af' }}>
                  Temporary Security Service
                </td>
              </tr>
            )}
            <tr>
              <td style={{ padding: '2px 10px 2px 0' }}>{tpl.month_label || 'Invoice Month'}</td>
              <td style={{ padding: '2px 8px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(formatMonthTitle(inv.billing_month || context.billing_month))}</td>
            </tr>
            <tr>
              <td style={{ padding: '2px 10px 2px 0' }}>{tpl.period_label || 'Invoice Period'}</td>
              <td style={{ padding: '2px 8px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(periodText)}</td>
            </tr>
          </tbody>
        </table>

        {tpl.show_tax_numbers && (
          <table className="invoice-doc-meta" style={{ borderCollapse: 'collapse', fontSize: '13px', fontWeight: 700 }}>
            <tbody>
              <tr>
                <td style={{ padding: '2px 14px 2px 0', textAlign: 'left' }}>NTN No:</td>
                <td style={{ padding: '2px 0', textAlign: 'right' }}>{renderCleanNumbers(companyNtn || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 14px 2px 0', textAlign: 'left' }}>S. Tax No:</td>
                <td style={{ padding: '2px 0', textAlign: 'right' }}>{renderCleanNumbers(companyStrn || '-')}</td>
              </tr>
            </tbody>
          </table>
        )}
      </div>

      {/* Box 1: Details of Security Staff Provided */}
      <table
        className="invoice-doc-table"
        style={{
          width: '100%',
          borderCollapse: 'collapse',
          border: '1.5px solid #0f172a',
          fontSize: '13.5px',
          tableLayout: 'fixed',
        }}
      >
        <colgroup>
          <col style={{ width: '50px' }} />
          {isCombinedInvoice && <col style={{ width: '155px' }} />}
          <col />
          <col style={{ width: '60px' }} />
          <col style={{ width: '110px' }} />
          <col style={{ width: '125px' }} />
        </colgroup>
        <thead>
          <tr>
            <th style={{ border: '1.5px solid #0f172a', padding: '6px 8px', width: '50px', textAlign: 'center' }}>
              {tpl.col_sno_label || 'S/No'}
            </th>
            {isCombinedInvoice && (
              <th style={{ border: '1.5px solid #0f172a', padding: '6px 8px', width: '155px', textAlign: 'center' }}>
                Location
              </th>
            )}
            <th style={{ border: '1.5px solid #0f172a', padding: '6px 10px', textAlign: 'center' }}>
              {tpl.col_description_label || 'Detail of Security Staff Provided'}
            </th>
            <th style={{ border: '1.5px solid #0f172a', padding: '6px 8px', width: '60px', textAlign: 'center' }}>
              {tpl.col_qty_label || 'Qty'}
            </th>
            <th style={{ border: '1.5px solid #0f172a', padding: '6px 8px', width: '110px', textAlign: 'center' }}>
              <div style={{ fontWeight: 700 }}>{tpl.col_rate_label || 'Rate Per Head'}</div>
            </th>
            <th style={{ border: '1.5px solid #0f172a', padding: '6px 8px', width: '125px', textAlign: 'center' }}>
              <div style={{ fontWeight: 700 }}>{tpl.col_amount_label || 'Amount'}</div>
              <div style={{ fontSize: '11px', fontWeight: 400 }}>{tpl.col_amount_sublabel || 'PKR Rupees'}</div>
            </th>
          </tr>
        </thead>
        <tbody>
          {staffLines.length === 0 ? (
            <tr>
              <td style={{ border: '1px solid #0f172a', padding: '8px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>1</span>
              </td>
              {isCombinedInvoice && (
                <td style={{ border: '1px solid #0f172a', padding: '8px 10px', fontWeight: 600 }}>
                  {renderCleanNumbers((inv as any).location_group_name || '-')}
                </td>
              )}
              <td style={{ border: '1px solid #0f172a', padding: '8px 10px' }}>Security Personnel Services</td>
              <td style={{ border: '1px solid #0f172a', padding: '8px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>1</span>
              </td>
              <td style={{ border: '1px solid #0f172a', padding: '8px 10px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(subtotal)}</span>
              </td>
              <td style={{ border: '1px solid #0f172a', padding: '8px 10px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(subtotal)}</span>
              </td>
            </tr>
          ) : (
            staffLines.map((ln, idx) => {
              const rawDesc = ln.description || '';
              let cleanDesc = rawDesc
                .replace(/\s*\(CRM Rate[^)]*\)/gi, '')
                .replace(/\s*\((?:Unarmed|Armed|Pistol|Shotgun|Rifle|SMG|With Weapon|Without Weapon|[^)]*\bHours?\b)[^)]*\)/gi, '')
                .replace(/--\s*temporary service/gi, '')
                .trim();
              const tempMatch = cleanDesc.match(/^Temporary Security:\s*(.*?)\s*@\s*(.*?)(?:\s*\(\d{4}-\d{2}-\d{2}\))?$/i);
              if (tempMatch) {
                const venueClean = tempMatch[2].replace(/--\s*temporary service/gi, '').trim();
                cleanDesc = `Security Personnel (Temporary Service) (at) ${venueClean}`;
              }
              cleanDesc = cleanDesc.replace(/\s*@\s*/g, ' (at) ').trim();
              return (
                <tr key={ln.id || idx}>
                  <td style={{ border: '1px solid #0f172a', padding: '7px 8px', textAlign: 'center' }}>
                    <span style={NUM_FONT_STYLE}>{idx + 1}</span>
                  </td>
                  {isCombinedInvoice && (
                    <td style={{ border: '1px solid #0f172a', padding: '7px 8px', fontWeight: 600 }}>
                      {renderCleanNumbers(ln.site_name || '-')}
                    </td>
                  )}
                  <td style={{ border: '1px solid #0f172a', padding: '7px 10px' }}>{renderCleanNumbers(cleanDesc)}</td>
                  <td style={{ border: '1px solid #0f172a', padding: '7px 8px', textAlign: 'center' }}>
                    <span style={NUM_FONT_STYLE}>{ln.quantity}</span>
                  </td>
                  <td style={{ border: '1px solid #0f172a', padding: '7px 10px', textAlign: 'right' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.unit_rate)}</span>
                  </td>
                  <td style={{ border: '1px solid #0f172a', padding: '7px 10px', textAlign: 'right' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.line_subtotal)}</span>
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>

      {/* Box 2: Separate Charges / Taxes (Food Allowance, Sales Tax) + Grand Total */}
      <table
        className="invoice-doc-table"
        style={{
          width: '100%',
          borderCollapse: 'collapse',
          border: '1.5px solid #0f172a',
          fontSize: '13.5px',
          marginTop: '12px',
          tableLayout: 'fixed',
        }}
      >
        <colgroup>
          <col style={{ width: '50px' }} />
          {isCombinedInvoice && <col style={{ width: '155px' }} />}
          <col />
          <col style={{ width: '60px' }} />
          <col style={{ width: '110px' }} />
          <col style={{ width: '125px' }} />
        </colgroup>
        <tbody>
          {summaryRows.map((sr, sIdx) => (
            <tr key={`summary-row-${sIdx}`} className="invoice-summary-row" style={{ backgroundColor: '#f8fafc' }}>
              <td style={{ border: '1px solid #0f172a', padding: '6px 8px', textAlign: 'center' }}></td>
              {isCombinedInvoice && <td style={{ border: '1px solid #0f172a', padding: '6px 8px' }}></td>}
              <td style={{ border: '1px solid #0f172a', padding: '6px 10px', fontWeight: 600 }}>
                {renderCleanNumbers(sr.desc)}
              </td>
              <td style={{ border: '1px solid #0f172a', padding: '6px 8px', textAlign: 'center' }}>
                {renderCleanNumbers(sr.qty)}
              </td>
              <td style={{ border: '1px solid #0f172a', padding: '6px 10px', textAlign: 'right' }}>
                {renderCleanNumbers(sr.rate)}
              </td>
              <td style={{ border: '1px solid #0f172a', padding: '6px 10px', textAlign: 'right', fontWeight: 600 }}>
                {renderCleanNumbers(sr.amount)}
              </td>
            </tr>
          ))}

          {/* Grand Total Section inside Box 2 */}
          <tr className="invoice-total-top">
            <td
              colSpan={isCombinedInvoice ? 5 : 4}
              style={{
                borderTop: summaryRows.length > 0 ? '2px solid #0f172a' : '1.5px solid #0f172a',
                borderLeft: '1.5px solid #0f172a',
                borderRight: '1px solid #0f172a',
                borderBottom: 'none',
                padding: '6px 10px 2px 10px',
                fontWeight: 800,
              }}
            >
              TOTAL:
            </td>
            <td
              style={{
                borderTop: summaryRows.length > 0 ? '2px solid #0f172a' : '1.5px solid #0f172a',
                borderLeft: '1px solid #0f172a',
                borderRight: '1.5px solid #0f172a',
                borderBottom: 'none',
                padding: '6px 10px 2px 10px',
                fontWeight: 800,
              }}
            >
              {currLabel}
            </td>
          </tr>
          <tr className="invoice-total-bottom">
            <td
              colSpan={isCombinedInvoice ? 5 : 4}
              style={{
                borderTop: 'none',
                borderBottom: '1.5px solid #0f172a',
                borderLeft: '1.5px solid #0f172a',
                borderRight: '1px solid #0f172a',
                padding: '2px 10px 8px 10px',
                fontWeight: 700,
              }}
            >
              (Rupees: {amountToWordsPkr(effectiveGrandTotal)})
            </td>
            <td
              style={{
                borderTop: 'none',
                borderBottom: '1.5px solid #0f172a',
                borderLeft: '1px solid #0f172a',
                borderRight: '1.5px solid #0f172a',
                padding: '2px 10px 8px 10px',
                textAlign: 'right',
                fontWeight: 800,
                fontSize: '15px',
              }}
            >
              <span style={NUM_FONT_STYLE}>{fmtMoney(effectiveGrandTotal)}</span>
            </td>
          </tr>
        </tbody>
      </table>

      {/* Payment Note + Signature Block matching Image 3 vs Image 4 order cleanly */}
      {mode === 'CASH' ? (
        <>
          <div style={{ marginTop: '14px', fontWeight: 700, fontSize: '13.5px' }}>
            {renderCleanNumbers(tpl.footer_note || 'Note: Please make the payment by 5th of each month.')}
          </div>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-end',
              marginTop: '34px',
              fontWeight: 700,
              fontSize: '13px',
            }}
          >
            <div style={{ width: '190px', textAlign: 'center' }}>
              <div style={{ height: '54px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
                {leftSignature?.image_data && (
                  <img
                    src={leftSignature.image_data}
                    alt={leftSignature.name}
                    style={{ maxHeight: '50px', maxWidth: '175px', objectFit: 'contain' }}
                  />
                )}
              </div>
              <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
                {tpl.left_signature_label || 'ACCOUNTS OFFICER'}
              </div>
            </div>
            <div style={{ width: '160px', textAlign: 'center' }}>
              <div style={{ height: '54px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
                {rightSignature?.image_data && (
                  <img
                    src={rightSignature.image_data}
                    alt={rightSignature.name}
                    style={{ maxHeight: '50px', maxWidth: '150px', objectFit: 'contain' }}
                  />
                )}
              </div>
              <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
                {tpl.right_signature_label || 'G.M'}
              </div>
            </div>
          </div>
        </>
      ) : (
        <>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'flex-end',
              marginTop: '30px',
              fontWeight: 700,
              fontSize: '13px',
            }}
          >
            <div style={{ width: '190px', textAlign: 'center' }}>
              <div style={{ height: '54px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
                {leftSignature?.image_data && (
                  <img
                    src={leftSignature.image_data}
                    alt={leftSignature.name}
                    style={{ maxHeight: '50px', maxWidth: '175px', objectFit: 'contain' }}
                  />
                )}
              </div>
              <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
                {tpl.left_signature_label || 'ACCOUNTS OFFICER'}
              </div>
            </div>
            <div style={{ width: '160px', textAlign: 'center' }}>
              <div style={{ height: '54px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
                {rightSignature?.image_data && (
                  <img
                    src={rightSignature.image_data}
                    alt={rightSignature.name}
                    style={{ maxHeight: '50px', maxWidth: '150px', objectFit: 'contain' }}
                  />
                )}
              </div>
              <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
                {tpl.right_signature_label || 'G.M'}
              </div>
            </div>
          </div>

          <hr style={{ border: 'none', borderTop: '2px dashed #0f172a', margin: '18px 0 10px 0' }} />

          <div style={{ fontWeight: 700, fontSize: '13.5px' }}>
            {renderCleanNumbers(tpl.footer_note || 'Note: Please make the payment by 5th of each month.')}
          </div>
        </>
      )}

      {/* Bank Detail Table (Shown on Cheque template or whenever toggled on in Editor) */}
      {tpl.show_bank_details && (
        <div style={{ marginTop: '18px', maxWidth: '460px', fontSize: '13px' }}>
          <div style={{ fontWeight: 800, textDecoration: 'underline', marginBottom: '6px' }}>
            {tpl.bank_section_title || 'Bank Detail'}
          </div>
          <table className="invoice-doc-bank" style={{ width: '100%', borderCollapse: 'collapse' }}>
            <tbody>
              <tr>
                <td style={{ borderTop: '1px solid #0f172a', borderBottom: '1px solid #0f172a', padding: '3px 6px', fontWeight: 700, width: '135px' }}>
                  Bank A/C Title
                </td>
                <td style={{ borderTop: '1px solid #0f172a', borderBottom: '1px solid #0f172a', padding: '3px 6px' }}>
                  : &nbsp;{renderCleanNumbers(bankTitle || '-')}
                </td>
              </tr>
              <tr>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px', fontWeight: 700 }}>
                  Bank A/C No
                </td>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px' }}>
                  : &nbsp;{renderCleanNumbers(bankNo || '-')}
                </td>
              </tr>
              <tr>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px', fontWeight: 700 }}>
                  Bank Name
                </td>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px' }}>
                  : &nbsp;{renderCleanNumbers(bankName || '-')}
                </td>
              </tr>
              <tr>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px', fontWeight: 700 }}>
                  IBAN No
                </td>
                <td style={{ borderBottom: '1px solid #0f172a', padding: '3px 6px' }}>
                  : &nbsp;{renderCleanNumbers(bankIban || '-')}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

