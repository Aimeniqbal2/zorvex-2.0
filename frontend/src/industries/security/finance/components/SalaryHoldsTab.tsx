import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient } from '../../../../api/client';
import type { SalaryHoldItem, SalaryHoldSummary } from '../api';
import { fetchActiveSalaryHolds, placeSalaryHold, releaseSalaryHold } from '../api';
import { useToastStore } from '../../../../stores/toastStore';

interface SalaryHoldsTabProps {
  readOnly?: boolean;
  onHoldsChanged?: () => void;
}

export const SalaryHoldsTab: React.FC<SalaryHoldsTabProps> = ({
  readOnly = false,
  onHoldsChanged,
}) => {
  const [holds, setHolds] = useState<SalaryHoldItem[]>([]);
  const [summary, setSummary] = useState<SalaryHoldSummary | null>(null);
  const [statusFilter, setStatusFilter] = useState<'HELD' | 'RELEASED' | 'ALL'>('HELD');
  const [monthFilter, setMonthFilter] = useState<string>('ALL');
  const [siteFilter, setSiteFilter] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [processingKey, setProcessingKey] = useState<string | null>(null);

  // Place Hold modal (Finance Only)
  const [placeModalOpen, setPlaceModalOpen] = useState(false);
  const [empOptions, setEmpOptions] = useState<any[]>([]);
  const [holdForm, setHoldForm] = useState({
    employee_id: '',
    billing_month: new Date().toISOString().slice(0, 7),
    held_amount: '',
    held_days: '',
    reason: '',
  });
  const [placing, setPlacing] = useState(false);

  const loadHolds = useCallback(async () => {
    setLoading(true);
    try {
      let data: { count: number; results: SalaryHoldItem[]; summary?: SalaryHoldSummary };
      if (readOnly) {
        const res = await apiClient.get('/api/hrm/employees/held-salaries/', {
          params: {
            status: statusFilter,
            billing_month: monthFilter,
          },
        });
        data = res.data;
      } else {
        data = await fetchActiveSalaryHolds({
          status: statusFilter,
          billing_month: monthFilter,
        });
      }
      setHolds(data.results || []);
      setSummary(data.summary || null);
    } catch (err: any) {
      useToastStore
        .getState()
        .error(err?.response?.data?.detail || err?.response?.data?.error || 'Failed to load held salaries.');
    } finally {
      setLoading(false);
    }
  }, [readOnly, statusFilter, monthFilter]);

  useEffect(() => {
    loadHolds();
  }, [loadHolds]);

  const availableMonths = useMemo(() => {
    const s = new Set<string>();
    holds.forEach((h) => {
      if (h.billing_month) s.add(h.billing_month);
    });
    return Array.from(s).sort().reverse();
  }, [holds]);

  const availableSites = useMemo(() => {
    const s = new Set<string>();
    holds.forEach((h) => {
      (h.sites || []).forEach((site) => {
        if (site) s.add(site);
      });
    });
    return Array.from(s).sort((a, b) => a.localeCompare(b));
  }, [holds]);

  const filteredHolds = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return holds.filter((h) => {
      if (siteFilter !== 'ALL') {
        const sitesList = h.sites || [];
        if (!sitesList.includes(siteFilter)) return false;
      }
      if (!q) return true;
      return (
        (h.employee_name || '').toLowerCase().includes(q) ||
        (h.employee_code || '').toLowerCase().includes(q) ||
        (h.cnic_number || '').toLowerCase().includes(q) ||
        (h.reason || '').toLowerCase().includes(q) ||
        (h.employment_status || '').toLowerCase().includes(q) ||
        (h.locations_text || '').toLowerCase().includes(q) ||
        (h.sites || []).some((s) => s.toLowerCase().includes(q))
      );
    });
  }, [holds, searchQuery, siteFilter]);

  const handleReleaseHold = async (item: SalaryHoldItem) => {
    if (readOnly) return;
    const notes = window.prompt(
      `Unhold / Release Salary Hold for ${item.employee_name} (${item.billing_month})?\n\nOptional release remarks:`,
      'Verified & cleared by Finance for disbursement / Full & Final'
    );
    if (notes === null) return;
    const key = `${item.employee_id}-${item.billing_month}`;
    setProcessingKey(key);
    try {
      await releaseSalaryHold({
        employee_id: item.employee_id,
        billing_month: item.billing_month,
        reason: notes,
      });
      useToastStore.getState().success(`Salary Hold released for ${item.employee_name} (${item.billing_month}).`);
      await loadHolds();
      onHoldsChanged?.();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to release salary hold.');
    } finally {
      setProcessingKey(null);
    }
  };

  const openPlaceHoldModal = async () => {
    if (readOnly) return;
    setPlaceModalOpen(true);
    if (empOptions.length === 0) {
      try {
        const res = await apiClient.get('/api/hrm/employees/directory/?status=ALL');
        setEmpOptions(res.data?.results || []);
      } catch {
        // non-blocking
      }
    }
  };

  const handleSubmitPlaceHold = async (e: React.FormEvent) => {
    e.preventDefault();
    if (readOnly || !holdForm.employee_id || !holdForm.billing_month) return;
    setPlacing(true);
    try {
      await placeSalaryHold({
        employee_id: holdForm.employee_id,
        billing_month: holdForm.billing_month,
        reason: holdForm.reason || 'Held by Finance',
        held_amount: holdForm.held_amount ? Number(holdForm.held_amount) : 0,
        held_days: holdForm.held_days ? Number(holdForm.held_days) : undefined,
      });
      useToastStore.getState().success('Salary placed ON HOLD successfully.');
      setPlaceModalOpen(false);
      setHoldForm({
        employee_id: '',
        billing_month: new Date().toISOString().slice(0, 7),
        held_amount: '',
        held_days: '',
        reason: '',
      });
      await loadHolds();
      onHoldsChanged?.();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to place salary hold.');
    } finally {
      setPlacing(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Role Governance Banner */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          padding: '14px 18px',
          borderRadius: '10px',
          background: readOnly ? 'rgba(217, 119, 6, 0.08)' : 'var(--color-surface)',
          border: readOnly ? '1px solid rgba(217, 119, 6, 0.35)' : '1px solid var(--color-border)',
        }}
      >
        <div>
          <h3 style={{ margin: 0, fontSize: '1.08rem', fontWeight: 700, color: 'var(--color-text)', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <i className="bx bx-lock-alt" style={{ color: '#dc2626' }}></i>
            <span>Hold Salaries Register</span>
            {readOnly && (
              <span
                style={{
                  fontSize: '0.72rem',
                  fontWeight: 700,
                  padding: '2px 8px',
                  borderRadius: '999px',
                  background: 'rgba(217, 119, 6, 0.16)',
                  color: '#b45309',
                  border: '1px solid rgba(217, 119, 6, 0.35)',
                }}
              >
                READ-ONLY VIEW (FINANCE CONTROLLED)
              </span>
            )}
          </h3>
          <p style={{ margin: '4px 0 0', fontSize: '0.84rem', color: 'var(--color-text-muted)' }}>
            {readOnly
              ? 'View-only register of employee salaries placed ON HOLD automatically (Suspend / OSL Confirmed / Resign / Terminate) or by Finance. Only Finance can release holds.'
              : 'Employees whose remaining or monthly salaries are ON HOLD automatically or manually. Unhold a salary here to allow disbursement and HR Full & Final Settlement.'}
          </p>
        </div>

        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <button
            type="button"
            onClick={loadHolds}
            style={{
              padding: '7px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontSize: '0.82rem',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Refresh
          </button>
          {!readOnly && (
            <button
              type="button"
              onClick={openPlaceHoldModal}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: 'none',
                background: '#dc2626',
                color: '#ffffff',
                fontSize: '0.82rem',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              + Place Salary Hold
            </button>
          )}
        </div>
      </div>

      {/* KPI Summary Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
        <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '10px', padding: '14px 16px' }}>
          <div style={{ fontSize: '0.74rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
            Active Held Salary Entries
          </div>
          <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#dc2626', marginTop: '4px' }}>
            {summary?.held_count ?? holds.filter((h) => h.status === 'HELD').length}
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            {summary?.held_employee_count ?? new Set(holds.filter((h) => h.status === 'HELD').map((h) => h.employee_id)).size} employee(s)
          </div>
        </div>

        <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '10px', padding: '14px 16px' }}>
          <div style={{ fontSize: '0.74rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
            Total Held Amount (PKR)
          </div>
          <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#d97706', marginTop: '4px' }}>
            PKR {Number(summary?.total_held_amount ?? 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Pending Finance release
          </div>
        </div>

        <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '10px', padding: '14px 16px' }}>
          <div style={{ fontSize: '0.74rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
            Previously Released Holds
          </div>
          <div style={{ fontSize: '1.4rem', fontWeight: 800, color: '#16a34a', marginTop: '4px' }}>
            {summary?.released_count ?? holds.filter((h) => h.status === 'RELEASED').length}
          </div>
          <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
            Cleared for Payment &amp; Full &amp; Final
          </div>
        </div>
      </div>

      {/* Filters */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '10px',
          background: 'var(--color-surface)',
          padding: '12px 16px',
          borderRadius: '10px',
          border: '1px solid var(--color-border)',
        }}
      >
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search employee name, code, CNIC, site / location, HR status, or hold reason..."
          style={{
            flex: '1 1 260px',
            padding: '8px 12px',
            borderRadius: '6px',
            border: '1px solid var(--color-border)',
            background: 'var(--color-background)',
            color: 'var(--color-text)',
            fontSize: '0.85rem',
          }}
        />
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
          <select
            value={siteFilter}
            onChange={(e) => setSiteFilter(e.target.value)}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontSize: '0.84rem',
              maxWidth: '220px',
            }}
          >
            <option value="ALL">All Sites / Locations</option>
            {availableSites.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            value={monthFilter}
            onChange={(e) => setMonthFilter(e.target.value)}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontSize: '0.84rem',
            }}
          >
            <option value="ALL">All Months</option>
            {availableMonths.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'HELD' | 'RELEASED' | 'ALL')}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontSize: '0.84rem',
            }}
          >
            <option value="HELD">Currently On Hold</option>
            <option value="RELEASED">Released / Unheld History</option>
            <option value="ALL">All Hold Records</option>
          </select>
        </div>
      </div>

      {/* Hold Register Table */}
      <div
        style={{
          background: 'var(--color-surface)',
          borderRadius: '10px',
          border: '1px solid var(--color-border)',
          overflowX: 'auto',
        }}
      >
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            Loading held salaries...
          </div>
        ) : filteredHolds.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            No salary hold records found for the selected filter.
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Employee</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Site / Location</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>HR Status</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Month / Days</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Held Amount</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Hold Reason</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Held On / By</th>
                <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Hold Status</th>
                {!readOnly && (
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Finance Action</th>
                )}
              </tr>
            </thead>
            <tbody>
              {filteredHolds.map((item) => {
                const isHeld = item.status === 'HELD';
                const rowKey = `${item.employee_id}-${item.billing_month}-${item.id}`;
                const procKey = `${item.employee_id}-${item.billing_month}`;
                return (
                  <tr
                    key={rowKey}
                    style={{
                      borderBottom: '1px solid var(--color-border)',
                      background: isHeld ? 'rgba(220, 38, 38, 0.04)' : undefined,
                    }}
                  >
                    <td style={{ padding: '11px 14px' }}>
                      <div style={{ fontWeight: 700, color: 'var(--color-text)' }}>{item.employee_name}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                        {item.employee_code}
                        {item.designation_name ? ` • ${item.designation_name}` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '11px 14px', fontSize: '0.8rem', color: 'var(--color-text)', maxWidth: '210px' }}>
                      {item.locations_text || '—'}
                    </td>
                    <td style={{ padding: '11px 14px' }}>
                      <span
                        style={{
                          padding: '2px 8px',
                          borderRadius: '999px',
                          fontSize: '0.73rem',
                          fontWeight: 700,
                          background: 'var(--color-surface-secondary)',
                          color: 'var(--color-text)',
                          border: '1px solid var(--color-border)',
                        }}
                      >
                        {item.employment_status || '—'}
                      </span>
                    </td>
                    <td style={{ padding: '11px 14px', fontWeight: 600, color: 'var(--color-text)' }}>
                      <div>{item.billing_month || 'Pending'}</div>
                      <div style={{ fontSize: '0.72rem', color: item.held_days != null ? '#d97706' : 'var(--color-text-muted)', fontWeight: 600 }}>
                        {item.held_days != null ? `${item.held_days}D Partial Hold` : 'Full Month'}
                      </div>
                    </td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', fontWeight: 700, color: isHeld ? '#dc2626' : '#16a34a' }}>
                      PKR {Number(item.held_amount || 0).toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                    <td style={{ padding: '11px 14px', color: 'var(--color-text)', maxWidth: '260px' }}>
                      {item.reason || '—'}
                    </td>
                    <td style={{ padding: '11px 14px', fontSize: '0.78rem', color: 'var(--color-text-muted)' }}>
                      <div>{item.held_at ? item.held_at.split('T')[0] : '—'}</div>
                      <div>{item.held_by_name ? `By ${item.held_by_name}` : ''}</div>
                    </td>
                    <td style={{ padding: '11px 14px' }}>
                      <span
                        style={{
                          padding: '3px 9px',
                          borderRadius: '999px',
                          fontSize: '0.73rem',
                          fontWeight: 700,
                          background: isHeld ? 'rgba(220, 38, 38, 0.14)' : 'rgba(22, 163, 74, 0.14)',
                          color: isHeld ? '#dc2626' : '#16a34a',
                        }}
                      >
                        {isHeld ? 'ON HOLD (PENDING)' : 'UNHELD / RELEASED'}
                      </span>
                      {!isHeld && item.released_at && (
                        <div style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                          {item.released_at.split('T')[0]} {item.released_by_name ? `(${item.released_by_name})` : ''}
                        </div>
                      )}
                    </td>
                    {!readOnly && (
                      <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                        {isHeld ? (
                          <button
                            type="button"
                            disabled={processingKey === procKey}
                            onClick={() => handleReleaseHold(item)}
                            style={{
                              padding: '5px 12px',
                              borderRadius: '6px',
                              border: '1px solid #16a34a',
                              background: 'rgba(22, 163, 74, 0.12)',
                              color: '#16a34a',
                              fontWeight: 700,
                              fontSize: '0.78rem',
                              cursor: 'pointer',
                            }}
                          >
                            {processingKey === procKey ? 'Releasing...' : 'Unhold Salary'}
                          </button>
                        ) : (
                          <span style={{ fontSize: '0.76rem', color: 'var(--color-text-muted)' }}>Released</span>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* Finance Manual Hold Modal */}
      {placeModalOpen && !readOnly && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.65)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1080,
            padding: '20px',
          }}
        >
          <form
            onSubmit={handleSubmitPlaceHold}
            style={{
              width: '100%',
              maxWidth: '460px',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              borderRadius: '12px',
              border: '1px solid var(--color-border)',
              padding: '20px',
              display: 'flex',
              flexDirection: 'column',
              gap: '12px',
            }}
          >
            <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700 }}>Place Employee Salary on Hold</h3>
            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                Employee *
              </label>
              <select
                required
                value={holdForm.employee_id}
                onChange={(e) => setHoldForm({ ...holdForm, employee_id: e.target.value })}
                style={{
                  width: '100%',
                  padding: '8px 10px',
                  borderRadius: '6px',
                  border: '1px solid var(--color-border)',
                  background: 'var(--color-background)',
                  color: 'var(--color-text)',
                  fontSize: '0.85rem',
                }}
              >
                <option value="">-- Select Employee --</option>
                {empOptions.map((e: any) => (
                  <option key={e.id} value={e.id}>
                    {e.display_code || e.employee_code} — {e.full_name}
                  </option>
                ))}
              </select>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '10px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                  Billing Month *
                </label>
                <input
                  type="month"
                  required
                  value={holdForm.billing_month}
                  onChange={(e) => setHoldForm({ ...holdForm, billing_month: e.target.value })}
                  style={{
                    width: '100%',
                    padding: '8px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-background)',
                    color: 'var(--color-text)',
                    fontSize: '0.85rem',
                  }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                  Held Days (Optional)
                </label>
                <input
                  type="number"
                  min="1"
                  max="31"
                  step="1"
                  value={holdForm.held_days}
                  onChange={(e) => setHoldForm({ ...holdForm, held_days: e.target.value })}
                  placeholder="Full"
                  style={{
                    width: '100%',
                    padding: '8px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-background)',
                    color: 'var(--color-text)',
                    fontSize: '0.85rem',
                  }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                  Held Amount (Optional)
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={holdForm.held_amount}
                  onChange={(e) => setHoldForm({ ...holdForm, held_amount: e.target.value })}
                  placeholder="0.00"
                  style={{
                    width: '100%',
                    padding: '8px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-background)',
                    color: 'var(--color-text)',
                    fontSize: '0.85rem',
                  }}
                />
              </div>
            </div>
            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 600, marginBottom: '4px' }}>
                Hold Reason *
              </label>
              <input
                type="text"
                required
                value={holdForm.reason}
                onChange={(e) => setHoldForm({ ...holdForm, reason: e.target.value })}
                placeholder="Verification / Kit Clearance / Deduction Hold..."
                style={{
                  width: '100%',
                  padding: '8px 10px',
                  borderRadius: '6px',
                  border: '1px solid var(--color-border)',
                  background: 'var(--color-background)',
                  color: 'var(--color-text)',
                  fontSize: '0.85rem',
                }}
              />
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
              <button
                type="button"
                onClick={() => setPlaceModalOpen(false)}
                style={{
                  padding: '8px 14px',
                  borderRadius: '6px',
                  border: '1px solid var(--color-border)',
                  background: 'var(--color-surface)',
                  color: 'var(--color-text)',
                  cursor: 'pointer',
                }}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={placing}
                style={{
                  padding: '8px 16px',
                  borderRadius: '6px',
                  border: 'none',
                  background: '#dc2626',
                  color: '#ffffff',
                  fontWeight: 700,
                  cursor: 'pointer',
                }}
              >
                {placing ? 'Holding...' : 'Place Hold'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
