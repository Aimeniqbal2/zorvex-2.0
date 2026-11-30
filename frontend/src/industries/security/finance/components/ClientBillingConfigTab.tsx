import React, { useState, useEffect } from 'react';
import {
  fetchClientBillingConfigMatrix,
  saveClientBillingConfig,
  type ClientBillingConfigMatrixItem,
  type ClientLocationGroupConfigItem,
} from '../api';

export const ClientBillingConfigTab: React.FC = () => {
  const [clients, setClients] = useState<ClientBillingConfigMatrixItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [methodFilter, setMethodFilter] = useState<string>('ALL');
  const [modeFilter, setModeFilter] = useState<string>('ALL');

  // Edit modal state
  const [editingClient, setEditingClient] = useState<ClientBillingConfigMatrixItem | null>(null);
  const [billingMethod, setBillingMethod] = useState<'CONTRACT_RATE' | 'ATTENDANCE_RATE'>('CONTRACT_RATE');
  const [invoiceMode, setInvoiceMode] = useState<'CHEQUE' | 'CASH'>('CHEQUE');
  const [groupingMode, setGroupingMode] = useState<'PER_LOCATION' | 'CONSOLIDATED' | 'CUSTOM_GROUPS'>('PER_LOCATION');
  const [ungroupedPolicy, setUngroupedPolicy] = useState<'SEPARATE_PER_LOCATION' | 'EXCLUDE_FROM_BATCH'>('SEPARATE_PER_LOCATION');
  const [paymentTermsDays, setPaymentTermsDays] = useState<number>(30);
  const [notes, setNotes] = useState<string>('');
  const [locationGroups, setLocationGroups] = useState<ClientLocationGroupConfigItem[]>([]);
  const [saving, setSaving] = useState(false);

  const loadMatrix = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchClientBillingConfigMatrix();
      setClients(res.clients || []);
    } catch (err: any) {
      setError(err?.response?.data?.error || err.message || 'Failed to load client billing configurations.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadMatrix();
  }, []);

  const openEditor = (item: ClientBillingConfigMatrixItem) => {
    setEditingClient(item);
    setBillingMethod(item.billing_method || 'CONTRACT_RATE');
    setInvoiceMode(item.invoice_mode || 'CHEQUE');
    setGroupingMode(item.grouping_mode || 'PER_LOCATION');
    setUngroupedPolicy(item.ungrouped_locations_policy || 'SEPARATE_PER_LOCATION');
    setPaymentTermsDays(item.payment_terms_days || 30);
    setNotes(item.notes || '');
    setLocationGroups(
      (item.location_groups || []).map((g) => ({
        group_name: g.group_name,
        invoice_mode_override: g.invoice_mode_override || '',
        site_ids: [...(g.site_ids || [])],
      }))
    );
  };

  const addGroup = () => {
    setLocationGroups((prev) => [
      ...prev,
      { group_name: `Group ${prev.length + 1}`, invoice_mode_override: '', site_ids: [] },
    ]);
  };

  const removeGroup = (idx: number) => {
    setLocationGroups((prev) => prev.filter((_, i) => i !== idx));
  };

  const toggleSiteInGroup = (groupIdx: number, siteId: string) => {
    setLocationGroups((prev) =>
      prev.map((grp, idx) => {
        if (idx === groupIdx) {
          const exists = grp.site_ids.includes(siteId);
          return {
            ...grp,
            site_ids: exists ? grp.site_ids.filter((id) => id !== siteId) : [...grp.site_ids, siteId],
          };
        }
        // Remove site from any other group so it never lives in two groups simultaneously
        return {
          ...grp,
          site_ids: grp.site_ids.filter((id) => id !== siteId),
        };
      })
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingClient) return;
    if (groupingMode === 'CUSTOM_GROUPS') {
      const validGroups = locationGroups.filter((g) => g.group_name.trim() && g.site_ids.length > 0);
      if (validGroups.length === 0) {
        alert('Add at least one named Custom Location Group with assigned locations, or switch Grouping Mode.');
        return;
      }
    }

    setSaving(true);
    try {
      await saveClientBillingConfig({
        client_id: editingClient.client_id,
        billing_method: billingMethod,
        invoice_mode: invoiceMode,
        grouping_mode: groupingMode,
        ungrouped_locations_policy: ungroupedPolicy,
        payment_terms_days: paymentTermsDays,
        payment_terms: `NET_${paymentTermsDays}`,
        notes,
        location_groups: groupingMode === 'CUSTOM_GROUPS'
          ? locationGroups
              .filter((g) => g.group_name.trim())
              .map((g) => ({
                group_name: g.group_name.trim(),
                invoice_mode_override: g.invoice_mode_override || '',
                site_ids: g.site_ids,
              }))
          : [],
      });
      setEditingClient(null);
      await loadMatrix();
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to save client configuration.');
    } finally {
      setSaving(false);
    }
  };

  const filtered = clients.filter((c) => {
    if (search.trim() && !c.client_name.toLowerCase().includes(search.trim().toLowerCase())) return false;
    if (methodFilter !== 'ALL' && c.billing_method !== methodFilter) return false;
    if (modeFilter !== 'ALL' && c.invoice_mode !== modeFilter) return false;
    return true;
  });

  const stats = {
    total: clients.length,
    crm: clients.filter((c) => c.billing_method === 'CONTRACT_RATE').length,
    att: clients.filter((c) => c.billing_method === 'ATTENDANCE_RATE').length,
    cash: clients.filter((c) => c.invoice_mode === 'CASH').length,
    cheque: clients.filter((c) => c.invoice_mode === 'CHEQUE').length,
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Header & Summary */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          padding: '16px 20px',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
        }}
      >
        <div>
          <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700 }}>
            Client Billing Configuration
          </h3>
          <p style={{ margin: '4px 0 0 0', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
            Configure each client&apos;s invoicing method (<strong>CRM Rate-Based</strong> vs <strong>Attendance-Based</strong>),
            invoice format (<strong>Cheque</strong> vs <strong>Cash</strong>), and location grouping rules.
            Attendance date ranges are chosen dynamically when generating invoices.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', fontSize: '12px' }}>
          <span style={{ padding: '4px 10px', borderRadius: '999px', background: '#eff6ff', color: '#1d4ed8', fontWeight: 600 }}>
            CRM Rate: {stats.crm}
          </span>
          <span style={{ padding: '4px 10px', borderRadius: '999px', background: '#f0fdf4', color: '#15803d', fontWeight: 600 }}>
            Attendance: {stats.att}
          </span>
          <span style={{ padding: '4px 10px', borderRadius: '999px', background: '#fef3c7', color: '#92400e', fontWeight: 600 }}>
            Cheque: {stats.cheque} | Cash: {stats.cash}
          </span>
        </div>
      </div>

      {/* Filters */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          padding: '12px 16px',
          display: 'flex',
          gap: '10px',
          flexWrap: 'wrap',
          alignItems: 'center',
        }}
      >
        <input
          type="text"
          placeholder="Search client..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{
            flex: 1,
            minWidth: '200px',
            padding: '7px 12px',
            borderRadius: '8px',
            border: '1px solid var(--color-border, #cbd5e1)',
            fontSize: '13px',
          }}
        />
        <select
          value={methodFilter}
          onChange={(e) => setMethodFilter(e.target.value)}
          style={{ padding: '7px 12px', borderRadius: '8px', border: '1px solid var(--color-border, #cbd5e1)', fontSize: '13px' }}
        >
          <option value="ALL">All Methods</option>
          <option value="CONTRACT_RATE">CRM Rate-Based</option>
          <option value="ATTENDANCE_RATE">Attendance-Based</option>
        </select>
        <select
          value={modeFilter}
          onChange={(e) => setModeFilter(e.target.value)}
          style={{ padding: '7px 12px', borderRadius: '8px', border: '1px solid var(--color-border, #cbd5e1)', fontSize: '13px' }}
        >
          <option value="ALL">All Invoice Modes</option>
          <option value="CHEQUE">Cheque (Sales Tax + WHT)</option>
          <option value="CASH">Cash (Base + Food Only)</option>
        </select>
      </div>

      {error && (
        <div style={{ padding: '12px 16px', borderRadius: '8px', background: '#fef2f2', color: '#b91c1c', fontSize: '13px' }}>
          {error}
        </div>
      )}

      {/* Clients Table */}
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          border: '1px solid var(--color-border, #e2e8f0)',
          borderRadius: '12px',
          overflowX: 'auto',
        }}
      >
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>Loading client configurations...</div>
        ) : filtered.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>No active CRM clients found.</div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary, #f8fafc)', borderBottom: '1px solid var(--color-border)' }}>
                <th style={{ padding: '11px 14px', textAlign: 'left' }}>Client & Locations</th>
                <th style={{ padding: '11px 14px', textAlign: 'center' }}>Billing Method</th>
                <th style={{ padding: '11px 14px', textAlign: 'center' }}>Invoice Mode</th>
                <th style={{ padding: '11px 14px', textAlign: 'left' }}>Location Grouping</th>
                <th style={{ padding: '11px 14px', textAlign: 'center' }}>Payment Terms</th>
                <th style={{ padding: '11px 14px', textAlign: 'right' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((c) => {
                const isAtt = c.billing_method === 'ATTENDANCE_RATE';
                const isCash = c.invoice_mode === 'CASH';
                return (
                  <tr key={c.client_id} style={{ borderBottom: '1px solid var(--color-border, #e2e8f0)' }}>
                    <td style={{ padding: '12px 14px' }}>
                      <div style={{ fontWeight: 700 }}>{c.client_name}</div>
                      <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                        {c.locations.length} location(s)
                        {!c.config_id && <span style={{ marginLeft: '6px', color: '#d97706' }}>• Using Default Rules</span>}
                      </div>
                    </td>
                    <td style={{ padding: '12px 14px', textAlign: 'center' }}>
                      <span
                        style={{
                          padding: '3px 9px',
                          borderRadius: '6px',
                          fontSize: '11.5px',
                          fontWeight: 600,
                          background: isAtt ? '#dcfce7' : '#dbeafe',
                          color: isAtt ? '#166534' : '#1e40af',
                        }}
                      >
                        {isAtt ? 'Attendance-Based' : 'CRM Rate-Based'}
                      </span>
                    </td>
                    <td style={{ padding: '12px 14px', textAlign: 'center' }}>
                      <span
                        style={{
                          padding: '3px 9px',
                          borderRadius: '6px',
                          fontSize: '11.5px',
                          fontWeight: 600,
                          background: isCash ? '#fef3c7' : '#f1f5f9',
                          color: isCash ? '#92400e' : '#0f172a',
                        }}
                      >
                        {isCash ? 'Cash (No Tax / No SC)' : 'Cheque (ST + WHT)'}
                      </span>
                    </td>
                    <td style={{ padding: '12px 14px', fontSize: '12px' }}>
                      <div style={{ fontWeight: 600 }}>
                        {c.grouping_mode === 'PER_LOCATION' && 'Separate Invoice Per Location'}
                        {c.grouping_mode === 'CONSOLIDATED' && 'One Combined Invoice (All Locations)'}
                        {c.grouping_mode === 'CUSTOM_GROUPS' && `Custom Groups (${c.location_groups.length})`}
                      </div>
                      {c.grouping_mode === 'CUSTOM_GROUPS' && c.location_groups.length > 0 && (
                        <div style={{ color: 'var(--color-text-muted)', marginTop: '2px' }}>
                          {c.location_groups.map((g) => `${g.group_name} (${g.site_ids.length})`).join(' | ')}
                        </div>
                      )}
                    </td>
                    <td style={{ padding: '12px 14px', textAlign: 'center', fontWeight: 600 }}>
                      NET {c.payment_terms_days} Days
                    </td>
                    <td style={{ padding: '12px 14px', textAlign: 'right' }}>
                      <button
                        type="button"
                        onClick={() => openEditor(c)}
                        style={{
                          padding: '6px 12px',
                          borderRadius: '6px',
                          border: '1px solid #0284c7',
                          background: 'rgba(2, 132, 199, 0.08)',
                          color: '#0284c7',
                          fontSize: '12px',
                          fontWeight: 600,
                          cursor: 'pointer',
                        }}
                      >
                        <i className="bx bx-edit-alt" style={{ marginRight: '4px' }}></i>
                        Configure
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Edit Configuration Modal */}
      {editingClient && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            backgroundColor: 'rgba(15, 23, 42, 0.72)',
            backdropFilter: 'blur(3px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1150,
            padding: '20px',
          }}
        >
          <div
            style={{
              background: 'var(--color-surface, #ffffff)',
              color: 'var(--color-text)',
              borderRadius: '14px',
              width: '100%',
              maxWidth: '720px',
              maxHeight: '90vh',
              overflowY: 'auto',
              padding: '24px',
              border: '1px solid var(--color-border)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '17px', fontWeight: 700 }}>
                  Configure Billing: {editingClient.client_name}
                </h3>
                <div style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                  {editingClient.locations.length} active/registered location(s)
                </div>
              </div>
              <button onClick={() => setEditingClient(null)} style={{ background: 'none', border: 'none', fontSize: '20px', cursor: 'pointer' }}>
                <i className="bx bx-x"></i>
              </button>
            </div>

            <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>
                    Invoice Billing Method
                  </label>
                  <select
                    value={billingMethod}
                    onChange={(e) => setBillingMethod(e.target.value as any)}
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '13px' }}
                  >
                    <option value="CONTRACT_RATE">CRM Rate-Based (Fixed Contract)</option>
                    <option value="ATTENDANCE_RATE">Attendance-Based (Custom Date Range at Generation)</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>
                    Invoice Mode (Payment Type)
                  </label>
                  <select
                    value={invoiceMode}
                    onChange={(e) => setInvoiceMode(e.target.value as any)}
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '13px' }}
                  >
                    <option value="CHEQUE">Cheque (Includes Service Charges, Sales Tax &amp; WHT)</option>
                    <option value="CASH">Cash (Base + Food Allowance Only — Zero SC/ST/WHT)</option>
                  </select>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>
                    Location Grouping Strategy
                  </label>
                  <select
                    value={groupingMode}
                    onChange={(e) => setGroupingMode(e.target.value as any)}
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '13px' }}
                  >
                    <option value="PER_LOCATION">Separate Invoice Per Location</option>
                    <option value="CONSOLIDATED">One Combined Invoice (All Locations)</option>
                    <option value="CUSTOM_GROUPS">Custom Location Groups</option>
                  </select>
                </div>

                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>
                    Payment Terms (Due Days)
                  </label>
                  <input
                    type="number"
                    min={0}
                    max={180}
                    value={paymentTermsDays}
                    onChange={(e) => setPaymentTermsDays(Math.max(0, Number(e.target.value) || 0))}
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '13px' }}
                  />
                </div>
              </div>

              {groupingMode === 'CUSTOM_GROUPS' && (
                <div style={{ padding: '14px', borderRadius: '10px', background: 'var(--color-surface-secondary, #f8fafc)', border: '1px solid var(--color-border)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                    <div>
                      <strong style={{ fontSize: '13px' }}>Custom Location Groups</strong>
                      <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                        Assign each location to at most one group.
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={addGroup}
                      style={{
                        padding: '5px 10px',
                        borderRadius: '6px',
                        border: 'none',
                        background: '#0284c7',
                        color: '#ffffff',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer',
                      }}
                    >
                      + Add Group
                    </button>
                  </div>

                  {locationGroups.length === 0 ? (
                    <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', padding: '8px 0' }}>
                      No custom groups yet. Click &quot;+ Add Group&quot; to combine specific locations on one invoice.
                    </div>
                  ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                      {locationGroups.map((grp, gIdx) => (
                        <div key={gIdx} style={{ padding: '10px', borderRadius: '8px', background: 'var(--color-surface, #ffffff)', border: '1px solid var(--color-border)' }}>
                          <div style={{ display: 'flex', gap: '8px', alignItems: 'center', marginBottom: '8px' }}>
                            <input
                              type="text"
                              placeholder="Group Name (e.g. Karachi Campuses)"
                              value={grp.group_name}
                              onChange={(e) =>
                                setLocationGroups((prev) =>
                                  prev.map((x, idx) => (idx === gIdx ? { ...x, group_name: e.target.value } : x))
                                )
                              }
                              style={{ flex: 1, padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
                            />
                            <select
                              value={grp.invoice_mode_override || ''}
                              onChange={(e) =>
                                setLocationGroups((prev) =>
                                  prev.map((x, idx) => (idx === gIdx ? { ...x, invoice_mode_override: e.target.value } : x))
                                )
                              }
                              style={{ padding: '6px 8px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12px' }}
                            >
                              <option value="">Inherit Mode ({invoiceMode})</option>
                              <option value="CHEQUE">Force Cheque</option>
                              <option value="CASH">Force Cash</option>
                            </select>
                            <button
                              type="button"
                              onClick={() => removeGroup(gIdx)}
                              style={{ padding: '5px 8px', borderRadius: '6px', border: '1px solid #fecaca', background: '#fef2f2', color: '#dc2626', fontSize: '12px', cursor: 'pointer' }}
                            >
                              Remove
                            </button>
                          </div>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                            {editingClient.locations.map((loc) => {
                              const checked = grp.site_ids.includes(loc.id);
                              return (
                                <label
                                  key={loc.id}
                                  style={{
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '5px',
                                    padding: '4px 8px',
                                    borderRadius: '6px',
                                    fontSize: '11.5px',
                                    cursor: 'pointer',
                                    border: checked ? '1px solid #0284c7' : '1px solid var(--color-border)',
                                    background: checked ? '#eff6ff' : 'transparent',
                                    color: checked ? '#1d4ed8' : 'inherit',
                                  }}
                                >
                                  <input
                                    type="checkbox"
                                    checked={checked}
                                    onChange={() => toggleSiteInGroup(gIdx, loc.id)}
                                  />
                                  <span>{loc.name}</span>
                                </label>
                              );
                            })}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  <div style={{ marginTop: '10px' }}>
                    <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px' }}>
                      Ungrouped Locations Policy
                    </label>
                    <select
                      value={ungroupedPolicy}
                      onChange={(e) => setUngroupedPolicy(e.target.value as any)}
                      style={{ width: '100%', padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px' }}
                    >
                      <option value="SEPARATE_PER_LOCATION">Bill Ungrouped Locations Separately Per Location</option>
                      <option value="EXCLUDE_FROM_BATCH">Hold Ungrouped Locations Until Assigned to a Group</option>
                    </select>
                  </div>
                </div>
              )}

              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>Notes</label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Optional billing instructions..."
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12.5px', resize: 'none' }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '6px' }}>
                <button
                  type="button"
                  onClick={() => setEditingClient(null)}
                  style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', cursor: 'pointer', fontSize: '13px' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={saving}
                  style={{ padding: '8px 18px', borderRadius: '6px', border: 'none', background: '#0284c7', color: '#ffffff', fontWeight: 600, cursor: 'pointer', fontSize: '13px' }}
                >
                  {saving ? 'Saving...' : 'Save Configuration'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
