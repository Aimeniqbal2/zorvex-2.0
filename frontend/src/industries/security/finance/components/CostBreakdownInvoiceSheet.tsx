import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
} from '../api';

interface CostBreakdownInvoiceSheetProps {
  context: InvoicePreviewContext;
  templateOverride?: InvoiceTemplateConfig;
  bankAccountOverride?: InvoiceBankAccountOption | null;
  leftSignatureIdOverride?: string;
  rightSignatureIdOverride?: string;
  digitalSignaturesOverride?: DigitalSignatureItem[];
  amountToWordsPkr: (amount: number) => string;
  renderCleanNumbers: (value: string | number | undefined | null) => React.ReactNode;
  fmtMoney: (n?: number) => string;
}

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

const NUM_FONT_STYLE: React.CSSProperties = {
  fontFamily: "'Segoe UI', 'Helvetica Neue', Arial, sans-serif",
  fontVariantNumeric: 'lining-nums tabular-nums',
};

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
  return `${MONTH_NAMES[idx] || parts[1]}- ${parts[0]}`;
}

function formatLongDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const idx = Number(parts[1]) - 1;
  return `${MONTH_NAMES[idx] || parts[1]} ${Number(parts[2])}, ${parts[0]}`;
}

export const CostBreakdownInvoiceSheet: React.FC<CostBreakdownInvoiceSheetProps> = ({
  context,
  templateOverride,
  bankAccountOverride,
  leftSignatureIdOverride,
  rightSignatureIdOverride,
  digitalSignaturesOverride,
  amountToWordsPkr,
  renderCleanNumbers,
  fmtMoney,
}) => {
  const tpl: InvoiceTemplateConfig =
    templateOverride ||
    context.templates?.cost_breakdown_min_wage ||
    context.templates?.cheque ||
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
    sales_tax_basis: 'SERVICE_CHARGES',
    sales_tax_rate: Number(context.tax_rate || 0),
    sales_tax_amount: Number(inv.tax_amount || context.tax_amount || 0),
  };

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

  const isScLine = (l: any) =>
    l.line_type === 'SERVICE_CHARGES' || (l.description || '').toLowerCase().includes('service charges');
  const isZeroPlaceholder = (l: any) =>
    /^CRM Retainer Security/i.test(String(l.description || '').trim()) &&
    Number(l.unit_rate || 0) === 0 &&
    Number(l.line_subtotal || 0) === 0;

  const nonScLines = lines.filter((l) => !isScLine(l) && !isZeroPlaceholder(l));
  const baseTotal =
    nonScLines.length > 0
      ? nonScLines.reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0)
      : Number(inv.subtotal ?? context.subtotal ?? 0);

  const guardQtyFromLines = nonScLines
    .filter((l) => l.line_type !== 'FOOD_ALLOWANCE' && l.line_type !== 'ALLOWANCE' && !(l.description || '').toLowerCase().includes('food allowance'))
    .reduce((acc, l) => acc + Number(l.quantity || 0), 0);
  const totalQty = sc.quantity > 0 ? sc.quantity : (guardQtyFromLines || 1);

  const taxAmount = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const taxRate = Number(sc.sales_tax_rate > 0 ? sc.sales_tax_rate : (inv.tax_rate ?? context.tax_rate ?? 0));
  const taxRateLabel = taxRate > 0 ? `${taxRate % 1 === 0 ? taxRate.toFixed(0) : taxRate.toFixed(2)}%` : '';

  // ALWAYS render the exact 5-row structure:
  // 1. Salary-Minimum Wage | 2. Eobi | 3. Sessi | 4. Service Charges | 5. Sales Tax X%
  // Uses one-time company-wide client statutory rates (or frozen approval snapshot) * Qty,
  // and adds EOBI + SESSI (+ Service Charges if present) into the invoice total so all rows sum to TOTAL.
  const effRates =
    context.effective_statutory_rates ||
    context.client_statutory_rates ||
    context.templates?.client_statutory_rates;
  const ratesConfigured = Boolean(effRates?.configured);

  const mwRateInput = Number(tpl.breakdown_min_wage_rate || 0) || 0;
  const eobiRateInput = ratesConfigured
    ? Number(effRates?.eobi_rate || 0)
    : Number(tpl.breakdown_eobi_rate || 0) || 0;
  const sessiRateInput = ratesConfigured
    ? Number(effRates?.sessi_rate || 0)
    : Number(tpl.breakdown_sessi_rate || 0) || 0;
  const rawScAmount = Number(sc.amount || 0) || 0;

  const mwAmt = mwRateInput > 0 ? mwRateInput * totalQty : baseTotal;
  const mwRate = mwRateInput > 0 ? mwRateInput : (totalQty > 0 ? mwAmt / totalQty : mwAmt);
  const eobiAmt = eobiRateInput > 0 ? eobiRateInput * totalQty : 0;
  const sessiAmt = sessiRateInput > 0 ? sessiRateInput * totalQty : 0;
  const scAmt = rawScAmount > 0 ? rawScAmount : 0;
  const scPer =
    scAmt > 0
      ? (Number(sc.per_guard || 0) > 0 ? Number(sc.per_guard) : (totalQty > 0 ? scAmt / totalQty : scAmt))
      : 0;
  const effectiveGrandTotal = mwAmt + eobiAmt + sessiAmt + scAmt + taxAmount;

  const rows: Array<{ desc: string; qty: string; rate: string; amount: string }> = [
    {
      desc: tpl.breakdown_min_wage_label || 'Salary-Minimum Wage',
      qty: String(totalQty),
      rate: mwRate > 0 ? fmtMoney(mwRate) : '-',
      amount: mwAmt > 0 ? fmtMoney(mwAmt) : '-',
    },
    {
      desc: tpl.breakdown_eobi_label || 'Eobi',
      qty: String(totalQty),
      rate: eobiRateInput > 0 ? fmtMoney(eobiRateInput) : '-',
      amount: eobiAmt > 0 ? fmtMoney(eobiAmt) : '-',
    },
    {
      desc: tpl.breakdown_sessi_label || 'Sessi',
      qty: String(totalQty),
      rate: sessiRateInput > 0 ? fmtMoney(sessiRateInput) : '-',
      amount: sessiAmt > 0 ? fmtMoney(sessiAmt) : '-',
    },
    {
      desc: tpl.service_charges_label || 'Service Charges',
      qty: String(totalQty),
      rate: scPer > 0 ? fmtMoney(scPer) : '-',
      amount: scAmt > 0 ? fmtMoney(scAmt) : '-',
    },
    {
      desc: `${tpl.sales_tax_label || 'Sales Tax'} ${taxRateLabel}`.trim(),
      qty: '-',
      rate: '-',
      amount: taxAmount > 0 ? fmtMoney(taxAmount) : '-',
    },
  ];

  const periodText =
    inv.period_start && inv.period_end
      ? (inv.period_start === inv.period_end
          ? formatLongDate(inv.period_start)
          : `${formatLongDate(inv.period_start)} to ${formatLongDate(inv.period_end)}`)
      : (context.period_display || '-');

  return (
    <div
      className="cost-breakdown-invoice-sheet"
      style={{
        background: '#ffffff',
        color: '#0f172a',
        fontFamily: "Georgia, 'Times New Roman', serif",
        padding: '30px 36px',
        maxWidth: '780px',
        margin: '0 auto',
        fontSize: '13px',
        lineHeight: 1.45,
      }}
    >
      <style>{`
        .cost-breakdown-invoice-sheet table.cb-table {
          width: 100%;
          border-collapse: collapse !important;
          border-radius: 0 !important;
          overflow: visible !important;
          border: 1.5px solid #0f172a !important;
          background: #ffffff !important;
        }
        .cost-breakdown-invoice-sheet table.cb-table th,
        .cost-breakdown-invoice-sheet table.cb-table td {
          border: 1px solid #0f172a !important;
          border-radius: 0 !important;
          color: #0f172a !important;
          font-size: 13px;
          background: #ffffff !important;
        }
        .cost-breakdown-invoice-sheet table.cb-table thead th {
          border: 1.5px solid #0f172a !important;
          background: #f8fafc !important;
          color: #0f172a !important;
          font-weight: 700 !important;
          text-transform: none !important;
          -webkit-print-color-adjust: exact;
          print-color-adjust: exact;
        }
        .cost-breakdown-invoice-sheet table.cb-table tbody tr:hover td {
          background: #ffffff !important;
        }
        .cost-breakdown-invoice-sheet table.cb-table tr.cb-blank-row td {
          height: 15px !important;
          padding: 0 !important;
          background: #ffffff !important;
        }
        .cost-breakdown-invoice-sheet table.cb-meta,
        .cost-breakdown-invoice-sheet table.cb-meta td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .cost-breakdown-invoice-sheet table.cb-meta tr:hover td {
          background: transparent !important;
        }
        .cost-breakdown-invoice-sheet table.cb-bank,
        .cost-breakdown-invoice-sheet table.cb-bank td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .cost-breakdown-invoice-sheet table.cb-bank td.cb-val {
          border-bottom: 1px solid #0f172a !important;
        }
      `}</style>

      {/* Header */}
      {tpl.show_header && (
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            borderBottom: '1.5px solid #0f172a',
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
                  width: '70px',
                  height: '70px',
                  borderRadius: '10px',
                  border: '2px solid #0f172a',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: 'system-ui, sans-serif',
                  fontWeight: 800,
                  fontSize: '19px',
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
              <div style={{ fontSize: '11.5px', color: '#0f172a', marginTop: '2px', whiteSpace: 'pre-line' }}>
                {renderCleanNumbers(companyAddress)}
              </div>
            )}
            {companyPhone && (
              <div style={{ fontSize: '11.5px', color: '#0f172a', marginTop: '2px' }}>
                Ph: {renderCleanNumbers(companyPhone)}
              </div>
            )}
            {(companyWebsite || companyEmail) && (
              <div style={{ fontSize: '11.5px', color: '#0f172a', marginTop: '2px' }}>
                {[companyWebsite, companyEmail].filter(Boolean).join('  |  ')}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Title */}
      <div
        style={{
          textAlign: 'center',
          fontSize: '19px',
          fontWeight: 800,
          fontStyle: 'italic',
          textDecoration: 'underline',
          letterSpacing: '0.4px',
          margin: '8px 0 14px 0',
        }}
      >
        {tpl.title || 'SALES TAX INVOICE'}
      </div>

      {/* Metadata */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          gap: '16px',
          marginBottom: '16px',
        }}
      >
        <table className="cb-meta" style={{ borderCollapse: 'collapse', fontSize: '13px' }}>
          <tbody>
            <tr>
              <td style={{ padding: '2px 8px 2px 0', minWidth: '148px', fontWeight: 500 }}>
                {tpl.date_label || 'S. Tax Invoice Date'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>
                {renderCleanNumbers(formatDisplayDate(inv.invoice_date || context.invoice_date))}
              </td>
            </tr>
            <tr>
              <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                {tpl.invoice_no_label || 'S. Tax Invoice #'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>
                {renderCleanNumbers(inv.invoice_number || context.invoice_number)}
              </td>
            </tr>
            <tr>
              <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                {tpl.customer_label || 'Customer Name'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{client.name}</td>
            </tr>
            {tpl.show_customer_ntn && (
              <tr>
                <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                  {tpl.customer_ntn_label || 'Customer NTN #'}
                </td>
                <td style={{ padding: '2px 6px' }}>:</td>
                <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(client.ntn || '-')}</td>
              </tr>
            )}
            <tr>
              <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                {tpl.month_label || 'Invoice Month'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>
                {renderCleanNumbers(formatMonthTitle(inv.billing_month || context.billing_month))}
              </td>
            </tr>
            <tr>
              <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                {tpl.period_label || 'Invoice Period'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(periodText)}</td>
            </tr>
          </tbody>
        </table>

        {tpl.show_tax_numbers && (
          <table className="cb-meta" style={{ borderCollapse: 'collapse', fontSize: '12.5px', fontWeight: 700, marginTop: '10px' }}>
            <tbody>
              <tr>
                <td style={{ padding: '2px 10px 2px 0' }}>NTN No:</td>
                <td style={{ padding: '2px 0', textAlign: 'right' }}>{renderCleanNumbers(companyNtn || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 10px 2px 0' }}>S. Tax No:</td>
                <td style={{ padding: '2px 0', textAlign: 'right' }}>{renderCleanNumbers(companyStrn || '-')}</td>
              </tr>
            </tbody>
          </table>
        )}
      </div>

      {/* 5-Column Cost Breakdown Table (matches Image 2 pixel-for-pixel) */}
      <table className="cb-table" style={{ tableLayout: 'fixed' }}>
        <colgroup>
          <col style={{ width: '48px' }} />
          <col />
          <col style={{ width: '58px' }} />
          <col style={{ width: '100px' }} />
          <col style={{ width: '118px' }} />
        </colgroup>
        <thead>
          <tr>
            <th style={{ padding: '6px', textAlign: 'center' }}>{tpl.col_sno_label || 'S/No'}</th>
            <th style={{ padding: '6px 10px', textAlign: 'center' }}>
              {tpl.col_description_label || 'Detail of Security Staff Provided'}
            </th>
            <th style={{ padding: '6px', textAlign: 'center' }}>{tpl.col_qty_label || 'Qty'}</th>
            <th style={{ padding: '6px', textAlign: 'center' }}>
              <div>{tpl.col_rate_label || 'Rate'}</div>
              <div style={{ fontSize: '10.5px', fontWeight: 400 }}>Per Head</div>
            </th>
            <th style={{ padding: '6px', textAlign: 'center' }}>
              <div>{tpl.col_amount_label || 'Amount'}</div>
              <div style={{ fontSize: '10.5px', fontWeight: 400 }}>
                {tpl.col_amount_sublabel || 'PKR Rupees'}
              </div>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr className="cb-blank-row">
            <td />
            <td />
            <td />
            <td />
            <td />
          </tr>
          {rows.map((r, idx) => (
            <tr key={`cb-row-${idx}`}>
              <td style={{ padding: '6px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>{idx + 1}</span>
              </td>
              <td style={{ padding: '6px 10px' }}>{renderCleanNumbers(r.desc)}</td>
              <td style={{ padding: '6px', textAlign: 'center' }}>{renderCleanNumbers(r.qty)}</td>
              <td style={{ padding: '6px 10px', textAlign: 'right' }}>{renderCleanNumbers(r.rate)}</td>
              <td style={{ padding: '6px 10px', textAlign: 'right' }}>{renderCleanNumbers(r.amount)}</td>
            </tr>
          ))}
          <tr>
            <td
              colSpan={4}
              style={{
                borderTop: '2px solid #0f172a',
                borderBottom: 'none',
                borderLeft: '1.5px solid #0f172a',
                padding: '6px 10px 2px 10px',
                fontWeight: 800,
              }}
            >
              TOTAL:
            </td>
            <td
              style={{
                borderTop: '2px solid #0f172a',
                borderBottom: 'none',
                borderRight: '1.5px solid #0f172a',
                padding: '6px 10px 2px 10px',
                fontWeight: 800,
              }}
            >
              {currLabel}
            </td>
          </tr>
          <tr>
            <td
              colSpan={4}
              style={{
                borderTop: 'none',
                borderBottom: '1.5px solid #0f172a',
                borderLeft: '1.5px solid #0f172a',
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
                borderRight: '1.5px solid #0f172a',
                padding: '2px 10px 8px 10px',
                textAlign: 'right',
                fontWeight: 800,
                fontSize: '14.5px',
              }}
            >
              <span style={NUM_FONT_STYLE}>{fmtMoney(effectiveGrandTotal)}</span>
            </td>
          </tr>
        </tbody>
      </table>

      {/* Primary WHT Note */}
      <div style={{ marginTop: '8px', fontWeight: 700, fontSize: '12.5px' }}>
        {renderCleanNumbers(tpl.footer_note || 'Note: Withholding Tax will be deducted on services charges')}
      </div>

      {/* Signatures */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-end',
          marginTop: '48px',
          fontWeight: 700,
          fontSize: '12.5px',
        }}
      >
        <div style={{ width: '215px', textAlign: 'left' }}>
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
        <div style={{ width: '165px', textAlign: 'center', paddingBottom: '12px' }}>
          <div style={{ height: '54px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
            {rightSignature?.image_data && (
              <img
                src={rightSignature.image_data}
                alt={rightSignature.name}
                style={{ maxHeight: '50px', maxWidth: '155px', objectFit: 'contain' }}
              />
            )}
          </div>
          <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
            {tpl.right_signature_label || 'G.M'}
          </div>
        </div>
      </div>

      <hr style={{ border: 'none', borderTop: '2px dashed #0f172a', margin: '14px 0 8px 0' }} />

      {/* Secondary Payment Note */}
      <div style={{ fontWeight: 700, fontSize: '12.5px' }}>
        {renderCleanNumbers(tpl.secondary_footer_note || 'Note: Please make the payment by 5th of each month.')}
      </div>

      {/* Bank Detail (Left-aligned underlined heading + underlined values matching Image 2) */}
      {tpl.show_bank_details && (
        <div style={{ marginTop: '12px', maxWidth: '460px', fontSize: '12.5px' }}>
          <div style={{ fontWeight: 800, textDecoration: 'underline', marginBottom: '6px', fontSize: '13.5px' }}>
            {tpl.bank_section_title || 'Bank Detail'}
          </div>
          <table className="cb-bank" style={{ width: '100%', borderCollapse: 'collapse' }}>
            <tbody>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700, width: '132px' }}>Bank A/C Title</td>
                <td className="cb-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankTitle || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank A/C No</td>
                <td className="cb-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankNo || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank Name</td>
                <td className="cb-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankName || '-')}</td>
              </tr>
              {bankIban && (
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>IBAN No</td>
                  <td className="cb-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankIban)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
