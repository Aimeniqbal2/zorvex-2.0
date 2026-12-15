import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { apiClient } from '../api';
import { useToastStore } from '../../../stores/toastStore';

interface EligibleEmployeeOption {
  id: string;
  employee_code: string;
  employee_name: string;
  father_name: string;
  cnic_number: string;
  designation_name: string;
  department_name: string;
  hire_date: string;
  employment_status: string;
  has_active_hold: boolean;
  hold_reason: string;
}

interface UnpaidMonthBreakdown {
  month: string;
  source: string;
  present_days: number;
  salary: number;
  ot_amount: number;
  additions: number;
  deductions: number;
  net_salary: number;
  is_on_hold: boolean;
  hold_reason: string;
}

interface CompletedSettlementRecord {
  id: string;
  settlement_number: string;
  employee: string;
  employee_code: string;
  employee_name: string;
  father_name: string;
  cnic_number: string;
  designation_name: string;
  location_name: string;
  enrollment_date: string | null;
  date_of_discharge: string;
  rate_salary: number | string;
  present_days: number | string;
  calculated_salary: number | string;
  ot_hours: number | string;
  ot_amount: number | string;
  total_additions: number | string;
  gross_salary: number | string;
  advance_deduction: number | string;
  penalty_deduction: number | string;
  other_deduction: number | string;
  mess_deduction: number | string;
  eobi_deduction: number | string;
  admin_deduction: number | string;
  insurance_deduction: number | string;
  document_charges_deduction: number | string;
  total_deductions: number | string;
  net_salary: number | string;
  reason_for_discharge: string;
  previous_status: string;
  status?: string;
  processed_by_name?: string;
  processed_at?: string;
  can_undo?: boolean;
  undo_expires_at?: string | null;
}

const fmtNum = (n: number | string | undefined | null) =>
  Number(n || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const FullAndFinalWorkspace: React.FC = () => {
  const [viewTab, setViewTab] = useState<'FORM' | 'HISTORY'>('FORM');
  const [empGroup, setEmpGroup] = useState<'PENDING' | 'ALL'>('PENDING');
  const [employees, setEmployees] = useState<EligibleEmployeeOption[]>([]);
  const [empSearch, setEmpSearch] = useState('');
  const [selectedEmpId, setSelectedEmpId] = useState('');
  const [dateOfDischarge, setDateOfDischarge] = useState(() => new Date().toISOString().split('T')[0]);

  const [loadingEmps, setLoadingEmps] = useState(false);
  const [fetchingData, setFetchingData] = useState(false);
  const [saving, setSaving] = useState(false);
  const [undoingId, setUndoingId] = useState<string | null>(null);
  const [treasuryAccounts, setTreasuryAccounts] = useState<
    Array<{ id: string; account_title: string; bank_name?: string; account_type?: string; current_balance?: number; is_active?: boolean }>
  >([]);
  const [treasuryAccountId, setTreasuryAccountId] = useState<string>('');

  // Loaded Metadata + Hold Guard
  const [empMeta, setEmpMeta] = useState<{
    employee_code: string;
    employee_name: string;
    father_name: string;
    cnic_number: string;
    location_id: string | null;
    location_code: string;
    location_name: string;
    designation_name: string;
    enrollment_date: string;
    employment_status: string;
    blocked_by_salary_hold: boolean;
    already_discharged: boolean;
    active_holds: Array<{ billing_month: string; held_amount: number; reason: string }>;
    unpaid_months_breakdown: UnpaidMonthBreakdown[];
    post_discharge_warning?: {
      has_post_discharge_days: boolean;
      days_count: number;
      total_amount: number;
      latest_date?: string | null;
      months?: Array<{ month: string; days: number; amount: number }>;
      message: string;
    } | null;
    existing_settlement?: {
      id: string;
      settlement_number: string;
      date_of_discharge: string;
      net_salary: number;
      reason_for_discharge: string;
      processed_at?: string | null;
      can_undo?: boolean;
      undo_expires_at?: string | null;
    } | null;
  } | null>(null);

  // Editable Settlement Form Values (exact parity with legacy screen + modern breakdowns)
  const [form, setForm] = useState({
    rate_salary: '0',
    present_days: '0',
    calculated_salary: '0',
    ot_hours: '0',
    ot_amount: '0',
    total_additions: '0',
    advance_deduction: '0',
    penalty_deduction: '0',
    other_deduction: '0',
    mess_deduction: '0',
    eobi_deduction: '0',
    admin_deduction: '0',
    insurance_deduction: '0',
    document_charges_deduction: '0',
    reason_for_discharge: '',
    notes: '',
  });

  // Archive / Print Slip state
  const [settlements, setSettlements] = useState<CompletedSettlementRecord[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [printRecord, setPrintRecord] = useState<CompletedSettlementRecord | null>(null);

  const loadEligibleEmployees = useCallback(async () => {
    setLoadingEmps(true);
    try {
      const res = await apiClient.get('/api/hrm/full-and-final/eligible-employees/', {
        params: { group: empGroup, q: empSearch.trim() || undefined },
      });
      setEmployees(res.data?.results || []);
    } catch {
      setEmployees([]);
    } finally {
      setLoadingEmps(false);
    }
  }, [empGroup, empSearch]);

  const loadHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const res = await apiClient.get('/api/hrm/full-and-final/', { params: { page_size: 100 } });
      setSettlements(res.data?.results || res.data || []);
    } catch {
      setSettlements([]);
    } finally {
      setLoadingHistory(false);
    }
  }, []);

  useEffect(() => {
    loadEligibleEmployees();
  }, [loadEligibleEmployees]);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    apiClient
      .get('/api/finance/bank-accounts/')
      .then((res) => {
        const list = Array.isArray(res.data) ? res.data : res.data?.results || [];
        const active = list.filter((b: any) => b.is_active !== false);
        const usable = active.length > 0 ? active : list;
        setTreasuryAccounts(usable);
        if (usable.length > 0) {
          setTreasuryAccountId((prev) => prev || usable[0].id);
        }
      })
      .catch(() => {
        setTreasuryAccounts([]);
      });
  }, []);

  const handleGetData = async (empIdOverride?: string) => {
    const eid = empIdOverride || selectedEmpId;
    if (!eid) {
      useToastStore.getState().error('Please select an employee first.');
      return;
    }
    setFetchingData(true);
    try {
      const res = await apiClient.get('/api/hrm/full-and-final/get-data/', {
        params: { employee_id: eid, date_of_discharge: dateOfDischarge },
      });
      const d = res.data;
      const calc = d.calculation || {};
      setEmpMeta({
        employee_code: d.employee_code || '',
        employee_name: d.employee_name || '',
        father_name: d.father_name || '',
        cnic_number: d.cnic_number || '',
        location_id: d.location_id || null,
        location_code: d.location_code || '',
        location_name: d.location_name || '',
        designation_name: d.designation_name || '',
        enrollment_date: d.enrollment_date || '',
        employment_status: d.employment_status || '',
        blocked_by_salary_hold: Boolean(d.blocked_by_salary_hold),
        already_discharged: Boolean(d.already_discharged),
        active_holds: d.active_holds || [],
        unpaid_months_breakdown: d.unpaid_months_breakdown || [],
        post_discharge_warning: d.post_discharge_warning || null,
        existing_settlement: d.existing_settlement || null,
      });
      if (d.date_of_discharge) {
        setDateOfDischarge(d.date_of_discharge);
      }
      setForm({
        rate_salary: String(calc.rate_salary ?? 0),
        present_days: String(calc.present_days ?? 0),
        calculated_salary: String(calc.calculated_salary ?? 0),
        ot_hours: String(calc.ot_hours ?? 0),
        ot_amount: String(calc.ot_amount ?? 0),
        total_additions: String(calc.total_additions ?? 0),
        advance_deduction: String(calc.advance_deduction ?? 0),
        penalty_deduction: String(calc.penalty_deduction ?? 0),
        other_deduction: String(calc.other_deduction ?? 0),
        mess_deduction: String(calc.mess_deduction ?? 0),
        eobi_deduction: String(calc.eobi_deduction ?? 0),
        admin_deduction: String(calc.admin_deduction ?? 0),
        insurance_deduction: String(calc.insurance_deduction ?? 0),
        document_charges_deduction: String(calc.document_charges_deduction ?? 0),
        reason_for_discharge: calc.reason_for_discharge || '',
        notes: '',
      });
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.error || 'Failed to fetch Full & Final data.');
    } finally {
      setFetchingData(false);
    }
  };

  const num = (val: string) => {
    const parsed = parseFloat(val);
    return Number.isFinite(parsed) ? parsed : 0;
  };

  const computedTotals = useMemo(() => {
    const sal = num(form.calculated_salary);
    const otAmt = num(form.ot_amount);
    const additions = num(form.total_additions);
    const gross = sal + otAmt + additions;
    const totalDed =
      num(form.advance_deduction) +
      num(form.penalty_deduction) +
      num(form.other_deduction) +
      num(form.mess_deduction) +
      num(form.eobi_deduction) +
      num(form.admin_deduction) +
      num(form.insurance_deduction) +
      num(form.document_charges_deduction);
    const net = gross - totalDed;
    return {
      salaryAndOt: sal + otAmt,
      additions,
      gross,
      totalDed,
      net,
    };
  }, [form]);

  const handleRecalcSalaryFromDays = () => {
    const r = num(form.rate_salary);
    const days = num(form.present_days);
    if (r <= 0) return;
    const dDate = dateOfDischarge ? new Date(dateOfDischarge) : new Date();
    const daysInMonth = new Date(dDate.getFullYear(), dDate.getMonth() + 1, 0).getDate() || 30;
    const calc = Math.round((r / daysInMonth) * days);
    setForm((prev) => ({ ...prev, calculated_salary: String(calc) }));
  };

  const handleSaveSettlement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEmpId || !empMeta) {
      useToastStore.getState().error('Select an employee and click Get Data first.');
      return;
    }
    if (empMeta.blocked_by_salary_hold) {
      useToastStore.getState().error('Blocked by Finance Salary Hold. Finance must Unhold the salary first.');
      return;
    }
    if (!form.reason_for_discharge.trim()) {
      useToastStore.getState().error('Reason For Discharge is required.');
      return;
    }

    setSaving(true);
    try {
      const res = await apiClient.post('/api/hrm/full-and-final/save-settlement/', {
        employee_id: selectedEmpId,
        date_of_discharge: dateOfDischarge,
        father_name: empMeta.father_name,
        designation_name: empMeta.designation_name,
        location_id: empMeta.location_id,
        location_name: empMeta.location_name,
        rate_salary: num(form.rate_salary),
        present_days: num(form.present_days),
        calculated_salary: num(form.calculated_salary),
        ot_hours: num(form.ot_hours),
        ot_amount: num(form.ot_amount),
        total_additions: num(form.total_additions),
        advance_deduction: num(form.advance_deduction),
        penalty_deduction: num(form.penalty_deduction),
        other_deduction: num(form.other_deduction),
        mess_deduction: num(form.mess_deduction),
        eobi_deduction: num(form.eobi_deduction),
        admin_deduction: num(form.admin_deduction),
        insurance_deduction: num(form.insurance_deduction),
        document_charges_deduction: num(form.document_charges_deduction),
        reason_for_discharge: form.reason_for_discharge.trim(),
        notes: form.notes.trim(),
        treasury_account_id: treasuryAccountId || undefined,
      });
      const saved: CompletedSettlementRecord = res.data?.settlement;
      useToastStore.getState().success(
        `Full & Final (${saved?.settlement_number || ''}) saved. Employee marked DISCHARGED.`
      );
      if (saved) setPrintRecord(saved);
      await Promise.all([loadEligibleEmployees(), loadHistory(), handleGetData(selectedEmpId)]);
    } catch (err: any) {
      useToastStore
        .getState()
        .error(err?.response?.data?.error || err?.response?.data?.detail || 'Failed to complete Full & Final Settlement.');
    } finally {
      setSaving(false);
    }
  };

  const handleUndoSettlement = async (settlementId: string, settlementNumber: string, empName: string) => {
    if (
      !window.confirm(
        `Undo Full & Final (${settlementNumber}) for ${empName}?\n\nThis is allowed within 1 day (24 hours) of completion and will restore the employee's previous HR status, deployments, advances, and unpaid salary sheet lines.`
      )
    ) {
      return;
    }
    setUndoingId(settlementId);
    try {
      const res = await apiClient.post(`/api/hrm/full-and-final/${settlementId}/undo/`, {});
      useToastStore
        .getState()
        .success(res.data?.message || `Full & Final (${settlementNumber}) undone successfully.`);
      if (printRecord && printRecord.id === settlementId) {
        setPrintRecord(null);
      }
      await Promise.all([
        loadEligibleEmployees(),
        loadHistory(),
        selectedEmpId ? handleGetData(selectedEmpId) : Promise.resolve(),
      ]);
    } catch (err: any) {
      useToastStore
        .getState()
        .error(err?.response?.data?.error || err?.response?.data?.detail || 'Failed to undo Full & Final Settlement.');
    } finally {
      setUndoingId(null);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '8px 10px',
    borderRadius: '6px',
    border: '1px solid var(--color-border)',
    background: 'var(--color-background)',
    color: 'var(--color-text)',
    fontSize: '0.86rem',
    boxSizing: 'border-box',
  };

  const readOnlyStyle: React.CSSProperties = {
    ...inputStyle,
    background: 'var(--color-surface-secondary)',
    fontWeight: 600,
  };

  const labelStyle: React.CSSProperties = {
    display: 'block',
    fontSize: '0.75rem',
    fontWeight: 700,
    color: 'var(--color-text-muted)',
    marginBottom: '4px',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
      {/* Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '12px',
          paddingBottom: '12px',
          borderBottom: '1px solid var(--color-border)',
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 700, color: 'var(--color-text)', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <i className="bx bx-check-double" style={{ color: '#7c3aed' }}></i>
            <span>Full and Final Settlement</span>
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '0.84rem', color: 'var(--color-text-muted)' }}>
            Final clearance &amp; discharge for resigned, suspended, or separated staff after Finance releases any Salary Holds.
          </p>
        </div>

        <div style={{ display: 'flex', gap: '8px' }}>
          <button
            type="button"
            onClick={() => setViewTab('FORM')}
            style={{
              padding: '8px 14px',
              borderRadius: '6px',
              border: viewTab === 'FORM' ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
              background: viewTab === 'FORM' ? 'var(--color-primary)' : 'var(--color-surface)',
              color: viewTab === 'FORM' ? '#ffffff' : 'var(--color-text)',
              fontSize: '0.84rem',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Settlement Form
          </button>
          <button
            type="button"
            onClick={() => setViewTab('HISTORY')}
            style={{
              padding: '8px 14px',
              borderRadius: '6px',
              border: viewTab === 'HISTORY' ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
              background: viewTab === 'HISTORY' ? 'var(--color-primary)' : 'var(--color-surface)',
              color: viewTab === 'HISTORY' ? '#ffffff' : 'var(--color-text)',
              fontSize: '0.84rem',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Discharged Register ({settlements.length})
          </button>
        </div>
      </div>

      {viewTab === 'FORM' && (
        <form onSubmit={handleSaveSettlement} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
          {/* Section 1: Employee Selection & Identity (Old Software Header Parity) */}
          <div
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: '10px',
              padding: '16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '12px',
            }}
          >
            <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 1fr auto', gap: '10px', alignItems: 'end' }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
                  <label style={{ ...labelStyle, marginBottom: 0 }}>Employee *</label>
                  <div style={{ display: 'flex', gap: '6px', fontSize: '0.73rem' }}>
                    <button
                      type="button"
                      onClick={() => setEmpGroup('PENDING')}
                      style={{
                        border: 'none',
                        background: empGroup === 'PENDING' ? 'var(--color-primary)' : 'var(--color-surface-secondary)',
                        color: empGroup === 'PENDING' ? '#fff' : 'var(--color-text-muted)',
                        borderRadius: '4px',
                        padding: '2px 8px',
                        cursor: 'pointer',
                        fontWeight: 600,
                      }}
                    >
                      Resigned / Suspended / OSL
                    </button>
                    <button
                      type="button"
                      onClick={() => setEmpGroup('ALL')}
                      style={{
                        border: 'none',
                        background: empGroup === 'ALL' ? 'var(--color-primary)' : 'var(--color-surface-secondary)',
                        color: empGroup === 'ALL' ? '#fff' : 'var(--color-text-muted)',
                        borderRadius: '4px',
                        padding: '2px 8px',
                        cursor: 'pointer',
                        fontWeight: 600,
                      }}
                    >
                      All Workforce
                    </button>
                  </div>
                </div>
                <select
                  value={selectedEmpId}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSelectedEmpId(val);
                    if (val) handleGetData(val);
                  }}
                  style={inputStyle}
                >
                  <option value="">
                    {loadingEmps ? 'Loading employees...' : '-- Select Employee (Code - Name - Status) --'}
                  </option>
                  {employees.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.employee_code} — {e.employee_name} [{e.employment_status}]
                      {e.has_active_hold ? ' (HOLD)' : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={labelStyle}>Quick Search</label>
                <input
                  type="text"
                  placeholder="Code / Name / CNIC..."
                  value={empSearch}
                  onChange={(e) => setEmpSearch(e.target.value)}
                  style={inputStyle}
                />
              </div>

              <div>
                <label style={labelStyle}>Date Of Discharge *</label>
                <input
                  type="date"
                  required
                  value={dateOfDischarge}
                  onChange={(e) => setDateOfDischarge(e.target.value)}
                  style={inputStyle}
                />
              </div>

              <button
                type="button"
                onClick={() => handleGetData()}
                disabled={!selectedEmpId || fetchingData}
                style={{
                  padding: '9px 18px',
                  borderRadius: '6px',
                  border: 'none',
                  background: '#0284c7',
                  color: '#ffffff',
                  fontWeight: 700,
                  fontSize: '0.85rem',
                  cursor: !selectedEmpId ? 'not-allowed' : 'pointer',
                  opacity: !selectedEmpId ? 0.6 : 1,
                }}
              >
                {fetchingData ? 'Loading...' : 'Get Data'}
              </button>
            </div>

            {empMeta && (
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px', marginTop: '4px' }}>
                <div>
                  <label style={labelStyle}>Father / Husband Name</label>
                  <input
                    type="text"
                    value={empMeta.father_name}
                    onChange={(e) => setEmpMeta({ ...empMeta, father_name: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Location</label>
                  <input
                    type="text"
                    value={empMeta.location_name || 'Unassigned / Relieved'}
                    onChange={(e) => setEmpMeta({ ...empMeta, location_name: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Designation</label>
                  <input type="text" readOnly value={empMeta.designation_name || '—'} style={readOnlyStyle} />
                </div>
                <div>
                  <label style={labelStyle}>Enrollment Date</label>
                  <input type="text" readOnly value={empMeta.enrollment_date || '—'} style={readOnlyStyle} />
                </div>
                <div>
                  <label style={labelStyle}>Current HR Status</label>
                  <input type="text" readOnly value={empMeta.employment_status} style={readOnlyStyle} />
                </div>
              </div>
            )}

            {/* Finance Hold Block Warning */}
            {empMeta?.blocked_by_salary_hold && (
              <div
                style={{
                  padding: '12px 14px',
                  borderRadius: '8px',
                  background: 'rgba(220, 38, 38, 0.1)',
                  border: '1px solid rgba(220, 38, 38, 0.4)',
                  color: '#dc2626',
                  fontSize: '0.84rem',
                  fontWeight: 600,
                }}
              >
                <i className="bx bx-lock-alt" style={{ marginRight: '6px' }}></i>
                <strong>FINANCE SALARY HOLD ACTIVE — FULL &amp; FINAL BLOCKED:</strong> Finance has not released this employee&apos;s held salary yet (
                {empMeta.active_holds.map((h) => `${h.billing_month || 'Pending'}: PKR ${Number(h.held_amount || 0).toLocaleString()} [${h.reason}]`).join('; ')}
                ). Ask Finance to unhold the salary in <em>Finance → Payroll &amp; Salaries → Hold Salaries</em> first.
              </div>
            )}

            {empMeta?.already_discharged && (
              <div
                style={{
                  padding: '10px 14px',
                  borderRadius: '8px',
                  background: 'rgba(124, 58, 237, 0.1)',
                  border: '1px solid rgba(124, 58, 237, 0.35)',
                  color: '#7c3aed',
                  fontSize: '0.84rem',
                  fontWeight: 600,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '12px',
                  flexWrap: 'wrap',
                }}
              >
                <span>
                  Employee is already marked <strong>DISCHARGED</strong> with a completed Full &amp; Final Settlement. View/Print in the Discharged Register tab.
                </span>
                {empMeta.existing_settlement?.can_undo && (
                  <button
                    type="button"
                    disabled={undoingId === empMeta.existing_settlement.id}
                    onClick={() =>
                      handleUndoSettlement(
                        empMeta.existing_settlement!.id,
                        empMeta.existing_settlement!.settlement_number,
                        empMeta.employee_name
                      )
                    }
                    title={`Undo available within 24 hours (expires ${new Date(empMeta.existing_settlement.undo_expires_at || '').toLocaleString()})`}
                    style={{
                      padding: '6px 12px',
                      borderRadius: '6px',
                      border: '1px solid #d97706',
                      background: '#fef3c7',
                      color: '#92400e',
                      fontSize: '0.8rem',
                      fontWeight: 700,
                      cursor: undoingId === empMeta.existing_settlement.id ? 'wait' : 'pointer',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    <i className="bx bx-undo" style={{ marginRight: '4px' }}></i>
                    {undoingId === empMeta.existing_settlement.id ? 'Undoing...' : 'Undo Full & Final'}
                  </button>
                )}
              </div>
            )}

            {empMeta?.post_discharge_warning?.has_post_discharge_days && (
              <div
                style={{
                  marginTop: '12px',
                  padding: '10px 14px',
                  borderRadius: '8px',
                  background: 'rgba(245, 158, 11, 0.14)',
                  border: '1px solid #d97706',
                  color: '#92400e',
                  fontSize: '0.82rem',
                  fontWeight: 600,
                }}
              >
                <div style={{ fontWeight: 700, marginBottom: '2px' }}>
                  ⚠ Post-Discharge Duty Days Detected (Excluded From Full &amp; Final)
                </div>
                <div>{empMeta.post_discharge_warning.message}</div>
              </div>
            )}
          </div>

          {/* Unpaid Months Breakdown (Modern Zorvex Enhancement) */}
          {empMeta && empMeta.unpaid_months_breakdown.length > 0 && (
            <div
              style={{
                background: 'var(--color-surface)',
                border: '1px solid var(--color-border)',
                borderRadius: '10px',
                padding: '12px 16px',
              }}
            >
              <div style={{ fontSize: '0.78rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)', marginBottom: '8px' }}>
                Unpaid Months Auto-Included in Full &amp; Final Calculation
              </div>
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                {empMeta.unpaid_months_breakdown.map((mb) => (
                  <div
                    key={mb.month}
                    style={{
                      padding: '8px 12px',
                      borderRadius: '8px',
                      background: mb.is_on_hold ? 'rgba(220, 38, 38, 0.08)' : 'var(--color-surface-secondary)',
                      border: `1px solid ${mb.is_on_hold ? '#dc2626' : 'var(--color-border)'}`,
                      fontSize: '0.78rem',
                      color: 'var(--color-text)',
                    }}
                  >
                    <strong>{mb.month}</strong> • {mb.present_days} days • Salary: Rs {fmtNum(mb.salary)}
                    {mb.ot_amount > 0 ? ` + OT: Rs ${fmtNum(mb.ot_amount)}` : ''}
                    {mb.is_on_hold && <span style={{ color: '#dc2626', fontWeight: 700 }}> (ON HOLD)</span>}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Section 2: Earnings & Additions (Matches Attached Screenshot Layout) */}
          <div
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: '10px',
              padding: '16px',
              display: 'grid',
              gridTemplateColumns: '2fr 1fr',
              gap: '20px',
              alignItems: 'start',
            }}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: '10px', alignItems: 'end' }}>
                <div>
                  <label style={labelStyle}>Rate Salary (PKR)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.rate_salary}
                    onChange={(e) => setForm({ ...form, rate_salary: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label style={labelStyle}>No. Of Present Days</label>
                  <input
                    type="number"
                    step="0.5"
                    value={form.present_days}
                    onChange={(e) => setForm({ ...form, present_days: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <button
                  type="button"
                  onClick={handleRecalcSalaryFromDays}
                  style={{
                    padding: '8px 12px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-surface-secondary)',
                    color: 'var(--color-text)',
                    fontSize: '0.78rem',
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  Recalc Days
                </button>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={labelStyle}>O.T Hours</label>
                  <input
                    type="number"
                    step="0.5"
                    value={form.ot_hours}
                    onChange={(e) => setForm({ ...form, ot_hours: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label style={labelStyle}>O.T. Amount (PKR)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.ot_amount}
                    onChange={(e) => setForm({ ...form, ot_amount: e.target.value })}
                    style={inputStyle}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Earned Salary Override (PKR)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={form.calculated_salary}
                    onChange={(e) => setForm({ ...form, calculated_salary: e.target.value })}
                    style={inputStyle}
                  />
                </div>
              </div>
            </div>

            <div
              style={{
                background: 'var(--color-surface-secondary)',
                border: '1px solid var(--color-border)',
                borderRadius: '8px',
                padding: '12px',
                display: 'flex',
                flexDirection: 'column',
                gap: '10px',
              }}
            >
              <div>
                <label style={labelStyle}>Salary (Earned Salary)</label>
                <input type="text" readOnly value={`PKR ${fmtNum(form.calculated_salary)}`} style={readOnlyStyle} />
              </div>
              <div>
                <label style={labelStyle}>Total Addition(s) (Food / Arrears / Bonus)</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.total_additions}
                  onChange={(e) => setForm({ ...form, total_additions: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div style={{ fontSize: '0.84rem', fontWeight: 700, color: '#059669', textAlign: 'right' }}>
                Gross Earnings: PKR {fmtNum(computedTotals.gross)}
              </div>
            </div>
          </div>

          {/* Section 3: Exact 8 Deductions Row + Total Deductions */}
          <div
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: '10px',
              padding: '16px',
            }}
          >
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#dc2626', textTransform: 'uppercase', marginBottom: '10px' }}>
              Deductions Breakdown
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(125px, 1fr))', gap: '10px' }}>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Advance</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.advance_deduction}
                  onChange={(e) => setForm({ ...form, advance_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Penalty</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.penalty_deduction}
                  onChange={(e) => setForm({ ...form, penalty_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Other Ded</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.other_deduction}
                  onChange={(e) => setForm({ ...form, other_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Mess Deduction</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.mess_deduction}
                  onChange={(e) => setForm({ ...form, mess_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>EOBI</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.eobi_deduction}
                  onChange={(e) => setForm({ ...form, eobi_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Admin</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.admin_deduction}
                  onChange={(e) => setForm({ ...form, admin_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Insurance</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.insurance_deduction}
                  onChange={(e) => setForm({ ...form, insurance_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Document Charges</label>
                <input
                  type="number"
                  step="0.01"
                  value={form.document_charges_deduction}
                  onChange={(e) => setForm({ ...form, document_charges_deduction: e.target.value })}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={{ ...labelStyle, color: '#dc2626' }}>Total Deduction(s)</label>
                <input
                  type="text"
                  readOnly
                  value={`PKR ${fmtNum(computedTotals.totalDed)}`}
                  style={{ ...readOnlyStyle, color: '#dc2626', fontWeight: 800 }}
                />
              </div>
            </div>
          </div>

          {/* Section 4: Reason For Discharge + Net Salary + Save */}
          <div
            style={{
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              borderRadius: '10px',
              padding: '16px',
              display: 'grid',
              gridTemplateColumns: '2fr 1fr',
              gap: '16px',
              alignItems: 'center',
            }}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              <div>
                <label style={labelStyle}>Reason For Discharge *</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Resigned / Returned from suspension — all uniform & kit cleared"
                  value={form.reason_for_discharge}
                  onChange={(e) => setForm({ ...form, reason_for_discharge: e.target.value })}
                  style={inputStyle}
                />
              </div>
              {treasuryAccounts.length > 0 && (
                <div>
                  <label style={labelStyle}>Deduct F&amp;F Payment From (Finance Treasury Account)</label>
                  <select
                    value={treasuryAccountId}
                    onChange={(e) => setTreasuryAccountId(e.target.value)}
                    style={inputStyle}
                  >
                    {treasuryAccounts.map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.account_title} ({acc.bank_name || acc.account_type || 'Treasury'})
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <div
              style={{
                padding: '12px 16px',
                borderRadius: '8px',
                background: 'rgba(124, 58, 237, 0.08)',
                border: '1px solid rgba(124, 58, 237, 0.35)',
                textAlign: 'right',
              }}
            >
              <div style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', color: '#7c3aed' }}>
                Net Salary (Payable / Settlement)
              </div>
              <div style={{ fontSize: '1.45rem', fontWeight: 900, color: computedTotals.net >= 0 ? '#7c3aed' : '#dc2626' }}>
                PKR {fmtNum(computedTotals.net)}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px' }}>
            <button
              type="submit"
              disabled={!empMeta || empMeta.blocked_by_salary_hold || empMeta.already_discharged || saving}
              style={{
                padding: '10px 24px',
                borderRadius: '8px',
                border: 'none',
                background: !empMeta || empMeta.blocked_by_salary_hold || empMeta.already_discharged ? '#94a3b8' : '#059669',
                color: '#ffffff',
                fontWeight: 700,
                fontSize: '0.9rem',
                cursor: !empMeta || empMeta.blocked_by_salary_hold || empMeta.already_discharged ? 'not-allowed' : 'pointer',
              }}
            >
              {saving ? 'Saving Settlement...' : 'Save Full & Final & Mark Discharged'}
            </button>
          </div>
        </form>
      )}

      {/* History / Discharged Register */}
      {viewTab === 'HISTORY' && (
        <div
          style={{
            background: 'var(--color-surface)',
            border: '1px solid var(--color-border)',
            borderRadius: '10px',
            overflowX: 'auto',
          }}
        >
          {loadingHistory ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              Loading completed Full &amp; Final settlements...
            </div>
          ) : settlements.length === 0 ? (
            <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
              No Full &amp; Final settlements processed yet.
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
              <thead>
                <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Voucher #</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Employee</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Location</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Discharge Date</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Gross</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Deductions</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Net Salary</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)' }}>Reason</th>
                  <th style={{ padding: '11px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Voucher</th>
                </tr>
              </thead>
              <tbody>
                {settlements.map((s) => (
                  <tr key={s.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                    <td style={{ padding: '11px 14px', fontWeight: 700, color: '#7c3aed' }}>{s.settlement_number}</td>
                    <td style={{ padding: '11px 14px' }}>
                      <div style={{ fontWeight: 700, color: 'var(--color-text)' }}>{s.employee_name}</div>
                      <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                        {s.employee_code} • {s.designation_name}
                      </div>
                    </td>
                    <td style={{ padding: '11px 14px', color: 'var(--color-text)' }}>{s.location_name || '—'}</td>
                    <td style={{ padding: '11px 14px', color: 'var(--color-text)' }}>{s.date_of_discharge}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', color: 'var(--color-text)' }}>Rs {fmtNum(s.gross_salary)}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', color: '#dc2626' }}>Rs {fmtNum(s.total_deductions)}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right', fontWeight: 800, color: '#059669' }}>Rs {fmtNum(s.net_salary)}</td>
                    <td style={{ padding: '11px 14px', color: 'var(--color-text-muted)', maxWidth: '220px' }}>{s.reason_for_discharge}</td>
                    <td style={{ padding: '11px 14px', textAlign: 'right' }}>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', justifyContent: 'flex-end' }}>
                        {s.can_undo && (
                          <button
                            type="button"
                            disabled={undoingId === s.id}
                            onClick={() => handleUndoSettlement(s.id, s.settlement_number, s.employee_name)}
                            title={
                              s.undo_expires_at
                                ? `Undo allowed within 1 day (expires ${new Date(s.undo_expires_at).toLocaleString()})`
                                : 'Undo Full & Final (within 1 day)'
                            }
                            style={{
                              padding: '5px 10px',
                              borderRadius: '5px',
                              border: '1px solid #f59e0b',
                              background: '#fef3c7',
                              color: '#92400e',
                              fontSize: '0.78rem',
                              fontWeight: 700,
                              cursor: undoingId === s.id ? 'wait' : 'pointer',
                              whiteSpace: 'nowrap',
                            }}
                          >
                            <i className="bx bx-undo" style={{ marginRight: '3px' }}></i>
                            {undoingId === s.id ? 'Undoing...' : 'Undo'}
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => setPrintRecord(s)}
                          style={{
                            padding: '5px 10px',
                            borderRadius: '5px',
                            border: '1px solid var(--color-border)',
                            background: 'var(--color-surface)',
                            color: 'var(--color-text)',
                            fontSize: '0.78rem',
                            fontWeight: 600,
                            cursor: 'pointer',
                            whiteSpace: 'nowrap',
                          }}
                        >
                          Print Slip
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Printable Full & Final Voucher Modal (A4 Page Format) */}
      {printRecord && (
        <div
          className="fnf-print-overlay"
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.65)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1150,
            padding: '16px',
          }}
        >
          <style>{`
            @media print {
              @page { size: A4 portrait; margin: 10mm; }
              body * { visibility: hidden !important; }
              .fnf-voucher-sheet, .fnf-voucher-sheet * { visibility: visible !important; }
              .fnf-voucher-sheet {
                position: fixed !important;
                left: 0 !important;
                top: 0 !important;
                width: 100% !important;
                max-width: 100% !important;
                max-height: none !important;
                overflow: visible !important;
                box-shadow: none !important;
                border-radius: 0 !important;
                padding: 8mm 10mm !important;
              }
              .fnf-no-print { display: none !important; }
            }
          `}</style>
          <div
            className="fnf-voucher-sheet"
            style={{
              width: '100%',
              maxWidth: '820px',
              background: '#ffffff',
              color: '#0f172a',
              borderRadius: '10px',
              padding: '24px 28px',
              boxShadow: '0 20px 50px rgba(0,0,0,0.35)',
              maxHeight: '92vh',
              overflowY: 'auto',
              fontSize: '0.84rem',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '2px solid #0f172a', paddingBottom: '10px', marginBottom: '14px' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800 }}>FULL AND FINAL SETTLEMENT VOUCHER</h3>
                <div style={{ fontSize: '0.82rem', color: '#475569' }}>
                  Settlement #: {printRecord.settlement_number} • Date of Discharge: {printRecord.date_of_discharge}
                </div>
              </div>
              <div className="fnf-no-print" style={{ display: 'flex', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => window.print()}
                  style={{ padding: '6px 12px', borderRadius: '5px', border: '1px solid #cbd5e1', background: '#0284c7', color: '#fff', fontWeight: 600, cursor: 'pointer' }}
                >
                  Print
                </button>
                <button
                  type="button"
                  onClick={() => setPrintRecord(null)}
                  style={{ padding: '6px 12px', borderRadius: '5px', border: '1px solid #cbd5e1', background: '#f8fafc', color: '#0f172a', fontWeight: 600, cursor: 'pointer' }}
                >
                  Close
                </button>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px 16px', fontSize: '0.85rem', marginBottom: '14px' }}>
              <div><strong>Employee Code:</strong> {printRecord.employee_code}</div>
              <div><strong>Employee Name:</strong> {printRecord.employee_name}</div>
              <div><strong>Father / Husband:</strong> {printRecord.father_name || '—'}</div>
              <div><strong>CNIC:</strong> {printRecord.cnic_number || '—'}</div>
              <div><strong>Designation:</strong> {printRecord.designation_name || '—'}</div>
              <div><strong>Location:</strong> {printRecord.location_name || '—'}</div>
              <div><strong>Enrollment Date:</strong> {printRecord.enrollment_date || '—'}</div>
              <div><strong>Discharge Status:</strong> DISCHARGED</div>
            </div>

            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem', marginBottom: '14px' }}>
              <thead>
                <tr style={{ background: '#f1f5f9', border: '1px solid #cbd5e1' }}>
                  <th style={{ padding: '7px 10px', textAlign: 'left', border: '1px solid #cbd5e1' }}>Earnings / Additions</th>
                  <th style={{ padding: '7px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>PKR</th>
                  <th style={{ padding: '7px 10px', textAlign: 'left', border: '1px solid #cbd5e1' }}>Deductions</th>
                  <th style={{ padding: '7px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>PKR</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Rate Salary ({printRecord.present_days} Present Days)</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.calculated_salary)}</td>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Advance</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.advance_deduction)}</td>
                </tr>
                <tr>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Overtime ({printRecord.ot_hours} Hrs)</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.ot_amount)}</td>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Penalty / Fine</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.penalty_deduction)}</td>
                </tr>
                <tr>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Total Additions</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.total_additions)}</td>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>Mess / Other Ded</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>
                    {fmtNum(Number(printRecord.mess_deduction || 0) + Number(printRecord.other_deduction || 0))}
                  </td>
                </tr>
                <tr>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}></td>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}></td>
                  <td style={{ padding: '6px 10px', border: '1px solid #cbd5e1' }}>EOBI / Admin / Insurance / Doc</td>
                  <td style={{ padding: '6px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>
                    {fmtNum(
                      Number(printRecord.eobi_deduction || 0) +
                        Number(printRecord.admin_deduction || 0) +
                        Number(printRecord.insurance_deduction || 0) +
                        Number(printRecord.document_charges_deduction || 0)
                    )}
                  </td>
                </tr>
                <tr style={{ fontWeight: 800, background: '#f8fafc' }}>
                  <td style={{ padding: '7px 10px', border: '1px solid #cbd5e1' }}>Total Gross Salary</td>
                  <td style={{ padding: '7px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.gross_salary)}</td>
                  <td style={{ padding: '7px 10px', border: '1px solid #cbd5e1' }}>Total Deductions</td>
                  <td style={{ padding: '7px 10px', textAlign: 'right', border: '1px solid #cbd5e1' }}>{fmtNum(printRecord.total_deductions)}</td>
                </tr>
              </tbody>
            </table>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 14px', background: '#f1f5f9', borderRadius: '6px', marginBottom: '16px', border: '1px solid #cbd5e1' }}>
              <div>
                <strong>Reason For Discharge:</strong> {printRecord.reason_for_discharge}
              </div>
              <div style={{ fontSize: '1.1rem', fontWeight: 900 }}>
                NET SALARY: PKR {fmtNum(printRecord.net_salary)}
              </div>
            </div>

            {/* Departmental Clearance & Approval Certificate (Full A4 Page) */}
            <div style={{ borderTop: '1.5px solid #0f172a', paddingTop: '12px', display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '0.82rem' }}>
              {[
                { num: '1.', title: 'Site / Supervisor Incharge:', desig: '' },
                { num: '2.', title: 'Operation Department:', desig: 'Ops Officer / Asst Ops Officer' },
                { num: '3.', title: 'Store Department:', desig: 'Store Incharge' },
                { num: '4.', title: 'HR Dept:', desig: 'HR Officer' },
                { num: '5.', title: 'Administration Dept:', desig: 'Admin/Office Manager' },
              ].map((dept) => (
                <div key={dept.num} style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                  <div style={{ fontWeight: 800, textDecoration: 'underline' }}>
                    {dept.num}&nbsp;&nbsp;&nbsp;{dept.title}
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', paddingLeft: '18px' }}>
                    <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                      <span>Name:</span>
                      <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '15px' }}></span>
                    </div>
                    <div></div>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', paddingLeft: '18px' }}>
                    <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                      <span>Designation:</span>
                      {dept.desig ? (
                        <span style={{ fontWeight: 600 }}>{dept.desig}</span>
                      ) : (
                        <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '15px' }}></span>
                      )}
                    </div>
                    <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                      <span>Signature:</span>
                      <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '15px' }}></span>
                    </div>
                  </div>
                  <div style={{ marginLeft: '18px', border: '1px solid #475569', padding: '5px 8px', minHeight: '26px' }}>
                    Remarks:
                  </div>
                </div>
              ))}

              {/* MD / COO / Account Sign-off Lines */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '10px', paddingTop: '6px' }}>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '20px' }}>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <strong style={{ minWidth: '64px' }}>MD:</strong>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <span>Remarks:</span>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '20px' }}>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <strong style={{ minWidth: '64px', letterSpacing: '1.5px' }}>COO</strong>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <span>Remarks</span>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: '20px' }}>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <strong style={{ minWidth: '64px' }}>Account</strong>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: '6px' }}>
                    <span>Remarks</span>
                    <span style={{ flex: 1, borderBottom: '1px solid #0f172a', minHeight: '16px' }}></span>
                  </div>
                </div>
              </div>

              {/* Note & Employee Signature */}
              <div style={{ marginTop: '10px', fontSize: '0.78rem', lineHeight: 1.45 }}>
                <div style={{ fontWeight: 800, marginBottom: '4px' }}>Note: -</div>
                <ul style={{ margin: 0, paddingLeft: '18px' }}>
                  <li>This certificate is required to be processed from the date of discharge of the employee.</li>
                  <li>Departmental Head is only authorized to give certificate.</li>
                  <li>Settlement will have to be made to the leaver only after obtaining this certificate duly approved by all concerned.</li>
                </ul>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '28px', paddingBottom: '6px' }}>
                <div style={{ width: '210px', textAlign: 'center' }}>
                  <div style={{ borderBottom: '1px solid #0f172a', marginBottom: '4px', minHeight: '22px' }}></div>
                  <div style={{ fontWeight: 800 }}>Signature of Employee</div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
