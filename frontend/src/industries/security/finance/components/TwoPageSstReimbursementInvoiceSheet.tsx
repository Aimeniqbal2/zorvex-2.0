import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
} from '../api';

interface TwoPageSstReimbursementInvoiceSheetProps {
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

function formatSlashDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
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

export const TwoPageSstReimbursementInvoiceSheet: React.FC<TwoPageSstReimbursementInvoiceSheetProps> = ({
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
    context.templates?.two_page_sst_reimbursement ||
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
  const contractCode = context.contract?.contract_number || inv.contract_code || '';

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

  const summaryLines = lines.filter((l) => !isScLine(l) && !isZeroPlaceholder(l));
  const reimbursementTotal =
    summaryLines.length > 0
      ? summaryLines.reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0)
      : Number(inv.subtotal ?? context.subtotal ?? 0);

  const scLinesSum = lines.filter((l) => isScLine(l)).reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0);
  const serviceChargesAmt = Number(sc.amount || 0) > 0 ? Number(sc.amount) : scLinesSum;
  const taxAmount = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const taxRate = Number(sc.sales_tax_rate > 0 ? sc.sales_tax_rate : (inv.tax_rate ?? context.tax_rate ?? 0));
  const taxRateLabel = taxRate > 0 ? `${taxRate % 1 === 0 ? taxRate.toFixed(0) : taxRate.toFixed(2)}%` : '';

  const row1Inclusive = serviceChargesAmt + taxAmount;
  const effectiveGrandTotal = reimbursementTotal + row1Inclusive;

  const periodText =
    inv.period_start && inv.period_end
      ? (inv.period_start === inv.period_end
          ? formatLongDate(inv.period_start)
          : `${formatLongDate(inv.period_start)} to ${formatLongDate(inv.period_end)}`)
      : (context.period_display || '-');

  const cleanLineDesc = (raw?: string) =>
    String(raw || '')
      .replace(/\s*\(CRM Rate[^)]*\)/gi, '')
      .replace(/\bCRM Retainer Security\b/gi, 'Security Services')
      .replace(/\s*\((?:Unarmed|Armed|Pistol|Shotgun|Rifle|SMG|With Weapon|Without Weapon|[^)]*\bHours?\b)[^)]*\)/gi, '')
      .replace(/--\s*temporary service/gi, '')
      .replace(/\s*@\s*/g, ' (at) ')
      .trim() || 'Security Services';

  const renderHeader = (showWeb: boolean) =>
    tpl.show_header ? (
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
          {showWeb && (companyWebsite || companyEmail) && (
            <div style={{ fontSize: '11.5px', color: '#0f172a', marginTop: '2px' }}>
              {[companyWebsite, companyEmail].filter(Boolean).join('  |  ')}
            </div>
          )}
        </div>
      </div>
    ) : null;

  return (
    <div className="sst-reimb-wrapper">
      <style>{`
        .sst-reimb-wrapper .sr-page {
          background: #ffffff;
          color: #0f172a;
          font-family: Georgia, 'Times New Roman', serif;
          padding: 28px 34px;
          max-width: 780px;
          margin: 0 auto;
          font-size: 13px;
          line-height: 1.42;
          box-sizing: border-box;
        }
        .sst-reimb-wrapper .sr-page-break {
          page-break-after: always !important;
          break-after: page !important;
          margin-bottom: 24px;
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        .sst-reimb-wrapper .sr-page-2 {
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        @media print {
          .sst-reimb-wrapper .sr-page-break {
            margin-bottom: 0 !important;
            box-shadow: none !important;
          }
          .sst-reimb-wrapper .sr-page-2 {
            box-shadow: none !important;
          }
        }
        .sst-reimb-wrapper table.sr-table {
          width: 100%;
          border-collapse: collapse !important;
          border-radius: 0 !important;
          overflow: visible !important;
          background: #ffffff !important;
        }
        .sst-reimb-wrapper table.sr-table th,
        .sst-reimb-wrapper table.sr-table td {
          border: 1px solid #0f172a !important;
          border-radius: 0 !important;
          color: #0f172a !important;
          background: #ffffff !important;
        }
        .sst-reimb-wrapper table.sr-table thead th {
          border: 1.5px solid #0f172a !important;
          background: #f8fafc !important;
          color: #0f172a !important;
          font-weight: 700 !important;
          text-transform: none !important;
          -webkit-print-color-adjust: exact;
          print-color-adjust: exact;
        }
        .sst-reimb-wrapper table.sr-table tbody tr:hover td {
          background: #ffffff !important;
        }
        .sst-reimb-wrapper table.sr-table tr.sr-blank-row td {
          height: 14px !important;
          padding: 0 !important;
          background: #ffffff !important;
        }
        .sst-reimb-wrapper table.sr-table td.sr-no-border {
          border: none !important;
          background: transparent !important;
        }
        .sst-reimb-wrapper table.sr-table td.sr-double-total {
          border-top: 1px solid #0f172a !important;
          border-bottom: 3px double #0f172a !important;
          border-left: none !important;
          border-right: none !important;
          background: #ffffff !important;
        }
        .sst-reimb-wrapper table.sr-meta,
        .sst-reimb-wrapper table.sr-meta td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .sst-reimb-wrapper table.sr-bank,
        .sst-reimb-wrapper table.sr-bank td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .sst-reimb-wrapper table.sr-bank td.sr-val {
          border-bottom: 1px solid #0f172a !important;
        }
      `}</style>

      {/* PAGE 1: SUMMARY */}
      <div className="sr-page sr-page-break">
        {renderHeader(false)}

        <div
          style={{
            textAlign: 'center',
            fontSize: '17px',
            fontWeight: 800,
            textDecoration: 'underline',
            letterSpacing: '0.6px',
            margin: '16px 0 22px 0',
          }}
        >
          {tpl.summary_title || 'SUMMARY'}
        </div>

        <table className="sr-table" style={{ tableLayout: 'fixed', border: '1.5px solid #0f172a' }}>
          <colgroup>
            <col style={{ width: '48px' }} />
            <col />
            <col style={{ width: '58px' }} />
            <col style={{ width: '100px' }} />
            <col style={{ width: '118px' }} />
          </colgroup>
          <thead>
            <tr>
              <th style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>{tpl.col_sno_label || 'S/No'}</th>
              <th style={{ padding: '7px 10px', textAlign: 'center', fontSize: '13px' }}>
                {tpl.col_description_label || 'Detail of Security Staff Provided'}
              </th>
              <th style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>{tpl.col_qty_label || 'Qty'}</th>
              <th style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                <div>{tpl.col_rate_label || 'Rate'}</div>
                <div style={{ fontSize: '10.5px', fontWeight: 400 }}>Per Head</div>
              </th>
              <th style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                <div>{tpl.col_amount_label || 'Amount'}</div>
                <div style={{ fontSize: '10.5px', fontWeight: 400 }}>
                  {tpl.col_amount_sublabel || 'PKR Rupees'}
                </div>
              </th>
            </tr>
          </thead>
          <tbody>
            {summaryLines.length === 0 ? (
              <tr>
                <td style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                  <span style={NUM_FONT_STYLE}>1</span>
                </td>
                <td style={{ padding: '7px 10px', fontSize: '13px' }}>Security Guards</td>
                <td style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                  <span style={NUM_FONT_STYLE}>1</span>
                </td>
                <td style={{ padding: '7px 10px', textAlign: 'right', fontSize: '13px' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(reimbursementTotal)}</span>
                </td>
                <td style={{ padding: '7px 10px', textAlign: 'right', fontSize: '13px' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(reimbursementTotal)}</span>
                </td>
              </tr>
            ) : (
              summaryLines.map((ln, idx) => (
                <tr key={ln.id || idx}>
                  <td style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                    <span style={NUM_FONT_STYLE}>{idx + 1}</span>
                  </td>
                  <td style={{ padding: '7px 10px', fontSize: '13px' }}>
                    {renderCleanNumbers(cleanLineDesc(ln.description))}
                  </td>
                  <td style={{ padding: '7px 6px', textAlign: 'center', fontSize: '13px' }}>
                    <span style={NUM_FONT_STYLE}>{ln.quantity}</span>
                  </td>
                  <td style={{ padding: '7px 10px', textAlign: 'right', fontSize: '13px' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.unit_rate)}</span>
                  </td>
                  <td style={{ padding: '7px 10px', textAlign: 'right', fontSize: '13px' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.line_subtotal)}</span>
                  </td>
                </tr>
              ))
            )}
            <tr className="sr-blank-row">
              <td />
              <td />
              <td />
              <td />
              <td />
            </tr>
            <tr>
              <td
                colSpan={4}
                style={{
                  borderTop: '1.5px solid #0f172a',
                  borderBottom: 'none',
                  borderLeft: '1.5px solid #0f172a',
                  padding: '8px 10px 2px 10px',
                  fontWeight: 800,
                  fontSize: '13px',
                }}
              >
                TOTAL:
              </td>
              <td
                style={{
                  borderTop: '1.5px solid #0f172a',
                  borderBottom: 'none',
                  borderRight: '1.5px solid #0f172a',
                  padding: '8px 10px 2px 10px',
                  fontWeight: 800,
                  fontSize: '13px',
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
                  padding: '2px 10px 10px 10px',
                  fontWeight: 700,
                  fontSize: '13px',
                }}
              >
                (Rupees: {amountToWordsPkr(reimbursementTotal)})
              </td>
              <td
                style={{
                  borderTop: 'none',
                  borderBottom: '1.5px solid #0f172a',
                  borderRight: '1.5px solid #0f172a',
                  padding: '2px 10px 10px 10px',
                  textAlign: 'right',
                  fontWeight: 800,
                  fontSize: '14.5px',
                }}
              >
                <span style={NUM_FONT_STYLE}>{fmtMoney(reimbursementTotal)}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            marginTop: '56px',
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
              {tpl.summary_left_signature_label || 'ACCOUNTS OFFICER'}
            </div>
          </div>
          <div style={{ width: '170px', textAlign: 'center', paddingBottom: '10px' }}>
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
              {tpl.summary_right_signature_label || 'OPS OFFICER'}
            </div>
          </div>
        </div>
      </div>

      {/* PAGE 2: SALES TAX INVOICE (6-Column Sindh Sales Tax Reimbursement) */}
      <div className="sr-page sr-page-2">
        {renderHeader(true)}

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

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            gap: '14px',
            marginBottom: '18px',
          }}
        >
          <table className="sr-meta" style={{ borderCollapse: 'collapse', fontSize: '13px' }}>
            <tbody>
              <tr>
                <td style={{ padding: '1px 8px 1px 0', minWidth: '148px', fontWeight: 500 }}>
                  {tpl.date_label || 'S. Tax Invoice Date'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(formatSlashDate(inv.invoice_date || context.invoice_date))}
                </td>
              </tr>
              <tr>
                <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                  {tpl.invoice_no_label || 'S. Tax Invoice #'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(inv.invoice_number || context.invoice_number)}
                </td>
              </tr>
              {tpl.show_contract_id && contractCode && (
                <tr>
                  <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                    {tpl.contract_label || 'Contract ID No'}
                  </td>
                  <td style={{ padding: '1px 6px' }}>:</td>
                  <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(contractCode)}</td>
                </tr>
              )}
              <tr>
                <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                  {tpl.customer_label || 'Customer Name'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>{client.name}</td>
              </tr>
              {tpl.show_customer_ntn && (
                <tr>
                  <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                    {tpl.customer_ntn_label || 'Customer NTN #'}
                  </td>
                  <td style={{ padding: '1px 6px' }}>:</td>
                  <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(client.ntn || '-')}</td>
                </tr>
              )}
              <tr>
                <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                  {tpl.month_label || 'Invoice Month'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(formatMonthTitle(inv.billing_month || context.billing_month))}
                </td>
              </tr>
              <tr>
                <td style={{ padding: '1px 8px 1px 0', fontWeight: 500 }}>
                  {tpl.period_label || 'Invoice Period'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(periodText)}</td>
              </tr>
            </tbody>
          </table>

          {tpl.show_tax_numbers && (
            <table className="sr-meta" style={{ borderCollapse: 'collapse', fontSize: '12.5px', fontWeight: 700, marginTop: '10px' }}>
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

        {/* 6-Column SST Reimbursement Table (matches Image 2 pixel-for-pixel) */}
        <table className="sr-table" style={{ tableLayout: 'fixed' }}>
          <colgroup>
            <col style={{ width: '42px' }} />
            <col />
            <col style={{ width: '98px' }} />
            <col style={{ width: '74px' }} />
            <col style={{ width: '90px' }} />
            <col style={{ width: '98px' }} />
          </colgroup>
          <thead>
            <tr>
              <th style={{ padding: '6px 4px', textAlign: 'center', fontSize: '12px' }}>
                {tpl.col_sno_label || 'S/No'}
              </th>
              <th style={{ padding: '6px 8px', textAlign: 'center', fontSize: '12px' }}>
                Description
              </th>
              <th style={{ padding: '6px 6px', textAlign: 'center', fontSize: '11.5px', lineHeight: 1.25 }}>
                {tpl.sst_col_excl_label || 'Value Exclusive of sindh sales Tax (PKRs)'}
              </th>
              <th style={{ padding: '6px 6px', textAlign: 'center', fontSize: '11.5px', lineHeight: 1.25 }}>
                {tpl.sst_col_rate_label || 'Rate of Sales Tax (PKRs)'}
              </th>
              <th style={{ padding: '6px 6px', textAlign: 'center', fontSize: '11.5px', lineHeight: 1.25 }}>
                {tpl.sst_col_tax_label || 'Amount of Sales Tax Payable (PKRs)'}
              </th>
              <th style={{ padding: '6px 6px', textAlign: 'center', fontSize: '11.5px', lineHeight: 1.25 }}>
                {tpl.sst_col_incl_label || 'Value Inclusive of Sindh Sales Tax'}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td style={{ padding: '9px 4px', textAlign: 'center', fontSize: '12.5px' }}>
                <span style={NUM_FONT_STYLE}>1</span>
              </td>
              <td style={{ padding: '9px 8px', fontSize: '12.5px' }}>
                {renderCleanNumbers(tpl.sst_service_desc || 'Security Agency Services (9818.1000)')}
              </td>
              <td style={{ padding: '9px 6px', textAlign: 'right', fontSize: '12.5px' }}>
                {serviceChargesAmt > 0 ? <span style={NUM_FONT_STYLE}>{fmtMoney(serviceChargesAmt)}</span> : ''}
              </td>
              <td style={{ padding: '9px 6px', textAlign: 'center', fontSize: '12.5px' }}>
                {taxRateLabel ? <span style={NUM_FONT_STYLE}>{taxRateLabel}</span> : ''}
              </td>
              <td style={{ padding: '9px 6px', textAlign: 'right', fontSize: '12.5px' }}>
                {taxAmount > 0 ? <span style={NUM_FONT_STYLE}>{fmtMoney(taxAmount)}</span> : ''}
              </td>
              <td style={{ padding: '9px 6px', textAlign: 'right', fontSize: '12.5px' }}>
                {row1Inclusive > 0 ? <span style={NUM_FONT_STYLE}>{fmtMoney(row1Inclusive)}</span> : ''}
              </td>
            </tr>
            <tr>
              <td style={{ padding: '9px 4px', textAlign: 'center', fontSize: '12.5px' }}>
                <span style={NUM_FONT_STYLE}>2</span>
              </td>
              <td style={{ padding: '9px 8px', fontSize: '12.5px', whiteSpace: 'pre-line' }}>
                {tpl.sst_reimbursement_desc || 'Reimbursement of salary & allowances at actual\n(Details attached)'}
              </td>
              <td style={{ padding: '9px 6px' }} />
              <td style={{ padding: '9px 6px' }} />
              <td style={{ padding: '9px 6px' }} />
              <td style={{ padding: '9px 6px', textAlign: 'right', fontSize: '12.5px', verticalAlign: 'middle' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(reimbursementTotal)}</span>
              </td>
            </tr>
            <tr style={{ fontWeight: 800 }}>
              <td colSpan={4} className="sr-no-border" style={{ padding: '8px' }} />
              <td className="sr-double-total" style={{ padding: '7px 6px', textAlign: 'right', fontSize: '13px', fontWeight: 800 }}>
                {taxAmount > 0 ? <span style={NUM_FONT_STYLE}>{fmtMoney(taxAmount)}</span> : ''}
              </td>
              <td className="sr-double-total" style={{ padding: '7px 6px', textAlign: 'right', fontSize: '13px', fontWeight: 800 }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(effectiveGrandTotal)}</span>
              </td>
            </tr>
          </tbody>
        </table>

        {/* Signatures */}
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            marginTop: '56px',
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
          <div style={{ width: '170px', textAlign: 'center', paddingBottom: '12px' }}>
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

        <hr style={{ border: 'none', borderTop: '2px dashed #0f172a', margin: '16px 0 8px 0' }} />

        <div style={{ fontWeight: 700, fontSize: '12.5px' }}>
          {renderCleanNumbers(tpl.footer_note || 'Note: Please make the payment by 5th of each month.')}
        </div>

        {tpl.show_bank_details && (
          <div style={{ marginTop: '12px', maxWidth: '460px', fontSize: '12.5px' }}>
            <div style={{ fontWeight: 800, textDecoration: 'underline', marginBottom: '6px', fontSize: '13.5px' }}>
              {tpl.bank_section_title || 'Bank Detail'}
            </div>
            <table className="sr-bank" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <tbody>
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700, width: '132px' }}>Bank A/C Title</td>
                  <td className="sr-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankTitle || '-')}</td>
                </tr>
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank A/C No</td>
                  <td className="sr-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankNo || '-')}</td>
                </tr>
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank Name</td>
                  <td className="sr-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankName || '-')}</td>
                </tr>
                {bankIban && (
                  <tr>
                    <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>IBAN No</td>
                    <td className="sr-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankIban)}</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
