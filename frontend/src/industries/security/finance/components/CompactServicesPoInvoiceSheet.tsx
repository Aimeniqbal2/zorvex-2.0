import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
} from '../api';

interface CompactServicesPoInvoiceSheetProps {
  context: InvoicePreviewContext;
  templateOverride?: InvoiceTemplateConfig;
  bankAccountOverride?: InvoiceBankAccountOption | null;
  leftSignatureIdOverride?: string;
  rightSignatureIdOverride?: string;
  digitalSignaturesOverride?: DigitalSignatureItem[];
  poNumberOverride?: string;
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

function formatDashDate(iso?: string): string {
  if (!iso) return '';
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

export const CompactServicesPoInvoiceSheet: React.FC<CompactServicesPoInvoiceSheetProps> = ({
  context,
  templateOverride,
  bankAccountOverride,
  leftSignatureIdOverride,
  rightSignatureIdOverride,
  digitalSignaturesOverride,
  poNumberOverride,
  amountToWordsPkr,
  renderCleanNumbers,
  fmtMoney,
}) => {
  const tpl: InvoiceTemplateConfig =
    templateOverride ||
    context.templates?.compact_services_po ||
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
    sales_tax_basis: 'TOTAL_SALE',
    sales_tax_rate: Number(context.tax_rate || 0),
    sales_tax_amount: Number(inv.tax_amount || context.tax_amount || 0),
  };

  const currLabel = tpl.currency_label || inv.currency || context.currency || 'PKR';
  const logoSrc = tpl.custom_logo_url || comp.logo_url || '';
  const companyDisplayName = tpl.company_name || comp.name || 'Company';
  const companyAddress = tpl.address || comp.address || '';
  const companyPhone = tpl.phone || comp.phone || '';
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
  const bankSwift = tpl.bank_swift_code || '';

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

  const serviceLines = lines.filter((l) => !isZeroPlaceholder(l));
  const baseSubtotal =
    serviceLines.length > 0
      ? serviceLines.reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0)
      : Number(inv.subtotal ?? context.subtotal ?? 0);
  const hasScLine = serviceLines.some((l) => isScLine(l));
  const scFallbackAmt = !hasScLine && Number(sc.amount || 0) > 0 ? Number(sc.amount) : 0;
  const subtotal = baseSubtotal + scFallbackAmt;
  const taxAmount = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const taxRate = Number(sc.sales_tax_rate > 0 ? sc.sales_tax_rate : (inv.tax_rate ?? context.tax_rate ?? 0));
  const rateLabel =
    taxRate > 0
      ? taxRate % 1 === 0
        ? `${taxRate < 10 ? '0' : ''}${taxRate.toFixed(0)}%`
        : `${taxRate.toFixed(2)}%`
      : '';
  const effectiveGrandTotal = subtotal + taxAmount;

  const poValue =
    poNumberOverride !== undefined && poNumberOverride !== ''
      ? poNumberOverride
      : (inv.po_number || tpl.po_number_default || '');

  const dateRangeLabel =
    inv.period_start && inv.period_end
      ? inv.period_start === inv.period_end
        ? formatDashDate(inv.period_start)
        : `${formatDashDate(inv.period_start)} to ${formatDashDate(inv.period_end)}`
      : '';

  const splitServiceText = (ln: any): { headline: string; detail: string } => {
    const raw = String(ln?.description || '')
      .replace(/\s*\(CRM Rate[^)]*\)/gi, '')
      .replace(/\bCRM Retainer Security\b/gi, 'Security Services')
      .replace(/\s*\((?:Unarmed|Armed|Pistol|Shotgun|Rifle|SMG|With Weapon|Without Weapon|[^)]*\bHours?\b)[^)]*\)/gi, '')
      .replace(/--\s*temporary service/gi, '')
      .replace(/\s*@\s*/g, ' (at) ')
      .trim();
    const cleaned = raw || 'Security Services';
    const siteName = String(ln?.site_name || '').trim();
    const parts = cleaned.split(/\s+[—–-]\s+/);
    if (parts.length >= 2) {
      return { headline: parts[0].trim(), detail: parts.slice(1).join(' - ').trim() };
    }
    const detailParts = [dateRangeLabel, siteName && siteName.toLowerCase() !== 'general site' ? siteName : ''].filter(Boolean);
    return { headline: cleaned, detail: detailParts.join(' - ') };
  };

  const taxSno = (serviceLines.length > 0 ? serviceLines.length : 1) + (scFallbackAmt > 0 ? 1 : 0) + 1;

  return (
    <div
      className="compact-po-invoice-sheet"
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
        .compact-po-invoice-sheet table.cp-table {
          width: 100%;
          border-collapse: collapse !important;
          border-radius: 0 !important;
          overflow: visible !important;
          border: 1.5px solid #0f172a !important;
          background: #ffffff !important;
        }
        .compact-po-invoice-sheet table.cp-table th,
        .compact-po-invoice-sheet table.cp-table td {
          border: 1px solid #0f172a !important;
          border-radius: 0 !important;
          color: #0f172a !important;
          font-size: 13px;
          background: #ffffff !important;
        }
        .compact-po-invoice-sheet table.cp-table thead th {
          border: 1.5px solid #0f172a !important;
          background: #f8fafc !important;
          color: #0f172a !important;
          font-weight: 700 !important;
          text-transform: none !important;
          -webkit-print-color-adjust: exact;
          print-color-adjust: exact;
        }
        .compact-po-invoice-sheet table.cp-table tbody tr:hover td {
          background: #ffffff !important;
        }
        .compact-po-invoice-sheet table.cp-table tr.cp-blank-row td {
          height: 15px !important;
          padding: 0 !important;
          background: #ffffff !important;
        }
        .compact-po-invoice-sheet table.cp-meta,
        .compact-po-invoice-sheet table.cp-meta td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .compact-po-invoice-sheet table.cp-meta tr:hover td {
          background: transparent !important;
        }
        .compact-po-invoice-sheet table.cp-bank,
        .compact-po-invoice-sheet table.cp-bank td {
          border: none !important;
          border-radius: 0 !important;
          background: transparent !important;
        }
        .compact-po-invoice-sheet table.cp-bank td.cp-val {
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
          margin: '10px 0 16px 0',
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
          marginBottom: '22px',
        }}
      >
        <table className="cp-meta" style={{ borderCollapse: 'collapse', fontSize: '13px', maxWidth: '72%' }}>
          <tbody>
            <tr>
              <td style={{ padding: '2px 8px 2px 0', minWidth: '148px', fontWeight: 500 }}>
                {tpl.date_label || 'S. Tax Invoice Date'}
              </td>
              <td style={{ padding: '2px 6px' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700 }}>
                {renderCleanNumbers(formatSlashDate(inv.invoice_date || context.invoice_date))}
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
              <td style={{ padding: '2px 8px 2px 0', fontWeight: 500, verticalAlign: 'top' }}>
                {tpl.customer_label || 'Customer Name'}
              </td>
              <td style={{ padding: '2px 6px', verticalAlign: 'top' }}>:</td>
              <td style={{ padding: '2px 0', fontWeight: 700, verticalAlign: 'top' }}>
                <div>{client.name}</div>
                {tpl.show_customer_address !== false && client.billing_address && (
                  <div style={{ fontWeight: 700, whiteSpace: 'pre-line', marginTop: '1px' }}>
                    {renderCleanNumbers(client.billing_address)}
                  </div>
                )}
              </td>
            </tr>
            {tpl.show_po_number !== false && poValue && (
              <tr>
                <td style={{ padding: '2px 8px 2px 0', fontWeight: 500 }}>
                  {tpl.po_label || 'P.O #'}
                </td>
                <td style={{ padding: '2px 6px' }}>:</td>
                <td style={{ padding: '2px 0', fontWeight: 700 }}>{renderCleanNumbers(poValue)}</td>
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
          </tbody>
        </table>

        {tpl.show_tax_numbers && (
          <table className="cp-meta" style={{ borderCollapse: 'collapse', fontSize: '12.5px', fontWeight: 700, marginTop: '12px' }}>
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

      {/* 3-Column Table: S/No | Services | Total-PKR (matches Image 1 pixel-for-pixel) */}
      <table className="cp-table" style={{ tableLayout: 'fixed' }}>
        <colgroup>
          <col style={{ width: '54px' }} />
          <col />
          <col style={{ width: '138px' }} />
        </colgroup>
        <thead>
          <tr>
            <th style={{ padding: '8px 6px', textAlign: 'center' }}>{tpl.col_sno_label || 'S/No'}</th>
            <th style={{ padding: '8px 10px', textAlign: 'center' }}>
              {tpl.col_description_label || 'Services'}
            </th>
            <th style={{ padding: '8px 10px', textAlign: 'center' }}>
              {tpl.col_amount_label || 'Total-PKR'}
            </th>
          </tr>
        </thead>
        <tbody>
          {/* Top blank spacer row matching Image 1 */}
          <tr className="cp-blank-row">
            <td />
            <td />
            <td />
          </tr>

          {serviceLines.length === 0 ? (
            <tr>
              <td style={{ padding: '10px 6px', textAlign: 'center', verticalAlign: 'middle' }}>
                <span style={NUM_FONT_STYLE}>1</span>
              </td>
              <td style={{ padding: '10px 10px' }}>
                <span style={{ textDecoration: 'underline', fontWeight: 500 }}>Security Services</span>
                {dateRangeLabel && (
                  <div style={{ fontWeight: 700, marginTop: '2px' }}>{renderCleanNumbers(dateRangeLabel)}</div>
                )}
              </td>
              <td style={{ padding: '10px 10px', textAlign: 'right', verticalAlign: 'middle' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(subtotal)}</span>
              </td>
            </tr>
          ) : (
            serviceLines.map((ln, idx) => {
              const { headline, detail } = splitServiceText(ln);
              return (
                <tr key={ln.id || idx}>
                  <td style={{ padding: '10px 6px', textAlign: 'center', verticalAlign: 'middle' }}>
                    <span style={NUM_FONT_STYLE}>{idx + 1}</span>
                  </td>
                  <td style={{ padding: '10px 10px' }}>
                    <span style={{ textDecoration: 'underline', fontWeight: 500 }}>
                      {renderCleanNumbers(headline)}
                    </span>
                    {detail && (
                      <span style={{ fontWeight: 700 }}>
                        {' '}
                        {renderCleanNumbers(detail)}
                      </span>
                    )}
                  </td>
                  <td style={{ padding: '10px 10px', textAlign: 'right', verticalAlign: 'middle' }}>
                    <span style={NUM_FONT_STYLE}>{fmtMoney(ln.line_subtotal)}</span>
                  </td>
                </tr>
              );
            })
          )}

          {/* Fallback Service Charges Row (if not already present as a line item) */}
          {scFallbackAmt > 0 && (
            <tr>
              <td style={{ padding: '7px 6px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>{serviceLines.length + 1}</span>
              </td>
              <td style={{ padding: '7px 10px' }}>
                {renderCleanNumbers(tpl.service_charges_label || 'Service Charges')}
              </td>
              <td style={{ padding: '7px 10px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(scFallbackAmt)}</span>
              </td>
            </tr>
          )}

          {/* Subtotal Row */}
          <tr style={{ fontWeight: 800 }}>
            <td />
            <td style={{ padding: '6px 10px', textAlign: 'center', fontWeight: 700 }}>Total</td>
            <td style={{ padding: '6px 10px', textAlign: 'right', fontWeight: 700 }}>
              <span style={NUM_FONT_STYLE}>{fmtMoney(subtotal)}</span>
            </td>
          </tr>

          {/* Sales Tax Row */}
          {(taxAmount > 0 || taxRate > 0) && (
            <tr>
              <td style={{ padding: '7px 6px', textAlign: 'center' }}>
                <span style={NUM_FONT_STYLE}>{taxSno}</span>
              </td>
              <td style={{ padding: '7px 10px' }}>
                {renderCleanNumbers(`${tpl.sales_tax_label || 'Add:Sales Tax on Service'} ${rateLabel}`.trim())}
              </td>
              <td style={{ padding: '7px 10px', textAlign: 'right' }}>
                <span style={NUM_FONT_STYLE}>{fmtMoney(taxAmount)}</span>
              </td>
            </tr>
          )}

          {/* Bottom blank spacer row matching Image 1 */}
          <tr className="cp-blank-row">
            <td />
            <td />
            <td />
          </tr>

          {/* Grand Total */}
          <tr>
            <td
              colSpan={2}
              style={{
                borderTop: '1.5px solid #0f172a',
                borderBottom: 'none',
                borderLeft: '1.5px solid #0f172a',
                padding: '8px 10px 2px 10px',
                fontWeight: 800,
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
              }}
            >
              {currLabel}
            </td>
          </tr>
          <tr>
            <td
              colSpan={2}
              style={{
                borderTop: 'none',
                borderBottom: '1.5px solid #0f172a',
                borderLeft: '1.5px solid #0f172a',
                padding: '2px 10px 10px 10px',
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
                padding: '2px 10px 10px 10px',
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

      {/* Optional Footer Note */}
      {tpl.footer_note && (
        <div style={{ marginTop: '10px', fontWeight: 700, fontSize: '12.5px' }}>
          {renderCleanNumbers(tpl.footer_note)}
        </div>
      )}

      {/* Signatures */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'flex-end',
          marginTop: '44px',
          fontWeight: 700,
          fontSize: '12.5px',
        }}
      >
        <div style={{ width: '215px', textAlign: 'left' }}>
          <div style={{ height: '58px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
            {leftSignature?.image_data && (
              <img
                src={leftSignature.image_data}
                alt={leftSignature.name}
                style={{ maxHeight: '54px', maxWidth: '185px', objectFit: 'contain' }}
              />
            )}
          </div>
          <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '5px' }}>
            {tpl.left_signature_label || 'ACCOUNTS OFFICER'}
          </div>
        </div>
        <div style={{ width: '165px', textAlign: 'center', paddingBottom: '6px' }}>
          <div style={{ height: '58px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center', marginBottom: '4px' }}>
            {rightSignature?.image_data && (
              <img
                src={rightSignature.image_data}
                alt={rightSignature.name}
                style={{ maxHeight: '54px', maxWidth: '155px', objectFit: 'contain' }}
              />
            )}
          </div>
          <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '5px' }}>
            {tpl.right_signature_label || 'G.M'}
          </div>
        </div>
      </div>

      <hr style={{ border: 'none', borderTop: '2px dashed #0f172a', margin: '18px 0 6px 0' }} />

      {/* Bank Detail (Centered underlined heading + underlined values + Swift Code) */}
      {tpl.show_bank_details && (
        <div style={{ maxWidth: '460px', fontSize: '12.5px' }}>
          <div style={{ fontWeight: 800, textDecoration: 'underline', marginBottom: '12px', textAlign: 'center', fontSize: '13.5px' }}>
            {tpl.bank_section_title || 'Bank Detail'}
          </div>
          <table className="cp-bank" style={{ width: '100%', borderCollapse: 'collapse' }}>
            <tbody>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700, width: '132px' }}>Bank A/C Title</td>
                <td className="cp-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankTitle || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank A/C No</td>
                <td className="cp-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankNo || '-')}</td>
              </tr>
              <tr>
                <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Bank Name</td>
                <td className="cp-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankName || '-')}</td>
              </tr>
              {bankIban && (
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>IBAN No</td>
                  <td className="cp-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankIban)}</td>
                </tr>
              )}
              {bankSwift && (
                <tr>
                  <td style={{ padding: '2px 6px 2px 0', fontWeight: 700 }}>Swift Code</td>
                  <td className="cp-val" style={{ padding: '2px 6px 2px 0', fontWeight: 600 }}>: &nbsp;{renderCleanNumbers(bankSwift)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
