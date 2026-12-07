import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '../api';
import { Button } from '../../../components/ui/Button';
import { LoadingState } from '../../../components/ui/LoadingState';
import { useToastStore } from '../../../stores/toastStore';

interface StaffAttendanceEmployee {
    employee_id: string;
    employee_code: string;
    employee_name: string;
    designation_name: string;
    department_name: string;
    days: Record<string, 'P' | 'A' | 'L'>;
    leave_quota: {
        year: number;
        annual_allotment: number;
        used_leaves: number;
        remaining_leaves: number;
    };
    compensation: {
        monthly_package_total: number;
        per_day_rate: number;
        effective_from: string | null;
        basic_salary: number;
        house_rent_allowance: number;
        conveyance_allowance: number;
        maintenance_allowance: number;
        disturbance_allowance: number;
        income_tax: number;
        eobi_amount: number;
        total_days: number;
        paid_days: number;
        present_days: number;
        leave_days: number;
        absent_days: number;
    };
    earned_gross: number;
}

export const StaffAttendanceTab: React.FC = () => {
    const [month, setMonth] = useState<string>(() => new Date().toISOString().slice(0, 7));
    const [daysInMonth, setDaysInMonth] = useState<number>(30);
    const [employees, setEmployees] = useState<StaffAttendanceEmployee[]>([]);
    const [loading, setLoading] = useState<boolean>(true);
    const [searchQuery, setSearchQuery] = useState<string>('');
    const [savingKey, setSavingKey] = useState<string | null>(null);
    const [bulkBusy, setBulkBusy] = useState<boolean>(false);

    const loadAttendance = useCallback(async () => {
        setLoading(true);
        try {
            const res = await apiClient.get('/api/hrm/indirect-staff/attendance/', { params: { month } });
            setDaysInMonth(res.data?.days_in_month || 30);
            setEmployees(res.data?.employees || []);
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Failed to load Indirect Staff Attendance.');
        } finally {
            setLoading(false);
        }
    }, [month]);

    useEffect(() => {
        loadAttendance();
    }, [loadAttendance]);

    const cycleOrSetStatus = async (emp: StaffAttendanceEmployee, dayNum: number, explicitStatus?: 'P' | 'A' | 'L' | '') => {
        const dtStr = `${month}-${String(dayNum).padStart(2, '0')}`;
        const cur: string = emp.days[dtStr] || '';
        const nextStatus: 'P' | 'A' | 'L' | '' =
            explicitStatus !== undefined
                ? explicitStatus
                : cur === ''
                ? 'P'
                : cur === 'P'
                ? 'A'
                : cur === 'A'
                ? 'L'
                : '';
        const key = `${emp.employee_id}-${dtStr}`;
        setSavingKey(key);
        try {
            await apiClient.post('/api/hrm/indirect-staff/mark-attendance/', {
                employee_id: emp.employee_id,
                attendance_date: dtStr,
                status: nextStatus || null,
            });
            await loadAttendance();
        } catch (err: any) {
            const msg =
                err?.response?.data?.detail ||
                err?.response?.data?.error ||
                (Array.isArray(err?.response?.data) ? err.response.data[0] : null) ||
                'Failed to update attendance.';
            useToastStore.getState().error(msg);
        } finally {
            setSavingKey(null);
        }
    };

    const handleMarkAllPresentForMonth = async () => {
        if (!window.confirm(`Mark all unmarked days in ${month} as 'P' (Present) for all listed Indirect Staff?`)) return;
        const entries: Array<{ employee_id: string; attendance_date: string; status: string }> = [];
        filteredEmployees.forEach((emp) => {
            for (let d = 1; d <= daysInMonth; d++) {
                const dtStr = `${month}-${String(d).padStart(2, '0')}`;
                if (!emp.days[dtStr]) {
                    entries.push({ employee_id: emp.employee_id, attendance_date: dtStr, status: 'P' });
                }
            }
        });
        if (entries.length === 0) {
            useToastStore.getState().info('All days are already marked.');
            return;
        }
        setBulkBusy(true);
        try {
            await apiClient.post('/api/hrm/indirect-staff/bulk-mark-attendance/', { entries });
            useToastStore.getState().success(`Marked ${entries.length} day(s) Present ('P').`);
            await loadAttendance();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Bulk mark failed.');
        } finally {
            setBulkBusy(false);
        }
    };

    const filteredEmployees = employees.filter((e) => {
        const q = searchQuery.trim().toLowerCase();
        if (!q) return true;
        return (
            e.employee_name.toLowerCase().includes(q) ||
            e.employee_code.toLowerCase().includes(q) ||
            e.designation_name.toLowerCase().includes(q)
        );
    });

    const dayHeaders = Array.from({ length: daysInMonth }, (_, i) => i + 1);

    const badgeStyle = (st?: string): React.CSSProperties => {
        if (st === 'P') return { background: '#dcfce7', color: '#15803d', border: '1px solid #86efac' };
        if (st === 'A') return { background: '#fee2e2', color: '#b91c1c', border: '1px solid #fca5a5' };
        if (st === 'L') return { background: '#dbeafe', color: '#1d4ed8', border: '1px solid #93c5fd' };
        return { background: 'var(--color-surface-secondary)', color: 'var(--color-text-muted)', border: '1px solid var(--color-border)' };
    };

    if (loading) return <LoadingState message={`Loading Indirect Staff Attendance (${month})...`} />;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            {/* Top Controls */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', background: 'var(--color-surface)', padding: '14px 18px', borderRadius: '10px', border: '1px solid var(--color-border)' }}>
                <div>
                    <h3 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 700 }}>Indirect Staff Attendance ({month})</h3>
                    <div style={{ fontSize: '0.8rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                        <strong>P</strong> = Present (Full Day Salary) • <strong>A</strong> = Absent (No Salary) • <strong>L</strong> = Paid Leave (Full Day Salary &amp; Deducts Annual Quota) • Calendar Month: <strong>{daysInMonth} Days</strong>
                    </div>
                </div>
                <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                    <input
                        type="month"
                        value={month}
                        onChange={(e) => setMonth(e.target.value)}
                        style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)' }}
                    />
                    <input
                        type="text"
                        placeholder="Search staff name, code..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', width: '200px' }}
                    />
                    <Button variant="primary" size="sm" onClick={handleMarkAllPresentForMonth} loading={bulkBusy}>
                        Mark Unmarked Days &apos;P&apos;
                    </Button>
                </div>
            </div>

            {/* Matrix Table */}
            <div style={{ background: 'var(--color-surface)', borderRadius: '10px', border: '1px solid var(--color-border)', overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.78rem' }}>
                    <thead>
                        <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)' }}>
                            <th style={{ padding: '8px 10px', textAlign: 'left', position: 'sticky', left: 0, background: 'var(--color-surface-secondary)', zIndex: 2, minWidth: '170px' }}>Staff / Compensation</th>
                            <th style={{ padding: '8px 8px', textAlign: 'center', minWidth: '90px' }}>Leave Bal</th>
                            {dayHeaders.map((d) => (
                                <th key={d} style={{ padding: '6px 3px', textAlign: 'center', minWidth: '28px' }}>{d}</th>
                            ))}
                            <th style={{ padding: '8px 8px', textAlign: 'center' }}>P / L / A</th>
                            <th style={{ padding: '8px 10px', textAlign: 'right', minWidth: '110px' }}>Earned Gross</th>
                        </tr>
                    </thead>
                    <tbody>
                        {filteredEmployees.length === 0 ? (
                            <tr>
                                <td colSpan={dayHeaders.length + 4} style={{ padding: '28px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                    No active Indirect Staff found. Assign Classification = INDIRECT in Guards &amp; Staff.
                                </td>
                            </tr>
                        ) : filteredEmployees.map((emp) => (
                            <tr key={emp.employee_id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                <td style={{ padding: '8px 10px', position: 'sticky', left: 0, background: 'var(--color-surface)', zIndex: 1, borderRight: '1px solid var(--color-border)' }}>
                                    <div style={{ fontWeight: 700, color: 'var(--color-text)' }}>{emp.employee_name}</div>
                                    <div style={{ fontSize: '0.7rem', color: 'var(--color-text-muted)' }}>
                                        {emp.employee_code} {emp.designation_name ? `• ${emp.designation_name}` : ''}
                                    </div>
                                    <div style={{ fontSize: '0.68rem', color: '#0369a1', fontWeight: 600 }}>
                                        Pkg: PKR {emp.compensation.monthly_package_total.toLocaleString()} ({emp.compensation.per_day_rate.toLocaleString()}/d)
                                    </div>
                                </td>
                                <td style={{ padding: '6px 8px', textAlign: 'center' }}>
                                    <div style={{ fontWeight: 700, color: emp.leave_quota.remaining_leaves <= 0 ? '#dc2626' : '#15803d' }}>
                                        {emp.leave_quota.remaining_leaves}/{emp.leave_quota.annual_allotment}
                                    </div>
                                    <div style={{ fontSize: '0.68rem', color: 'var(--color-text-muted)' }}>Rem ({emp.leave_quota.year})</div>
                                </td>
                                {dayHeaders.map((d) => {
                                    const dtStr = `${month}-${String(d).padStart(2, '0')}`;
                                    const st = emp.days[dtStr] || '';
                                    const isSaving = savingKey === `${emp.employee_id}-${dtStr}`;
                                    return (
                                        <td key={d} style={{ padding: '3px 2px', textAlign: 'center' }}>
                                            <button
                                                type="button"
                                                disabled={isSaving}
                                                title={`Click to cycle: Empty -> P -> A -> L (${dtStr})`}
                                                onClick={() => cycleOrSetStatus(emp, d)}
                                                style={{
                                                    width: '24px',
                                                    height: '24px',
                                                    borderRadius: '5px',
                                                    fontSize: '0.72rem',
                                                    fontWeight: 800,
                                                    cursor: isSaving ? 'wait' : 'pointer',
                                                    ...badgeStyle(st),
                                                }}
                                            >
                                                {isSaving ? '·' : st || '-'}
                                            </button>
                                        </td>
                                    );
                                })}
                                <td style={{ padding: '6px 8px', textAlign: 'center', fontWeight: 600 }}>
                                    <span style={{ color: '#15803d' }}>{emp.compensation.present_days}P</span> /{' '}
                                    <span style={{ color: '#1d4ed8' }}>{emp.compensation.leave_days}L</span> /{' '}
                                    <span style={{ color: '#b91c1c' }}>{emp.compensation.absent_days}A</span>
                                    <div style={{ fontSize: '0.68rem', color: 'var(--color-text-muted)' }}>Paid: {emp.compensation.paid_days}D</div>
                                </td>
                                <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 800, color: '#059669' }}>
                                    PKR {emp.earned_gross.toLocaleString()}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
};
