import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
} from '../api';

interface TwoPageSummaryInvoiceSheetProps {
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

function formatMonthDash(ym?: string): string {
  if (!ym) return '-';
  const parts = ym.split('-');
  if (parts.length !== 2) return ym;
  const idx = Number(parts[1]) - 1;
  return `${MONTH_NAMES[idx] || parts[1]}-${parts[0]}`;
}

function formatLongDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const idx = Number(parts[1]) - 1;
  return `${MONTH_NAMES[idx] || parts[1]} ${Number(parts[2])}, ${parts[0]}`;
}

export const TwoPageSummaryInvoiceSheet: React.FC<TwoPageSummaryInvoiceSheetProps> = ({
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
    context.templates?.two_page_summary ||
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
  const isZeroRetainerPlaceholder = (l: any) =>
    /^CRM Retainer Security/i.test((l.description || '').trim()) &&
    Number(l.unit_rate || 0) === 0 &&
    Number(l.line_subtotal || 0) === 0;

  const rawSummaryLines = lines.filter((l) => !isScLine(l) && !isZeroRetainerPlaceholder(l));
  const summaryLines =
    rawSummaryLines.length > 0
      ? rawSummaryLines
      : [
          {
            id: 'fallback-1',
            line_type: 'REGULAR_SERVICE',
            description: 'Security Guards',
            site_name: (inv as any).location_group_name || 'Main Location',
            quantity: 1,
            unit_rate: Number(inv.subtotal ?? context.subtotal ?? 0),
            line_subtotal: Number(inv.subtotal ?? context.subtotal ?? 0),
            tax_rate: 0,
            tax_amount: 0,
            total_amount: Number(inv.subtotal ?? context.subtotal ?? 0),
          },
        ];

  // Group Page 1 lines by location preserving insertion order
  const locationGroups: Array<{ siteName: string; lines: typeof summaryLines; subtotal: number }> = [];
  const groupIdxMap = new Map<string, number>();
  summaryLines.forEach((ln) => {
    const siteName = String(ln.site_name || '').trim() || (inv as any).location_group_name || 'Main Location';
    const existingIdx = groupIdxMap.get(siteName);
    if (existingIdx !== undefined) {
      locationGroups[existingIdx].lines.push(ln);
      locationGroups[existingIdx].subtotal += Number(ln.line_subtotal || 0);
    } else {
      groupIdxMap.set(siteName, locationGroups.length);
      locationGroups.push({
        siteName,
        lines: [ln],
        subtotal: Number(ln.line_subtotal || 0),
      });
    }
  });

  const baseTotal = locationGroups.reduce((acc, g) => acc + g.subtotal, 0);
  const guardQtyFromLines = summaryLines
    .filter((l) => l.line_type !== 'FOOD_ALLOWANCE' && l.line_type !== 'ALLOWANCE' && !(l.description || '').toLowerCase().includes('food allowance'))
    .reduce((acc, l) => acc + Number(l.quantity || 0), 0);
  const totalQty = sc.quantity > 0 ? sc.quantity : (guardQtyFromLines || 1);

  const scLinesSum = lines.filter((l) => isScLine(l)).reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0);
  const rawScAmount = Number(sc.amount || 0) > 0 ? Number(sc.amount) : scLinesSum;
  // Base lines exclude SERVICE_CHARGES, so Salary+Allowance = baseTotal and Subtotal = baseTotal + scAmount (no double-counting)
  const scAmount = rawScAmount > 0 ? rawScAmount : 0;
  const scPerGuard =
    scAmount > 0
      ? (Number(sc.per_guard || 0) > 0 ? Number(sc.per_guard) : (totalQty > 0 ? scAmount / totalQty : scAmount))
      : 0;
  const salaryPlusAllowance = baseTotal;
  const subtotalWithSc = baseTotal + scAmount;

  const taxAmount = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const taxRate = Number(sc.sales_tax_rate > 0 ? sc.sales_tax_rate : (inv.tax_rate ?? context.tax_rate ?? 0));
  const taxRateLabel = taxRate > 0 ? `${taxRate % 1 === 0 ? taxRate.toFixed(0) : taxRate.toFixed(2)}%` : '';
  const effectiveGrandTotal = subtotalWithSc + taxAmount;

  const periodText =
    inv.period_start && inv.period_end
      ? (inv.period_start === inv.period_end
          ? formatLongDate(inv.period_start)
          : `${formatLongDate(inv.period_start)} to ${formatLongDate(inv.period_end)}`)
      : (context.period_display || '-');

  const monthDash = formatMonthDash(inv.billing_month || context.billing_month);
  const svcPrefix = tpl.page2_service_line_prefix || 'Security Guarding Service';

  const cleanLineDesc = (raw?: string) =>
    String(raw || '')
      .replace(/\s*\(CRM Rate[^)]*\)/gi, '')
      .replace(/\bCRM Retainer Security\b/gi, 'Security Services')
      .replace(/\s*\((?:Unarmed|Armed|Pistol|Shotgun|Rifle|SMG|With Weapon|Without Weapon|[^)]*\bHours?\b)[^)]*\)/gi, '')
      .replace(/--\s*temporary service/gi, '')
      .replace(/\s*@\s*/g, ' (at) ')
      .trim();

  const renderHeader = () =>
    tpl.show_header ? (
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-start',
          borderBottom: '2px solid #0f172a',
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
            <div style={{ fontSize: '11.5px', color: '#1e293b', marginTop: '2px', whiteSpace: 'pre-line' }}>
              {renderCleanNumbers(companyAddress)}
            </div>
          )}
          {companyPhone && (
            <div style={{ fontSize: '11.5px', color: '#1e293b', marginTop: '2px' }}>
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
    ) : null;

  let nextSno = locationGroups.length + 1;
  const salarySno = nextSno++;
  const scSno = scAmount > 0 ? nextSno++ : null;
  const taxSno = taxAmount > 0 || taxRate > 0 ? nextSno++ : null;

  return (
    <div className="two-page-invoice-wrapper">
      <style>{`
        .two-page-invoice-wrapper .tp-page {
          background: #ffffff;
          color: #0f172a;
          font-family: Georgia, 'Times New Roman', serif;
          padding: 26px 32px;
          max-width: 780px;
          margin: 0 auto;
          font-size: 13px;
          line-height: 1.4;
          box-sizing: border-box;
        }
        .two-page-invoice-wrapper .tp-page-break {
          page-break-after: always !important;
          break-after: page !important;
          margin-bottom: 24px;
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        .two-page-invoice-wrapper .tp-page-2 {
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        @media print {
          .two-page-invoice-wrapper .tp-page-break {
            margin-bottom: 0 !important;
            box-shadow: none !important;
          }
          .two-page-invoice-wrapper .tp-page-2 {
            box-shadow: none !important;
          }
        }
        .two-page-invoice-wrapper table.tp-table {
          width: 100%;
          border-collapse: collapse !important;
          border: 1.5px solid #0f172a !important;
          background: #ffffff !important;
        }
        .two-page-invoice-wrapper table.tp-table th,
        .two-page-invoice-wrapper table.tp-table td {
          border: 1px solid #0f172a !important;
          color: #0f172a;
          font-size: 12.5px;
        }
        .two-page-invoice-wrapper table.tp-table thead th {
          border: 1.5px solid #0f172a !important;
          background: #d1d5db !important;
          font-weight: 700 !important;
          text-transform: none !important;
          -webkit-print-color-adjust: exact;
          print-color-adjust: exact;
        }
        .two-page-invoice-wrapper table.tp-table tr.tp-spacer td {
          background: #d1d5db !important;
          height: 11px !important;
          padding: 0 !important;
          -webkit-print-color-adjust: exact;
          print-color-adjust: exact;
        }
        .two-page-invoice-wrapper table.tp-meta,
        .two-page-invoice-wrapper table.tp-meta td {
          border: none !important;
          background: transparent !important;
        }
        .two-page-invoice-wrapper table.tp-bank td {
          border-top: 1px solid #0f172a !important;
          border-bottom: 1px solid #0f172a !important;
          border-left: none !important;
          border-right: none !important;
        }
      `}</style>

      {/* PAGE 1: SUMMARY */}
      <div className="tp-page tp-page-break">
        {renderHeader()}

        <div
          style={{
            textAlign: 'center',
            fontSize: '17px',
            fontWeight: 800,
            textDecoration: 'underline',
            letterSpacing: '0.6px',
            margin: '16px 0 20px 0',
          }}
        >
          {tpl.summary_title || 'SUMMARY'}
        </div>

        <table className="tp-table" style={{ tableLayout: 'fixed' }}>
          <colgroup>
            <col style={{ width: '44px' }} />
            <col style={{ width: '142px' }} />
            <col />
            <col style={{ width: '48px' }} />
            <col style={{ width: '92px' }} />
            <col style={{ width: '108px' }} />
          </colgroup>
          <thead>
            <tr>
              <th style={{ padding: '6px', textAlign: 'center' }}>{tpl.col_sno_label || 'S/No'}</th>
              <th style={{ padding: '6px', textAlign: 'center' }}>Location</th>
              <th style={{ padding: '6px 8px', textAlign: 'center' }}>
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
            {locationGroups.map((grp, gIdx) =>
              grp.lines.map((ln, lIdx) => (
                <tr key={`${grp.siteName}-${ln.id || lIdx}`}>
                  {lIdx === 0 && (
                    <>
                      <td
                        rowSpan={grp.lines.length}
                        style={{ padding: '6px', textAlign: 'center', verticalAlign: 'middle' }}
                      >
                        <span style={NUM_FONT_STYLE}>{gIdx + 1}</span>
                      </td>
                      <td
                        rowSpan={grp.lines.length}
                        style={{ padding: '6px 8px', fontWeight: 700, verticalAlign: 'middle' }}
                      >
                        {renderCleanNumbers(grp.siteName)}
                      </td>
                    </>
                  )}
                  <td style={{ padding: '6px 8px' }}>{renderCleanNumbers(cleanLineDesc(ln.description))}</td>
                  <td style={{ padding: '6px', textAlign: 'center' }}>
                    <span style={NUM_FONT_STYLE}>{ln.quantity}</span>
                  </td>
                  <td style={{ padding: '6px 8px', textAlign: 'right' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.unit_rate)}</span>
                  </td>
                  <td style={{ padding: '6px 8px', textAlign: 'right' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.line_subtotal)}</span>
                  </td>
                </tr>
              ))
            )}
            <tr className="tp-spacer">
              <td />
              <td />
              <td />
              <td />
              <td />
              <td />
            </tr>
            <tr>
              <td
                colSpan={5}
                style={{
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
                  borderBottom: 'none',
                  borderRight: '1.5px solid #0f172a',
                  padding: '6px 8px 2px 8px',
                  fontWeight: 800,
                }}
              >
                {currLabel}
              </td>
            </tr>
            <tr>
              <td
                colSpan={5}
                style={{
                  borderTop: 'none',
                  borderBottom: '1.5px solid #0f172a',
                  borderLeft: '1.5px solid #0f172a',
                  padding: '2px 10px 8px 10px',
                  fontWeight: 700,
                }}
              >
                (Rupees: {amountToWordsPkr(baseTotal)})
              </td>
              <td
                style={{
                  borderTop: 'none',
                  borderBottom: '1.5px solid #0f172a',
                  borderRight: '1.5px solid #0f172a',
                  padding: '2px 8px 8px 8px',
                  textAlign: 'right',
                  fontWeight: 800,
                  fontSize: '14px',
                }}
              >
                <span style={NUM_FONT_STYLE}>{fmtMoney(baseTotal)}</span>
              </td>
            </tr>
          </tbody>
        </table>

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
              {tpl.summary_left_signature_label || 'ACCOUNTS OFFICER'}
            </div>
          </div>
          <div style={{ width: '170px', textAlign: 'center' }}>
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

      {/* PAGE 2: SALES TAX INVOICE */}
      <div className="tp-page tp-page-2">
        {renderHeader()}

        <div
          style={{
            textAlign: 'center',
            fontSize: '19px',
            fontWeight: 800,
            fontStyle: 'italic',
            textDecoration: 'underline',
            letterSpacing: '0.4px',
            margin: '8px 0 12px 0',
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
            marginBottom: '12px',
          }}
        >
          <table className="tp-meta" style={{ borderCollapse: 'collapse', fontSize: '12.5px' }}>
            <tbody>
              <tr>
                <td style={{ padding: '1px 10px 1px 0', minWidth: '145px', fontWeight: 600 }}>
                  {tpl.date_label || 'S. Tax Invoice Date'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(formatSlashDate(inv.invoice_date || context.invoice_date))}
                </td>
              </tr>
              <tr>
                <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                  {tpl.invoice_no_label || 'S. Tax Invoice #'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(inv.invoice_number || context.invoice_number)}
                </td>
              </tr>
              {tpl.show_contract_id && contractCode && (
                <tr>
                  <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                    {tpl.contract_label || 'Contract ID No'}
                  </td>
                  <td style={{ padding: '1px 6px' }}>:</td>
                  <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(contractCode)}</td>
                </tr>
              )}
              <tr>
                <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                  {tpl.customer_label || 'Customer Name'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>{client.name}</td>
              </tr>
              {tpl.show_customer_ntn && (
                <tr>
                  <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                    {tpl.customer_ntn_label || 'Customer NTN #'}
                  </td>
                  <td style={{ padding: '1px 6px' }}>:</td>
                  <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(client.ntn || '-')}</td>
                </tr>
              )}
              <tr>
                <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                  {tpl.month_label || 'Invoice Month'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>
                  {renderCleanNumbers(formatMonthTitle(inv.billing_month || context.billing_month))}
                </td>
              </tr>
              <tr>
                <td style={{ padding: '1px 10px 1px 0', fontWeight: 600 }}>
                  {tpl.period_label || 'Invoice Period'}
                </td>
                <td style={{ padding: '1px 6px' }}>:</td>
                <td style={{ padding: '1px 0', fontWeight: 700 }}>{renderCleanNumbers(periodText)}</td>
              </tr>
            </tbody>
          </table>

          {tpl.show_tax_numbers && (
            <table className="tp-meta" style={{ borderCollapse: 'collapse', fontSize: '12.5px', fontWeight: 700 }}>
              <tbody>
                <tr>
                  <td style={{ padding: '1px 12px 1px 0' }}>NTN:</td>
                  <td style={{ padding: '1px 0', textAlign: 'right' }}>{renderCleanNumbers(companyNtn || '-')}</td>
                </tr>
                <tr>
                  <td style={{ padding: '1px 12px 1px 0' }}>Sales Tax No:</td>
                  <td style={{ padding: '1px 0', textAlign: 'right' }}>{renderCleanNumbers(companyStrn || '-')}</td>
                </tr>
              </tbody>
            </table>
          )}
        </div>

        <table className="tp-table" style={{ tableLayout: 'fixed' }}>
          <colgroup>
            <col style={{ width: '44px' }} />
            <col style={{ width: '142px' }} />
            <col />
            <col style={{ width: '48px' }} />
            <col style={{ width: '92px' }} />
            <col style={{ width: '108px' }} />
          </colgroup>
          <thead>
            <tr>
              <th style={{ padding: '6px', textAlign: 'center' }}>{tpl.col_sno_label || 'S/No'}</th>
              <th style={{ padding: '6px', textAlign: 'center' }}>Location</th>
              <th style={{ padding: '6px 8px', textAlign: 'center' }}>
                {tpl.page2_col_description_label || 'Description of Services'}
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
            {locationGroups.map((grp, gIdx) => (
              <tr key={`p2-loc-${grp.siteName}`}>
                <td style={{ padding: '6px', textAlign: 'center' }}>
                  <span style={NUM_FONT_STYLE}>{gIdx + 1}</span>
                </td>
                <td style={{ padding: '6px 8px', fontWeight: 700 }}>{renderCleanNumbers(grp.siteName)}</td>
                <td style={{ padding: '6px 8px' }}>
                  <div>{svcPrefix}</div>
                  <div>For the M/o {renderCleanNumbers(monthDash)}</div>
                </td>
                <td style={{ padding: '6px', textAlign: 'center' }} />
                <td style={{ padding: '6px 8px', textAlign: 'right' }} />
                <td style={{ padding: '6px 8px', textAlign: 'right' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(grp.subtotal)}</span>
                </td>
              </tr>
            ))}

            {/* First Total Row (Location Sum) */}
            <tr style={{ fontWeight: 800 }}>
              <td />
              <td />
              <td style={{ padding: '5px 8px', textAlign: 'center' }}>Total</td>
              <td />
              <td />
              <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(baseTotal)}</span>
              </td>
            </tr>

            {/* Salary+Allowance Row */}
            <tr>
              <td style={{ padding: '5px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>{salarySno}</span>
              </td>
              <td />
              <td style={{ padding: '5px 8px' }}>
                {tpl.page2_salary_allowance_label || 'Salary+Allowance'}
              </td>
              <td />
              <td />
              <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(salaryPlusAllowance)}</span>
              </td>
            </tr>

            {/* Service Charges Row */}
            {scAmount > 0 && scSno !== null && (
              <tr>
                <td style={{ padding: '5px', textAlign: 'center' }}>
                  <span style={NUM_FONT_STYLE}>{scSno}</span>
                </td>
                <td />
                <td style={{ padding: '5px 8px' }}>{tpl.service_charges_label || 'Service Charges'}</td>
                <td style={{ padding: '5px', textAlign: 'center' }}>
                  <span style={NUM_FONT_STYLE}>{totalQty}</span>
                </td>
                <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(scPerGuard)}</span>
                </td>
                <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(scAmount)}</span>
                </td>
              </tr>
            )}

            {/* Reconciled Total Row */}
            <tr style={{ fontWeight: 800 }}>
              <td />
              <td />
              <td style={{ padding: '5px 8px', textAlign: 'center' }}>Total</td>
              <td />
              <td />
              <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(subtotalWithSc)}</span>
              </td>
            </tr>

            {/* Sales Tax Row */}
            {(taxAmount > 0 || taxRate > 0) && taxSno !== null && (
              <tr>
                <td style={{ padding: '5px', textAlign: 'center' }}>
                  <span style={NUM_FONT_STYLE}>{taxSno}</span>
                </td>
                <td />
                <td style={{ padding: '5px 8px' }}>
                  {renderCleanNumbers(`${tpl.sales_tax_label || 'Add:Sales Tax on Service'} ${taxRateLabel}`.trim())}
                </td>
                <td />
                <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                  <span style={NUM_FONT_STYLE}>{taxRateLabel || '-'}</span>
                </td>
                <td style={{ padding: '5px 8px', textAlign: 'right' }}>
                  <span style={NUM_FONT_STYLE}>{fmtMoney(taxAmount)}</span>
                </td>
              </tr>
            )}

            <tr className="tp-spacer">
              <td />
              <td />
              <td />
              <td />
              <td />
              <td />
            </tr>
            <tr>
              <td
                colSpan={5}
                style={{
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
                  borderBottom: 'none',
                  borderRight: '1.5px solid #0f172a',
                  padding: '6px 8px 2px 8px',
                  fontWeight: 800,
                }}
              >
                {currLabel}
              </td>
            </tr>
            <tr>
              <td
                colSpan={5}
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
                  padding: '2px 8px 8px 8px',
                  textAlign: 'right',
                  fontWeight: 800,
                  fontSize: '14px',
                }}
              >
                <span style={NUM_FONT_STYLE}>{fmtMoney(effectiveGrandTotal)}</span>
              </td>
            </tr>
          </tbody>
        </table>

        <div style={{ marginTop: '8px', fontWeight: 700, fontSize: '12.5px' }}>
          {renderCleanNumbers(tpl.footer_note || 'Note: With Holding Tax will be deducted on services charges')}
        </div>

        {(tpl.page2_nb_label || tpl.page2_nb_text) && (
          <div style={{ marginTop: '10px', fontSize: '12px' }}>
            <div style={{ fontWeight: 700 }}>{tpl.page2_nb_label || 'N.B:'}</div>
            <div style={{ paddingLeft: '28px', marginTop: '2px' }}>
              {tpl.page2_nb_text || 'Details are attached.'}
            </div>
          </div>
        )}

        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-end',
            marginTop: '24px',
            fontWeight: 700,
            fontSize: '12.5px',
          }}
        >
          <div style={{ width: '190px', textAlign: 'center' }}>
            <div style={{ height: '48px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
              {leftSignature?.image_data && (
                <img
                  src={leftSignature.image_data}
                  alt={leftSignature.name}
                  style={{ maxHeight: '44px', maxWidth: '170px', objectFit: 'contain' }}
                />
              )}
            </div>
            <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
              {tpl.left_signature_label || 'ACCOUNTS OFFICER'}
            </div>
          </div>
          <div style={{ width: '160px', textAlign: 'center' }}>
            <div style={{ height: '48px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
              {rightSignature?.image_data && (
                <img
                  src={rightSignature.image_data}
                  alt={rightSignature.name}
                  style={{ maxHeight: '44px', maxWidth: '150px', objectFit: 'contain' }}
                />
              )}
            </div>
            <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '4px' }}>
              {tpl.right_signature_label || 'G.M'}
            </div>
          </div>
        </div>

        <hr style={{ border: 'none', borderTop: '2px dashed #0f172a', margin: '12px 0 8px 0' }} />

        {tpl.show_bank_details && (
          <div style={{ maxWidth: '430px', fontSize: '12.5px' }}>
            <div style={{ fontWeight: 800, textDecoration: 'underline', marginBottom: '4px', textAlign: 'center' }}>
              {tpl.bank_section_title || 'Bank Detail'}
            </div>
            <table className="tp-bank" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <tbody>
                <tr>
                  <td style={{ padding: '3px 6px', fontWeight: 700, width: '130px' }}>Bank A/C Title</td>
                  <td style={{ padding: '3px 6px' }}>: &nbsp;{renderCleanNumbers(bankTitle || '-')}</td>
                </tr>
                <tr>
                  <td style={{ padding: '3px 6px', fontWeight: 700 }}>Bank A/C No</td>
                  <td style={{ padding: '3px 6px' }}>: &nbsp;{renderCleanNumbers(bankNo || '-')}</td>
                </tr>
                <tr>
                  <td style={{ padding: '3px 6px', fontWeight: 700 }}>Bank Name</td>
                  <td style={{ padding: '3px 6px' }}>: &nbsp;{renderCleanNumbers(bankName || '-')}</td>
                </tr>
                {bankIban && (
                  <tr>
                    <td style={{ padding: '3px 6px', fontWeight: 700 }}>IBAN No</td>
                    <td style={{ padding: '3px 6px' }}>: &nbsp;{renderCleanNumbers(bankIban)}</td>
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
