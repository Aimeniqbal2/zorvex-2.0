import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { apiClient } from '../api';
import { Button } from '../../../components/ui/Button';
import { LoadingState } from '../../../components/ui/LoadingState';
import { useToastStore } from '../../../stores/toastStore';

interface StaffSheetRow {
    line_id?: string | null;
    serial_no: number;
    employee_id: string;
    employee_code: string;
    employee_name: string;
    designation_name: string;
    monthly_package_total: number;
    effective_from: string | null;
    basic_salary: number;
    house_rent_allowance: number;
    conveyance_allowance: number;
    maintenance_allowance: number;
    disturbance_allowance: number;
    total_days: number;
    paid_days: number;
    present_days: number;
    leave_days: number;
    absent_days: number;
    arrears_amount: number;
    auto_arrears_amount: number;
    auto_duty_shifts?: number;
    auto_duty_overtime?: number;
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
    secondary_account_number: string;
    payment_status: string;
    paid_amount: number;
    held_amount: number;
    is_on_hold: boolean;
    notes: string;
}

export const StaffSalarySheetHRTab: React.FC = () => {
    const [month, setMonth] = useState<string>(() => new Date().toISOString().slice(0, 7));
    const [rows, setRows] = useState<StaffSheetRow[]>([]);
    const [sheetInfo, setSheetInfo] = useState<{ sheet_number?: string | null; status: string; sent_to_finance: boolean; days_in_month: number }>({
        sheet_number: null,
        status: 'DRAFT',
        sent_to_finance: false,
        days_in_month: 30,
    });
    const [loading, setLoading] = useState<boolean>(true);
    const [saving, setSaving] = useState<boolean>(false);
    const [searchQuery, setSearchQuery] = useState<string>('');

    const loadPreview = useCallback(async () => {
        setLoading(true);
        try {
            const res = await apiClient.get('/api/finance/staff-salary-sheets/preview/', { params: { month } });
            setRows(res.data?.rows || []);
            setSheetInfo({
                sheet_number: res.data?.sheet_number || null,
                status: res.data?.status || 'DRAFT',
                sent_to_finance: Boolean(res.data?.sent_to_finance),
                days_in_month: res.data?.days_in_month || 30,
            });
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Failed to load Staff Salary Sheet.');
        } finally {
            setLoading(false);
        }
    }, [month]);

    useEffect(() => {
        loadPreview();
    }, [loadPreview]);

    const updateRowField = (empId: string, field: 'arrears_amount' | 'overtime_payable' | 'mess_deduction' | 'mode_of_payment' | 'secondary_account_number', rawVal: string) => {
        setRows((prev) =>
            prev.map((r) => {
                if (r.employee_id !== empId) return r;
                const next: StaffSheetRow = { ...r };
                if (field === 'mode_of_payment' || field === 'secondary_account_number') {
                    next[field] = rawVal;
                } else {
                    next[field] = Math.max(0, Math.round(Number(rawVal) || 0));
                }
                next.gross_salary_payable = Math.round(
                    next.basic_salary +
                    next.house_rent_allowance +
                    next.conveyance_allowance +
                    next.maintenance_allowance +
                    next.disturbance_allowance +
                    next.arrears_amount +
                    next.overtime_payable +
                    next.finance_additions
                );
                next.total_deduction = Math.round(
                    next.advance_amount +
                    next.income_tax +
                    next.eobi_amount +
                    next.mess_deduction +
                    next.finance_deductions
                );
                next.net_salary_payable = Math.round(next.gross_salary_payable - next.total_deduction);
                return next;
            })
        );
    };

    const handleSave = async (finalize: boolean) => {
        if (finalize && !window.confirm(`Finalize & Send Indirect Staff Salary Sheet (${month}) to Finance?`)) return;
        setSaving(true);
        try {
            const payload = {
                month,
                finalize,
                lines: rows.map((r) => ({
                    employee_id: r.employee_id,
                    arrears_amount: r.arrears_amount,
                    overtime_payable: r.overtime_payable,
                    mess_deduction: r.mess_deduction,
                    mode_of_payment: r.mode_of_payment,
                    secondary_account_number: r.secondary_account_number,
                })),
            };
            const res = await apiClient.post('/api/finance/staff-salary-sheets/save-sheet/', payload);
            useToastStore.getState().success(
                finalize
                    ? `Staff Salary Sheet ${res.data?.sheet_number || month} finalized & sent to Finance!`
                    : `Draft Staff Salary Sheet (${month}) saved.`
            );
            await loadPreview();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Failed to save Staff Salary Sheet.');
        } finally {
            setSaving(false);
        }
    };

    const filteredRows = useMemo(() => {
        const q = searchQuery.trim().toLowerCase();
        if (!q) return rows;
        return rows.filter(
            (r) =>
                r.employee_name.toLowerCase().includes(q) ||
                r.employee_code.toLowerCase().includes(q) ||
                r.designation_name.toLowerCase().includes(q)
        );
    }, [rows, searchQuery]);

    const totals = useMemo(() => {
        return filteredRows.reduce(
            (acc, r) => {
                acc.basic += r.basic_salary;
                acc.hr += r.house_rent_allowance;
                acc.conv += r.conveyance_allowance;
                acc.maint += r.maintenance_allowance;
                acc.dist += r.disturbance_allowance;
                acc.arrears += r.arrears_amount;
                acc.ot += r.overtime_payable;
                acc.gross += r.gross_salary_payable;
                acc.adv += r.advance_amount;
                acc.tax += r.income_tax;
                acc.eobi += r.eobi_amount;
                acc.mess += r.mess_deduction;
                acc.ded += r.total_deduction;
                acc.net += r.net_salary_payable;
                return acc;
            },
            { basic: 0, hr: 0, conv: 0, maint: 0, dist: 0, arrears: 0, ot: 0, gross: 0, adv: 0, tax: 0, eobi: 0, mess: 0, ded: 0, net: 0 }
        );
    }, [filteredRows]);

    const fmt = (n: number) => (n ? Math.round(n).toLocaleString() : '-');
    const thStyle: React.CSSProperties = { padding: '7px 6px', border: '1px solid #cbd5e1', fontSize: '10.5px', fontWeight: 700, textAlign: 'center', background: '#f1f5f9', whiteSpace: 'nowrap' };
    const tdStyle: React.CSSProperties = { padding: '6px', border: '1px solid #e2e8f0', fontSize: '11.5px', textAlign: 'right', whiteSpace: 'nowrap' };

    if (loading) return <LoadingState message={`Loading Indirect Staff Salary Sheet (${month})...`} />;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', background: 'var(--color-surface)', padding: '14px 18px', borderRadius: '10px', border: '1px solid var(--color-border)' }}>
                <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                        <h3 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800 }}>
                            Indirect Staff Salary Sheet ({month})
                        </h3>
                        <span style={{
                            padding: '2px 9px',
                            borderRadius: '99px',
                            fontSize: '0.72rem',
                            fontWeight: 700,
                            background: sheetInfo.sent_to_finance ? '#dcfce7' : '#fef3c7',
                            color: sheetInfo.sent_to_finance ? '#15803d' : '#b45309',
                        }}>
                            {sheetInfo.sheet_number ? `${sheetInfo.sheet_number} • ${sheetInfo.status}` : 'DRAFT (UNSAVED)'}
                        </span>
                    </div>
                    <div style={{ fontSize: '0.78rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                        Auto-pulls Compensation (w/ Effective Date), Staff Attendance ({sheetInfo.days_in_month} Days), Advances &amp; Prior Arrears. Add manual OverTime / Mess / Mode of Payment, then Finalize to send to Finance.
                    </div>
                </div>
                <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                    <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)' }} />
                    <input type="text" placeholder="Search staff..." value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', width: '170px' }} />
                    <Button variant="secondary" size="sm" onClick={() => handleSave(false)} loading={saving}>
                        Save Draft
                    </Button>
                    <Button variant="primary" size="sm" onClick={() => handleSave(true)} loading={saving}>
                        {sheetInfo.sent_to_finance ? 'Update & Sync to Finance' : 'Finalize & Send to Finance'}
                    </Button>
                </div>
            </div>

            <div style={{ background: 'var(--color-surface)', borderRadius: '10px', border: '1px solid var(--color-border)', overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                        <tr>
                            <th rowSpan={2} style={thStyle}>#</th>
                            <th rowSpan={2} style={{ ...thStyle, textAlign: 'left', minWidth: '140px' }}>Employee&apos;s Name</th>
                            <th rowSpan={2} style={{ ...thStyle, textAlign: 'left' }}>Designation</th>
                            <th rowSpan={2} style={thStyle}>Basic Salary</th>
                            <th rowSpan={2} style={thStyle}>House Rent</th>
                            <th rowSpan={2} style={thStyle}>Conveyance Allowance</th>
                            <th rowSpan={2} style={thStyle}>Maint Allowance</th>
                            <th rowSpan={2} style={thStyle}>Disturbance Allowance</th>
                            <th rowSpan={2} style={thStyle}>Total Days</th>
                            <th rowSpan={2} style={thStyle}>Paid Days</th>
                            <th rowSpan={2} style={thStyle}>Arrears</th>
                            <th rowSpan={2} style={thStyle}>OverTime Payable</th>
                            <th rowSpan={2} style={thStyle}>Gross Salary Payable</th>
                            <th colSpan={4} style={{ ...thStyle, background: '#e2e8f0' }}>Deduction</th>
                            <th rowSpan={2} style={thStyle}>Total Deduction</th>
                            <th rowSpan={2} style={thStyle}>Net Salary Payable</th>
                            <th rowSpan={2} style={thStyle}>Mode of Payment</th>
                            <th rowSpan={2} style={thStyle}>Employee&apos;s Acct # / Sign</th>
                            <th rowSpan={2} style={thStyle}>Acct / Ref #</th>
                        </tr>
                        <tr>
                            <th style={{ ...thStyle, background: '#fef9c3' }}>Adv</th>
                            <th style={{ ...thStyle, background: '#e0f2fe' }}>Income Tax</th>
                            <th style={{ ...thStyle, background: '#cffafe' }}>EOBI</th>
                            <th style={{ ...thStyle, background: '#fce7f3' }}>Mess</th>
                        </tr>
                    </thead>
                    <tbody>
                        {filteredRows.length === 0 ? (
                            <tr>
                                <td colSpan={22} style={{ padding: '28px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                    No active Indirect Staff found.
                                </td>
                            </tr>
                        ) : filteredRows.map((r) => {
                            const locked = r.payment_status !== 'UNPAID';
                            return (
                                <tr key={r.employee_id} style={{ background: locked ? 'rgba(22, 163, 74, 0.04)' : undefined }}>
                                    <td style={{ ...tdStyle, textAlign: 'center' }}>{r.serial_no}</td>
                                    <td style={{ ...tdStyle, textAlign: 'left', fontWeight: 700 }}>
                                        {r.employee_name}
                                        {locked && <span style={{ marginLeft: '5px', fontSize: '9.5px', background: '#dcfce7', color: '#15803d', padding: '1px 5px', borderRadius: '4px' }}>{r.payment_status}</span>}
                                    </td>
                                    <td style={{ ...tdStyle, textAlign: 'left' }}>{r.designation_name || '-'}</td>
                                    <td style={tdStyle}>{fmt(r.basic_salary)}</td>
                                    <td style={tdStyle}>{fmt(r.house_rent_allowance)}</td>
                                    <td style={tdStyle}>{fmt(r.conveyance_allowance)}</td>
                                    <td style={tdStyle}>{fmt(r.maintenance_allowance)}</td>
                                    <td style={tdStyle}>{fmt(r.disturbance_allowance)}</td>
                                    <td style={{ ...tdStyle, textAlign: 'center' }}>{r.total_days}</td>
                                    <td style={{ ...tdStyle, textAlign: 'center', fontWeight: 700 }}>{r.paid_days}</td>
                                    <td style={{ ...tdStyle, padding: '3px' }}>
                                        <input type="number" disabled={locked} value={r.arrears_amount || ''} placeholder="0" onChange={(e) => updateRowField(r.employee_id, 'arrears_amount', e.target.value)} style={{ width: '64px', padding: '2px 4px', textAlign: 'right', border: '1px solid #cbd5e1', borderRadius: '4px', fontSize: '11px' }} />
                                    </td>
                                    <td style={{ ...tdStyle, padding: '3px' }}>
                                        <input type="number" disabled={locked} value={r.overtime_payable || ''} placeholder="0" onChange={(e) => updateRowField(r.employee_id, 'overtime_payable', e.target.value)} style={{ width: '68px', padding: '2px 4px', textAlign: 'right', border: '1px solid #0284c7', borderRadius: '4px', fontSize: '11px', background: '#f0f9ff' }} />
                                        {(r.auto_duty_shifts || 0) > 0 && (
                                            <div style={{ fontSize: '9px', color: '#0369a1', fontWeight: 600, marginTop: '2px', whiteSpace: 'nowrap' }} title="Auto-calculated from Monthly Duty Muster (Rs 1,000 per Present / duty)">
                                                {r.auto_duty_shifts} duty &times; 1,000
                                            </div>
                                        )}
                                    </td>
                                    <td style={{ ...tdStyle, fontWeight: 800, color: '#1d4ed8' }}>{fmt(r.gross_salary_payable)}</td>
                                    <td style={tdStyle}>{fmt(r.advance_amount)}</td>
                                    <td style={tdStyle}>{fmt(r.income_tax)}</td>
                                    <td style={tdStyle}>{fmt(r.eobi_amount)}</td>
                                    <td style={{ ...tdStyle, padding: '3px' }}>
                                        <input type="number" disabled={locked} value={r.mess_deduction || ''} placeholder="0" onChange={(e) => updateRowField(r.employee_id, 'mess_deduction', e.target.value)} style={{ width: '62px', padding: '2px 4px', textAlign: 'right', border: '1px solid #cbd5e1', borderRadius: '4px', fontSize: '11px' }} />
                                    </td>
                                    <td style={{ ...tdStyle, fontWeight: 700, color: '#dc2626' }}>{fmt(r.total_deduction)}</td>
                                    <td style={{ ...tdStyle, fontWeight: 800, color: '#059669' }}>{fmt(r.net_salary_payable)}</td>
                                    <td style={{ ...tdStyle, padding: '3px', textAlign: 'center' }}>
                                        <input type="text" disabled={locked} value={r.mode_of_payment} onChange={(e) => updateRowField(r.employee_id, 'mode_of_payment', e.target.value)} style={{ width: '72px', padding: '2px 4px', textAlign: 'center', border: '1px solid #cbd5e1', borderRadius: '4px', fontSize: '11px' }} />
                                    </td>
                                    <td style={{ ...tdStyle, textAlign: 'center', fontFamily: 'monospace' }}>{r.bank_account_number || '-'}</td>
                                    <td style={{ ...tdStyle, padding: '3px', textAlign: 'center' }}>
                                        <input type="text" disabled={locked} value={r.secondary_account_number} onChange={(e) => updateRowField(r.employee_id, 'secondary_account_number', e.target.value)} style={{ width: '82px', padding: '2px 4px', textAlign: 'center', border: '1px solid #cbd5e1', borderRadius: '4px', fontSize: '11px', fontFamily: 'monospace' }} />
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                    {filteredRows.length > 0 && (
                        <tfoot>
                            <tr style={{ background: '#f8fafc', fontWeight: 800 }}>
                                <td colSpan={3} style={{ ...tdStyle, textAlign: 'left' }}>TOTAL ({filteredRows.length} Staff)</td>
                                <td style={tdStyle}>{fmt(totals.basic)}</td>
                                <td style={tdStyle}>{fmt(totals.hr)}</td>
                                <td style={tdStyle}>{fmt(totals.conv)}</td>
                                <td style={tdStyle}>{fmt(totals.maint)}</td>
                                <td style={tdStyle}>{fmt(totals.dist)}</td>
                                <td style={tdStyle}></td>
                                <td style={tdStyle}></td>
                                <td style={tdStyle}>{fmt(totals.arrears)}</td>
                                <td style={tdStyle}>{fmt(totals.ot)}</td>
                                <td style={{ ...tdStyle, color: '#1d4ed8' }}>{fmt(totals.gross)}</td>
                                <td style={tdStyle}>{fmt(totals.adv)}</td>
                                <td style={tdStyle}>{fmt(totals.tax)}</td>
                                <td style={tdStyle}>{fmt(totals.eobi)}</td>
                                <td style={tdStyle}>{fmt(totals.mess)}</td>
                                <td style={{ ...tdStyle, color: '#dc2626' }}>{fmt(totals.ded)}</td>
                                <td style={{ ...tdStyle, color: '#059669' }}>{fmt(totals.net)}</td>
                                <td colSpan={3} style={tdStyle}></td>
                            </tr>
                        </tfoot>
                    )}
                </table>
            </div>
        </div>
    );
};
