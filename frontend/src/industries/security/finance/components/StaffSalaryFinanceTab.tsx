import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '../../../../modules/hr/api';
import { Button } from '../../../../components/ui/Button';
import { useToastStore } from '../../../../stores/toastStore';
import type { BankAccount } from '../api';
import { fetchBankAccounts } from '../api';

interface StaffSheetSummary {
  id: string;
  sheet_number: string;
  month: string;
  title: string;
  days_in_month: number;
  status: string;
  prepared_by_name: string;
  total_employees: number;
  total_gross_payable: number;
  total_deductions: number;
  total_net_payable: number;
  total_paid: number;
  lines?: StaffSheetLine[];
}

interface StaffSheetLine {
  id: string;
  serial_no: number;
  employee_id: string;
  employee_code: string;
  employee_name: string;
  designation_name: string;
  basic_salary: number;
  house_rent_allowance: number;
  conveyance_allowance: number;
  maintenance_allowance: number;
  disturbance_allowance: number;
  total_days: number;
  paid_days: number;
  arrears_amount: number;
  overtime_payable: number;
  finance_additions: number;
  gross_salary_payable: number;
  advance_amount: number;
  income_tax: number;
  eobi_amount: number;
  mess_deduction: number;
  finance_deductions: number;
  total_deduction: number;
  net_salary_payable: number;
  mode_of_payment: string;
  bank_account_number: string;
  payment_status: 'UNPAID' | 'PARTIAL' | 'PAID';
  paid_amount: number;
  held_amount: number;
  remaining_payable: number;
  is_on_hold: boolean;
  hold_reason: string;
  payment_reference: string;
}

export const StaffSalaryFinanceTab: React.FC = () => {
  const [sheets, setSheets] = useState<StaffSheetSummary[]>([]);
  const [activeSheet, setActiveSheet] = useState<StaffSheetSummary | null>(null);
  const [bankAccounts, setBankAccounts] = useState<BankAccount[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [selectedIds, setSelectedIds] = useState<Record<string, boolean>>({});
  const [savingLineId, setSavingLineId] = useState<string | null>(null);

  // Pay Modal
  const [payModalOpen, setPayModalOpen] = useState(false);
  const [treasuryId, setTreasuryId] = useState('');
  const [payDate, setPayDate] = useState(() => new Date().toISOString().split('T')[0]);
  const [payRef, setPayRef] = useState('');
  const [payNotes, setPayNotes] = useState('');
  const [payMode, setPayMode] = useState<'FULL' | 'PARTIAL'>('FULL');
  const [payAmountInput, setPayAmountInput] = useState('');
  const [holdRemaining, setHoldRemaining] = useState(true);
  const [holdReasonInput, setHoldReasonInput] = useState('Partial Hold by Finance');
  const [paying, setPaying] = useState(false);

  const loadSheetDetail = useCallback(async (sheetId: string) => {
    try {
      const res = await apiClient.get(`/api/finance/staff-salary-sheets/${sheetId}/`);
      setActiveSheet(res.data);
      setSelectedIds({});
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to load Staff Salary Sheet detail.');
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [sheetsRes, banks] = await Promise.all([
        apiClient.get('/api/finance/staff-salary-sheets/'),
        fetchBankAccounts().catch(() => []),
      ]);
      const list: StaffSheetSummary[] = Array.isArray(sheetsRes.data) ? sheetsRes.data : [];
      setSheets(list);
      const activeBanks = (banks || []).filter((b: BankAccount) => b.is_active);
      const usable = activeBanks.length > 0 ? activeBanks : banks || [];
      setBankAccounts(usable);
      if (usable.length > 0 && !treasuryId) setTreasuryId(usable[0].id);

      if (list.length > 0) {
        const targetId = activeSheet && list.some((s) => s.id === activeSheet.id) ? activeSheet.id : list[0].id;
        await loadSheetDetail(targetId);
      } else {
        setActiveSheet(null);
      }
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to load Staff Salary Sheets.');
    } finally {
      setLoading(false);
    }
  }, [activeSheet?.id, treasuryId, loadSheetDetail]);

  useEffect(() => {
    loadAll();
  }, []);

  const handleAdjustLine = async (ln: StaffSheetLine, additions: number, deductions: number) => {
    setSavingLineId(ln.id);
    try {
      const res = await apiClient.post('/api/finance/staff-salary-sheets/finance-adjust-line/', {
        line_id: ln.id,
        finance_additions: additions,
        finance_deductions: deductions,
      });
      setActiveSheet(res.data);
      useToastStore.getState().success(`Updated additions/deductions for ${ln.employee_name}.`);
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to adjust line.');
    } finally {
      setSavingLineId(null);
    }
  };

  const handleToggleHold = async (ln: StaffSheetLine) => {
    let reason = '';
    if (!ln.is_on_hold) {
      const input = window.prompt(`Hold ${ln.employee_name}'s salary?\nReason (optional):`, 'Finance Review Hold');
      if (input === null) return;
      reason = input;
    } else {
      if (!window.confirm(`Unhold salary for ${ln.employee_name}?`)) return;
    }
    setSavingLineId(ln.id);
    try {
      const res = await apiClient.post('/api/finance/staff-salary-sheets/toggle-hold-line/', {
        line_id: ln.id,
        reason,
      });
      if (res.data?.sheet) setActiveSheet(res.data.sheet);
      useToastStore.getState().success(res.data?.is_on_hold ? 'Salary placed ON HOLD.' : 'Salary UNHELD.');
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update hold.');
    } finally {
      setSavingLineId(null);
    }
  };

  const lines = activeSheet?.lines || [];
  const filteredLines = lines.filter((ln) => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      ln.employee_name.toLowerCase().includes(q) ||
      ln.employee_code.toLowerCase().includes(q) ||
      ln.designation_name.toLowerCase().includes(q)
    );
  });

  const selectedPayable = lines.filter(
    (ln) => selectedIds[ln.id] && ln.payment_status !== 'PAID' && !ln.is_on_hold && ln.remaining_payable > 0
  );

  const openPayModal = (targetLines: StaffSheetLine[]) => {
    if (targetLines.length === 0) return;
    const map: Record<string, boolean> = {};
    targetLines.forEach((l) => (map[l.id] = true));
    setSelectedIds(map);
    setPayMode('FULL');
    if (targetLines.length === 1) {
      setPayAmountInput(String(targetLines[0].remaining_payable));
      setHoldRemaining(true);
      setHoldReasonInput('Partial Hold by Finance');
    }
    setPayModalOpen(true);
  };

  const handleConfirmPay = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSheet) return;
    const ids = selectedPayable.map((l) => l.id);
    if (ids.length === 0) return;
    const payload: Record<string, any> = {
      line_ids: ids,
      treasury_account_id: treasuryId || undefined,
      payment_date: payDate,
      payment_reference: payRef,
      notes: payNotes,
    };
    if (selectedPayable.length === 1 && payMode === 'PARTIAL') {
      const pAmt = Number(payAmountInput || 0);
      const maxRem = selectedPayable[0].remaining_payable;
      if (pAmt <= 0 || pAmt > maxRem) {
        useToastStore.getState().error(`Pay Amount must be between 1 and PKR ${maxRem}.`);
        return;
      }
      payload.pay_amount = pAmt;
      payload.hold_remaining = holdRemaining;
      payload.hold_reason = holdReasonInput;
    }
    setPaying(true);
    try {
      const res = await apiClient.post(`/api/finance/staff-salary-sheets/${activeSheet.id}/pay/`, payload);
      useToastStore.getState().success(res.data?.message || 'Staff salary disbursed.');
      setPayModalOpen(false);
      setPayRef('');
      setPayNotes('');
      await loadAll();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Disbursement failed.');
    } finally {
      setPaying(false);
    }
  };

  const fmt = (n: number) => Math.round(Number(n || 0)).toLocaleString();

  if (loading) {
    return <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>Loading HR-finalized Staff Salary Sheets...</div>;
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', background: 'var(--color-surface)', padding: '14px 18px', borderRadius: '10px', border: '1px solid var(--color-border)' }}>
        <div>
          <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 700 }}>Indirect Staff Salary (From HR)</h3>
          <div style={{ fontSize: '0.82rem', color: 'var(--color-text-muted)' }}>
            Finalized monthly Indirect Staff Salary Sheets sent from HR. Add Finance Additions/Deductions, Hold/Unhold, or Pay Full / Partial.
          </div>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
          {sheets.length > 0 && (
            <select
              value={activeSheet?.id || ''}
              onChange={(e) => loadSheetDetail(e.target.value)}
              style={{ padding: '7px 12px', borderRadius: '6px', border: '1px solid var(--color-border)', fontWeight: 600 }}
            >
              {sheets.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.month} — {s.sheet_number} ({s.status})
                </option>
              ))}
            </select>
          )}
          <input
            type="text"
            placeholder="Search staff..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)' }}
          />
          {selectedPayable.length > 0 && (
            <Button variant="primary" size="sm" onClick={() => openPayModal(selectedPayable)}>
              Pay Selected ({selectedPayable.length})
            </Button>
          )}
        </div>
      </div>

      {!activeSheet ? (
        <div style={{ padding: '48px', textAlign: 'center', background: 'var(--color-surface)', borderRadius: '10px', border: '1px solid var(--color-border)', color: 'var(--color-text-muted)' }}>
          No finalized Indirect Staff Salary Sheets sent from HR yet. Ask HR to finalize a month in <strong>Guards &amp; Staff → Staff Salary Sheet (Indirect)</strong>.
        </div>
      ) : (
        <div style={{ background: 'var(--color-surface)', borderRadius: '10px', border: '1px solid var(--color-border)', overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                <th style={{ padding: '10px 8px', textAlign: 'center' }}>Sel</th>
                <th style={{ padding: '10px 10px' }}>Staff</th>
                <th style={{ padding: '10px 8px', textAlign: 'center' }}>Days</th>
                <th style={{ padding: '10px 8px', textAlign: 'right' }}>Earned + OT + Arr</th>
                <th style={{ padding: '10px 8px', textAlign: 'right' }}>Fin. Add (+)</th>
                <th style={{ padding: '10px 8px', textAlign: 'right' }}>HR Ded (Adv/Tax/EOBI/Mess)</th>
                <th style={{ padding: '10px 8px', textAlign: 'right' }}>Fin. Ded (-)</th>
                <th style={{ padding: '10px 8px', textAlign: 'right' }}>Net Payable</th>
                <th style={{ padding: '10px 8px' }}>Mode / Acct</th>
                <th style={{ padding: '10px 8px' }}>Status</th>
                <th style={{ padding: '10px 10px', textAlign: 'right' }}>Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredLines.map((ln) => {
                const isPaid = ln.payment_status === 'PAID';
                const canSel = !isPaid && !ln.is_on_hold && ln.remaining_payable > 0;
                const earnedBase = ln.basic_salary + ln.house_rent_allowance + ln.conveyance_allowance + ln.maintenance_allowance + ln.disturbance_allowance;
                const hrDed = ln.advance_amount + ln.income_tax + ln.eobi_amount + ln.mess_deduction;
                return (
                  <tr key={ln.id} style={{ borderBottom: '1px solid var(--color-border)', background: ln.is_on_hold ? 'rgba(220,38,38,0.04)' : undefined }}>
                    <td style={{ padding: '8px', textAlign: 'center' }}>
                      {canSel && (
                        <input
                          type="checkbox"
                          checked={!!selectedIds[ln.id]}
                          onChange={() => setSelectedIds((p) => ({ ...p, [ln.id]: !p[ln.id] }))}
                        />
                      )}
                    </td>
                    <td style={{ padding: '8px 10px' }}>
                      <div style={{ fontWeight: 700 }}>{ln.employee_name}</div>
                      <div style={{ fontSize: '0.73rem', color: 'var(--color-text-muted)' }}>
                        {ln.employee_code} {ln.designation_name ? `• ${ln.designation_name}` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '8px', textAlign: 'center', fontWeight: 600 }}>
                      {ln.paid_days} / {ln.total_days}
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right' }}>
                      <div style={{ fontWeight: 600 }}>PKR {fmt(earnedBase + ln.arrears_amount + ln.overtime_payable)}</div>
                      <div style={{ fontSize: '0.7rem', color: 'var(--color-text-muted)' }}>
                        Pkg: {fmt(earnedBase)}
                        {ln.arrears_amount > 0 ? ` • Arr: ${fmt(ln.arrears_amount)}` : ''}
                        {ln.overtime_payable > 0 ? ` • OT: ${fmt(ln.overtime_payable)}` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right' }}>
                      <input
                        type="number"
                        disabled={isPaid || savingLineId === ln.id}
                        defaultValue={ln.finance_additions}
                        onBlur={(e) => {
                          const v = Number(e.target.value || 0);
                          if (v !== ln.finance_additions) handleAdjustLine(ln, v, ln.finance_deductions);
                        }}
                        style={{ width: '72px', padding: '3px 6px', textAlign: 'right', borderRadius: '5px', border: '1px solid var(--color-border)' }}
                      />
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right', color: '#dc2626' }}>
                      <div>PKR {fmt(hrDed)}</div>
                      <div style={{ fontSize: '0.69rem', color: '#b45309' }}>
                        {ln.advance_amount > 0 ? `Adv:${fmt(ln.advance_amount)} ` : ''}
                        {ln.income_tax > 0 ? `Tax:${fmt(ln.income_tax)} ` : ''}
                        {ln.eobi_amount > 0 ? `EOBI:${fmt(ln.eobi_amount)} ` : ''}
                        {ln.mess_deduction > 0 ? `Mess:${fmt(ln.mess_deduction)}` : ''}
                      </div>
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right' }}>
                      <input
                        type="number"
                        disabled={isPaid || savingLineId === ln.id}
                        defaultValue={ln.finance_deductions}
                        onBlur={(e) => {
                          const v = Number(e.target.value || 0);
                          if (v !== ln.finance_deductions) handleAdjustLine(ln, ln.finance_additions, v);
                        }}
                        style={{ width: '72px', padding: '3px 6px', textAlign: 'right', borderRadius: '5px', border: '1px solid var(--color-border)' }}
                      />
                    </td>
                    <td style={{ padding: '8px', textAlign: 'right', fontWeight: 800, color: isPaid ? '#16a34a' : 'var(--color-text)' }}>
                      <div>PKR {fmt(isPaid ? ln.net_salary_payable : ln.remaining_payable)}</div>
                      {ln.paid_amount > 0 && !isPaid && (
                        <div style={{ fontSize: '0.7rem', color: '#047857' }}>Paid: {fmt(ln.paid_amount)}</div>
                      )}
                    </td>
                    <td style={{ padding: '8px' }}>
                      <div style={{ fontWeight: 600 }}>{ln.mode_of_payment || '-'}</div>
                      <div style={{ fontSize: '0.7rem', fontFamily: 'monospace', color: 'var(--color-text-muted)' }}>{ln.bank_account_number || ''}</div>
                    </td>
                    <td style={{ padding: '8px' }}>
                      <span style={{
                        padding: '2px 8px',
                        borderRadius: '99px',
                        fontSize: '0.7rem',
                        fontWeight: 700,
                        background: isPaid ? '#dcfce7' : ln.is_on_hold ? '#fee2e2' : ln.payment_status === 'PARTIAL' ? '#fef3c7' : '#e0f2fe',
                        color: isPaid ? '#15803d' : ln.is_on_hold ? '#b91c1c' : ln.payment_status === 'PARTIAL' ? '#b45309' : '#0369a1',
                      }}>
                        {isPaid ? 'PAID' : ln.is_on_hold ? 'ON HOLD' : ln.payment_status === 'PARTIAL' ? 'PARTIAL' : 'UNPAID'}
                      </span>
                      {ln.is_on_hold && ln.held_amount > 0 && (
                        <div style={{ fontSize: '0.69rem', color: '#dc2626', fontWeight: 600 }}>Held: PKR {fmt(ln.held_amount)}</div>
                      )}
                    </td>
                    <td style={{ padding: '8px 10px', textAlign: 'right' }}>
                      {!isPaid ? (
                        <div style={{ display: 'inline-flex', gap: '6px' }}>
                          <button
                            type="button"
                            disabled={savingLineId === ln.id}
                            onClick={() => handleToggleHold(ln)}
                            style={{
                              padding: '4px 9px',
                              borderRadius: '5px',
                              border: `1px solid ${ln.is_on_hold ? '#16a34a' : '#dc2626'}`,
                              background: 'transparent',
                              color: ln.is_on_hold ? '#16a34a' : '#dc2626',
                              fontSize: '0.75rem',
                              fontWeight: 600,
                              cursor: 'pointer',
                            }}
                          >
                            {ln.is_on_hold ? 'Unhold' : 'Hold'}
                          </button>
                          {!ln.is_on_hold && ln.remaining_payable > 0 && (
                            <button
                              type="button"
                              onClick={() => openPayModal([ln])}
                              style={{
                                padding: '4px 10px',
                                borderRadius: '5px',
                                border: 'none',
                                background: '#16a34a',
                                color: '#fff',
                                fontSize: '0.75rem',
                                fontWeight: 600,
                                cursor: 'pointer',
                              }}
                            >
                              Pay
                            </button>
                          )}
                        </div>
                      ) : (
                        <span style={{ fontSize: '0.74rem', color: '#16a34a', fontWeight: 600 }}>Disbursed</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {payModalOpen && activeSheet && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(15, 23, 42, 0.65)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1050, padding: '16px' }}>
          <div style={{ background: 'var(--color-surface)', borderRadius: '12px', border: '1px solid var(--color-border)', width: '100%', maxWidth: '470px', padding: '20px' }}>
            <h3 style={{ margin: '0 0 12px 0', fontSize: '16px', fontWeight: 800 }}>Disburse Staff Salary ({activeSheet.sheet_number})</h3>
            <form onSubmit={handleConfirmPay} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(2, 132, 199, 0.08)', color: '#0369a1', fontWeight: 600, fontSize: '13px' }}>
                {selectedPayable.length === 1
                  ? `${selectedPayable[0].employee_name} — Remaining: PKR ${fmt(selectedPayable[0].remaining_payable)}`
                  : `${selectedPayable.length} Staff Selected — Total: PKR ${fmt(selectedPayable.reduce((a, b) => a + b.remaining_payable, 0))}`}
              </div>

              {selectedPayable.length === 1 && (
                <div style={{ padding: '10px', borderRadius: '8px', border: '1px solid var(--color-border)', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontSize: '12px', fontWeight: 700 }}>Disbursement Split</span>
                    <div style={{ display: 'inline-flex', gap: '4px' }}>
                      <button type="button" onClick={() => setPayMode('FULL')} style={{ padding: '3px 8px', borderRadius: '4px', border: '1px solid var(--color-border)', background: payMode === 'FULL' ? '#0284c7' : 'transparent', color: payMode === 'FULL' ? '#fff' : 'inherit', fontSize: '11px', fontWeight: 600, cursor: 'pointer' }}>Full Pay</button>
                      <button type="button" onClick={() => setPayMode('PARTIAL')} style={{ padding: '3px 8px', borderRadius: '4px', border: '1px solid var(--color-border)', background: payMode === 'PARTIAL' ? '#d97706' : 'transparent', color: payMode === 'PARTIAL' ? '#fff' : 'inherit', fontSize: '11px', fontWeight: 600, cursor: 'pointer' }}>Partial Pay + Hold</button>
                    </div>
                  </div>
                  {payMode === 'PARTIAL' && (
                    <>
                      <div>
                        <label style={{ fontSize: '11.5px', fontWeight: 600, display: 'block', marginBottom: '3px' }}>Amount to Pay Now (Max PKR {fmt(selectedPayable[0].remaining_payable)})</label>
                        <input type="number" step="1" min="1" max={selectedPayable[0].remaining_payable} value={payAmountInput} onChange={(e) => setPayAmountInput(e.target.value)} required style={{ width: '100%', padding: '7px 9px', borderRadius: '6px', border: '1px solid var(--color-border)' }} />
                      </div>
                      <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}>
                        <input type="checkbox" checked={holdRemaining} onChange={(e) => setHoldRemaining(e.target.checked)} />
                        Place remaining balance (PKR {fmt(Math.max(0, selectedPayable[0].remaining_payable - Number(payAmountInput || 0)))}) ON HOLD
                      </label>
                      {holdRemaining && (
                        <input type="text" value={holdReasonInput} onChange={(e) => setHoldReasonInput(e.target.value)} placeholder="Hold reason..." style={{ width: '100%', padding: '7px 9px', borderRadius: '6px', border: '1px solid var(--color-border)', fontSize: '12px' }} />
                      )}
                    </>
                  )}
                </div>
              )}

              <div>
                <label style={{ fontSize: '12px', fontWeight: 600, display: 'block', marginBottom: '4px' }}>Treasury Bank / Cash Account</label>
                <select value={treasuryId} onChange={(e) => setTreasuryId(e.target.value)} required style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                  {bankAccounts.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.account_title} ({b.bank_name || b.account_type}) — Bal: PKR {Number(b.current_balance || 0).toLocaleString()}
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                <div>
                  <label style={{ fontSize: '12px', fontWeight: 600, display: 'block', marginBottom: '4px' }}>Payment Date</label>
                  <input type="date" value={payDate} onChange={(e) => setPayDate(e.target.value)} required style={{ width: '100%', padding: '7px 9px', borderRadius: '6px', border: '1px solid var(--color-border)' }} />
                </div>
                <div>
                  <label style={{ fontSize: '12px', fontWeight: 600, display: 'block', marginBottom: '4px' }}>Reference #</label>
                  <input type="text" value={payRef} onChange={(e) => setPayRef(e.target.value)} placeholder="Optional" style={{ width: '100%', padding: '7px 9px', borderRadius: '6px', border: '1px solid var(--color-border)' }} />
                </div>
              </div>

              <div>
                <label style={{ fontSize: '12px', fontWeight: 600, display: 'block', marginBottom: '4px' }}>Notes</label>
                <input type="text" value={payNotes} onChange={(e) => setPayNotes(e.target.value)} style={{ width: '100%', padding: '7px 9px', borderRadius: '6px', border: '1px solid var(--color-border)' }} />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
                <Button type="button" variant="secondary" onClick={() => setPayModalOpen(false)} disabled={paying}>Cancel</Button>
                <Button type="submit" variant="primary" loading={paying}>Confirm &amp; Pay</Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
