import React, { useEffect, useMemo, useState } from 'react';
import { Button } from '../../../../components/ui/Button';
import { useToastStore } from '../../../../stores/toastStore';
import type {
  BankAccount,
  FinancePaymentMode,
  LiveSalarySheetResponse,
  LiveSalarySheetRow,
  SalarySheetItem,
  SalarySheetLineItem,
} from '../api';
import {
  clearSalaryCustomDateRange,
  deleteSalarySheet,
  fetchBankAccounts,
  fetchFinancePaymentModes,
  fetchLiveSalarySheet,
  fetchSalarySheetDetail,
  fetchSalarySheets,
  makeSalarySheet,
  paySalarySheetLines,
  resolveLocationPayBreakdown,
  setSalaryCustomDateRange,
  toggleSalaryLineHold,
  updateSalaryDraftLine,
  updateSalarySheet,
} from '../api';
import { PaymentModesModal } from './PaymentModesModal';
import { SalarySheetPrintModal } from './SalarySheetPrintModal';

const fmtInt = (val: number | string | undefined | null) =>
  Math.round(Number(val || 0)).toLocaleString('en-PK');

const fmtPkr = (val: number | string | undefined | null) =>
  `Rs ${Math.round(Number(val || 0)).toLocaleString('en-PK')}`;

const renderLocationPayBreakdown = (
  summary: SalarySheetLineItem['locations_summary'] | undefined | null,
  proratedSalary: number | string | undefined | null,
  overtimePayable: number | string | undefined | null
) => {
  const { items, otherOtAmount, isEstimated } = resolveLocationPayBreakdown(
    summary,
    proratedSalary,
    overtimePayable
  );
  if (items.length === 0) {
    return <span style={{ color: 'var(--color-text-muted)' }}>—</span>;
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
      {items.map((loc, idx) => {
        const parts: string[] = [];
        if (loc.regular_shifts > 0 || loc.regular_amount > 0) {
          parts.push(`${loc.regular_shifts}D: ${fmtInt(loc.regular_amount)}`);
        }
        if (loc.ot_shifts > 0 || loc.ot_amount > 0) {
          parts.push(`${loc.ot_shifts}OT: ${fmtInt(loc.ot_amount)}`);
        }
        return (
          <div
            key={idx}
            style={{
              fontSize: '10.5px',
              lineHeight: 1.3,
              paddingBottom: idx < items.length - 1 ? '2px' : 0,
              borderBottom: idx < items.length - 1 ? '1px dashed var(--color-border)' : 'none',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: '8px', alignItems: 'baseline' }}>
              <strong style={{ fontWeight: 700, color: 'var(--color-text)' }}>{loc.site_name}</strong>
              <strong style={{ color: '#0369a1', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
                {fmtInt(loc.total_amount)}
              </strong>
            </div>
            {parts.length > 0 && (
              <div style={{ fontSize: '9.5px', color: 'var(--color-text-muted)', fontVariantNumeric: 'tabular-nums' }}>
                {parts.join(' • ')}
              </div>
            )}
          </div>
        );
      })}
      {otherOtAmount > 0 && (
        <div style={{ fontSize: '9.5px', color: '#7c3aed', display: 'flex', justifyContent: 'space-between', gap: '8px', paddingTop: '2px', borderTop: '1px dashed var(--color-border)' }}>
          <span>Other OT / Add.</span>
          <strong style={{ fontVariantNumeric: 'tabular-nums' }}>+{fmtInt(otherOtAmount)}</strong>
        </div>
      )}
      {isEstimated && (
        <div style={{ fontSize: '9px', color: '#b45309', fontStyle: 'italic' }}>
          Shift-based est. (Sync sheet for exact)
        </div>
      )}
    </div>
  );
};

interface SalarySheetWorkspaceProps {
  onOpenGlMappings?: () => void;
  onSheetChanged?: () => void;
}

export const SalarySheetWorkspace: React.FC<SalarySheetWorkspaceProps> = ({
  onOpenGlMappings,
  onSheetChanged,
}) => {
  const [viewMode, setViewMode] = useState<'BUILDER' | 'SHEETS'>('BUILDER');
  const [selectedMonth, setSelectedMonth] = useState<string>('AUTO');
  const [searchQuery, setSearchQuery] = useState('');
  const [liveData, setLiveData] = useState<LiveSalarySheetResponse | null>(null);
  const [rows, setRows] = useState<LiveSalarySheetRow[]>([]);
  const [loadingLive, setLoadingLive] = useState(false);
  const [creatingSheet, setCreatingSheet] = useState(false);
  const [updatingSheet, setUpdatingSheet] = useState(false);

  // Builder Multi-Select & Custom Attendance Date Range Modal State
  const [selectedBuilderEmpIds, setSelectedBuilderEmpIds] = useState<string[]>([]);
  const [showDateRangeModal, setShowDateRangeModal] = useState(false);
  const [customStartDate, setCustomStartDate] = useState('');
  const [customEndDate, setCustomEndDate] = useState('');
  const [savingDateRange, setSavingDateRange] = useState(false);
  const [dateRangeError, setDateRangeError] = useState<string | null>(null);

  const [paymentModes, setPaymentModes] = useState<FinancePaymentMode[]>([]);
  const [showPaymentModesModal, setShowPaymentModesModal] = useState(false);

  // Generated Sheets List & Detail Viewer
  const [sheets, setSheets] = useState<SalarySheetItem[]>([]);
  const [loadingSheets, setLoadingSheets] = useState(false);
  const [activeSheet, setActiveSheet] = useState<SalarySheetItem | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [sheetSearch, setSheetSearch] = useState('');
  const [selectedLineIds, setSelectedLineIds] = useState<Record<string, boolean>>({});
  const [printSheet, setPrintSheet] = useState<SalarySheetItem | null>(null);

  // Pay Modal State
  const [showPayModal, setShowPayModal] = useState(false);
  const [bankAccounts, setBankAccounts] = useState<BankAccount[]>([]);
  const [treasuryAccountId, setTreasuryAccountId] = useState('');
  const [paymentDate, setPaymentDate] = useState(() => new Date().toISOString().split('T')[0]);
  const [paymentReference, setPaymentReference] = useState('');
  const [payNotes, setPayNotes] = useState('');
  const [sheetPaySplitMode, setSheetPaySplitMode] = useState<'FULL' | 'PARTIAL'>('FULL');
  const [sheetPayDays, setSheetPayDays] = useState('');
  const [sheetHoldDays, setSheetHoldDays] = useState('0');
  const [sheetHoldReason, setSheetHoldReason] = useState('Partial Days Hold');
  const [sheetDedSwitches, setSheetDedSwitches] = useState<{
    eobi_deduction_enabled: boolean;
    admin_charges_deduction_enabled: boolean;
    insurance_deduction_enabled: boolean;
  }>({
    eobi_deduction_enabled: true,
    admin_charges_deduction_enabled: true,
    insurance_deduction_enabled: true,
  });
  const [paying, setPaying] = useState(false);

  const loadLivePreview = async (monthParam?: string) => {
    setLoadingLive(true);
    try {
      const m = monthParam ?? selectedMonth;
      const data = await fetchLiveSalarySheet(m === 'AUTO' ? undefined : m);
      setLiveData(data);
      setRows(data.rows || []);
      if (m === 'AUTO' && data.month) {
        setSelectedMonth(data.month);
      }
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to load live salary sheet.');
    } finally {
      setLoadingLive(false);
    }
  };

  const loadSheetsList = async () => {
    setLoadingSheets(true);
    try {
      const list = await fetchSalarySheets();
      setSheets(list);
    } catch (err: any) {
      useToastStore.getState().error('Failed to load generated salary sheets.');
    } finally {
      setLoadingSheets(false);
    }
  };

  const loadModesAndBanks = async () => {
    try {
      const [mList, bList] = await Promise.all([
        fetchFinancePaymentModes(),
        fetchBankAccounts(),
      ]);
      setPaymentModes(mList);
      setBankAccounts(bList);
      if (bList.length > 0 && !treasuryAccountId) {
        setTreasuryAccountId(bList[0].id);
      }
    } catch {
      // non-blocking
    }
  };

  useEffect(() => {
    loadLivePreview('AUTO');
    loadSheetsList();
    loadModesAndBanks();
  }, []);

  const handleMonthChange = (newMonth: string) => {
    setSelectedMonth(newMonth);
    setSelectedBuilderEmpIds([]);
    loadLivePreview(newMonth);
  };

  const getPrevMonth21To20Range = (ym: string): { start: string; end: string } => {
    const parts = (ym || '').split('-');
    if (parts.length !== 2) return { start: '', end: '' };
    const yr = Number(parts[0]);
    const mo = Number(parts[1]);
    if (!Number.isFinite(yr) || !Number.isFinite(mo) || mo < 1 || mo > 12) return { start: '', end: '' };
    const prevYr = mo === 1 ? yr - 1 : yr;
    const prevMo = mo === 1 ? 12 : mo - 1;
    return {
      start: `${String(prevYr).padStart(4, '0')}-${String(prevMo).padStart(2, '0')}-21`,
      end: `${String(yr).padStart(4, '0')}-${String(mo).padStart(2, '0')}-20`,
    };
  };

  const formatShortRangeDate = (iso?: string | null) => {
    if (!iso || !iso.includes('-')) return '';
    const [y, m, d] = iso.split('-');
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return `${Number(d)} ${months[Number(m) - 1] || m} ${y.slice(-2)}`;
  };

  const openCustomDateRangeModal = () => {
    if (!liveData) return;
    if (selectedBuilderEmpIds.length === 0) {
      useToastStore.getState().info('Please select one or more guards first.');
      return;
    }
    const selectedRows = rows.filter((r) => selectedBuilderEmpIds.includes(r.employee_id));
    const existingCustom = selectedRows.find((r) => r.has_custom_date_range && r.custom_period_start && r.custom_period_end);
    if (existingCustom && existingCustom.custom_period_start && existingCustom.custom_period_end) {
      setCustomStartDate(existingCustom.custom_period_start);
      setCustomEndDate(existingCustom.custom_period_end);
    } else {
      const preset = getPrevMonth21To20Range(liveData.month);
      setCustomStartDate(preset.start || liveData.period_start);
      setCustomEndDate(preset.end || liveData.period_end);
    }
    setDateRangeError(null);
    setShowDateRangeModal(true);
  };

  const handleApplyCustomDateRange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!liveData || selectedBuilderEmpIds.length === 0) return;
    setDateRangeError(null);
    if (!customStartDate || !customEndDate) {
      setDateRangeError('Please select both Start Date and End Date.');
      useToastStore.getState().error('Please select both Start Date and End Date.');
      return;
    }
    if (customEndDate < customStartDate) {
      setDateRangeError('End Date cannot be earlier than Start Date.');
      useToastStore.getState().error('End Date cannot be earlier than Start Date.');
      return;
    }
    setSavingDateRange(true);
    try {
      const res = await setSalaryCustomDateRange({
        month: liveData.month,
        employee_ids: selectedBuilderEmpIds,
        period_start: customStartDate,
        period_end: customEndDate,
      });
      useToastStore.getState().success(
        `Applied ${res.period_start} to ${res.period_end} (${res.days_in_range} days) for ${res.updated_count} guard(s).`
        + (res.skipped_paid_count > 0 ? ` (${res.skipped_paid_count} already PAID skipped)` : '')
      );
      setDateRangeError(null);
      setShowDateRangeModal(false);
      await loadLivePreview(liveData.month);
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Failed to apply custom date range.';
      setDateRangeError(msg);
      useToastStore.getState().error(msg);
    } finally {
      setSavingDateRange(false);
    }
  };

  const handleResetSelectedDateRanges = async () => {
    if (!liveData || selectedBuilderEmpIds.length === 0) return;
    setSavingDateRange(true);
    try {
      const res = await clearSalaryCustomDateRange({
        month: liveData.month,
        employee_ids: selectedBuilderEmpIds,
      });
      useToastStore.getState().success(
        `Reset ${res.cleared_count} guard(s) back to default full month (${liveData.month}).`
        + (res.skipped_paid_count > 0 ? ` (${res.skipped_paid_count} already PAID skipped)` : '')
      );
      setShowDateRangeModal(false);
      setSelectedBuilderEmpIds([]);
      await loadLivePreview(liveData.month);
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to reset date ranges.');
    } finally {
      setSavingDateRange(false);
    }
  };

  // Recomputes row client-side immediately on fine edit so totals are instant
  const recomputeRow = (r: LiveSalarySheetRow, patch: Partial<LiveSalarySheetRow>): LiveSalarySheetRow => {
    const crm = liveData?.crm_rules;
    const updated: LiveSalarySheetRow = { ...r, ...patch };
    const foodAmt = Number(updated.food_allowance) || 0;
    const totalSalary = Math.round(updated.basic_salary + foodAmt);

    let prorated = 0;
    if (updated.paid_shifts > 0) {
      if (updated.paid_shifts === updated.total_shifts) {
        prorated = totalSalary;
      } else {
        prorated = Math.round((totalSalary / updated.total_shifts) * updated.paid_shifts);
      }
    }
    const gross = Math.round(prorated + updated.overtime_payable);

    // Recompute toggleable deductions (EOBI / Admin / Insurance)
    const eobiAmt =
      updated.eobi_enabled && updated.paid_shifts > 0
        ? (updated.eobi_potential_amount && updated.eobi_potential_amount > 0
            ? Math.round(updated.eobi_potential_amount)
            : (r.eobi_amount > 0 ? Math.round(r.eobi_amount) : 0))
        : 0;
    const adminAmt =
      updated.admin_charges_enabled && updated.paid_shifts > 0 && totalSalary > 0
        ? (updated.admin_potential_amount && updated.admin_potential_amount > 0 && updated.food_allowance === r.food_allowance
            ? Math.round(updated.admin_potential_amount)
            : r.total_salary > 0 && r.admin_charges > 0
            ? Math.round((r.admin_charges / r.total_salary) * totalSalary)
            : Math.round(totalSalary * ((crm?.admin_charges_percentage ?? 5) / 100)))
        : 0;
    const insAmt =
      updated.insurance_enabled && updated.paid_shifts > 0 && totalSalary > 0
        ? (updated.insurance_potential_amount && updated.insurance_potential_amount > 0 && updated.food_allowance === r.food_allowance
            ? Math.round(updated.insurance_potential_amount)
            : r.total_salary > 0 && r.insurance_amount > 0
            ? Math.round((r.insurance_amount / r.total_salary) * totalSalary)
            : Math.round(totalSalary * ((crm?.insurance_percentage ?? 2) / 100)))
        : 0;

    const totalDed = Math.round(
      updated.doc_charges +
        eobiAmt +
        adminAmt +
        updated.fine_amount +
        insAmt +
        updated.advance_amount +
        updated.other_deductions
    );
    const net = Math.round(gross - totalDed);

    return {
      ...updated,
      food_allowance: foodAmt,
      total_salary: totalSalary,
      prorated_salary: prorated,
      gross_salary_payable: gross,
      eobi_amount: eobiAmt,
      eobi_removed: !updated.eobi_enabled && (updated.eobi_potential_amount || 0) > 0,
      admin_charges: adminAmt,
      admin_removed: !updated.admin_charges_enabled && (updated.admin_potential_amount || 0) > 0,
      insurance_amount: insAmt,
      insurance_removed: !updated.insurance_enabled && (updated.insurance_potential_amount || 0) > 0,
      total_deduction: totalDed,
      net_salary_payable: net,
    };
  };

  const handleToggleDeductionSwitch = async (row: LiveSalarySheetRow, kind: 'eobi' | 'admin' | 'insurance') => {
    if (!liveData || row.is_paid_in_sheet) return;
    const nextEnabled =
      kind === 'eobi'
        ? !row.eobi_enabled
        : kind === 'admin'
        ? !row.admin_charges_enabled
        : !row.insurance_enabled;
    const patch: Partial<LiveSalarySheetRow> =
      kind === 'eobi'
        ? { eobi_enabled: nextEnabled }
        : kind === 'admin'
        ? { admin_charges_enabled: nextEnabled }
        : { insurance_enabled: nextEnabled };
    setRows((prev) =>
      prev.map((r) => (r.employee_id === row.employee_id ? recomputeRow(r, patch) : r))
    );
    try {
      await updateSalaryDraftLine({
        month: liveData.month,
        employee_id: row.employee_id,
        ...(kind === 'eobi' ? { eobi_deduction_enabled: nextEnabled } : {}),
        ...(kind === 'admin' ? { admin_charges_deduction_enabled: nextEnabled } : {}),
        ...(kind === 'insurance' ? { insurance_deduction_enabled: nextEnabled } : {}),
      });
    } catch {
      useToastStore.getState().error('Failed to update deduction preference.');
    }
  };

  const handleFineChange = (row: LiveSalarySheetRow, rawVal: string) => {
    const manualFine = Math.max(0, Math.round(Number(rawVal) || 0));
    const fixedOtherFine = Math.max(0, Math.round(row.fine_amount - row.manual_fine_amount));
    const totalFine = manualFine + fixedOtherFine;
    setRows((prev) =>
      prev.map((r) =>
        r.employee_id === row.employee_id
          ? recomputeRow(r, { manual_fine_amount: manualFine, fine_amount: totalFine })
          : r
      )
    );
  };

  const handleFineBlur = async (row: LiveSalarySheetRow) => {
    if (!liveData) return;
    try {
      await updateSalaryDraftLine({
        month: liveData.month,
        employee_id: row.employee_id,
        fine_amount: row.manual_fine_amount,
      });
    } catch {
      useToastStore.getState().error('Failed to save fine amount.');
    }
  };

  const handleModeChange = async (row: LiveSalarySheetRow, modeIdOrName: string) => {
    if (!liveData) return;
    const matched = paymentModes.find((m) => m.id === modeIdOrName || m.name === modeIdOrName);
    const modeId = matched ? matched.id : null;
    const modeName = matched ? matched.name : modeIdOrName;
    setRows((prev) =>
      prev.map((r) =>
        r.employee_id === row.employee_id ? { ...r, payment_mode_id: modeId, mode_of_payment: modeName } : r
      )
    );
    try {
      await updateSalaryDraftLine({
        month: liveData.month,
        employee_id: row.employee_id,
        payment_mode_id: modeId,
        mode_of_payment: modeName,
      });
    } catch {
      useToastStore.getState().error('Failed to save payment mode.');
    }
  };

  const handleMakeSalarySheet = async () => {
    if (!liveData) return;
    if (liveData.has_generated_sheet) {
      useToastStore.getState().info(`Salary sheet ${liveData.existing_sheet_number} already exists for ${liveData.month}.`);
      setViewMode('SHEETS');
      if (liveData.existing_sheet_id) {
        openSheetDetail(liveData.existing_sheet_id);
      }
      return;
    }
    if (rows.length === 0) {
      useToastStore.getState().error('No employee rows to generate a salary sheet.');
      return;
    }
    setCreatingSheet(true);
    try {
      const overrides = rows.map((r) => ({
        employee_id: r.employee_id,
        food_allowance: r.food_allowance,
        fine_amount: r.manual_fine_amount,
        payment_mode_id: r.payment_mode_id,
        mode_of_payment: r.mode_of_payment,
        eobi_deduction_enabled: r.eobi_enabled,
        admin_charges_deduction_enabled: r.admin_charges_enabled,
        insurance_deduction_enabled: r.insurance_enabled,
      }));
      const created = await makeSalarySheet({ month: liveData.month, overrides });
      useToastStore.getState().success(`Salary Sheet ${created.sheet_number} created for ${created.month}!`);
      await Promise.all([loadLivePreview(liveData.month), loadSheetsList()]);
      onSheetChanged?.();
      setActiveSheet(created);
      setViewMode('SHEETS');
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to generate salary sheet.');
    } finally {
      setCreatingSheet(false);
    }
  };

  const handleUpdateSalarySheetFromBuilder = async () => {
    if (!liveData?.existing_sheet_id) return;
    if (liveData.existing_sheet_status === 'PAID') {
      useToastStore.getState().info(`Salary Sheet ${liveData.existing_sheet_number} is already fully PAID and locked.`);
      return;
    }
    if (rows.length === 0) {
      useToastStore.getState().error('No employee rows to update the salary sheet.');
      return;
    }
    setUpdatingSheet(true);
    try {
      const overrides = rows
        .filter((r) => !r.is_paid_in_sheet)
        .map((r) => ({
          employee_id: r.employee_id,
          food_allowance: r.food_allowance,
          fine_amount: r.manual_fine_amount,
          payment_mode_id: r.payment_mode_id,
          mode_of_payment: r.mode_of_payment,
          eobi_deduction_enabled: r.eobi_enabled,
          admin_charges_deduction_enabled: r.admin_charges_enabled,
          insurance_deduction_enabled: r.insurance_enabled,
        }));
      const updated = await updateSalarySheet(liveData.existing_sheet_id, { overrides });
      useToastStore.getState().success(`Salary Sheet ${updated.sheet_number} updated for ${updated.month}!`);
      await Promise.all([loadLivePreview(liveData.month), loadSheetsList()]);
      onSheetChanged?.();
      setActiveSheet(updated);
      setViewMode('SHEETS');
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update salary sheet.');
    } finally {
      setUpdatingSheet(false);
    }
  };

  const handleOpenInBuilderForUpdate = (sheet: SalarySheetItem) => {
    setSelectedMonth(sheet.month);
    setViewMode('BUILDER');
    loadLivePreview(sheet.month);
  };

  const handleSyncSheetFromLive = async (sheet: SalarySheetItem) => {
    if (sheet.status === 'PAID') {
      useToastStore.getState().info(`Salary Sheet ${sheet.sheet_number} is already fully PAID and locked.`);
      return;
    }
    setUpdatingSheet(true);
    try {
      const updated = await updateSalarySheet(sheet.id);
      useToastStore.getState().success(`Salary Sheet ${updated.sheet_number} synced & updated from latest data!`);
      await Promise.all([loadSheetsList(), loadLivePreview(sheet.month)]);
      onSheetChanged?.();
      if (activeSheet?.id === sheet.id) {
        setActiveSheet(updated);
      }
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update salary sheet.');
    } finally {
      setUpdatingSheet(false);
    }
  };

  const openSheetDetail = async (sheetId: string) => {
    setLoadingDetail(true);
    setSelectedLineIds({});
    try {
      const detail = await fetchSalarySheetDetail(sheetId);
      setActiveSheet(detail);
    } catch (err: any) {
      useToastStore.getState().error('Failed to load salary sheet details.');
    } finally {
      setLoadingDetail(false);
    }
  };

  const handleDeleteSheet = async (sheet: SalarySheetItem) => {
    if (
      !window.confirm(
        `Delete Salary Sheet ${sheet.sheet_number} (${sheet.month})? You can then adjust entries and regenerate it.`
      )
    ) {
      return;
    }
    try {
      await deleteSalarySheet(sheet.id);
      useToastStore.getState().success(`Deleted ${sheet.sheet_number}.`);
      if (activeSheet?.id === sheet.id) setActiveSheet(null);
      await Promise.all([loadSheetsList(), loadLivePreview(sheet.month)]);
      onSheetChanged?.();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Cannot delete salary sheet.');
    }
  };

  const handleToggleHold = async (line: SalarySheetLineItem) => {
    if (!activeSheet) return;
    let reason = line.stop_payment_reason || '';
    if (!line.is_stop_payment) {
      const promptReason = window.prompt('Optional hold reason (or leave blank):', 'Verification Pending');
      if (promptReason === null) return;
      reason = promptReason;
    }
    try {
      const res = await toggleSalaryLineHold(line.id, reason);
      setActiveSheet((prev) =>
        prev
          ? {
              ...prev,
              lines: (prev.lines || []).map((l) =>
                l.id === line.id
                  ? { ...l, is_stop_payment: res.is_stop_payment, stop_payment_reason: res.stop_payment_reason }
                  : l
              ),
            }
          : null
      );
      useToastStore.getState().success(res.is_stop_payment ? 'Employee marked ON HOLD.' : 'Hold released.');
      onSheetChanged?.();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update hold status.');
    }
  };

  const openSheetPayModal = () => {
    const selectedLines = (activeSheet?.lines || []).filter(
      (l) => selectedLineIds[l.id] && l.payment_status === 'UNPAID' && !l.is_stop_payment
    );
    if (selectedLines.length === 1) {
      const ln = selectedLines[0];
      const availDays = Math.max(0, Number(ln.paid_shifts || 0) - Number(ln.partial_paid_days || 0));
      setSheetPaySplitMode('FULL');
      setSheetPayDays(String(availDays));
      setSheetHoldDays('0');
      setSheetHoldReason('Partial Days Hold');
      setSheetDedSwitches({
        eobi_deduction_enabled: ln.eobi_deduction_enabled ?? Number(ln.eobi_amount || 0) > 0,
        admin_charges_deduction_enabled: ln.admin_charges_deduction_enabled ?? Number(ln.admin_charges || 0) > 0,
        insurance_deduction_enabled: ln.insurance_deduction_enabled ?? Number(ln.insurance_amount || 0) > 0,
      });
    } else {
      setSheetPaySplitMode('FULL');
    }
    setShowPayModal(true);
  };

  const handleConfirmPayLines = async () => {
    if (!activeSheet) return;
    const checkedIds = Object.keys(selectedLineIds).filter((id) => selectedLineIds[id]);
    const selectedLines = (activeSheet.lines || []).filter(
      (l) => selectedLineIds[l.id] && l.payment_status === 'UNPAID' && !l.is_stop_payment
    );
    const payload: Parameters<typeof paySalarySheetLines>[1] = {
      line_ids: checkedIds.length > 0 ? checkedIds : undefined,
      treasury_account_id: treasuryAccountId || undefined,
      payment_date: paymentDate,
      payment_reference: paymentReference,
      notes: payNotes,
    };
    if (selectedLines.length === 1) {
      const ln = selectedLines[0];
      const availDays = Math.max(0, Number(ln.paid_shifts || 0) - Number(ln.partial_paid_days || 0));
      payload.deduction_overrides = { ...sheetDedSwitches };
      if (sheetPaySplitMode === 'PARTIAL') {
        const pDays = Math.max(0, Number(sheetPayDays || 0));
        const hDays = Math.max(0, Number(sheetHoldDays || 0));
        if (pDays <= 0 || pDays > availDays) {
          useToastStore.getState().error(`Pay Days must be between 1 and ${availDays}.`);
          return;
        }
        payload.pay_days = pDays;
        payload.hold_days = hDays;
        payload.hold_reason = sheetHoldReason || 'Partial Days Hold';
      }
    }
    setPaying(true);
    try {
      const res = await paySalarySheetLines(activeSheet.id, payload);
      useToastStore.getState().success(res.message);
      setShowPayModal(false);
      setPaymentReference('');
      setPayNotes('');
      await Promise.all([openSheetDetail(activeSheet.id), loadSheetsList(), loadLivePreview(activeSheet.month)]);
      onSheetChanged?.();
    } catch (err: any) {
      useToastStore.getState().error(err?.response?.data?.detail || 'Salary payment failed.');
    } finally {
      setPaying(false);
    }
  };

  const filteredRows = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter(
      (r) =>
        r.oss_code.toLowerCase().includes(q) ||
        r.employee_name.toLowerCase().includes(q) ||
        r.locations_text.toLowerCase().includes(q) ||
        r.cnic_number.toLowerCase().includes(q)
    );
  }, [rows, searchQuery]);

  const selectableBuilderRows = useMemo(
    () => filteredRows.filter((r) => !r.is_paid_in_sheet),
    [filteredRows]
  );

  const allBuilderSelected =
    selectableBuilderRows.length > 0 &&
    selectableBuilderRows.every((r) => selectedBuilderEmpIds.includes(r.employee_id));

  const selectedBuilderHasCustomRange = useMemo(
    () =>
      rows.some(
        (r) => selectedBuilderEmpIds.includes(r.employee_id) && Boolean(r.has_custom_date_range)
      ),
    [rows, selectedBuilderEmpIds]
  );

  const toggleSelectAllBuilder = () => {
    const visibleIds = selectableBuilderRows.map((r) => r.employee_id);
    if (allBuilderSelected) {
      setSelectedBuilderEmpIds((prev) => prev.filter((id) => !visibleIds.includes(id)));
    } else {
      setSelectedBuilderEmpIds((prev) => Array.from(new Set([...prev, ...visibleIds])));
    }
  };

  const toggleSelectBuilderEmp = (empId: string) => {
    setSelectedBuilderEmpIds((prev) =>
      prev.includes(empId) ? prev.filter((id) => id !== empId) : [...prev, empId]
    );
  };

  const liveTotals = useMemo(() => {
    return filteredRows.reduce(
      (acc, r) => {
        acc.basic += r.basic_salary;
        acc.foodAllowance += Number(r.food_allowance) || 0;
        acc.totalSal += r.total_salary;
        acc.totalShifts += Number(r.total_shifts) || 0;
        acc.paidShifts += Number(r.paid_shifts) || 0;
        acc.otShifts += Number(r.overtime_shifts) || 0;
        acc.prorated += r.prorated_salary;
        acc.otPay += r.overtime_payable;
        acc.gross += r.gross_salary_payable;
        acc.doc += r.doc_charges;
        acc.eobi += r.eobi_amount;
        acc.admin += r.admin_charges;
        acc.fine += r.fine_amount;
        acc.ins += r.insurance_amount;
        acc.adv += r.advance_amount;
        acc.ded += r.total_deduction;
        acc.net += r.net_salary_payable;
        return acc;
      },
      {
        basic: 0,
        foodAllowance: 0,
        totalSal: 0,
        totalShifts: 0,
        paidShifts: 0,
        otShifts: 0,
        prorated: 0,
        otPay: 0,
        gross: 0,
        doc: 0,
        eobi: 0,
        admin: 0,
        fine: 0,
        ins: 0,
        adv: 0,
        ded: 0,
        net: 0,
      }
    );
  }, [filteredRows]);

  const filteredSheetLines = useMemo(() => {
    const allLines = activeSheet?.lines || [];
    const q = sheetSearch.trim().toLowerCase();
    if (!q) return allLines;
    return allLines.filter(
      (l) =>
        (l.oss_code || '').toLowerCase().includes(q) ||
        (l.employee_name || '').toLowerCase().includes(q) ||
        (l.locations_text || '').toLowerCase().includes(q) ||
        (l.cnic_number || '').toLowerCase().includes(q)
    );
  }, [activeSheet, sheetSearch]);

  const selectedUnpaidCount = useMemo(() => {
    if (!activeSheet?.lines) return 0;
    const ids = Object.keys(selectedLineIds).filter((k) => selectedLineIds[k]);
    if (ids.length > 0) return ids.length;
    return activeSheet.lines.filter((l) => l.payment_status === 'UNPAID' && !l.is_stop_payment && Number(l.net_salary_payable) > 0).length;
  }, [activeSheet, selectedLineIds]);

  const thBase: React.CSSProperties = {
    border: '1px solid var(--color-border)',
    padding: '6px 7px',
    fontSize: '10.5px',
    fontWeight: 700,
    textAlign: 'center',
    whiteSpace: 'nowrap',
    background: 'var(--color-surface-secondary)',
  };

  const tdBase: React.CSSProperties = {
    border: '1px solid var(--color-border)',
    padding: '5px 7px',
    fontSize: '11.5px',
    textAlign: 'center',
    whiteSpace: 'nowrap',
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
      {/* Top Action Header */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '10px',
          padding: '12px 16px',
          borderRadius: '10px',
          border: '1px solid var(--color-border)',
          background: 'var(--color-surface)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={() => setViewMode('BUILDER')}
            style={{
              padding: '7px 14px',
              borderRadius: '7px',
              border: '1px solid var(--color-border)',
              fontWeight: 700,
              fontSize: '12.5px',
              cursor: 'pointer',
              background: viewMode === 'BUILDER' ? 'var(--color-primary)' : 'var(--color-surface-secondary)',
              color: viewMode === 'BUILDER' ? '#fff' : 'var(--color-text)',
            }}
          >
            <i className="bx bx-spreadsheet" style={{ marginRight: '6px' }}></i>
            Monthly Salary Builder
          </button>
          <button
            type="button"
            onClick={() => {
              setViewMode('SHEETS');
              loadSheetsList();
            }}
            style={{
              padding: '7px 14px',
              borderRadius: '7px',
              border: '1px solid var(--color-border)',
              fontWeight: 700,
              fontSize: '12.5px',
              cursor: 'pointer',
              background: viewMode === 'SHEETS' ? 'var(--color-primary)' : 'var(--color-surface-secondary)',
              color: viewMode === 'SHEETS' ? '#fff' : 'var(--color-text)',
            }}
          >
            <i className="bx bx-archive" style={{ marginRight: '6px' }}></i>
            Generated Salary Sheets ({sheets.length})
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <Button size="sm" variant="secondary" onClick={() => setShowPaymentModesModal(true)}>
            <i className="bx bx-credit-card" style={{ marginRight: '5px' }}></i>
            Manage Payment Modes
          </Button>
          {onOpenGlMappings && (
            <Button size="sm" variant="secondary" onClick={onOpenGlMappings}>
              <i className="bx bx-git-branch" style={{ marginRight: '5px' }}></i>
              GL Mappings
            </Button>
          )}
        </div>
      </div>

      {/* VIEW 1: MONTHLY SALARY BUILDER */}
      {viewMode === 'BUILDER' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {/* Filter + Make Sheet Bar */}
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '10px',
              padding: '12px 16px',
              borderRadius: '10px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              <div>
                <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)', display: 'block', marginBottom: '2px' }}>
                  Payroll Month
                </span>
                <select
                  className="input-base"
                  style={{ minWidth: '150px', height: '34px', fontWeight: 700 }}
                  value={liveData?.month || selectedMonth}
                  onChange={(e) => handleMonthChange(e.target.value)}
                >
                  {(liveData?.available_months || [selectedMonth]).map((m) => (
                    <option key={m} value={m}>
                      {m} {m === liveData?.previous_month ? '(Last Month)' : m === liveData?.current_month ? '(Current)' : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)', display: 'block', marginBottom: '2px' }}>
                  Search Employee / Site / CNIC
                </span>
                <input
                  type="text"
                  className="input-base"
                  style={{ width: '240px', height: '34px' }}
                  placeholder="OSS code, name, site, CNIC..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>

              <div style={{ paddingTop: '16px' }}>
                <Button size="sm" variant="secondary" onClick={() => loadLivePreview(selectedMonth)} loading={loadingLive}>
                  <i className="bx bx-refresh"></i>
                </Button>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
              {liveData && (
                <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', padding: '6px 10px', borderRadius: '6px', background: 'var(--color-surface-secondary)', border: '1px solid var(--color-border)' }}>
                  <strong>{liveData.days_in_month} Days ({liveData.month})</strong>
                  {Number(liveData.custom_date_range_count || 0) > 0 && (
                    <span style={{ marginLeft: '8px', padding: '1px 6px', borderRadius: '99px', background: '#ccfbf1', color: '#0f766e', fontWeight: 700, fontSize: '10.5px' }}>
                      {liveData.custom_date_range_count} Custom Range
                    </span>
                  )}
                </div>
              )}

              <Button
                size="sm"
                variant="secondary"
                onClick={openCustomDateRangeModal}
                disabled={loadingLive || selectedBuilderEmpIds.length === 0}
              >
                <i className="bx bx-calendar-edit" style={{ marginRight: '5px', color: '#0f766e' }}></i>
                Custom Date Range{selectedBuilderEmpIds.length > 0 ? ` (${selectedBuilderEmpIds.length})` : ''}
              </Button>

              {liveData?.has_generated_sheet ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  {liveData.existing_sheet_status !== 'PAID' && (
                    <Button
                      variant="primary"
                      onClick={handleUpdateSalarySheetFromBuilder}
                      loading={updatingSheet}
                      disabled={loadingLive || rows.length === 0}
                    >
                      <i className="bx bx-save" style={{ marginRight: '6px' }}></i>
                      Update Sheet ({liveData.existing_sheet_number})
                    </Button>
                  )}
                  <Button
                    variant={liveData.existing_sheet_status === 'PAID' ? 'primary' : 'secondary'}
                    onClick={() => {
                      setViewMode('SHEETS');
                      if (liveData.existing_sheet_id) openSheetDetail(liveData.existing_sheet_id);
                    }}
                  >
                    <i className="bx bx-check-shield" style={{ marginRight: '6px' }}></i>
                    Open Sheet ({liveData.existing_sheet_number})
                  </Button>
                </div>
              ) : (
                  <Button
                  variant="primary"
                  onClick={handleMakeSalarySheet}
                  loading={creatingSheet}
                  disabled={loadingLive || rows.length === 0}
                >
                  <i className="bx bx-file-plus" style={{ marginRight: '6px' }}></i>
                  Make Salary Sheet for {liveData?.month || selectedMonth}
                </Button>
              )}
            </div>
          </div>

          {liveData?.has_generated_sheet && (
            <div style={{ padding: '10px 14px', borderRadius: '8px', background: liveData.existing_sheet_status === 'PAID' ? 'rgba(16, 185, 129, 0.1)' : 'rgba(2, 132, 199, 0.08)', border: liveData.existing_sheet_status === 'PAID' ? '1px solid rgba(16, 185, 129, 0.3)' : '1px solid rgba(2, 132, 199, 0.3)', color: liveData.existing_sheet_status === 'PAID' ? '#047857' : '#0369a1', fontSize: '12.5px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
              <span>
                <i className={liveData.existing_sheet_status === 'PAID' ? 'bx bx-lock-alt' : 'bx bx-edit'} style={{ marginRight: '6px' }}></i>
                {liveData.existing_sheet_status === 'PAID' ? (
                  <>
                    <strong>Salary Sheet {liveData.existing_sheet_number}</strong> is completely PAID and locked for <strong>{liveData.month}</strong>.
                  </>
                ) : liveData.existing_sheet_status === 'PARTIALLY_PAID' ? (
                  <>
                    <strong>Salary Sheet {liveData.existing_sheet_number}</strong> is partially paid for <strong>{liveData.month}</strong>. Adjust unpaid entries below or in Attendance/CRM/HR and click <strong>Update Sheet ({liveData.existing_sheet_number})</strong> (already PAID rows remain locked).
                  </>
                ) : (
                  <>
                    <strong>Salary Sheet {liveData.existing_sheet_number}</strong> already exists for <strong>{liveData.month}</strong>. Edit Fine / Payment Mode below or update Attendance / Food Allowance / Deductions / Advances, then click <strong>Update Sheet ({liveData.existing_sheet_number})</strong> to update it without deleting.
                  </>
                )}
              </span>
            </div>
          )}

          {/* Multi-Select Action Bar for Custom Attendance Date Ranges */}
          {selectedBuilderEmpIds.length > 0 && (
            <div
              style={{
                padding: '10px 14px',
                borderRadius: '8px',
                background: '#f0fdfa',
                border: '1px solid #99f6e4',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '10px',
              }}
            >
              <div style={{ fontSize: '12.5px', fontWeight: 700, color: '#0f766e', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <i className="bx bx-check-square" style={{ fontSize: '16px' }}></i>
                <span>{selectedBuilderEmpIds.length} guard(s) selected for custom attendance date range</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <Button size="sm" variant="primary" onClick={openCustomDateRangeModal}>
                  <i className="bx bx-calendar-event" style={{ marginRight: '5px' }}></i>
                  Set Attendance Date Range
                </Button>
                {selectedBuilderHasCustomRange && (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={handleResetSelectedDateRanges}
                    loading={savingDateRange}
                  >
                    Reset to Full Month
                  </Button>
                )}
                <Button size="sm" variant="secondary" onClick={() => setSelectedBuilderEmpIds([])}>
                  Clear Selection
                </Button>
              </div>
            </div>
          )}

          {/* KPI Strip */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px' }}>
            <div style={{ padding: '12px 14px', borderRadius: '8px', border: '1px solid var(--color-border)', background: 'var(--color-surface)' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)' }}>EMPLOYEES</div>
              <div style={{ fontSize: '20px', fontWeight: 800, marginTop: '2px' }}>{filteredRows.length}</div>
            </div>
            <div style={{ padding: '12px 14px', borderRadius: '8px', border: '1px solid var(--color-border)', background: 'var(--color-surface)' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)' }}>GROSS SALARY PAYABLE</div>
              <div style={{ fontSize: '20px', fontWeight: 800, marginTop: '2px', color: '#2563eb' }}>{fmtPkr(liveTotals.gross)}</div>
            </div>
            <div style={{ padding: '12px 14px', borderRadius: '8px', border: '1px solid var(--color-border)', background: 'var(--color-surface)' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)' }}>TOTAL DEDUCTIONS</div>
              <div style={{ fontSize: '20px', fontWeight: 800, marginTop: '2px', color: '#dc2626' }}>{fmtPkr(liveTotals.ded)}</div>
            </div>
            <div style={{ padding: '12px 14px', borderRadius: '8px', border: '1px solid var(--color-border)', background: 'var(--color-surface)' }}>
              <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)' }}>NET SALARY PAYABLE</div>
              <div style={{ fontSize: '20px', fontWeight: 800, marginTop: '2px', color: '#059669' }}>{fmtPkr(liveTotals.net)}</div>
            </div>
          </div>

          {/* Live Salary Sheet Table (Matches Sample Image 1) */}
          <div style={{ border: '1px solid var(--color-border)', borderRadius: '10px', overflow: 'auto', maxHeight: '620px', background: 'var(--color-surface)' }}>
            {loadingLive ? (
              <div style={{ padding: '48px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                <i className="bx bx-loader-alt bx-spin" style={{ fontSize: '28px', marginBottom: '8px' }}></i>
                <div>Loading attendance & salary calculations...</div>
              </div>
            ) : filteredRows.length === 0 ? (
              <div style={{ padding: '48px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                No employee attendance or salary records found for <strong>{liveData?.month || selectedMonth}</strong>.
              </div>
            ) : (
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead style={{ position: 'sticky', top: 0, zIndex: 2 }}>
                  <tr>
                    <th rowSpan={2} style={{ ...thBase, width: '34px' }}>
                      <input
                        type="checkbox"
                        checked={allBuilderSelected}
                        onChange={toggleSelectAllBuilder}
                        title="Select / Deselect all unpaid guards visible in builder"
                        style={{ cursor: 'pointer' }}
                      />
                    </th>
                    <th rowSpan={2} style={thBase}>S#</th>
                    <th rowSpan={2} style={thBase}>OSS</th>
                    <th rowSpan={2} style={{ ...thBase, textAlign: 'left', minWidth: '140px' }}>Employee&apos;s Name</th>
                    <th rowSpan={2} style={thBase}>Basic Salary</th>
                    <th rowSpan={2} style={thBase}>Food Allowance</th>
                    <th rowSpan={2} style={thBase}>Total Salary</th>
                    <th rowSpan={2} style={thBase}>Total Shifts</th>
                    <th rowSpan={2} style={thBase}>Paid Shifts</th>
                    <th rowSpan={2} style={thBase}>OT Shifts</th>
                    <th rowSpan={2} style={thBase}>Salary</th>
                    <th rowSpan={2} style={thBase}>OT Payable</th>
                    <th rowSpan={2} style={thBase}>Gross Salary</th>
                    <th colSpan={6} style={{ ...thBase, background: '#e2e8f0', color: '#0f172a' }}>Deduction</th>
                    <th rowSpan={2} style={thBase}>Total Deduction</th>
                    <th rowSpan={2} style={thBase}>Net Salary Payable</th>
                    <th rowSpan={2} style={{ ...thBase, minWidth: '110px' }}>Mode Of Payment</th>
                    <th rowSpan={2} style={{ ...thBase, minWidth: '150px' }}>Location</th>
                    <th rowSpan={2} style={{ ...thBase, minWidth: '215px', textAlign: 'left' }}>Location Pay Breakdown</th>
                    <th rowSpan={2} style={thBase}>Sign / Contact</th>
                    <th rowSpan={2} style={thBase}>CNIC #</th>
                    <th rowSpan={2} style={thBase}>Date of Issue</th>
                  </tr>
                  <tr>
                    <th style={{ ...thBase, background: '#f5c197', color: '#000' }}>Doc Charges</th>
                    <th style={{ ...thBase, background: '#8fd1df', color: '#000' }}>EOBI</th>
                    <th style={{ ...thBase, background: '#b6d19a', color: '#000' }}>Admin Chg</th>
                    <th style={{ ...thBase, background: '#cbc1dc', color: '#000' }}>Fine / Accom</th>
                    <th style={{ ...thBase, background: '#f9dec4', color: '#000' }}>Insurance</th>
                    <th style={{ ...thBase, background: '#ffff00', color: '#000' }}>Adv</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((row) => {
                    const isBuilderChecked = selectedBuilderEmpIds.includes(row.employee_id);
                    return (
                    <tr
                      key={row.employee_id}
                      style={{
                        background: isBuilderChecked
                          ? 'rgba(15, 118, 110, 0.08)'
                          : row.has_custom_date_range
                          ? 'rgba(20, 184, 166, 0.04)'
                          : undefined,
                      }}
                    >
                      <td style={{ ...tdBase, width: '34px' }}>
                        <input
                          type="checkbox"
                          disabled={Boolean(row.is_paid_in_sheet)}
                          checked={isBuilderChecked}
                          onChange={() => toggleSelectBuilderEmp(row.employee_id)}
                          title={row.is_paid_in_sheet ? 'Already PAID — date range locked' : 'Select guard for custom attendance date range'}
                          style={{ cursor: row.is_paid_in_sheet ? 'not-allowed' : 'pointer' }}
                        />
                      </td>
                      <td style={tdBase}>{row.serial_no}</td>
                      <td style={{ ...tdBase, fontFamily: 'monospace', fontWeight: 700 }}>{row.oss_code}</td>
                      <td style={{ ...tdBase, textAlign: 'left', fontWeight: 600 }}>
                        {row.employee_name}
                        {row.has_custom_date_range && row.custom_period_start && row.custom_period_end && (
                          <div style={{ fontSize: '9.5px', color: '#0f766e', fontWeight: 700, marginTop: '1px' }}>
                            <i className="bx bx-calendar" style={{ marginRight: '2px' }}></i>
                            {formatShortRangeDate(row.custom_period_start)} – {formatShortRangeDate(row.custom_period_end)} ({row.total_shifts}D)
                          </div>
                        )}
                        {row.is_fnf_settled ? (
                          <span style={{ marginLeft: '6px', padding: '1px 5px', borderRadius: '4px', fontSize: '9.5px', fontWeight: 700, background: '#dcfce7', color: '#15803d' }}>
                            PAID • F&amp;F {row.fnf_settlement_number ? `(${row.fnf_settlement_number})` : ''}
                          </span>
                        ) : row.is_paid_in_sheet ? (
                          <span style={{ marginLeft: '6px', padding: '1px 5px', borderRadius: '4px', fontSize: '9.5px', fontWeight: 700, background: '#dcfce7', color: '#15803d' }}>
                            PAID
                          </span>
                        ) : Number(row.partial_paid_days || 0) > 0 ? (
                          <span style={{ marginLeft: '6px', padding: '1px 5px', borderRadius: '4px', fontSize: '9.5px', fontWeight: 700, background: '#fef3c7', color: '#b45309' }}>
                            PARTIAL {row.partial_paid_days}D
                          </span>
                        ) : null}
                        {Number(row.post_discharge_days || 0) > 0 && (
                          <div style={{ fontSize: '9.5px', color: '#b45309', fontWeight: 600 }}>
                            ⚠ {row.post_discharge_days}D post-discharge excluded
                          </div>
                        )}
                      </td>
                      <td style={tdBase}>{fmtInt(row.basic_salary)}</td>

                      {/* Food Allowance */}
                      <td style={tdBase}>
                        {Number(row.food_allowance) > 0 ? (
                          <span
                            style={{
                              padding: '2px 8px',
                              borderRadius: '99px',
                              fontSize: '11px',
                              fontWeight: 700,
                              background: '#059669',
                              color: '#fff',
                              display: 'inline-block',
                            }}
                          >
                            {fmtInt(row.food_allowance)}
                          </span>
                        ) : (
                          <span style={{ color: 'var(--color-text-muted)', fontSize: '11px' }}>0</span>
                        )}
                      </td>

                      <td style={{ ...tdBase, fontWeight: 700 }}>{fmtInt(row.total_salary)}</td>
                      <td style={tdBase}>{row.total_shifts}</td>
                      <td style={tdBase}>{row.paid_shifts}</td>
                      <td style={tdBase}>{row.overtime_shifts || ''}</td>
                      <td style={{ ...tdBase, fontWeight: 700 }}>{fmtInt(row.prorated_salary)}</td>
                      <td style={tdBase}>{row.overtime_payable > 0 ? fmtInt(row.overtime_payable) : '-'}</td>
                      <td style={{ ...tdBase, fontWeight: 700, color: '#1d4ed8' }}>{fmtInt(row.gross_salary_payable)}</td>

                      <td style={{ ...tdBase, background: 'rgba(245, 193, 151, 0.25)' }}>
                        {row.doc_charges > 0 ? fmtInt(row.doc_charges) : ''}
                      </td>
                      <td style={{ ...tdBase, background: 'rgba(143, 209, 223, 0.25)' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <span style={{ opacity: row.eobi_enabled ? 1 : 0.45, textDecoration: row.eobi_enabled ? 'none' : 'line-through' }}>
                            {row.eobi_enabled
                              ? row.eobi_amount > 0
                                ? fmtInt(row.eobi_amount)
                                : ''
                              : (row.eobi_potential_amount || 0) > 0
                              ? fmtInt(row.eobi_potential_amount || 0)
                              : ''}
                          </span>
                          {((row.eobi_potential_amount || 0) > 0 || row.eobi_amount > 0 || row.eobi_removed) && !row.is_paid_in_sheet && (
                            <button
                              type="button"
                              title={row.eobi_enabled ? 'Remove EOBI deduction for this employee' : 'Restore EOBI deduction'}
                              onClick={() => handleToggleDeductionSwitch(row, 'eobi')}
                              style={{
                                border: 'none',
                                borderRadius: '3px',
                                padding: '0 4px',
                                fontSize: '10px',
                                fontWeight: 700,
                                cursor: 'pointer',
                                background: row.eobi_enabled ? 'rgba(220,38,38,0.14)' : 'rgba(22,163,74,0.16)',
                                color: row.eobi_enabled ? '#b91c1c' : '#15803d',
                              }}
                            >
                              {row.eobi_enabled ? '×' : '+'}
                            </button>
                          )}
                        </div>
                      </td>
                      <td style={{ ...tdBase, background: 'rgba(182, 209, 154, 0.25)' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <span style={{ opacity: row.admin_charges_enabled ? 1 : 0.45, textDecoration: row.admin_charges_enabled ? 'none' : 'line-through' }}>
                            {row.admin_charges_enabled
                              ? row.admin_charges > 0
                                ? fmtInt(row.admin_charges)
                                : ''
                              : (row.admin_potential_amount || 0) > 0
                              ? fmtInt(row.admin_potential_amount || 0)
                              : ''}
                          </span>
                          {((row.admin_potential_amount || 0) > 0 || row.admin_charges > 0 || row.admin_removed) && !row.is_paid_in_sheet && (
                            <button
                              type="button"
                              title={row.admin_charges_enabled ? 'Remove Admin Charges for this employee' : 'Restore Admin Charges'}
                              onClick={() => handleToggleDeductionSwitch(row, 'admin')}
                              style={{
                                border: 'none',
                                borderRadius: '3px',
                                padding: '0 4px',
                                fontSize: '10px',
                                fontWeight: 700,
                                cursor: 'pointer',
                                background: row.admin_charges_enabled ? 'rgba(220,38,38,0.14)' : 'rgba(22,163,74,0.16)',
                                color: row.admin_charges_enabled ? '#b91c1c' : '#15803d',
                              }}
                            >
                              {row.admin_charges_enabled ? '×' : '+'}
                            </button>
                          )}
                        </div>
                      </td>

                      {/* Manual Fine Input */}
                      <td style={{ ...tdBase, background: 'rgba(203, 193, 220, 0.25)', padding: '3px' }}>
                        <input
                          type="number"
                          min="0"
                          step="1"
                          disabled={!!row.is_paid_in_sheet}
                          value={row.manual_fine_amount || ''}
                          placeholder="0"
                          onChange={(e) => handleFineChange(row, e.target.value)}
                          onBlur={() => handleFineBlur(row)}
                          style={{
                            width: '68px',
                            padding: '2px 5px',
                            fontSize: '11.5px',
                            textAlign: 'right',
                            border: '1px solid var(--color-border)',
                            borderRadius: '4px',
                            background: row.is_paid_in_sheet ? 'var(--color-surface-secondary)' : 'var(--color-surface)',
                            color: 'var(--color-text)',
                            opacity: row.is_paid_in_sheet ? 0.65 : 1,
                          }}
                        />
                      </td>

                      <td style={{ ...tdBase, background: 'rgba(249, 222, 196, 0.25)' }}>
                        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <span style={{ opacity: row.insurance_enabled ? 1 : 0.45, textDecoration: row.insurance_enabled ? 'none' : 'line-through' }}>
                            {row.insurance_enabled
                              ? row.insurance_amount > 0
                                ? fmtInt(row.insurance_amount)
                                : ''
                              : (row.insurance_potential_amount || 0) > 0
                              ? fmtInt(row.insurance_potential_amount || 0)
                              : ''}
                          </span>
                          {((row.insurance_potential_amount || 0) > 0 || row.insurance_amount > 0 || row.insurance_removed) && !row.is_paid_in_sheet && (
                            <button
                              type="button"
                              title={row.insurance_enabled ? 'Remove Insurance deduction for this employee' : 'Restore Insurance deduction'}
                              onClick={() => handleToggleDeductionSwitch(row, 'insurance')}
                              style={{
                                border: 'none',
                                borderRadius: '3px',
                                padding: '0 4px',
                                fontSize: '10px',
                                fontWeight: 700,
                                cursor: 'pointer',
                                background: row.insurance_enabled ? 'rgba(220,38,38,0.14)' : 'rgba(22,163,74,0.16)',
                                color: row.insurance_enabled ? '#b91c1c' : '#15803d',
                              }}
                            >
                              {row.insurance_enabled ? '×' : '+'}
                            </button>
                          )}
                        </div>
                      </td>
                      <td style={{ ...tdBase, background: 'rgba(255, 255, 0, 0.18)' }}>
                        {row.advance_amount > 0 ? fmtInt(row.advance_amount) : ''}
                      </td>

                      <td style={{ ...tdBase, fontWeight: 700, color: '#dc2626' }}>{fmtInt(row.total_deduction)}</td>
                      <td style={{ ...tdBase, fontWeight: 800, color: '#059669' }}>{fmtInt(row.net_salary_payable)}</td>

                      {/* Sticky Mode of Payment Dropdown */}
                      <td style={{ ...tdBase, padding: '3px' }}>
                        <select
                          className="input-base"
                          disabled={!!row.is_paid_in_sheet}
                          style={{ height: '27px', fontSize: '11px', padding: '0 6px', minWidth: '95px', opacity: row.is_paid_in_sheet ? 0.65 : 1 }}
                          value={row.payment_mode_id || row.mode_of_payment || ''}
                          onChange={(e) => handleModeChange(row, e.target.value)}
                        >
                          {paymentModes.length === 0 && <option value="Cash">Cash</option>}
                          {paymentModes.map((pm) => (
                            <option key={pm.id} value={pm.id}>
                              {pm.name}
                            </option>
                          ))}
                          {row.mode_of_payment &&
                            !paymentModes.some((pm) => pm.id === row.payment_mode_id || pm.name === row.mode_of_payment) && (
                              <option value={row.mode_of_payment}>{row.mode_of_payment}</option>
                            )}
                        </select>
                      </td>

                      {/* Location(s) with small shift counts */}
                      <td style={{ ...tdBase, textAlign: 'left', whiteSpace: 'normal', minWidth: '150px' }}>
                        {row.locations_summary && row.locations_summary.length > 0 ? (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '1px' }}>
                            {row.locations_summary.map((loc, i) => (
                              <div key={i} style={{ fontSize: '11px' }}>
                                <strong>{loc.site_name}</strong>{' '}
                                <span style={{ fontSize: '9.5px', color: 'var(--color-text-muted)', fontWeight: 600 }}>
                                  ({[loc.regular_shifts > 0 ? `${loc.regular_shifts}D` : '', loc.ot_shifts > 0 ? `${loc.ot_shifts}OT` : ''].filter(Boolean).join(', ')})
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span>{row.locations_text || '—'}</span>
                        )}
                      </td>

                      {/* Informational Location-Wise Salary Breakdown */}
                      <td style={{ ...tdBase, textAlign: 'left', whiteSpace: 'normal', minWidth: '215px', background: 'rgba(2, 132, 199, 0.03)' }}>
                        {renderLocationPayBreakdown(row.locations_summary, row.prorated_salary, row.overtime_payable)}
                      </td>

                      <td style={tdBase}>{row.contact_number || '—'}</td>
                      <td style={{ ...tdBase, fontFamily: 'monospace' }}>{row.cnic_number || '—'}</td>
                      <td style={tdBase}>{row.cnic_issue_date || '—'}</td>
                    </tr>
                    );
                  })}

                  {/* Grand Total Footer Row */}
                  <tr style={{ background: 'var(--color-surface-secondary)', fontWeight: 800 }}>
                    <td colSpan={4} style={{ ...tdBase, textAlign: 'right' }}>TOTALS ({filteredRows.length}):</td>
                    <td style={tdBase}>{fmtInt(liveTotals.basic)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.foodAllowance)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.totalSal)}</td>
                    <td style={tdBase}>{liveTotals.totalShifts.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                    <td style={{ ...tdBase, color: '#0369a1' }}>{liveTotals.paidShifts.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                    <td style={{ ...tdBase, color: '#7c3aed' }}>{liveTotals.otShifts.toLocaleString(undefined, { maximumFractionDigits: 2 })}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.prorated)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.otPay)}</td>
                    <td style={{ ...tdBase, color: '#1d4ed8' }}>{fmtInt(liveTotals.gross)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.doc)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.eobi)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.admin)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.fine)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.ins)}</td>
                    <td style={tdBase}>{fmtInt(liveTotals.adv)}</td>
                    <td style={{ ...tdBase, color: '#dc2626' }}>{fmtInt(liveTotals.ded)}</td>
                    <td style={{ ...tdBase, color: '#059669' }}>{fmtInt(liveTotals.net)}</td>
                    <td colSpan={6} style={tdBase}></td>
                  </tr>
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {/* VIEW 2: GENERATED SALARY SHEETS (UNEDITABLE ARCHIVE + PRINT + PAY) */}
      {viewMode === 'SHEETS' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
          {!activeSheet ? (
            <div style={{ border: '1px solid var(--color-border)', borderRadius: '10px', overflow: 'hidden', background: 'var(--color-surface)' }}>
              {loadingSheets ? (
                <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                  Loading salary sheets...
                </div>
              ) : sheets.length === 0 ? (
                <div style={{ padding: '48px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                  No Salary Sheets generated yet. Switch to <strong>Monthly Salary Builder</strong> and click <strong>Make Salary Sheet</strong>.
                </div>
              ) : (
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                  <thead>
                    <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)' }}>
                      <th style={{ padding: '10px 12px', textAlign: 'left' }}>Sheet #</th>
                      <th style={{ padding: '10px 12px', textAlign: 'left' }}>Month</th>
                      <th style={{ padding: '10px 12px', textAlign: 'left' }}>Title</th>
                      <th style={{ padding: '10px 12px', textAlign: 'center' }}>Employees</th>
                      <th style={{ padding: '10px 12px', textAlign: 'right' }}>Gross Payable</th>
                      <th style={{ padding: '10px 12px', textAlign: 'right' }}>Deductions</th>
                      <th style={{ padding: '10px 12px', textAlign: 'right' }}>Net Payable</th>
                      <th style={{ padding: '10px 12px', textAlign: 'right' }}>Paid</th>
                      <th style={{ padding: '10px 12px', textAlign: 'center' }}>Status</th>
                      <th style={{ padding: '10px 12px', textAlign: 'left' }}>Prepared By</th>
                      <th style={{ padding: '10px 12px', textAlign: 'right' }}>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sheets.map((s) => (
                      <tr key={s.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                        <td style={{ padding: '10px 12px', fontFamily: 'monospace', fontWeight: 700 }}>{s.sheet_number}</td>
                        <td style={{ padding: '10px 12px', fontWeight: 700 }}>{s.month}</td>
                        <td style={{ padding: '10px 12px' }}>{s.title}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'center' }}>{s.total_employees}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right' }}>{fmtPkr(s.total_gross_payable)}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right', color: '#dc2626' }}>{fmtPkr(s.total_deductions)}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right', fontWeight: 800, color: '#059669' }}>{fmtPkr(s.total_net_payable)}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right' }}>{fmtPkr(s.total_paid)}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                          <span
                            style={{
                              padding: '2px 8px',
                              borderRadius: '99px',
                              fontSize: '11px',
                              fontWeight: 700,
                              background: s.status === 'PAID' ? '#dcfce7' : s.status === 'PARTIALLY_PAID' ? '#fef3c7' : '#e0f2fe',
                              color: s.status === 'PAID' ? '#15803d' : s.status === 'PARTIALLY_PAID' ? '#b45309' : '#0369a1',
                            }}
                          >
                            {s.status}
                          </span>
                        </td>
                        <td style={{ padding: '10px 12px', fontSize: '12px' }}>{s.prepared_by_name || '—'}</td>
                        <td style={{ padding: '10px 12px', textAlign: 'right' }}>
                          <div style={{ display: 'inline-flex', gap: '6px' }}>
                            <Button size="sm" variant="primary" onClick={() => openSheetDetail(s.id)} loading={loadingDetail}>
                              Open Sheet
                            </Button>
                            {s.status !== 'PAID' && (
                              <Button size="sm" variant="secondary" onClick={() => handleOpenInBuilderForUpdate(s)}>
                                Edit / Update
                              </Button>
                            )}
                            {Number(s.total_paid || 0) <= 0 && (
                              <Button size="sm" variant="secondary" onClick={() => handleDeleteSheet(s)}>
                                Delete
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          ) : (
            /* Uneditable Read-Only Detail Viewer */
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                  gap: '10px',
                  padding: '12px 16px',
                  borderRadius: '10px',
                  border: '1px solid var(--color-border)',
                  background: 'var(--color-surface)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                  <Button size="sm" variant="secondary" onClick={() => setActiveSheet(null)}>
                    &larr; Back to Sheets List
                  </Button>
                  <div>
                    <div style={{ fontWeight: 800, fontSize: '14px' }}>
                      {activeSheet.sheet_number} &bull; {activeSheet.title}
                    </div>
                    <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                      Read-Only Finalized Sheet &bull; Prepared By: <strong>{activeSheet.prepared_by_name || 'Finance'}</strong> &bull; Status: <strong>{activeSheet.status}</strong>
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <input
                    type="text"
                    className="input-base"
                    style={{ width: '200px', height: '32px' }}
                    placeholder="Filter employee / site..."
                    value={sheetSearch}
                    onChange={(e) => setSheetSearch(e.target.value)}
                  />
                  <Button size="sm" variant="secondary" onClick={() => setPrintSheet(activeSheet)}>
                    <i className="bx bx-printer" style={{ marginRight: '5px' }}></i>
                    Print Landscape Sheet
                  </Button>
                  {activeSheet.status !== 'PAID' && (
                    <>
                      <Button size="sm" variant="secondary" onClick={() => handleOpenInBuilderForUpdate(activeSheet)}>
                        <i className="bx bx-edit" style={{ marginRight: '5px' }}></i>
                        Edit in Builder
                      </Button>
                      <Button size="sm" variant="primary" onClick={() => handleSyncSheetFromLive(activeSheet)} loading={updatingSheet}>
                        <i className="bx bx-refresh" style={{ marginRight: '5px' }}></i>
                        Sync & Update Sheet
                      </Button>
                    </>
                  )}
                  {selectedUnpaidCount > 0 && (
                    <Button size="sm" variant="primary" onClick={openSheetPayModal}>
                      <i className="bx bx-money" style={{ marginRight: '5px' }}></i>
                      Pay Salaries ({selectedUnpaidCount})
                    </Button>
                  )}
                  {Number(activeSheet.total_paid || 0) <= 0 && (
                    <Button size="sm" variant="secondary" onClick={() => handleDeleteSheet(activeSheet)}>
                      Delete & Recreate
                    </Button>
                  )}
                </div>
              </div>

              <div style={{ border: '1px solid var(--color-border)', borderRadius: '10px', overflow: 'auto', maxHeight: '620px', background: 'var(--color-surface)' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead style={{ position: 'sticky', top: 0, zIndex: 2 }}>
                    <tr>
                      <th rowSpan={2} style={thBase}>Sel</th>
                      <th rowSpan={2} style={thBase}>S#</th>
                      <th rowSpan={2} style={thBase}>OSS</th>
                      <th rowSpan={2} style={{ ...thBase, textAlign: 'left', minWidth: '140px' }}>Employee&apos;s Name</th>
                      <th rowSpan={2} style={thBase}>Basic</th>
                      <th rowSpan={2} style={thBase}>Food Allow</th>
                      <th rowSpan={2} style={thBase}>Total Sal</th>
                      <th rowSpan={2} style={thBase}>Shifts</th>
                      <th rowSpan={2} style={thBase}>Paid</th>
                      <th rowSpan={2} style={thBase}>OT</th>
                      <th rowSpan={2} style={thBase}>Salary</th>
                      <th rowSpan={2} style={thBase}>OT Pay</th>
                      <th rowSpan={2} style={thBase}>Gross</th>
                      <th colSpan={6} style={{ ...thBase, background: '#e2e8f0', color: '#0f172a' }}>Deduction</th>
                      <th rowSpan={2} style={thBase}>Total Ded</th>
                      <th rowSpan={2} style={thBase}>Net Payable</th>
                      <th rowSpan={2} style={thBase}>Mode</th>
                      <th rowSpan={2} style={{ ...thBase, minWidth: '140px' }}>Location</th>
                      <th rowSpan={2} style={{ ...thBase, minWidth: '210px', textAlign: 'left' }}>Location Pay Breakdown</th>
                      <th rowSpan={2} style={thBase}>Contact / CNIC</th>
                      <th rowSpan={2} style={thBase}>Status / Action</th>
                    </tr>
                    <tr>
                      <th style={{ ...thBase, background: '#f5c197', color: '#000' }}>Doc</th>
                      <th style={{ ...thBase, background: '#8fd1df', color: '#000' }}>EOBI</th>
                      <th style={{ ...thBase, background: '#b6d19a', color: '#000' }}>Admin</th>
                      <th style={{ ...thBase, background: '#cbc1dc', color: '#000' }}>Fine</th>
                      <th style={{ ...thBase, background: '#f9dec4', color: '#000' }}>Ins</th>
                      <th style={{ ...thBase, background: '#ffff00', color: '#000' }}>Adv</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredSheetLines.map((ln) => {
                      const canSelect = ln.payment_status === 'UNPAID' && !ln.is_stop_payment && !ln.is_fnf_settled && Number(ln.net_salary_payable) > 0;
                      const isPartialLine = Number(ln.partial_paid_days || 0) > 0 && ln.payment_status === 'UNPAID';
                      const rowBg = ln.is_stop_payment ? 'rgba(214, 147, 143, 0.35)' : undefined;
                      return (
                        <tr key={ln.id} style={{ background: rowBg }}>
                          <td style={tdBase}>
                            <input
                              type="checkbox"
                              disabled={!canSelect}
                              checked={!!selectedLineIds[ln.id]}
                              onChange={(e) =>
                                setSelectedLineIds((prev) => ({ ...prev, [ln.id]: e.target.checked }))
                              }
                            />
                          </td>
                          <td style={tdBase}>{ln.serial_no}</td>
                          <td style={{ ...tdBase, fontFamily: 'monospace', fontWeight: 700 }}>{ln.oss_code}</td>
                          <td style={{ ...tdBase, textAlign: 'left', fontWeight: 600 }}>
                            {ln.employee_name}
                            {(() => {
                              const cMeta = activeSheet.crm_rules_snapshot?.custom_date_ranges?.[ln.employee];
                              if (cMeta?.start && cMeta?.end) {
                                return (
                                  <div style={{ fontSize: '9.5px', color: '#0f766e', fontWeight: 700, marginTop: '1px' }}>
                                    <i className="bx bx-calendar" style={{ marginRight: '2px' }}></i>
                                    {formatShortRangeDate(cMeta.start)} – {formatShortRangeDate(cMeta.end)} ({cMeta.days || ln.total_shifts}D)
                                  </div>
                                );
                              }
                              return null;
                            })()}
                          </td>
                          <td style={tdBase}>{fmtInt(ln.basic_salary)}</td>
                          <td style={tdBase}>{Number(ln.food_allowance) > 0 ? fmtInt(ln.food_allowance) : '-'}</td>
                          <td style={{ ...tdBase, fontWeight: 700 }}>{fmtInt(ln.total_salary)}</td>
                          <td style={tdBase}>{ln.total_shifts}</td>
                          <td style={tdBase}>{ln.paid_shifts}</td>
                          <td style={tdBase}>{Number(ln.overtime_shifts) || ''}</td>
                          <td style={{ ...tdBase, fontWeight: 700 }}>{fmtInt(ln.prorated_salary)}</td>
                          <td style={tdBase}>{Number(ln.overtime_payable) > 0 ? fmtInt(ln.overtime_payable) : '-'}</td>
                          <td style={{ ...tdBase, fontWeight: 700 }}>{fmtInt(ln.gross_salary_payable)}</td>
                          <td style={{ ...tdBase, background: 'rgba(245, 193, 151, 0.25)' }}>{Number(ln.doc_charges) > 0 ? fmtInt(ln.doc_charges) : ''}</td>
                          <td style={{ ...tdBase, background: 'rgba(143, 209, 223, 0.25)' }}>{Number(ln.eobi_amount) > 0 ? fmtInt(ln.eobi_amount) : ''}</td>
                          <td style={{ ...tdBase, background: 'rgba(182, 209, 154, 0.25)' }}>{Number(ln.admin_charges) > 0 ? fmtInt(ln.admin_charges) : ''}</td>
                          <td style={{ ...tdBase, background: 'rgba(203, 193, 220, 0.25)' }}>{Number(ln.fine_amount) > 0 ? fmtInt(ln.fine_amount) : ''}</td>
                          <td style={{ ...tdBase, background: 'rgba(249, 222, 196, 0.25)' }}>{Number(ln.insurance_amount) > 0 ? fmtInt(ln.insurance_amount) : ''}</td>
                          <td style={{ ...tdBase, background: 'rgba(255, 255, 0, 0.18)' }}>{Number(ln.advance_amount) > 0 ? fmtInt(ln.advance_amount) : ''}</td>
                          <td style={{ ...tdBase, fontWeight: 700, color: '#dc2626' }}>{fmtInt(ln.total_deduction)}</td>
                          <td style={{ ...tdBase, fontWeight: 800, color: '#059669' }}>
                            <div>{fmtInt(ln.net_salary_payable)}</div>
                            {isPartialLine && (
                              <div style={{ fontSize: '9.5px', color: '#b45309', fontWeight: 600 }}>
                                Paid: {ln.partial_paid_days}D ({fmtInt(ln.partial_paid_amount || 0)})
                              </div>
                            )}
                            {ln.is_fnf_settled && ln.fnf_paid_amount != null && (
                              <div style={{ fontSize: '9.5px', color: '#15803d', fontWeight: 600 }}>
                                F&amp;F Net: {fmtInt(ln.fnf_paid_amount)}
                              </div>
                            )}
                          </td>
                          <td style={tdBase}>{ln.mode_of_payment || '-'}</td>
                          <td style={{ ...tdBase, textAlign: 'left', whiteSpace: 'normal' }}>{ln.locations_text || '-'}</td>
                          <td style={{ ...tdBase, textAlign: 'left', whiteSpace: 'normal', minWidth: '210px', background: 'rgba(2, 132, 199, 0.03)' }}>
                            {renderLocationPayBreakdown(ln.locations_summary, ln.prorated_salary, ln.overtime_payable)}
                          </td>
                          <td style={{ ...tdBase, fontSize: '10.5px' }}>
                            <div>{ln.contact_number || '-'}</div>
                            <div style={{ color: 'var(--color-text-muted)', fontFamily: 'monospace' }}>{ln.cnic_number || ''}</div>
                          </td>
                          <td style={tdBase}>
                            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                              <span
                                style={{
                                  padding: '2px 7px',
                                  borderRadius: '99px',
                                  fontSize: '10px',
                                  fontWeight: 700,
                                  background: ln.payment_status === 'PAID' || ln.is_fnf_settled ? '#dcfce7' : ln.is_stop_payment ? '#fee2e2' : isPartialLine ? '#fef3c7' : '#e0f2fe',
                                  color: ln.payment_status === 'PAID' || ln.is_fnf_settled ? '#15803d' : ln.is_stop_payment ? '#b91c1c' : isPartialLine ? '#b45309' : '#0369a1',
                                }}
                              >
                                {ln.is_fnf_settled
                                  ? `PAID • F&F`
                                  : ln.payment_status === 'PAID'
                                  ? 'PAID'
                                  : ln.is_stop_payment
                                  ? 'HOLD'
                                  : isPartialLine
                                  ? `PARTIAL (${ln.partial_paid_days}D)`
                                  : 'UNPAID'}
                              </span>
                              {ln.payment_status !== 'PAID' && !ln.is_fnf_settled && (
                                <button
                                  type="button"
                                  onClick={() => handleToggleHold(ln)}
                                  style={{
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-surface)',
                                    borderRadius: '4px',
                                    padding: '2px 6px',
                                    fontSize: '10.5px',
                                    cursor: 'pointer',
                                    color: 'var(--color-text)',
                                  }}
                                >
                                  {ln.is_stop_payment ? 'Unhold' : 'Hold'}
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Pay Salary Sheet Lines Modal */}
      {showPayModal && activeSheet && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 9998,
            background: 'rgba(15, 23, 42, 0.6)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '16px',
          }}
        >
          <div
            style={{
              width: '100%',
              maxWidth: '480px',
              background: 'var(--color-surface)',
              borderRadius: '10px',
              border: '1px solid var(--color-border)',
              padding: '20px',
              display: 'flex',
              flexDirection: 'column',
              gap: '14px',
            }}
          >
            <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 800 }}>
              Disburse Salaries — {activeSheet.sheet_number}
            </h3>
            <p style={{ margin: 0, fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
              Paying <strong>{selectedUnpaidCount}</strong> employee(s). Creates a posted Payment Voucher, records Treasury outflow, settles due advances, and marks HR Doc Charges as Paid.
            </p>

            {(() => {
              const selectedLines = (activeSheet.lines || []).filter(
                (l) => selectedLineIds[l.id] && l.payment_status === 'UNPAID' && !l.is_stop_payment
              );
              if (selectedLines.length !== 1) return null;
              const ln = selectedLines[0];
              const availDays = Math.max(0, Number(ln.paid_shifts || 0) - Number(ln.partial_paid_days || 0));
              const eobiVal = Number(ln.eobi_amount || 0);
              const admVal = Number(ln.admin_charges || 0);
              const insVal = Number(ln.insurance_amount || 0);
              const hasSwitchable = eobiVal > 0 || admVal > 0 || insVal > 0;
              const removedAmt =
                (!sheetDedSwitches.eobi_deduction_enabled && ln.eobi_deduction_enabled !== false ? eobiVal : 0) +
                (!sheetDedSwitches.admin_charges_deduction_enabled && ln.admin_charges_deduction_enabled !== false ? admVal : 0) +
                (!sheetDedSwitches.insurance_deduction_enabled && ln.insurance_deduction_enabled !== false ? insVal : 0);
              const remNet = Math.max(0, Number(ln.net_salary_payable || 0) - Number(ln.partial_paid_amount || 0) + removedAmt);
              const pDays = sheetPaySplitMode === 'PARTIAL' ? Math.min(availDays, Math.max(0, Number(sheetPayDays || 0))) : availDays;
              const hDays = sheetPaySplitMode === 'PARTIAL' ? Math.max(0, Math.min(availDays, Number(sheetHoldDays || 0))) : 0;
              const payNow = availDays > 0 ? Math.round((remNet * (pDays / availDays)) * 100) / 100 : remNet;
              const holdNow = Math.max(0, Math.round((remNet - payNow) * 100) / 100);
              return (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  <div style={{ padding: '8px 12px', borderRadius: '8px', background: 'rgba(2, 132, 199, 0.08)', color: '#0369a1', fontSize: '12px', fontWeight: 600 }}>
                    <div>{ln.employee_name} ({ln.oss_code})</div>
                    <div>
                      Pay Now: PKR {payNow.toLocaleString()} ({pDays}D)
                      {hDays > 0 ? ` • Hold Remaining: PKR ${holdNow.toLocaleString()} (${hDays}D)` : ''}
                    </div>
                  </div>

                  {hasSwitchable && (
                    <div style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface-secondary)' }}>
                      <div style={{ fontSize: '10.5px', fontWeight: 700, color: 'var(--color-text-muted)', marginBottom: '5px', textTransform: 'uppercase' }}>
                        Deduction Switches
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
                        {eobiVal > 0 && (
                          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}>
                            <input
                              type="checkbox"
                              checked={sheetDedSwitches.eobi_deduction_enabled}
                              onChange={(ev) => setSheetDedSwitches((prev) => ({ ...prev, eobi_deduction_enabled: ev.target.checked }))}
                            />
                            EOBI ({fmtInt(eobiVal)})
                          </label>
                        )}
                        {admVal > 0 && (
                          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}>
                            <input
                              type="checkbox"
                              checked={sheetDedSwitches.admin_charges_deduction_enabled}
                              onChange={(ev) => setSheetDedSwitches((prev) => ({ ...prev, admin_charges_deduction_enabled: ev.target.checked }))}
                            />
                            Admin ({fmtInt(admVal)})
                          </label>
                        )}
                        {insVal > 0 && (
                          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}>
                            <input
                              type="checkbox"
                              checked={sheetDedSwitches.insurance_deduction_enabled}
                              onChange={(ev) => setSheetDedSwitches((prev) => ({ ...prev, insurance_deduction_enabled: ev.target.checked }))}
                            />
                            Insurance ({fmtInt(insVal)})
                          </label>
                        )}
                      </div>
                    </div>
                  )}

                  <div style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ fontSize: '11.5px', fontWeight: 700 }}>Days Settlement ({availDays}D Available)</span>
                      <div style={{ display: 'inline-flex', borderRadius: '5px', overflow: 'hidden', border: '1px solid var(--color-border)' }}>
                        <button
                          type="button"
                          onClick={() => {
                            setSheetPaySplitMode('FULL');
                            setSheetPayDays(String(availDays));
                            setSheetHoldDays('0');
                          }}
                          style={{
                            padding: '3px 8px',
                            fontSize: '11px',
                            fontWeight: 600,
                            border: 'none',
                            cursor: 'pointer',
                            background: sheetPaySplitMode === 'FULL' ? '#0284c7' : 'transparent',
                            color: sheetPaySplitMode === 'FULL' ? '#fff' : 'var(--color-text)',
                          }}
                        >
                          Full ({availDays}D)
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setSheetPaySplitMode('PARTIAL');
                            const defPay = availDays > 1 ? availDays - 1 : availDays;
                            setSheetPayDays(String(defPay));
                            setSheetHoldDays(String(Math.max(0, availDays - defPay)));
                          }}
                          style={{
                            padding: '3px 8px',
                            fontSize: '11px',
                            fontWeight: 600,
                            border: 'none',
                            cursor: 'pointer',
                            background: sheetPaySplitMode === 'PARTIAL' ? '#d97706' : 'transparent',
                            color: sheetPaySplitMode === 'PARTIAL' ? '#fff' : 'var(--color-text)',
                          }}
                        >
                          Pay Days + Hold Days
                        </button>
                      </div>
                    </div>
                    {sheetPaySplitMode === 'PARTIAL' && (
                      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                        <div>
                          <label style={{ fontSize: '11px', fontWeight: 600, display: 'block', marginBottom: '2px' }}>Pay Days</label>
                          <input
                            type="number"
                            className="input-base"
                            min={1}
                            max={availDays}
                            value={sheetPayDays}
                            onChange={(ev) => {
                              const v = Math.min(availDays, Math.max(0, Number(ev.target.value || 0)));
                              setSheetPayDays(ev.target.value);
                              setSheetHoldDays(String(Math.max(0, availDays - v)));
                            }}
                          />
                        </div>
                        <div>
                          <label style={{ fontSize: '11px', fontWeight: 600, display: 'block', marginBottom: '2px' }}>Hold Days</label>
                          <input
                            type="number"
                            className="input-base"
                            min={0}
                            max={Math.max(0, availDays - 1)}
                            value={sheetHoldDays}
                            onChange={(ev) => {
                              const h = Math.min(availDays, Math.max(0, Number(ev.target.value || 0)));
                              setSheetHoldDays(ev.target.value);
                              setSheetPayDays(String(Math.max(0, availDays - h)));
                            }}
                          />
                        </div>
                        <div style={{ gridColumn: '1 / -1' }}>
                          <label style={{ fontSize: '11px', fontWeight: 600, display: 'block', marginBottom: '2px' }}>Hold Reason</label>
                          <input
                            type="text"
                            className="input-base"
                            value={sheetHoldReason}
                            onChange={(ev) => setSheetHoldReason(ev.target.value)}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              );
            })()}

            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                Treasury Bank / Cash Account *
              </label>
              <select
                className="input-base"
                value={treasuryAccountId}
                onChange={(e) => setTreasuryAccountId(e.target.value)}
              >
                {bankAccounts.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.account_title} ({b.account_type}) — Bal: {Number(b.current_balance || 0).toLocaleString()}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                Payment Date *
              </label>
              <input
                type="date"
                className="input-base"
                value={paymentDate}
                onChange={(e) => setPaymentDate(e.target.value)}
              />
            </div>

            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                Reference / Advice #
              </label>
              <input
                type="text"
                className="input-base"
                placeholder="e.g. SAL-OCT-2026"
                value={paymentReference}
                onChange={(e) => setPaymentReference(e.target.value)}
              />
            </div>

            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                Notes
              </label>
              <input
                type="text"
                className="input-base"
                placeholder="Optional disbursement remarks"
                value={payNotes}
                onChange={(e) => setPayNotes(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
              <Button variant="secondary" onClick={() => setShowPayModal(false)} disabled={paying}>
                Cancel
              </Button>
              <Button variant="primary" onClick={handleConfirmPayLines} loading={paying}>
                Confirm & Disburse Salaries
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Custom Attendance Date Range Modal (Selected Guards Only) */}
      {showDateRangeModal && liveData && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 9999,
            background: 'rgba(15, 23, 42, 0.65)',
            backdropFilter: 'blur(3px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '16px',
          }}
        >
          <div
            style={{
              width: '100%',
              maxWidth: '540px',
              background: 'var(--color-surface, #ffffff)',
              color: 'var(--color-text, #0f172a)',
              borderRadius: '12px',
              border: '1px solid var(--color-border, #e2e8f0)',
              overflow: 'hidden',
              boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.4)',
            }}
          >
            <div
              style={{
                padding: '14px 20px',
                borderBottom: '1px solid var(--color-border, #e2e8f0)',
                background: 'var(--color-surface-secondary, #f8fafc)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <div>
                <h3 style={{ margin: 0, fontSize: '15.5px', fontWeight: 800 }}>
                  Set Custom Salary Date Range
                </h3>
                <p style={{ margin: '2px 0 0 0', fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                  Payroll Month: <strong>{liveData.month}</strong> &bull; Applies ONLY to the <strong>{selectedBuilderEmpIds.length}</strong> selected guard(s).
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowDateRangeModal(false)}
                style={{ border: 'none', background: 'none', fontSize: '18px', cursor: 'pointer', color: 'var(--color-text-muted)' }}
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleApplyCustomDateRange} style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: '8px',
                  background: '#f0fdfa',
                  border: '1px solid #99f6e4',
                  fontSize: '12px',
                  color: '#115e59',
                  lineHeight: 1.5,
                }}
              >
                Only the selected guard(s) will be calculated from their shifts, attendance, overtime, additions, deductions, and advances inside this date range. All other guards remain on the default full month ({liveData.period_start} to {liveData.period_end}).
              </div>

              {dateRangeError && (
                <div
                  style={{
                    padding: '10px 12px',
                    borderRadius: '8px',
                    background: '#fef2f2',
                    border: '1px solid #fecaca',
                    fontSize: '12px',
                    color: '#b91c1c',
                    fontWeight: 600,
                    lineHeight: 1.45,
                  }}
                >
                  <i className="bx bx-error-circle" style={{ marginRight: '6px', verticalAlign: 'middle' }}></i>
                  {dateRangeError}
                </div>
              )}

              {/* Preview Selected Guards */}
              <div>
                <div style={{ fontSize: '11px', fontWeight: 700, color: 'var(--color-text-muted)', marginBottom: '5px', textTransform: 'uppercase' }}>
                  Selected Guards ({selectedBuilderEmpIds.length})
                </div>
                <div
                  style={{
                    maxHeight: '92px',
                    overflowY: 'auto',
                    padding: '6px 8px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-surface-secondary)',
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '5px',
                  }}
                >
                  {rows
                    .filter((r) => selectedBuilderEmpIds.includes(r.employee_id))
                    .map((r) => (
                      <span
                        key={r.employee_id}
                        style={{
                          padding: '2px 7px',
                          borderRadius: '99px',
                          background: 'var(--color-surface)',
                          border: '1px solid var(--color-border)',
                          fontSize: '11px',
                          fontWeight: 600,
                        }}
                      >
                        {r.oss_code} — {r.employee_name}
                      </span>
                    ))}
                </div>
              </div>

              {/* Quick Presets */}
              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  onClick={() => {
                    const p = getPrevMonth21To20Range(liveData.month);
                    setCustomStartDate(p.start);
                    setCustomEndDate(p.end);
                  }}
                  style={{
                    padding: '5px 10px',
                    borderRadius: '6px',
                    border: '1px solid #0f766e',
                    background: '#f0fdfa',
                    color: '#0f766e',
                    fontSize: '11.5px',
                    fontWeight: 700,
                    cursor: 'pointer',
                  }}
                >
                  Preset: 21st Prev Month → 20th ({liveData.month})
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setCustomStartDate(liveData.period_start);
                    setCustomEndDate(liveData.period_end);
                  }}
                  style={{
                    padding: '5px 10px',
                    borderRadius: '6px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-surface)',
                    color: 'var(--color-text)',
                    fontSize: '11.5px',
                    fontWeight: 600,
                    cursor: 'pointer',
                  }}
                >
                  Full Month ({liveData.days_in_month} Days)
                </button>
              </div>

              {/* Start / End Dates */}
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                    Attendance Start Date *
                  </label>
                  <input
                    type="date"
                    className="input-base"
                    required
                    value={customStartDate}
                    onChange={(e) => setCustomStartDate(e.target.value)}
                  />
                </div>
                <div>
                  <label style={{ fontSize: '12px', fontWeight: 700, display: 'block', marginBottom: '4px' }}>
                    Attendance End Date *
                  </label>
                  <input
                    type="date"
                    className="input-base"
                    required
                    value={customEndDate}
                    onChange={(e) => setCustomEndDate(e.target.value)}
                  />
                </div>
              </div>

              {customStartDate && customEndDate && customEndDate >= customStartDate && (() => {
                const sDt = new Date(`${customStartDate}T00:00:00`);
                const eDt = new Date(`${customEndDate}T00:00:00`);
                const diffDays = Math.round((eDt.getTime() - sDt.getTime()) / (1000 * 60 * 60 * 24)) + 1;
                return (
                  <div style={{ fontSize: '12px', fontWeight: 700, color: '#0369a1' }}>
                    Selected Period: {diffDays} Day(s) ({formatShortRangeDate(customStartDate)} to {formatShortRangeDate(customEndDate)})
                  </div>
                );
              })()}

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap', marginTop: '4px' }}>
                <div>
                  {selectedBuilderHasCustomRange && (
                    <Button
                      type="button"
                      size="sm"
                      variant="secondary"
                      onClick={handleResetSelectedDateRanges}
                      disabled={savingDateRange}
                    >
                      Reset to Full Month
                    </Button>
                  )}
                </div>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <Button type="button" variant="secondary" onClick={() => setShowDateRangeModal(false)} disabled={savingDateRange}>
                    Cancel
                  </Button>
                  <Button type="submit" variant="primary" loading={savingDateRange}>
                    Apply Date Range &amp; Recalculate
                  </Button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}

      <PaymentModesModal
        isOpen={showPaymentModesModal}
        onClose={() => setShowPaymentModesModal(false)}
        onUpdated={(modes) => setPaymentModes(modes)}
      />

      <SalarySheetPrintModal
        isOpen={!!printSheet}
        sheet={printSheet}
        onClose={() => setPrintSheet(null)}
      />
    </div>
  );
};
