import React, { useState, useEffect } from 'react';
import type {
  ClientWithholdingCertificateItem,
  VendorWithholdingRecordItem,
  SalesTaxSplitRecordItem,
  TaxCodeItem,
  TaxAuthorityItem,
  COAItem,
  BankAccount,
  SecurityFinanceConfiguration,
} from '../api';
import {
  fetchClientWithholdingCertificates,
  confirmClientWhtPaid,
  fetchVendorWithholdingRecords,
  fetchSalesTaxSplits,
  confirmClientSalesTaxChallan,
  payCompanySalesTax,
  fetchTaxCodes,
  fetchTaxAuthorities,
  fetchChartOfAccounts,
  fetchBankAccounts,
  fetchSecurityFinanceConfig,
  updateSecurityFinanceConfig,
} from '../api';
import { NewTaxCodeModal } from './NewTaxCodeModal';

type PrimaryTab = 'WHT' | 'SALES_TAX';
type WhtFilter = 'CLIENT_WHT' | 'VENDOR_WHT';
type SalesTaxSubSection = 'CLIENT_ST' | 'COMPANY_ST';

export const TaxManagementTab: React.FC = () => {
  const [primaryTab, setPrimaryTab] = useState<PrimaryTab>('WHT');
  const [whtView, setWhtView] = useState<WhtFilter>('CLIENT_WHT');
  const [stSubSection, setStSubSection] = useState<SalesTaxSubSection>('CLIENT_ST');

  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');

  const [clientWhtList, setClientWhtList] = useState<ClientWithholdingCertificateItem[]>([]);
  const [vendorWhtList, setVendorWhtList] = useState<VendorWithholdingRecordItem[]>([]);
  const [stSplitList, setStSplitList] = useState<SalesTaxSplitRecordItem[]>([]);
  const [taxCodes, setTaxCodes] = useState<TaxCodeItem[]>([]);
  const [authorities, setAuthorities] = useState<TaxAuthorityItem[]>([]);
  const [coaAccounts, setCoaAccounts] = useState<COAItem[]>([]);
  const [bankAccounts, setBankAccounts] = useState<BankAccount[]>([]);
  const [finConfig, setFinConfig] = useState<SecurityFinanceConfiguration | null>(null);

  // Small Settings modal (ST Split % + Tax Codes)
  const [showSettingsModal, setShowSettingsModal] = useState(false);
  const [clientSharePct, setClientSharePct] = useState<string>('20.00');
  const [companySharePct, setCompanySharePct] = useState<string>('80.00');
  const [savingSettings, setSavingSettings] = useState(false);
  const [showTaxCodeModal, setShowTaxCodeModal] = useState(false);

  // Confirm Client WHT Paid modal
  const [confirmingWht, setConfirmingWht] = useState<ClientWithholdingCertificateItem | null>(null);
  const [whtChallanNo, setWhtChallanNo] = useState('');
  const [whtChallanDate, setWhtChallanDate] = useState(new Date().toISOString().split('T')[0]);
  const [whtBankName, setWhtBankName] = useState('');
  const [whtNotes, setWhtNotes] = useState('');

  // Confirm Client ST / Pay Company ST modal
  const [activeStRecord, setActiveStRecord] = useState<SalesTaxSplitRecordItem | null>(null);
  const [stChallanNo, setStChallanNo] = useState('');
  const [stPsidCpr, setStPsidCpr] = useState('');
  const [stChallanDate, setStChallanDate] = useState(new Date().toISOString().split('T')[0]);
  const [stBankName, setStBankName] = useState('');
  const [stTreasuryId, setStTreasuryId] = useState('');
  const [stDeductTreasury, setStDeductTreasury] = useState(false);
  const [stNotes, setStNotes] = useState('');
  const [submittingAction, setSubmittingAction] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [cw, vw, splits, tcs, auths, coas, banks, cfg] = await Promise.all([
        fetchClientWithholdingCertificates().catch(() => []),
        fetchVendorWithholdingRecords().catch(() => []),
        fetchSalesTaxSplits().catch(() => []),
        fetchTaxCodes().catch(() => []),
        fetchTaxAuthorities().catch(() => []),
        fetchChartOfAccounts().catch(() => []),
        fetchBankAccounts({ is_active: true }).catch(() => []),
        fetchSecurityFinanceConfig().catch(() => null),
      ]);
      setClientWhtList(cw);
      setVendorWhtList(vw);
      setStSplitList(splits);
      setTaxCodes(tcs);
      setAuthorities(auths);
      setCoaAccounts(coas);
      setBankAccounts(banks.filter((b) => b.is_active));
      setFinConfig(cfg);
      if (cfg) {
        setClientSharePct(String(cfg.client_sales_tax_share_pct ?? '20.00'));
        setCompanySharePct(String(cfg.company_sales_tax_share_pct ?? '80.00'));
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const openConfirmWht = (item: ClientWithholdingCertificateItem) => {
    setConfirmingWht(item);
    setWhtChallanNo(item.cpr_challan_no || '');
    setWhtChallanDate(item.challan_date || new Date().toISOString().split('T')[0]);
    setWhtBankName(item.bank_name || '');
    setWhtNotes('');
  };

  const handleConfirmWhtSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confirmingWht || !whtChallanNo.trim()) return;
    setSubmittingAction(true);
    try {
      await confirmClientWhtPaid(confirmingWht.id, {
        cpr_challan_no: whtChallanNo.trim(),
        challan_date: whtChallanDate,
        bank_name: whtBankName,
        notes: whtNotes,
      });
      setConfirmingWht(null);
      await loadData();
    } catch (err: any) {
      alert(err?.response?.data?.detail || err.message || 'Failed to confirm WHT payment.');
    } finally {
      setSubmittingAction(false);
    }
  };

  const openStModal = (rec: SalesTaxSplitRecordItem) => {
    setActiveStRecord(rec);
    setStChallanNo(rec.challan_number || '');
    setStPsidCpr(rec.psid_cpr_number || '');
    setStChallanDate(rec.challan_date || new Date().toISOString().split('T')[0]);
    setStBankName(rec.bank_name || '');
    setStTreasuryId(rec.treasury_account || (bankAccounts[0]?.id || ''));
    setStDeductTreasury(false);
    setStNotes('');
  };

  const handleStSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeStRecord) return;
    if (!stChallanNo.trim() && !stPsidCpr.trim()) {
      alert('Please enter a Challan number or CPR/PSID reference.');
      return;
    }
    setSubmittingAction(true);
    try {
      if (activeStRecord.portion_type === 'CLIENT') {
        await confirmClientSalesTaxChallan(activeStRecord.id, {
          challan_number: stChallanNo.trim(),
          psid_cpr_number: stPsidCpr.trim(),
          challan_date: stChallanDate,
          bank_name: stBankName,
          notes: stNotes,
        });
      } else {
        await payCompanySalesTax(activeStRecord.id, {
          challan_number: stChallanNo.trim(),
          psid_cpr_number: stPsidCpr.trim(),
          challan_date: stChallanDate,
          bank_name: stBankName,
          treasury_account_id: stTreasuryId || undefined,
          deduct_treasury: stDeductTreasury,
          confirm_challan: true,
          notes: stNotes,
        });
      }
      setActiveStRecord(null);
      await loadData();
    } catch (err: any) {
      alert(err?.response?.data?.detail || err.message || 'Failed to update Sales Tax record.');
    } finally {
      setSubmittingAction(false);
    }
  };

  const handleSaveSplitSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    const cPct = Number(clientSharePct);
    const coPct = Number(companySharePct);
    if (isNaN(cPct) || isNaN(coPct) || cPct < 0 || coPct < 0 || Math.abs(cPct + coPct - 100) > 0.01) {
      alert('Client % and Company % must be non-negative and sum to exactly 100%.');
      return;
    }
    setSavingSettings(true);
    try {
      await updateSecurityFinanceConfig({
        client_sales_tax_share_pct: cPct.toFixed(2),
        company_sales_tax_share_pct: coPct.toFixed(2),
      });
      await loadData();
      setShowSettingsModal(false);
    } catch (err: any) {
      alert(err?.response?.data?.detail || JSON.stringify(err?.response?.data) || 'Failed to update Tax Management settings.');
    } finally {
      setSavingSettings(false);
    }
  };

  const clientStRecords = stSplitList.filter((r) => r.portion_type === 'CLIENT');
  const companyStRecords = stSplitList.filter((r) => r.portion_type === 'COMPANY');

  const filteredClientWht = clientWhtList.filter((c) => {
    const pStatus = c.payment_status || (c.verification_status === 'VERIFIED' ? 'PAID' : 'PENDING');
    if (statusFilter !== 'ALL' && pStatus !== statusFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!(c.client_name || '').toLowerCase().includes(q) && !(c.invoice_number || '').toLowerCase().includes(q) && !(c.cpr_challan_no || '').toLowerCase().includes(q)) {
        return false;
      }
    }
    return true;
  });

  const filteredVendorWht = vendorWhtList.filter((v) => {
    if (search.trim() && !(v.vendor_name || '').toLowerCase().includes(search.trim().toLowerCase())) return false;
    return true;
  });

  const activeStRows = (stSubSection === 'CLIENT_ST' ? clientStRecords : companyStRecords).filter((r) => {
    if (statusFilter !== 'ALL' && r.payment_status !== statusFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!(r.client_name || '').toLowerCase().includes(q) && !(r.invoice_number || '').toLowerCase().includes(q) && !(r.challan_number || '').toLowerCase().includes(q)) {
        return false;
      }
    }
    return true;
  });

  const totalPendingWht = clientWhtList
    .filter((c) => (c.payment_status || 'PENDING') === 'PENDING')
    .reduce((acc, c) => acc + Number(c.withheld_amount || 0), 0);
  const totalPaidWht = clientWhtList
    .filter((c) => c.payment_status === 'PAID')
    .reduce((acc, c) => acc + Number(c.withheld_amount || 0), 0);
  const totalClientStPendingChallan = clientStRecords
    .filter((r) => r.challan_status !== 'CHALLAN_RECEIVED')
    .reduce((acc, r) => acc + Number(r.tax_amount || 0), 0);
  const totalCompanyStPending = companyStRecords
    .filter((r) => r.payment_status !== 'PAID')
    .reduce((acc, r) => acc + Number(r.tax_amount || 0), 0);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Header + Settings button */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          padding: '18px 20px',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <i className="bx bx-pie-chart-alt-2" style={{ color: '#0284c7' }}></i>
            <span>Tax Management</span>
          </h2>
          <p style={{ margin: '4px 0 0 0', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
            Centralized tracking for <strong>Withholding Tax</strong> (from Recovery &amp; Challan Confirmation) and{' '}
            <strong>Sales Tax Splits</strong> (Client {finConfig?.client_sales_tax_share_pct ?? '20'}% / Company {finConfig?.company_sales_tax_share_pct ?? '80'}%).
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowSettingsModal(true)}
          style={{
            padding: '8px 14px',
            borderRadius: '8px',
            border: '1px solid var(--color-border)',
            background: 'var(--color-surface-secondary, #f8fafc)',
            color: 'var(--color-text)',
            fontSize: '12.5px',
            fontWeight: 600,
            cursor: 'pointer',
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
          }}
        >
          <i className="bx bx-cog"></i>
          <span>Tax Settings ({finConfig?.client_sales_tax_share_pct ?? '20'}% / {finConfig?.company_sales_tax_share_pct ?? '80'}%)</span>
        </button>
      </div>

      {/* KPI Strip */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
        <div style={{ padding: '14px 16px', borderRadius: '10px', background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
          <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>Client WHT Pending Confirmation</div>
          <div style={{ fontSize: '18px', fontWeight: 700, color: '#d97706', marginTop: '4px' }}>Rs {totalPendingWht.toLocaleString()}</div>
        </div>
        <div style={{ padding: '14px 16px', borderRadius: '10px', background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
          <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>Client WHT Paid &amp; Challan Confirmed</div>
          <div style={{ fontSize: '18px', fontWeight: 700, color: '#16a34a', marginTop: '4px' }}>Rs {totalPaidWht.toLocaleString()}</div>
        </div>
        <div style={{ padding: '14px 16px', borderRadius: '10px', background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
          <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>Client Sales Tax Pending Challan</div>
          <div style={{ fontSize: '18px', fontWeight: 700, color: '#0284c7', marginTop: '4px' }}>Rs {totalClientStPendingChallan.toLocaleString()}</div>
        </div>
        <div style={{ padding: '14px 16px', borderRadius: '10px', background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}>
          <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>Company Sales Tax Payable (Pending)</div>
          <div style={{ fontSize: '18px', fontWeight: 700, color: '#dc2626', marginTop: '4px' }}>Rs {totalCompanyStPending.toLocaleString()}</div>
        </div>
      </div>

      {/* Primary Two-Tab Switcher: 1. Withholding Tax | 2. Sales Tax */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '10px',
          background: 'var(--color-surface-secondary, #f8fafc)',
          padding: '10px 14px',
          borderRadius: '10px',
          border: '1px solid var(--color-border)',
        }}
      >
        <div style={{ display: 'flex', gap: '8px' }}>
          <button
            type="button"
            onClick={() => { setPrimaryTab('WHT'); setStatusFilter('ALL'); }}
            style={{
              padding: '7px 16px',
              borderRadius: '8px',
              border: primaryTab === 'WHT' ? '1px solid #0284c7' : '1px solid var(--color-border)',
              background: primaryTab === 'WHT' ? '#0284c7' : 'var(--color-surface)',
              color: primaryTab === 'WHT' ? '#ffffff' : 'var(--color-text)',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
            }}
          >
            1. Withholding Tax
          </button>
          <button
            type="button"
            onClick={() => { setPrimaryTab('SALES_TAX'); setStatusFilter('ALL'); }}
            style={{
              padding: '7px 16px',
              borderRadius: '8px',
              border: primaryTab === 'SALES_TAX' ? '1px solid #0284c7' : '1px solid var(--color-border)',
              background: primaryTab === 'SALES_TAX' ? '#0284c7' : 'var(--color-surface)',
              color: primaryTab === 'SALES_TAX' ? '#ffffff' : 'var(--color-text)',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
            }}
          >
            2. Sales Tax (Client &amp; Company)
          </button>
        </div>

        {/* Sub-filters */}
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
          {primaryTab === 'WHT' ? (
            <div style={{ display: 'inline-flex', borderRadius: '6px', overflow: 'hidden', border: '1px solid var(--color-border)' }}>
              <button
                type="button"
                onClick={() => setWhtView('CLIENT_WHT')}
                style={{
                  padding: '5px 12px',
                  border: 'none',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  background: whtView === 'CLIENT_WHT' ? '#0284c7' : 'var(--color-surface)',
                  color: whtView === 'CLIENT_WHT' ? '#ffffff' : 'var(--color-text)',
                }}
              >
                Client WHT ({clientWhtList.length})
              </button>
              <button
                type="button"
                onClick={() => setWhtView('VENDOR_WHT')}
                style={{
                  padding: '5px 12px',
                  border: 'none',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  background: whtView === 'VENDOR_WHT' ? '#0284c7' : 'var(--color-surface)',
                  color: whtView === 'VENDOR_WHT' ? '#ffffff' : 'var(--color-text)',
                }}
              >
                Vendor WHT ({vendorWhtList.length})
              </button>
            </div>
          ) : (
            <div style={{ display: 'inline-flex', borderRadius: '6px', overflow: 'hidden', border: '1px solid var(--color-border)' }}>
              <button
                type="button"
                onClick={() => setStSubSection('CLIENT_ST')}
                style={{
                  padding: '5px 12px',
                  border: 'none',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  background: stSubSection === 'CLIENT_ST' ? '#0284c7' : 'var(--color-surface)',
                  color: stSubSection === 'CLIENT_ST' ? '#ffffff' : 'var(--color-text)',
                }}
              >
                Client Sales Tax ({clientStRecords.length})
              </button>
              <button
                type="button"
                onClick={() => setStSubSection('COMPANY_ST')}
                style={{
                  padding: '5px 12px',
                  border: 'none',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  background: stSubSection === 'COMPANY_ST' ? '#0284c7' : 'var(--color-surface)',
                  color: stSubSection === 'COMPANY_ST' ? '#ffffff' : 'var(--color-text)',
                }}
              >
                Company Sales Tax ({companyStRecords.length})
              </button>
            </div>
          )}

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '12px' }}
          >
            <option value="ALL">All Statuses</option>
            <option value="PENDING">Pending</option>
            <option value="PAID">Paid</option>
          </select>

          <input
            type="text"
            placeholder="Search client / invoice / challan..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '12px', minWidth: '180px' }}
          />
        </div>
      </div>

      {/* Main Content Table */}
      <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '12px', overflowX: 'auto' }}>
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>Loading tax records...</div>
        ) : primaryTab === 'WHT' && whtView === 'CLIENT_WHT' ? (
          filteredClientWht.length === 0 ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              No Client Withholding Tax records yet. Records appear automatically when Recovery marks WHT deducted on Cheque invoices.
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
              <thead>
                <tr style={{ background: 'var(--color-surface-secondary, #f8fafc)', borderBottom: '1px solid var(--color-border)' }}>
                  <th style={{ padding: '10px 14px', textAlign: 'left' }}>Client / Invoice</th>
                  <th style={{ padding: '10px 14px', textAlign: 'left' }}>Date &amp; CRM WHT Basis</th>
                  <th style={{ padding: '10px 14px', textAlign: 'right' }}>WHT Amount</th>
                  <th style={{ padding: '10px 14px', textAlign: 'center' }}>Payment Status</th>
                  <th style={{ padding: '10px 14px', textAlign: 'left' }}>Challan / CPR</th>
                  <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredClientWht.map((c) => {
                  const isPaid = c.payment_status === 'PAID' || c.verification_status === 'VERIFIED';
                  const hasChallan = c.challan_status === 'CHALLAN_RECEIVED' || c.verification_status === 'VERIFIED';
                  return (
                    <tr key={c.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                      <td style={{ padding: '11px 14px' }}>
                        <div style={{ fontWeight: 700 }}>{c.client_name || 'Client'}</div>
                        <div style={{ fontSize: '11.5px', color: '#0284c7' }}>
                          #{c.invoice_number || c.certificate_number} {c.billing_month ? `(${c.billing_month})` : ''}
                        </div>
                      </td>
                      <td style={{ padding: '11px 14px', fontSize: '12px' }}>
                        <div>{c.certificate_date}</div>
                        <div style={{ color: 'var(--color-text-muted)', fontSize: '11px' }}>
                          Rate: {c.wht_rate_snapshot || '0'}% ({c.wht_basis_snapshot || 'CRM'})
                        </div>
                      </td>
                      <td style={{ padding: '11px 14px', textAlign: 'right', fontWeight: 700 }}>
                        Rs {Number(c.withheld_amount || 0).toLocaleString()}
                      </td>
                      <td style={{ padding: '11px 14px', textAlign: 'center' }}>
                        <span style={{ padding: '3px 8px', borderRadius: '6px', fontSize: '11px', fontWeight: 600, background: isPaid ? '#dcfce7' : '#fef3c7', color: isPaid ? '#166534' : '#92400e' }}>
                          {isPaid ? 'Paid' : 'Pending'}
                        </span>
                        <div style={{ fontSize: '10.5px', color: hasChallan ? '#16a34a' : '#d97706', marginTop: '2px' }}>
                          {hasChallan ? 'Challan Confirmed' : 'Pending Challan'}
                        </div>
                      </td>
                      <td style={{ padding: '11px 14px', fontSize: '12px' }}>
                        <div>{c.cpr_challan_no || '—'}</div>
                        {c.confirmed_by_name && <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>By: {c.confirmed_by_name}</div>}
                      </td>
                      <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                        <button
                          type="button"
                          onClick={() => openConfirmWht(c)}
                          style={{
                            padding: '5px 10px',
                            borderRadius: '6px',
                            border: isPaid ? '1px solid var(--color-border)' : 'none',
                            background: isPaid ? 'var(--color-surface)' : '#16a34a',
                            color: isPaid ? 'var(--color-text)' : '#ffffff',
                            fontSize: '11.5px',
                            fontWeight: 600,
                            cursor: 'pointer',
                          }}
                        >
                          {isPaid ? 'View / Update Challan' : 'Confirm Paid & Challan'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )
        ) : primaryTab === 'WHT' && whtView === 'VENDOR_WHT' ? (
          filteredVendorWht.length === 0 ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>No Vendor WHT records found.</div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
              <thead>
                <tr style={{ background: 'var(--color-surface-secondary, #f8fafc)', borderBottom: '1px solid var(--color-border)' }}>
                  <th style={{ padding: '10px 14px', textAlign: 'left' }}>Vendor / Bill</th>
                  <th style={{ padding: '10px 14px', textAlign: 'center' }}>Date</th>
                  <th style={{ padding: '10px 14px', textAlign: 'right' }}>Withheld Amount</th>
                  <th style={{ padding: '10px 14px', textAlign: 'center' }}>Status</th>
                  <th style={{ padding: '10px 14px', textAlign: 'left' }}>CPR / Challan</th>
                </tr>
              </thead>
              <tbody>
                {filteredVendorWht.map((v) => (
                  <tr key={v.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                    <td style={{ padding: '11px 14px' }}>
                      <div style={{ fontWeight: 700 }}>{v.vendor_name || 'Vendor'}</div>
                      <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>{v.vendor_bill_number || v.tax_code_name}</div>
                    </td>
                    <td style={{ padding: '11px 14px', textAlign: 'center' }}>{v.withheld_date}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', fontWeight: 700 }}>Rs {Number(v.withheld_amount || 0).toLocaleString()}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'center' }}>{v.status}</td>
                    <td style={{ padding: '11px 14px' }}>{v.cpr_number || v.challan_reference || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        ) : activeStRows.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            No {stSubSection === 'CLIENT_ST' ? 'Client Sales Tax' : 'Company Sales Tax'} records yet. Records appear automatically from Recovery on Cheque invoices.
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary, #f8fafc)', borderBottom: '1px solid var(--color-border)' }}>
                <th style={{ padding: '10px 14px', textAlign: 'left' }}>Client / Invoice</th>
                <th style={{ padding: '10px 14px', textAlign: 'right' }}>Total Inv ST</th>
                <th style={{ padding: '10px 14px', textAlign: 'center' }}>Share %</th>
                <th style={{ padding: '10px 14px', textAlign: 'right' }}>Portion Amount</th>
                <th style={{ padding: '10px 14px', textAlign: 'center' }}>Payment &amp; Challan Status</th>
                <th style={{ padding: '10px 14px', textAlign: 'left' }}>Challan / Bank Info</th>
                <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {activeStRows.map((r) => {
                const isPaid = r.payment_status === 'PAID';
                const challanOk = r.challan_status === 'CHALLAN_RECEIVED';
                return (
                  <tr key={r.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                    <td style={{ padding: '11px 14px' }}>
                      <div style={{ fontWeight: 700 }}>{r.client_name || 'Client'}</div>
                      <div style={{ fontSize: '11.5px', color: '#0284c7' }}>
                        #{r.invoice_number} {r.billing_month ? `(${r.billing_month})` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '11px 14px', textAlign: 'right' }}>Rs {Number(r.total_invoice_sales_tax || 0).toLocaleString()}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'center', fontWeight: 600 }}>{Number(r.share_percentage).toFixed(0)}%</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', fontWeight: 700 }}>Rs {Number(r.tax_amount || 0).toLocaleString()}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'center' }}>
                      <span style={{ padding: '3px 8px', borderRadius: '6px', fontSize: '11px', fontWeight: 600, background: isPaid ? '#dcfce7' : '#fef3c7', color: isPaid ? '#166534' : '#92400e' }}>
                        {isPaid ? 'Paid' : 'Pending'}
                      </span>
                      <div style={{ fontSize: '10.5px', color: challanOk ? '#16a34a' : '#d97706', marginTop: '2px' }}>
                        {challanOk ? 'Challan Received' : 'Pending Challan'}
                      </div>
                    </td>
                    <td style={{ padding: '11px 14px', fontSize: '12px' }}>
                      <div>{r.challan_number || r.psid_cpr_number || '—'}</div>
                      {r.bank_name && <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>{r.bank_name} ({r.challan_date || ''})</div>}
                      {r.confirmed_by_name && <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>Confirmed: {r.confirmed_by_name}</div>}
                    </td>
                    <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                      <button
                        type="button"
                        onClick={() => openStModal(r)}
                        style={{
                          padding: '5px 11px',
                          borderRadius: '6px',
                          border: challanOk ? '1px solid var(--color-border)' : 'none',
                          background: challanOk ? 'var(--color-surface)' : (r.portion_type === 'CLIENT' ? '#0284c7' : '#16a34a'),
                          color: challanOk ? 'var(--color-text)' : '#ffffff',
                          fontSize: '11.5px',
                          fontWeight: 600,
                          cursor: 'pointer',
                        }}
                      >
                        {r.portion_type === 'CLIENT'
                          ? (challanOk ? 'View Challan' : 'Confirm Challan')
                          : (isPaid && challanOk ? 'View Deposit' : 'Pay & Confirm Challan')}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Confirm Client WHT Modal */}
      {confirmingWht && (
        <div style={{ position: 'fixed', inset: 0, backgroundColor: 'rgba(15, 23, 42, 0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1150, padding: '20px' }}>
          <div style={{ background: 'var(--color-surface)', color: 'var(--color-text)', borderRadius: '14px', width: '100%', maxWidth: '460px', padding: '22px', border: '1px solid var(--color-border)' }}>
            <h3 style={{ margin: '0 0 12px 0', fontSize: '16px', fontWeight: 700 }}>Confirm WHT Payment &amp; Challan</h3>
            <div style={{ fontSize: '12.5px', padding: '10px', borderRadius: '8px', background: 'var(--color-surface-secondary)', marginBottom: '12px' }}>
              <div>Client: <strong>{confirmingWht.client_name}</strong> | Invoice: <strong>#{confirmingWht.invoice_number}</strong></div>
              <div>Withheld Amount: <strong>Rs {Number(confirmingWht.withheld_amount).toLocaleString()}</strong></div>
            </div>
            <form onSubmit={handleConfirmWhtSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>CPR / Challan Number *</label>
                <input type="text" required value={whtChallanNo} onChange={(e) => setWhtChallanNo(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Challan Date</label>
                  <input type="date" value={whtChallanDate} onChange={(e) => setWhtChallanDate(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Bank / Authority</label>
                  <input type="text" value={whtBankName} onChange={(e) => setWhtBankName(e.target.value)} placeholder="e.g. NBP / FBR" style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Notes</label>
                <textarea rows={2} value={whtNotes} onChange={(e) => setWhtNotes(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)', resize: 'none' }} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
                <button type="button" onClick={() => setConfirmingWht(null)} style={{ padding: '7px 14px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', cursor: 'pointer' }}>Cancel</button>
                <button type="submit" disabled={submittingAction} style={{ padding: '7px 16px', borderRadius: '6px', border: 'none', background: '#16a34a', color: '#ffffff', fontWeight: 600, cursor: 'pointer' }}>
                  {submittingAction ? 'Confirming...' : 'Confirm Paid & Challan'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Sales Tax Confirm / Pay Modal */}
      {activeStRecord && (
        <div style={{ position: 'fixed', inset: 0, backgroundColor: 'rgba(15, 23, 42, 0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1150, padding: '20px' }}>
          <div style={{ background: 'var(--color-surface)', color: 'var(--color-text)', borderRadius: '14px', width: '100%', maxWidth: '480px', padding: '22px', border: '1px solid var(--color-border)' }}>
            <h3 style={{ margin: '0 0 12px 0', fontSize: '16px', fontWeight: 700 }}>
              {activeStRecord.portion_type === 'CLIENT'
                ? `Confirm Client ${Number(activeStRecord.share_percentage).toFixed(0)}% Sales Tax Challan`
                : `Pay & Confirm Company ${Number(activeStRecord.share_percentage).toFixed(0)}% Sales Tax`}
            </h3>
            <div style={{ fontSize: '12.5px', padding: '10px', borderRadius: '8px', background: 'var(--color-surface-secondary)', marginBottom: '12px' }}>
              <div>Client: <strong>{activeStRecord.client_name}</strong> | Invoice: <strong>#{activeStRecord.invoice_number}</strong></div>
              <div>Amount Due: <strong>Rs {Number(activeStRecord.tax_amount).toLocaleString()}</strong></div>
            </div>
            <form onSubmit={handleStSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Challan Number *</label>
                  <input type="text" value={stChallanNo} onChange={(e) => setStChallanNo(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>PSID / CPR Number</label>
                  <input type="text" value={stPsidCpr} onChange={(e) => setStPsidCpr(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Challan / Deposit Date</label>
                  <input type="date" value={stChallanDate} onChange={(e) => setStChallanDate(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Bank / Portal</label>
                  <input type="text" value={stBankName} onChange={(e) => setStBankName(e.target.value)} placeholder="e.g. SRB / FBR / Bank" style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }} />
                </div>
              </div>
              {activeStRecord.portion_type === 'COMPANY' && activeStRecord.payment_status !== 'PAID' && (
                <div style={{ padding: '10px', borderRadius: '8px', border: '1px solid var(--color-border)' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', fontWeight: 600, cursor: 'pointer', marginBottom: stDeductTreasury ? '8px' : 0 }}>
                    <input type="checkbox" checked={stDeductTreasury} onChange={(e) => setStDeductTreasury(e.target.checked)} />
                    <span>Also record cash outflow from Treasury Bank Account</span>
                  </label>
                  {stDeductTreasury && (
                    <select value={stTreasuryId} onChange={(e) => setStTreasuryId(e.target.value)} style={{ width: '100%', padding: '7px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}>
                      {bankAccounts.map((b) => (
                        <option key={b.id} value={b.id}>{b.bank_name} - {b.account_title}</option>
                      ))}
                    </select>
                  )}
                </div>
              )}
              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '3px' }}>Remarks</label>
                <textarea rows={2} value={stNotes} onChange={(e) => setStNotes(e.target.value)} style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)', resize: 'none' }} />
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
                <button type="button" onClick={() => setActiveStRecord(null)} style={{ padding: '7px 14px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', cursor: 'pointer' }}>Cancel</button>
                <button type="submit" disabled={submittingAction} style={{ padding: '7px 16px', borderRadius: '6px', border: 'none', background: '#0284c7', color: '#ffffff', fontWeight: 600, cursor: 'pointer' }}>
                  {submittingAction ? 'Saving...' : 'Confirm & Save'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Tax Management Small Settings Modal */}
      {showSettingsModal && (
        <div style={{ position: 'fixed', inset: 0, backgroundColor: 'rgba(15, 23, 42, 0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1150, padding: '20px' }}>
          <div style={{ background: 'var(--color-surface)', color: 'var(--color-text)', borderRadius: '14px', width: '100%', maxWidth: '520px', maxHeight: '85vh', overflowY: 'auto', padding: '22px', border: '1px solid var(--color-border)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700 }}>Tax Management Settings</h3>
              <button onClick={() => setShowSettingsModal(false)} style={{ background: 'none', border: 'none', fontSize: '20px', cursor: 'pointer' }}><i className="bx bx-x"></i></button>
            </div>
            <form onSubmit={handleSaveSplitSettings} style={{ display: 'flex', flexDirection: 'column', gap: '12px', paddingBottom: '16px', borderBottom: '1px solid var(--color-border)' }}>
              <div style={{ fontSize: '12.5px', fontWeight: 600 }}>Sales Tax Responsibility Split (Must Equal 100%)</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '3px' }}>Client Sales Tax Share (%)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    value={clientSharePct}
                    onChange={(e) => {
                      const val = e.target.value;
                      setClientSharePct(val);
                      const num = Number(val);
                      if (!isNaN(num) && num >= 0 && num <= 100) {
                        setCompanySharePct((100 - num).toFixed(2));
                      }
                    }}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '3px' }}>Company Sales Tax Share (%)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    value={companySharePct}
                    onChange={(e) => setCompanySharePct(e.target.value)}
                    style={{ width: '100%', padding: '8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }}
                  />
                </div>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                <button type="submit" disabled={savingSettings} style={{ padding: '7px 14px', borderRadius: '6px', border: 'none', background: '#0284c7', color: '#ffffff', fontWeight: 600, fontSize: '12.5px', cursor: 'pointer' }}>
                  {savingSettings ? 'Saving...' : 'Save Split Ratio'}
                </button>
              </div>
            </form>

            <div style={{ marginTop: '14px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                <strong style={{ fontSize: '13px' }}>Configured Tax Codes ({taxCodes.length})</strong>
                <button type="button" onClick={() => setShowTaxCodeModal(true)} style={{ padding: '4px 10px', borderRadius: '6px', border: '1px solid #0284c7', background: 'transparent', color: '#0284c7', fontSize: '11.5px', fontWeight: 600, cursor: 'pointer' }}>
                  + New Tax Code
                </button>
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', maxHeight: '180px', overflowY: 'auto' }}>
                {taxCodes.map((tc) => (
                  <div key={tc.id} style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', padding: '6px 10px', borderRadius: '6px', background: 'var(--color-surface-secondary)' }}>
                    <span><strong>{tc.code}</strong> - {tc.name}</span>
                    <span>{tc.rate}% ({tc.tax_category})</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {showTaxCodeModal && (
        <NewTaxCodeModal
          authorities={authorities}
          accounts={coaAccounts}
          onClose={() => setShowTaxCodeModal(false)}
          onCreated={() => { setShowTaxCodeModal(false); loadData(); }}
        />
      )}
    </div>
  );
};
