import React from 'react';
import type {
  InvoicePreviewContext,
  InvoiceTemplateConfig,
  InvoiceBankAccountOption,
  DigitalSignatureItem,
  CorporateFormatData,
} from '../api';

interface TwoPageCorporateReimbursableSheetProps {
  context: InvoicePreviewContext;
  templateOverride?: InvoiceTemplateConfig;
  bankAccountOverride?: InvoiceBankAccountOption | null;
  leftSignatureIdOverride?: string;
  rightSignatureIdOverride?: string;
  digitalSignaturesOverride?: DigitalSignatureItem[];
  formatDataOverride?: CorporateFormatData;
  amountToWordsPkr: (amount: number) => string;
  fmtMoney: (n?: number) => string;
}

const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function formatShortDate(iso?: string): string {
  if (!iso) return '-';
  const parts = iso.split('-');
  if (parts.length !== 3) return iso;
  const mIdx = Number(parts[1]) - 1;
  return `${parts[2]}-${SHORT_MONTHS[mIdx] || parts[1]}-${parts[0].slice(-2)}`;
}

function formatShortMonth(ym?: string): string {
  if (!ym) return '-';
  const parts = ym.split('-');
  if (parts.length !== 2) return ym;
  const mIdx = Number(parts[1]) - 1;
  return `${SHORT_MONTHS[mIdx] || parts[1]}-${parts[0].slice(-2)}`;
}

function formatPrevShortMonth(ym?: string): string {
  if (!ym || !ym.includes('-')) return '';
  const parts = ym.split('-');
  if (parts.length !== 2) return '';
  let yr = Number(parts[0]);
  let mo = Number(parts[1]);
  if (!Number.isFinite(yr) || !Number.isFinite(mo)) return '';
  if (mo === 1) {
    yr -= 1;
    mo = 12;
  } else {
    mo -= 1;
  }
  return `${SHORT_MONTHS[mo - 1]}-${String(yr).slice(-2)}`;
}

function toNum(v: any): number {
  const s = String(v ?? '').replace(/,/g, '').trim();
  if (!s) return 0;
  const n = Number(s);
  return Number.isFinite(n) ? n : 0;
}

function hasVal(v: any): boolean {
  return v !== undefined && v !== null && String(v).trim() !== '';
}

function fmtCell(n: number, fmtMoney: (v?: number) => string): string {
  return n !== 0 ? fmtMoney(n) : '-';
}

function fmtDed(n: number, fmtMoney: (v?: number) => string): string {
  const a = Math.abs(n);
  return a > 0 ? `(${fmtMoney(a)})` : '-';
}

export const TwoPageCorporateReimbursableSheet: React.FC<TwoPageCorporateReimbursableSheetProps> = ({
  context,
  templateOverride,
  bankAccountOverride,
  leftSignatureIdOverride,
  rightSignatureIdOverride,
  digitalSignaturesOverride,
  formatDataOverride,
  amountToWordsPkr,
  fmtMoney,
}) => {
  const tpl: InvoiceTemplateConfig =
    templateOverride ||
    context.templates?.two_page_corporate_reimbursable ||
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

  const fd: CorporateFormatData = formatDataOverride || inv.format_data || {};

  const logoSrc = tpl.custom_logo_url || comp.logo_url || '';
  const companyDisplayName = tpl.company_name || comp.name || 'Company';
  const companyAddress = tpl.address || comp.address || '';
  const companyPhone = tpl.phone || comp.phone || '';
  const companyWebsite = tpl.website || comp.website || '';
  const companyEmail = tpl.email || comp.email || '';
  const companyNtn = tpl.ntn || comp.ntn || '';
  const companyStrn = tpl.strn || comp.strn || '';
  const forCompanyLabel = tpl.corp_for_company_label || companyDisplayName;

  const companyBanks = context.bank_accounts || context.templates?.bank_accounts || [];
  const selectedTplBank =
    !bankAccountOverride && tpl.selected_bank_account_id
      ? companyBanks.find((b) => String(b.id) === String(tpl.selected_bank_account_id)) || null
      : null;
  const effectiveBank = bankAccountOverride || selectedTplBank;

  const bankName = effectiveBank
    ? effectiveBank.bank_name || ''
    : tpl.bank_name || context.bank_details?.bank_name || '';
  const bankAccNo = effectiveBank
    ? effectiveBank.iban || effectiveBank.account_number || ''
    : tpl.bank_iban || tpl.bank_account_number || context.bank_details?.iban || context.bank_details?.account_number || '';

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
  const autoBase =
    nonScLines.length > 0
      ? nonScLines.reduce((acc, l) => acc + Number(l.line_subtotal || 0), 0)
      : Number(inv.subtotal ?? context.subtotal ?? 0);
  const guardQtyFromLines = nonScLines
    .filter((l) => l.line_type !== 'FOOD_ALLOWANCE' && l.line_type !== 'ALLOWANCE')
    .reduce((acc, l) => acc + Number(l.quantity || 0), 0);
  const totalQty = sc.quantity > 0 ? sc.quantity : (guardQtyFromLines || 1);

  const accCode = fd.account_code || tpl.corp_account_code_default || "Workers' Wages";
  const prevMonthTag = formatPrevShortMonth(inv.billing_month || context.billing_month);
  const monthSuffix = prevMonthTag ? `(${prevMonthTag})` : '';

  // Page 1 Calculations (Service Charges Sales Tax Invoice)
  const scAmt = hasVal(fd.service_charges_override)
    ? toNum(fd.service_charges_override)
    : Number(sc.amount || 0);
  const scPer =
    Number(sc.per_guard || 0) > 0
      ? Number(sc.per_guard)
      : scAmt > 0 && totalQty > 0
      ? Math.round(scAmt / totalQty)
      : 0;
  const p1TaxRate = Number(sc.sales_tax_rate > 0 ? sc.sales_tax_rate : (inv.tax_rate ?? context.tax_rate ?? 0));
  const p1TaxRateStr = p1TaxRate > 0 ? `${p1TaxRate % 1 === 0 ? p1TaxRate.toFixed(0) : p1TaxRate.toFixed(2)}%` : '0%';
  const p1TaxAmt = Number(inv.tax_amount ?? context.tax_amount ?? 0);
  const p1Net = scAmt + p1TaxAmt;

  // Page 2 Calculations (Reimbursable Invoice)
  const grossWages = hasVal(fd.gross_wages_override) ? toNum(fd.gross_wages_override) : autoBase;
  const overtime = toNum(fd.overtime);
  const arrearsWages = toNum(fd.arrears_wages);
  const arrearsOt = toNum(fd.arrears_ot);
  const subTotal = grossWages + overtime + arrearsWages + arrearsOt;

  const allowances = toNum(fd.allowances);
  const effRates =
    context.effective_statutory_rates ||
    context.client_statutory_rates ||
    context.templates?.client_statutory_rates;
  const ratesConfigured = Boolean(effRates?.configured);
  const eobiRateEff = ratesConfigured ? toNum(effRates?.eobi_rate) : toNum(tpl.corp_eobi_rate);
  const pessiRateEff = ratesConfigured ? toNum(effRates?.sessi_rate) : toNum(tpl.corp_pessi_rate);
  const gliRateEff = ratesConfigured ? toNum(effRates?.gli_rate) : toNum(tpl.corp_gli_rate);
  const eobi = hasVal(fd.eobi) ? toNum(fd.eobi) : eobiRateEff * totalQty;
  const pessi = hasVal(fd.pessi) ? toNum(fd.pessi) : pessiRateEff * totalQty;
  const gli = hasVal(fd.gli) ? toNum(fd.gli) : gliRateEff * totalQty;
  const canteenDed = Math.abs(toNum(fd.canteen_deduction));
  const conveyanceDed = Math.abs(toNum(fd.conveyance_deduction));
  const grandTotal = subTotal + allowances + eobi + pessi + gli - canteenDed - conveyanceDed;

  // ALL 9 Others items (manual per invoice)
  const othersItems: Array<{ label: string; value: number }> = [
    { label: "Workers' Conveyance", value: toNum(fd.workers_conveyance) },
    { label: "Workers' Gratuity", value: toNum(fd.workers_gratuity) },
    { label: "Workers' Uniforms", value: toNum(fd.workers_uniforms) },
    { label: 'Medical Screening', value: toNum(fd.medical_screening) },
    { label: 'Hygienic Check-up', value: toNum(fd.hygienic_checkup) },
    { label: 'Education Cess', value: toNum(fd.education_cess) },
    { label: "Workers' Canteen", value: toNum(fd.workers_canteen) },
    { label: 'Drivers (Conveyance,Meal,Toll Taxes)', value: toNum(fd.drivers_charges) },
    { label: 'Others:(Workers Hand Book)charges', value: toNum(fd.workers_handbook_charges) },
  ];
  const othersSum = othersItems.reduce((acc, it) => acc + it.value, 0);
  const totalWithOthers = grandTotal + othersSum;
  const reimbTaxRate = toNum(fd.reimb_sales_tax_rate);
  const reimbTaxAmt = reimbTaxRate > 0 ? Math.round((totalWithOthers * reimbTaxRate) / 100) : 0;
  const netWages = totalWithOthers + reimbTaxAmt;

  const renderHeader = () => (
    <div
      style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'flex-start',
        marginBottom: '8px',
        gap: '16px',
      }}
    >
      <div style={{ minWidth: '120px', display: 'flex', alignItems: 'center' }}>
        {tpl.show_logo && logoSrc ? (
          <img
            src={logoSrc}
            alt={companyDisplayName}
            style={{ maxHeight: '72px', maxWidth: '140px', objectFit: 'contain' }}
          />
        ) : (
          <div
            style={{
              width: '66px',
              height: '66px',
              borderRadius: '10px',
              border: '2px solid #0f172a',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: 800,
              fontSize: '18px',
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
      <div style={{ textAlign: 'right' }}>
        <div style={{ fontSize: '20px', fontWeight: 800, color: '#0f172a', letterSpacing: '0.3px' }}>
          {companyDisplayName}
        </div>
        {companyAddress && (
          <div style={{ fontSize: '11px', color: '#0f172a', marginTop: '1px', whiteSpace: 'pre-line' }}>
            {companyAddress}
          </div>
        )}
        {companyPhone && (
          <div style={{ fontSize: '11px', color: '#0f172a', marginTop: '1px' }}>Ph: {companyPhone}</div>
        )}
        {(companyWebsite || companyEmail) && (
          <div style={{ fontSize: '11px', color: '#0f172a', marginTop: '1px' }}>
            {[companyWebsite, companyEmail].filter(Boolean).join('  |  ')}
          </div>
        )}
      </div>
    </div>
  );

  const renderMetaRow = () => (
    <tr>
      <td
        style={{
          width: '44%',
          borderRight: '1px solid #0f172a',
          borderBottom: '1.5px solid #0f172a',
          padding: '6px 8px',
          verticalAlign: 'top',
          fontSize: '11px',
          lineHeight: 1.4,
        }}
      >
        <div>To,</div>
        <div style={{ fontWeight: 800, marginTop: '3px' }}>{client.name}</div>
        {client.billing_address && (
          <div style={{ whiteSpace: 'pre-line', marginTop: '2px' }}>{client.billing_address}</div>
        )}
        <div style={{ marginTop: '6px' }}>NTN: {client.ntn || ''}</div>
        <div>GST: {client.strn || ''}</div>
      </td>
      <td
        colSpan={2}
        style={{
          borderBottom: '1.5px solid #0f172a',
          padding: '4px 8px',
          verticalAlign: 'top',
          fontSize: '11px',
        }}
      >
        <table className="cr-inner-meta" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <tbody>
            <tr>
              <td style={{ width: '42%', padding: '1px 0' }}>Account Code:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{accCode}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Invoice No.:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{inv.invoice_number || context.invoice_number}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Invoice Date:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{formatShortDate(inv.invoice_date || context.invoice_date)}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Billing Month:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{formatShortMonth(inv.billing_month || context.billing_month)}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Bank Name:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{bankName}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Bank A/c No.:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{bankAccNo}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>Sales Tax Number:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{companyStrn}</td>
            </tr>
            <tr>
              <td style={{ padding: '1px 0' }}>NTN Number:</td>
              <td style={{ fontWeight: 700, padding: '1px 0' }}>{companyNtn}</td>
            </tr>
          </tbody>
        </table>
      </td>
    </tr>
  );

  const renderFooterBox = () => (
    <table className="cr-footer-tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
      <tbody>
        <tr>
          <td style={{ width: '48%', padding: '14px 10px 10px 10px', verticalAlign: 'top', fontSize: '11.5px' }}>
            <div style={{ fontStyle: 'italic', fontWeight: 700 }}>For,</div>
            <div style={{ fontWeight: 800, marginTop: '8px' }}>{forCompanyLabel}</div>
            {leftSignature?.image_data && (
              <img
                src={leftSignature.image_data}
                alt={leftSignature.name}
                style={{ maxHeight: '40px', maxWidth: '150px', objectFit: 'contain', marginTop: '6px', display: 'block' }}
              />
            )}
          </td>
          <td style={{ width: '52%', padding: '10px 0 0 0', verticalAlign: 'top' }}>
            <div
              style={{
                borderTop: '1.5px solid #0f172a',
                borderLeft: '1.5px solid #0f172a',
                borderBottom: '1px solid #0f172a',
                textAlign: 'center',
                fontStyle: 'italic',
                fontWeight: 800,
                fontSize: '11px',
                padding: '3px',
              }}
            >
              For Official Use Only
            </div>
            <div style={{ borderLeft: '1.5px solid #0f172a', padding: '8px 12px', fontSize: '11px', lineHeight: 2.2 }}>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <span style={{ width: '82px' }}>Checked By:</span>
                <span style={{ flex: 1, borderBottom: '1px dotted #0f172a', height: '14px' }} />
              </div>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                <span style={{ width: '82px' }}>Verified by:</span>
                <span style={{ flex: 1, borderBottom: '1px dotted #0f172a', height: '14px' }} />
              </div>
              <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-end' }}>
                <span style={{ width: '82px' }}>Approved by:</span>
                <span style={{ flex: 1, borderBottom: '1px dotted #0f172a', minHeight: '18px', display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}>
                  {rightSignature?.image_data && (
                    <img
                      src={rightSignature.image_data}
                      alt={rightSignature.name}
                      style={{ maxHeight: '28px', maxWidth: '120px', objectFit: 'contain' }}
                    />
                  )}
                </span>
              </div>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  );

  return (
    <div className="corp-reimb-wrapper">
      <style>{`
        .corp-reimb-wrapper .cr-page {
          background: #ffffff;
          color: #0f172a;
          font-family: Arial, 'Segoe UI', sans-serif;
          padding: 20px 26px;
          max-width: 780px;
          margin: 0 auto;
          font-size: 11.5px;
          box-sizing: border-box;
          font-variant-numeric: lining-nums tabular-nums;
        }
        .corp-reimb-wrapper .cr-page-break {
          page-break-after: always !important;
          break-after: page !important;
          margin-bottom: 24px;
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        .corp-reimb-wrapper .cr-page-2 {
          box-shadow: 0 8px 24px rgba(15,23,42,0.16);
        }
        @media print {
          .corp-reimb-wrapper .cr-page-break {
            margin-bottom: 0 !important;
            box-shadow: none !important;
          }
          .corp-reimb-wrapper .cr-page-2 {
            box-shadow: none !important;
          }
          .corp-reimb-wrapper .cr-screen-only {
            display: none !important;
          }
        }
        .corp-reimb-wrapper table.cr-main,
        .corp-reimb-wrapper table.cr-main td,
        .corp-reimb-wrapper table.cr-inner-meta td,
        .corp-reimb-wrapper table.cr-footer-tbl td {
          border-radius: 0 !important;
          background: #ffffff !important;
          color: #0f172a !important;
        }
        .corp-reimb-wrapper table.cr-inner-meta td,
        .corp-reimb-wrapper table.cr-footer-tbl td {
          border: none !important;
        }
        .corp-reimb-wrapper table.cr-main tbody tr:hover td {
          background: #ffffff !important;
        }
        .corp-reimb-wrapper .cr-amt-col {
          width: 116px;
          border-left: 1px solid #0f172a;
          text-align: right;
          padding: 2px 8px;
          font-size: 11px;
        }
        .corp-reimb-wrapper .cr-double {
          border-top: 1px solid #0f172a !important;
          border-bottom: 3px double #0f172a !important;
        }
      `}</style>

      {/* Screen-only combined total strip (hidden when printing) */}
      <div
        className="cr-screen-only"
        style={{
          maxWidth: '780px',
          margin: '0 auto 14px auto',
          padding: '8px 14px',
          borderRadius: '8px',
          background: '#ecfdf5',
          border: '1px solid #6ee7b7',
          color: '#065f46',
          fontSize: '12px',
          fontFamily: "Arial, 'Segoe UI', sans-serif",
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '8px',
        }}
      >
        <span>
          Page 1 Net: <strong>PKR {fmtMoney(p1Net)}</strong> &nbsp;|&nbsp; Page 2 Net Wages: <strong>PKR {fmtMoney(netWages)}</strong>
        </span>
        <span style={{ fontWeight: 800, fontSize: '13px' }}>
          Combined Invoice Total (Sent to Recovery): PKR {fmtMoney(p1Net + netWages)}
        </span>
      </div>

      {/* PAGE 1: Sales Tax Invoice (Service Charges) */}
      <div className="cr-page cr-page-break">
        {renderHeader()}
        <div style={{ border: '1.5px solid #0f172a' }}>
          <div
            style={{
              textAlign: 'center',
              fontWeight: 800,
              fontSize: '14px',
              padding: '4px',
              borderBottom: '1px solid #0f172a',
            }}
          >
            {tpl.corp_page1_title || 'Sales Tax Invoice'}
          </div>
          <table className="cr-main" style={{ width: '100%', borderCollapse: 'collapse' }}>
            <tbody>
              {renderMetaRow()}
              <tr>
                <td
                  colSpan={2}
                  style={{
                    height: '440px',
                    padding: '8px',
                    verticalAlign: 'top',
                    fontSize: '11.5px',
                    fontWeight: 600,
                  }}
                >
                  {scPer > 0
                    ? `${tpl.service_charges_label || 'Service Charges'} @Rs:${fmtMoney(scPer)}`
                    : (tpl.service_charges_label || 'Service Charges')}
                </td>
                <td
                  className="cr-amt-col"
                  style={{
                    verticalAlign: 'top',
                    padding: '8px',
                    fontSize: '11.5px',
                    fontWeight: 600,
                  }}
                >
                  {fmtCell(scAmt, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td
                  colSpan={2}
                  style={{ borderTop: '1px solid #0f172a', padding: '4px 8px', fontWeight: 800, fontSize: '11.5px' }}
                >
                  Total
                </td>
                <td
                  className="cr-amt-col cr-double"
                  style={{ padding: '4px 8px', fontWeight: 800, fontSize: '11.5px' }}
                >
                  {fmtCell(scAmt, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td
                  colSpan={2}
                  style={{ padding: '4px 8px', fontStyle: 'italic', fontWeight: 700, fontSize: '11.5px' }}
                >
                  {tpl.sales_tax_label || 'Sales Tax'} @ {p1TaxRateStr}
                </td>
                <td className="cr-amt-col" style={{ padding: '4px 8px', fontSize: '11.5px' }}>
                  {fmtCell(p1TaxAmt, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td
                  colSpan={2}
                  style={{
                    borderTop: '1px solid #0f172a',
                    borderBottom: '1.5px solid #0f172a',
                    padding: '5px 8px',
                    fontWeight: 800,
                    fontSize: '12px',
                  }}
                >
                  Net
                </td>
                <td
                  className="cr-amt-col"
                  style={{
                    borderTop: '1px solid #0f172a',
                    borderBottom: '1.5px solid #0f172a',
                    padding: '5px 8px',
                    fontWeight: 800,
                    fontSize: '12px',
                  }}
                >
                  {fmtCell(p1Net, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td
                  colSpan={3}
                  style={{
                    borderBottom: '1.5px solid #0f172a',
                    padding: '6px 8px',
                    fontWeight: 800,
                    fontSize: '11.5px',
                  }}
                >
                  Rupees: {amountToWordsPkr(p1Net)}
                </td>
              </tr>
            </tbody>
          </table>
          {renderFooterBox()}
        </div>
      </div>

      {/* PAGE 2: Reimbursable Invoice */}
      <div className="cr-page cr-page-2">
        {renderHeader()}
        <div style={{ border: '1.5px solid #0f172a' }}>
          <div
            style={{
              textAlign: 'center',
              fontWeight: 800,
              fontSize: '14px',
              padding: '4px',
              borderBottom: '1px solid #0f172a',
            }}
          >
            {tpl.corp_page2_title || 'Reimbursable Invoice'}
          </div>
          <table className="cr-main" style={{ width: '100%', borderCollapse: 'collapse' }}>
            <tbody>
              {renderMetaRow()}
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Gross Wages</td>
                <td className="cr-amt-col">{fmtCell(grossWages, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Overtime</td>
                <td className="cr-amt-col">{fmtCell(overtime, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Arrears - Wages</td>
                <td className="cr-amt-col">{fmtCell(arrearsWages, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Arrears - Overtime</td>
                <td className="cr-amt-col">{fmtCell(arrearsOt, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '4px 8px', fontWeight: 800, fontSize: '11px' }}>Sub-Total</td>
                <td className="cr-amt-col cr-double" style={{ padding: '4px 8px', fontWeight: 800 }}>
                  {fmtCell(subTotal, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Allowances</td>
                <td className="cr-amt-col">{allowances !== 0 ? fmtMoney(allowances) : ''}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>EOBI{monthSuffix}</td>
                <td className="cr-amt-col">{fmtCell(eobi, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>PESSI{monthSuffix}</td>
                <td className="cr-amt-col">{fmtCell(pessi, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>GLI {monthSuffix}</td>
                <td className="cr-amt-col">{fmtCell(gli, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Canteen Deduction (Guards)</td>
                <td className="cr-amt-col">{fmtDed(canteenDed, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>Conveyance Deduction</td>
                <td className="cr-amt-col">{fmtDed(conveyanceDed, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '4px 8px', fontWeight: 800, fontSize: '11px' }}>Grand Total</td>
                <td className="cr-amt-col cr-double" style={{ padding: '4px 8px', fontWeight: 800 }}>
                  {fmtCell(grandTotal, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '4px 8px', fontWeight: 800, textDecoration: 'underline', fontSize: '11px' }}>
                  Others:
                </td>
                <td className="cr-amt-col" />
              </tr>
              {othersItems.map((it) => (
                <tr key={it.label}>
                  <td colSpan={2} style={{ padding: '2px 8px', fontSize: '11px' }}>{it.label}</td>
                  <td className="cr-amt-col">{fmtCell(it.value, fmtMoney)}</td>
                </tr>
              ))}
              <tr>
                <td colSpan={2} style={{ padding: '4px 8px' }} />
                <td className="cr-amt-col cr-double" style={{ padding: '4px 8px', fontWeight: 800 }}>
                  {fmtCell(totalWithOthers, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '3px 8px', fontWeight: 800, fontSize: '11px' }}>Gross Wages</td>
                <td className="cr-amt-col" style={{ padding: '3px 8px' }}>{fmtCell(totalWithOthers, fmtMoney)}</td>
              </tr>
              <tr>
                <td colSpan={2} style={{ padding: '3px 8px', fontStyle: 'italic', fontWeight: 700, fontSize: '11px' }}>
                  Sales Tax @ {reimbTaxRate > 0 ? `${reimbTaxRate}%` : p1TaxRateStr}
                </td>
                <td className="cr-amt-col" style={{ padding: '3px 8px' }}>{fmtCell(reimbTaxAmt, fmtMoney)}</td>
              </tr>
              <tr>
                <td
                  colSpan={2}
                  style={{
                    borderTop: '1px solid #0f172a',
                    borderBottom: '1.5px solid #0f172a',
                    padding: '4px 8px',
                    fontWeight: 800,
                    fontSize: '11.5px',
                  }}
                >
                  Net Wages
                </td>
                <td
                  className="cr-amt-col"
                  style={{
                    borderTop: '1px solid #0f172a',
                    borderBottom: '1.5px solid #0f172a',
                    padding: '4px 8px',
                    fontWeight: 800,
                    fontSize: '11.5px',
                  }}
                >
                  {fmtCell(netWages, fmtMoney)}
                </td>
              </tr>
              <tr>
                <td
                  colSpan={3}
                  style={{
                    borderBottom: '1.5px solid #0f172a',
                    padding: '6px 8px',
                    fontWeight: 800,
                    fontSize: '11.5px',
                  }}
                >
                  Rupees: {amountToWordsPkr(netWages)}
                </td>
              </tr>
            </tbody>
          </table>
          {renderFooterBox()}
        </div>
      </div>
    </div>
  );
};
