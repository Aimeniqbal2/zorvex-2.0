import React, { useState, useEffect, useMemo } from 'react';
import {
  fetchCRMBillingPreview,
  generateConfiguredInvoices,
  type CRMBillingPreviewResponse,
  type CRMBillingPreviewSite,
  type ConfiguredInvoiceBatchItem,
} from '../api';

interface PreviewInvoiceRow {
  rowKey: string;
  client_id: string;
  client_name: string;
  label: string;
  billing_method: 'CONTRACT_RATE' | 'ATTENDANCE_RATE';
  invoice_mode: 'CHEQUE' | 'CASH';
  grouping_mode: 'PER_LOCATION' | 'CONSOLIDATED' | 'CUSTOM_GROUPS';
  site_ids: string[];
  heads: number;
  shifts: number;
  baseAmount: number;
  serviceCharges: number;
  foodAllowance: number;
  salesTax: number;
  clientSt: number;
  companySt: number;
  crmWhtAmount: number;
  grandTotal: number;
  existingInvoiceNumber: string | null;
  paymentTerms: string;
  paymentTermsDays: number;
}

interface GenerateInvoicesTabProps {
  onGenerated?: () => void;
}

export const GenerateInvoicesTab: React.FC<GenerateInvoicesTabProps> = ({ onGenerated }) => {
  const [billingMonth, setBillingMonth] = useState<string>('');
  const [startDate, setStartDate] = useState<string>('');
  const [endDate, setEndDate] = useState<string>('');
  const [methodFilter, setMethodFilter] = useState<'ALL' | 'CONTRACT_RATE' | 'ATTENDANCE_RATE'>('ALL');
  const [modeFilter, setModeFilter] = useState<'ALL' | 'CHEQUE' | 'CASH'>('ALL');
  const [search, setSearch] = useState<string>('');

  const [preview, setPreview] = useState<CRMBillingPreviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [calculatingRange, setCalculatingRange] = useState<boolean>(false);
  const [generating, setGenerating] = useState<boolean>(false);
  const [selectedKeys, setSelectedKeys] = useState<Record<string, boolean>>({});
  const [rowSiteOverrides, setRowSiteOverrides] = useState<Record<string, CRMBillingPreviewSite[]>>({});
  const [rowDateRanges, setRowDateRanges] = useState<Record<string, { start: string; end: string }>>({});
  const [resultMsg, setResultMsg] = useState<string | null>(null);

  const loadPreview = async (monthParam?: string, sDate?: string, eDate?: string) => {
    setLoading(true);
    setResultMsg(null);
    try {
      const data = await fetchCRMBillingPreview(monthParam || undefined, sDate || undefined, eDate || undefined);
      setPreview(data);
      setRowSiteOverrides({});
      setRowDateRanges({});
      if (data.billing_month && (!monthParam || !sDate)) setBillingMonth(data.billing_month);
      if (!sDate && data.period_start) setStartDate(data.period_start);
      if (!eDate && data.period_end) setEndDate(data.period_end);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to load billing preview.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPreview();
  }, []);

  const rows: PreviewInvoiceRow[] = useMemo(() => {
    if (!preview) return [];
    const clientPct = preview.sales_tax_split?.client_pct ?? 20;
    const configs = preview.client_billing_configs || {};
    const itemsByClient: Record<string, CRMBillingPreviewSite[]> = {};
    for (const s of preview.permanent_services) {
      if (!itemsByClient[s.client_id]) itemsByClient[s.client_id] = [];
      itemsByClient[s.client_id].push(s);
    }

    const buildRow = (
      rowKey: string,
      clientName: string,
      label: string,
      rawSites: CRMBillingPreviewSite[],
      method: 'CONTRACT_RATE' | 'ATTENDANCE_RATE',
      mode: 'CHEQUE' | 'CASH',
      grouping: 'PER_LOCATION' | 'CONSOLIDATED' | 'CUSTOM_GROUPS',
      terms: string,
      termsDays: number
    ): PreviewInvoiceRow | null => {
      const sites = rowSiteOverrides[rowKey] || rawSites;
      const isAtt = method === 'ATTENDANCE_RATE';
      const isCash = mode === 'CASH';
      let baseAmount = 0;
      let serviceCharges = 0;
      let foodAllowance = 0;
      let salesTax = 0;
      let crmWhtAmount = 0;
      let heads = 0;
      let shifts = 0;

      for (const s of sites) {
        heads += s.contract_heads || 0;
        shifts += s.fulfilled_shifts || 0;
        baseAmount += isAtt ? (s.attendance_monthly_amount || 0) : (s.contract_monthly_rate || 0);
        foodAllowance += s.food_allowance || 0;
        if (!isCash) {
          serviceCharges += s.total_service_charges || 0;
          salesTax += isAtt ? (s.attendance_tax_amount || 0) : (s.sales_tax_amount || 0);
          crmWhtAmount += isAtt ? (s.attendance_wht_amount || 0) : (s.crm_wht_amount || 0);
        }
      }

      const subtotal = baseAmount + (isCash ? 0 : serviceCharges) + foodAllowance;
      if (subtotal <= 0 && shifts <= 0) return null;

      const grandTotal = subtotal + salesTax;
      const clientSt = isCash ? 0 : Math.round((salesTax * (clientPct / 100)) * 100) / 100;
      const companySt = isCash ? 0 : Math.round((salesTax - clientSt) * 100) / 100;

      // For consolidated/group rows, compute WHT dynamically if basis isn't MANUAL
      if (!isCash && sites.length > 1) {
        const s0 = sites[0];
        const basis = (s0.wht_basis || 'INVOICE_AMOUNT').toUpperCase();
        const rate = s0.wht_rate || 0;
        if (basis === 'SERVICE_CHARGES') {
          crmWhtAmount = Math.round((serviceCharges * rate / 100) * 100) / 100;
        } else if (basis === 'INVOICE_AMOUNT') {
          crmWhtAmount = Math.round((grandTotal * rate / 100) * 100) / 100;
        }
      }

      const existingNums = sites.map((s) => s.existing_invoice_number).filter(Boolean) as string[];

      return {
        rowKey,
        client_id: sites[0].client_id,
        client_name: clientName,
        label,
        billing_method: method,
        invoice_mode: mode,
        grouping_mode: grouping,
        site_ids: sites.map((s) => s.site_id),
        heads,
        shifts,
        baseAmount,
        serviceCharges,
        foodAllowance,
        salesTax,
        clientSt,
        companySt,
        crmWhtAmount,
        grandTotal,
        existingInvoiceNumber: existingNums[0] || null,
        paymentTerms: terms,
        paymentTermsDays: termsDays,
      };
    };

    const output: PreviewInvoiceRow[] = [];
    for (const [cid, clientSites] of Object.entries(itemsByClient)) {
      const cfg = configs[cid];
      const method: 'CONTRACT_RATE' | 'ATTENDANCE_RATE' = cfg?.billing_method || 'CONTRACT_RATE';
      const defaultMode: 'CHEQUE' | 'CASH' = cfg?.invoice_mode || 'CHEQUE';
      const grouping: 'PER_LOCATION' | 'CONSOLIDATED' | 'CUSTOM_GROUPS' = cfg?.grouping_mode || 'PER_LOCATION';
      const ungroupedPolicy = cfg?.ungrouped_locations_policy || 'SEPARATE_PER_LOCATION';
      const terms = cfg?.payment_terms || 'NET_30';
      const termsDays = cfg?.payment_terms_days || 30;
      const clientName = clientSites[0].client_name;

      if (grouping === 'CONSOLIDATED') {
        const r = buildRow(`cons-${cid}`, clientName, `Consolidated (${clientSites.length} Locations)`, clientSites, method, defaultMode, 'CONSOLIDATED', terms, termsDays);
        if (r) output.push(r);
      } else if (grouping === 'CUSTOM_GROUPS') {
        const assignedSiteIds = new Set<string>();
        for (const grp of cfg?.location_groups || []) {
          const memberSet = new Set(grp.members.map((m) => m.site_id));
          const grpSites = clientSites.filter((s) => memberSet.has(s.site_id));
          grpSites.forEach((s) => assignedSiteIds.add(s.site_id));
          if (grpSites.length > 0) {
            const gMode = (grp.invoice_mode_override === 'CASH' || grp.invoice_mode_override === 'CHEQUE')
              ? (grp.invoice_mode_override as 'CASH' | 'CHEQUE')
              : defaultMode;
            const r = buildRow(`grp-${cid}-${grp.id}`, clientName, `${grp.group_name} (${grpSites.length} Locs)`, grpSites, method, gMode, 'CUSTOM_GROUPS', terms, termsDays);
            if (r) output.push(r);
          }
        }
        if (ungroupedPolicy === 'SEPARATE_PER_LOCATION') {
          for (const s of clientSites.filter((x) => !assignedSiteIds.has(x.site_id))) {
            const r = buildRow(`site-${s.site_id}`, clientName, s.site_name, [s], method, defaultMode, 'PER_LOCATION', terms, termsDays);
            if (r) output.push(r);
          }
        }
      } else {
        for (const s of clientSites) {
          const r = buildRow(`site-${s.site_id}`, clientName, s.site_name, [s], method, defaultMode, 'PER_LOCATION', terms, termsDays);
          if (r) output.push(r);
        }
      }
    }

    return output.sort((a, b) => a.client_name.localeCompare(b.client_name) || a.label.localeCompare(b.label));
  }, [preview, rowSiteOverrides]);

  const filteredRows = rows.filter((r) => {
    if (methodFilter !== 'ALL' && r.billing_method !== methodFilter) return false;
    if (modeFilter !== 'ALL' && r.invoice_mode !== modeFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!r.client_name.toLowerCase().includes(q) && !r.label.toLowerCase().includes(q)) return false;
    }
    return true;
  });

  const handleToggleAll = (checked: boolean) => {
    const next: Record<string, boolean> = {};
    if (checked) {
      filteredRows.forEach((r) => {
        if (!r.existingInvoiceNumber) next[r.rowKey] = true;
      });
    }
    setSelectedKeys(next);
  };

  const selectedRows = filteredRows.filter((r) => selectedKeys[r.rowKey]);

  const handleGenerate = async (initialStatus: 'DRAFT' | 'ISSUED') => {
    if (selectedRows.length === 0) {
      alert('Select at least one invoice batch to generate.');
      return;
    }
    const hasAtt = selectedRows.some((r) => r.billing_method === 'ATTENDANCE_RATE');
    if (hasAtt && (!startDate || !endDate)) {
      alert('Please specify Start Date and End Date for Attendance-Based generation.');
      return;
    }

    setGenerating(true);
    setResultMsg(null);
    try {
      const batches: ConfiguredInvoiceBatchItem[] = selectedRows.map((r) => {
        const customRange = rowDateRanges[r.rowKey];
        const effStart = customRange?.start || (r.billing_method === 'ATTENDANCE_RATE' ? startDate : undefined);
        const effEnd = customRange?.end || (r.billing_method === 'ATTENDANCE_RATE' ? endDate : undefined);
        return {
          client_id: r.client_id,
          billing_month: (effEnd ? effEnd.slice(0, 7) : '') || billingMonth || preview?.billing_month,
          period_start: effStart,
          period_end: effEnd,
          billing_method: r.billing_method,
          invoice_mode: r.invoice_mode,
          grouping_mode: r.grouping_mode,
          location_group_name: r.label,
          site_ids: r.site_ids,
          initial_status: initialStatus,
          payment_terms: r.paymentTerms,
          payment_terms_days: r.paymentTermsDays,
        };
      });
      const res = await generateConfiguredInvoices({
        batches,
        billing_month: billingMonth || preview?.billing_month,
      });
      const skipMsg = res.skipped_count > 0 ? ` (${res.skipped_count} skipped due to overlap/inactivity)` : '';
      setResultMsg(`Generated ${res.count} ${initialStatus} invoice(s) successfully${skipMsg}.`);
      setSelectedKeys({});
      await loadPreview(billingMonth, methodFilter === 'ATTENDANCE_RATE' || hasAtt ? startDate : undefined, methodFilter === 'ATTENDANCE_RATE' || hasAtt ? endDate : undefined);
      if (onGenerated) onGenerated();
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed generating invoices.');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Top Control Bar */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          padding: '16px 20px',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700 }}>
              Generate Client Invoices (Finance-Controlled)
            </h3>
            <p style={{ margin: '4px 0 0 0', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
              Filter by <strong>CRM Rate-Based</strong> or <strong>Attendance-Based</strong> clients.
              Select custom <strong>Start Date &amp; End Date</strong> for Attendance cycles (e.g. 26 Oct – 26 Nov), review CRM WHT &amp; {preview?.sales_tax_split?.client_pct ?? 20}%/{preview?.sales_tax_split?.company_pct ?? 80}% ST splits, and generate on demand.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              disabled={generating || selectedRows.length === 0}
              onClick={() => handleGenerate('DRAFT')}
              style={{
                padding: '8px 14px',
                borderRadius: '8px',
                border: '1px solid #0284c7',
                background: 'rgba(2, 132, 199, 0.08)',
                color: '#0284c7',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: selectedRows.length === 0 ? 'not-allowed' : 'pointer',
              }}
            >
              Generate Drafts ({selectedRows.length})
            </button>
            <button
              type="button"
              disabled={generating || selectedRows.length === 0}
              onClick={() => handleGenerate('ISSUED')}
              style={{
                padding: '8px 16px',
                borderRadius: '8px',
                border: 'none',
                background: selectedRows.length === 0 ? '#94a3b8' : '#16a34a',
                color: '#ffffff',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: selectedRows.length === 0 ? 'not-allowed' : 'pointer',
              }}
            >
              {generating ? 'Generating...' : `Generate & Approve (${selectedRows.length})`}
            </button>
          </div>
        </div>

        {/* Filter & Date Range Controls */}
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', alignItems: 'flex-end' }}>
          <div>
            <label style={{ display: 'block', fontSize: '11px', fontWeight: 600, marginBottom: '3px' }}>Billing Method</label>
            <select
              value={methodFilter}
              onChange={(e) => setMethodFilter(e.target.value as any)}
              style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
            >
              <option value="ALL">All Configured Clients</option>
              <option value="CONTRACT_RATE">CRM Rate-Based Only</option>
              <option value="ATTENDANCE_RATE">Attendance-Based Only</option>
            </select>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11px', fontWeight: 600, marginBottom: '3px' }}>Invoice Mode</label>
            <select
              value={modeFilter}
              onChange={(e) => setModeFilter(e.target.value as any)}
              style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
            >
              <option value="ALL">Cheque &amp; Cash</option>
              <option value="CHEQUE">Cheque (ST + WHT)</option>
              <option value="CASH">Cash (Base + Food)</option>
            </select>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11px', fontWeight: 600, marginBottom: '3px' }}>CRM Billing Month</label>
            <select
              value={billingMonth}
              onChange={(e) => {
                const m = e.target.value;
                setBillingMonth(m);
                loadPreview(m);
              }}
              style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
            >
              {(preview?.available_months || [billingMonth].filter(Boolean)).map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11px', fontWeight: 600, marginBottom: '3px' }}>
              Attendance Start Date
            </label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
            />
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '11px', fontWeight: 600, marginBottom: '3px' }}>
              Attendance End Date
            </label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
            />
          </div>

          <button
            type="button"
            disabled={calculatingRange}
            onClick={async () => {
              if (!startDate || !endDate) {
                alert('Please choose both Attendance Start Date and Attendance End Date.');
                return;
              }
              if (selectedRows.length === 0) {
                alert('Please tick/select at least one client or location row first, then click Calculate Date Range.');
                return;
              }
              setCalculatingRange(true);
              setResultMsg(null);
              try {
                const targetMonth = endDate.slice(0, 7) || billingMonth;
                const data = await fetchCRMBillingPreview(targetMonth || undefined, startDate, endDate);
                const siteMap = new Map<string, CRMBillingPreviewSite>();
                for (const s of data.permanent_services || []) {
                  siteMap.set(s.site_id, s);
                }
                setRowSiteOverrides((prev) => {
                  const next = { ...prev };
                  for (const r of selectedRows) {
                    const updatedSites = r.site_ids.map((sid) => siteMap.get(sid)).filter(Boolean) as CRMBillingPreviewSite[];
                    if (updatedSites.length > 0) {
                      next[r.rowKey] = updatedSites;
                    }
                  }
                  return next;
                });
                setRowDateRanges((prev) => {
                  const next = { ...prev };
                  for (const r of selectedRows) {
                    next[r.rowKey] = { start: startDate, end: endDate };
                  }
                  return next;
                });
                setResultMsg(`Calculated date range (${startDate} → ${endDate}) for ${selectedRows.length} selected client/location row(s). All other rows remain unchanged.`);
              } catch (err: any) {
                alert(err?.response?.data?.error || err.message || 'Failed to calculate date range.');
              } finally {
                setCalculatingRange(false);
              }
            }}
            style={{
              padding: '7px 12px',
              borderRadius: '6px',
              border: '1px solid #0284c7',
              background: '#0284c7',
              color: '#ffffff',
              fontSize: '12.5px',
              fontWeight: 600,
              cursor: calculatingRange ? 'wait' : 'pointer',
              opacity: calculatingRange ? 0.7 : 1,
            }}
          >
            {calculatingRange ? 'Calculating...' : `Calculate Date Range (${selectedRows.length} Selected)`}
          </button>

          <input
            type="text"
            placeholder="Filter client / group..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{
              flex: 1,
              minWidth: '160px',
              padding: '7px 10px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              fontSize: '12.5px',
            }}
          />
        </div>
      </div>

      {resultMsg && (
        <div style={{ padding: '12px 16px', borderRadius: '8px', background: '#f0fdf4', border: '1px solid #bbf7d0', color: '#166534', fontSize: '13px', fontWeight: 600 }}>
          {resultMsg}
        </div>
      )}

      {/* Preview Table */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          overflowX: 'auto',
        }}
      >
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>Calculating live CRM &amp; Attendance preview...</div>
        ) : filteredRows.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>No billable client batches match current filters.</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary, #f8fafc)', borderBottom: '1px solid var(--color-border)' }}>
                <th style={{ padding: '10px 12px', textAlign: 'center' }}>
                  <input
                    type="checkbox"
                    checked={filteredRows.some((r) => !r.existingInvoiceNumber) && filteredRows.filter((r) => !r.existingInvoiceNumber).every((r) => selectedKeys[r.rowKey])}
                    onChange={(e) => handleToggleAll(e.target.checked)}
                  />
                </th>
                <th style={{ padding: '10px 12px', textAlign: 'left' }}>Client / Group</th>
                <th style={{ padding: '10px 12px', textAlign: 'center' }}>Method &amp; Mode</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Base + Food</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Service Chg</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Sales Tax (C/Co)</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>CRM WHT Ref</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Invoice Total</th>
                <th style={{ padding: '10px 12px', textAlign: 'center' }}>Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.map((r) => {
                const isCash = r.invoice_mode === 'CASH';
                const isAtt = r.billing_method === 'ATTENDANCE_RATE';
                return (
                  <tr key={r.rowKey} style={{ borderBottom: '1px solid var(--color-border, #e2e8f0)' }}>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      <input
                        type="checkbox"
                        checked={!!selectedKeys[r.rowKey]}
                        onChange={(e) => setSelectedKeys((prev) => ({ ...prev, [r.rowKey]: e.target.checked }))}
                      />
                    </td>
                    <td style={{ padding: '10px 12px' }}>
                      <div style={{ fontWeight: 700 }}>{r.client_name}</div>
                      <div style={{ fontSize: '11.5px', color: '#0284c7' }}>{r.label}</div>
                      <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                        Heads: {r.heads} | Shifts in range: {r.shifts}
                      </div>
                      {rowDateRanges[r.rowKey] && (
                        <div style={{ marginTop: '3px', display: 'inline-block', padding: '2px 7px', borderRadius: '4px', fontSize: '10.5px', fontWeight: 600, background: '#e0f2fe', color: '#0369a1' }}>
                          Date Range: {rowDateRanges[r.rowKey].start} → {rowDateRanges[r.rowKey].end}
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', alignItems: 'center' }}>
                        <span style={{ padding: '2px 7px', borderRadius: '4px', fontSize: '10.5px', fontWeight: 600, background: isAtt ? '#dcfce7' : '#dbeafe', color: isAtt ? '#166534' : '#1e40af' }}>
                          {isAtt ? 'ATTENDANCE' : 'CRM RATE'}
                        </span>
                        <span style={{ padding: '2px 7px', borderRadius: '4px', fontSize: '10.5px', fontWeight: 600, background: isCash ? '#fef3c7' : '#f1f5f9', color: isCash ? '#92400e' : '#0f172a' }}>
                          {r.invoice_mode}
                        </span>
                      </div>
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                      <div style={{ fontWeight: 600 }}>Rs {r.baseAmount.toLocaleString()}</div>
                      {r.foodAllowance > 0 && (
                        <div style={{ fontSize: '11px', color: '#0f766e' }}>+Food Rs {r.foodAllowance.toLocaleString()}</div>
                      )}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                      {isCash ? <span style={{ color: '#94a3b8' }}>Rs 0 (Cash)</span> : `Rs ${r.serviceCharges.toLocaleString()}`}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                      {isCash ? (
                        <span style={{ color: '#94a3b8' }}>Rs 0 (Cash)</span>
                      ) : (
                        <div>
                          <div style={{ fontWeight: 600 }}>Rs {r.salesTax.toLocaleString()}</div>
                          {r.salesTax > 0 && (
                            <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>
                              C: {r.clientSt.toLocaleString()} | Co: {r.companySt.toLocaleString()}
                            </div>
                          )}
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                      {isCash ? (
                        <span style={{ color: '#94a3b8' }}>Rs 0</span>
                      ) : (
                        <span style={{ fontWeight: 600, color: '#b45309' }}>Rs {r.crmWhtAmount.toLocaleString()}</span>
                      )}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', fontWeight: 700, fontSize: '13px', color: '#0284c7' }}>
                      Rs {r.grandTotal.toLocaleString()}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                      {r.existingInvoiceNumber ? (
                        <span style={{ padding: '3px 8px', borderRadius: '6px', background: '#fef3c7', color: '#92400e', fontSize: '11px', fontWeight: 600 }}>
                          Exists: {r.existingInvoiceNumber}
                        </span>
                      ) : (
                        <span style={{ padding: '3px 8px', borderRadius: '6px', background: '#f0fdf4', color: '#15803d', fontSize: '11px', fontWeight: 600 }}>
                          Ready
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};
