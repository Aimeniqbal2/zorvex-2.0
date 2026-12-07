import React, { useState, useEffect, useCallback } from 'react';
import { apiClient } from '../api';
import type { LeaveRequest } from '../types';

import { Button } from '../../../components/ui/Button';
import { DataTable } from '../../../components/tables/DataTable';
import type { Column } from '../../../components/tables/DataTable';
import { LoadingState } from '../../../components/ui/LoadingState';
import { ErrorState } from '../../../components/ui/ErrorState';
import { Badge } from '../../../components/ui/Badge';
import { LeaveRequestModal } from './LeaveRequestModal';
import { LeaveTypesList } from './LeaveTypesList';
import { useToastStore } from '../../../stores/toastStore';

interface IndirectQuotaItem {
    id: string;
    employee_id: string;
    employee_code: string;
    employee_name: string;
    designation_name: string;
    department_name: string;
    year: number;
    annual_allotment: number;
    used_leaves: number;
    remaining_leaves: number;
    notes: string;
}

export const LeaveList: React.FC = () => {
    const [requests, setRequests] = useState<LeaveRequest[]>([]);
    const [quotas, setQuotas] = useState<IndirectQuotaItem[]>([]);
    const [quotaYear, setQuotaYear] = useState<number>(new Date().getFullYear());
    const [quotaEdits, setQuotaEdits] = useState<Record<string, string>>({});
    const [savingQuotaEmpId, setSavingQuotaEmpId] = useState<string | null>(null);
    const [busyReqId, setBusyReqId] = useState<string | null>(null);

    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [view, setView] = useState<'requests' | 'quotas' | 'types'>('requests');
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [selectedRequest, setSelectedRequest] = useState<LeaveRequest | null>(null);

    const fetchData = useCallback(async () => {
        setLoading(true);
        try {
            if (view === 'requests') {
                const reqRes = await apiClient.get('/api/hrm/leave-requests/');
                const reqData = reqRes.data.results || (Array.isArray(reqRes.data) ? reqRes.data : []);
                setRequests(reqData);
            } else if (view === 'quotas') {
                const qRes = await apiClient.get('/api/hrm/indirect-staff/leave-quotas/', {
                    params: { year: quotaYear },
                });
                const list: IndirectQuotaItem[] = qRes.data?.results || [];
                setQuotas(list);
                const map: Record<string, string> = {};
                list.forEach((item) => {
                    map[item.employee_id] = String(item.annual_allotment);
                });
                setQuotaEdits(map);
            }
            setError(null);
        } catch (err: any) {
            setError(err?.response?.data?.detail || err.message || 'Failed to load leave data');
        } finally {
            setLoading(false);
        }
    }, [view, quotaYear]);

    useEffect(() => {
        if (view !== 'types') {
            fetchData();
        }
    }, [view, fetchData]);

    if (view === 'types') {
        return <LeaveTypesList onBack={() => setView('requests')} />;
    }

    const handleStatusChange = async (id: string, status: string) => {
        setBusyReqId(id);
        try {
            await apiClient.patch(`/api/hrm/leave-requests/${id}/`, { status });
            useToastStore.getState().success(`Leave request ${status.toLowerCase()}.`);
            fetchData();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || err.message || 'Failed to update leave status.');
        } finally {
            setBusyReqId(null);
        }
    };

    const handleSendToCeo = async (id: string) => {
        setBusyReqId(id);
        try {
            const res = await apiClient.post(`/api/hrm/leave-requests/${id}/send-to-ceo/`);
            useToastStore.getState().success(res.data?.message || 'Sent to CEO Executive Command for approval.');
            fetchData();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Failed to send to CEO.');
        } finally {
            setBusyReqId(null);
        }
    };

    const handleApplyToAttendance = async (id: string) => {
        setBusyReqId(id);
        try {
            const res = await apiClient.post(`/api/hrm/leave-requests/${id}/apply-to-attendance/`);
            useToastStore.getState().success(`Applied Paid Leave ('L') for ${res.data?.applied_days || 0} day(s) in Staff Attendance.`);
            fetchData();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || err?.response?.data?.error || 'Failed to apply leave to Staff Attendance.');
        } finally {
            setBusyReqId(null);
        }
    };

    const handleSaveQuota = async (item: IndirectQuotaItem) => {
        const val = Number(quotaEdits[item.employee_id]);
        if (!Number.isFinite(val) || val < 0) {
            useToastStore.getState().error('Enter a valid non-negative leave allotment.');
            return;
        }
        setSavingQuotaEmpId(item.employee_id);
        try {
            await apiClient.post('/api/hrm/indirect-staff/update-leave-quota/', {
                employee_id: item.employee_id,
                year: quotaYear,
                annual_allotment: val,
            });
            useToastStore.getState().success(`Updated ${item.employee_name}'s ${quotaYear} leave allotment to ${val} days.`);
            fetchData();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update leave allotment.');
        } finally {
            setSavingQuotaEmpId(null);
        }
    };

    const columns: Column<LeaveRequest>[] = [
        { key: 'Employee', header: 'Employee', render: (l: any) => (
            <div>
                <div style={{ fontWeight: 600 }}>{l.employee_name || l.employee}</div>
                {l.employee_code && <div style={{ fontSize: '0.74rem', color: 'var(--color-text-muted)' }}>{l.employee_code}</div>}
            </div>
        )},
        { key: 'Type', header: 'Leave Type', render: (l: any) => l.leave_type_name || l.leave_type },
        { key: 'Dates', header: 'Dates', render: (l: LeaveRequest) => `${l.start_date} to ${l.end_date}` },
        { key: 'Days', header: 'Days', render: (l: LeaveRequest) => l.total_days || (l as any).requested_days },
        { key: 'Status', header: 'Approval Status', render: (l: any) => (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                <Badge variant={l.status === 'APPROVED' ? 'success' : l.status === 'PENDING' ? 'warning' : l.status === 'REJECTED' ? 'danger' : 'default'}>
                    {l.status}
                </Badge>
                {l.send_to_ceo && l.status === 'PENDING' && (
                    <span style={{ fontSize: '0.7rem', color: '#0369a1', fontWeight: 600 }}>Sent to CEO Cockpit</span>
                )}
                {l.applied_to_attendance && (
                    <span style={{ fontSize: '0.7rem', color: '#15803d', fontWeight: 600 }}>Applied (&apos;L&apos;) in Attendance</span>
                )}
            </div>
        )},
        { key: 'actions', header: 'Actions', render: (l: any) => (
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {l.status === 'PENDING' && !l.send_to_ceo && (
                    <Button size="sm" variant="primary" disabled={busyReqId === l.id} onClick={() => handleSendToCeo(l.id)}>
                        Send to CEO
                    </Button>
                )}
                {l.status === 'PENDING' && (
                    <>
                        <Button size="sm" variant="secondary" disabled={busyReqId === l.id} onClick={() => handleStatusChange(l.id, 'APPROVED')}>Approve</Button>
                        <Button size="sm" variant="secondary" disabled={busyReqId === l.id} onClick={() => handleStatusChange(l.id, 'REJECTED')}>Reject</Button>
                    </>
                )}
                {l.status === 'APPROVED' && !l.applied_to_attendance && (
                    <Button size="sm" variant="primary" disabled={busyReqId === l.id} onClick={() => handleApplyToAttendance(l.id)}>
                        Apply &apos;L&apos; to Attendance
                    </Button>
                )}
                <Button size="sm" variant="secondary" onClick={() => { setSelectedRequest(l); setIsModalOpen(true); }}>Edit/View</Button>
            </div>
        )}
    ];

    if (loading) return <LoadingState message="Loading leaves..." />;
    if (error) return <ErrorState message={error} onRetry={fetchData} />;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                <div style={{ display: 'flex', gap: '8px' }}>
                    <Button variant={view === 'requests' ? 'primary' : 'secondary'} onClick={() => setView('requests')}>
                        Leave Requests &amp; CEO Approval
                    </Button>
                    <Button variant={view === 'quotas' ? 'primary' : 'secondary'} onClick={() => setView('quotas')}>
                        Indirect Staff Leave Allotments
                    </Button>
                    <Button variant="secondary" onClick={() => setView('types')}>
                        Leave Types
                    </Button>
                </div>
                {view === 'requests' && (
                    <Button variant="primary" onClick={() => { setSelectedRequest(null); setIsModalOpen(true); }}>
                        + Request Leave
                    </Button>
                )}
                {view === 'quotas' && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        <label style={{ fontSize: '0.84rem', fontWeight: 600 }}>Calendar Year:</label>
                        <select
                            value={quotaYear}
                            onChange={(e) => setQuotaYear(Number(e.target.value))}
                            style={{ padding: '6px 10px', borderRadius: '6px', border: '1px solid var(--color-border)' }}
                        >
                            {[new Date().getFullYear() - 1, new Date().getFullYear(), new Date().getFullYear() + 1].map((yr) => (
                                <option key={yr} value={yr}>{yr}</option>
                            ))}
                        </select>
                    </div>
                )}
            </div>

            {view === 'requests' && (
                <DataTable columns={columns} data={requests} keyExtractor={(item: any) => item.id} />
            )}

            {view === 'quotas' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                    <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(2, 132, 199, 0.08)', border: '1px solid rgba(2, 132, 199, 0.25)', fontSize: '0.82rem', color: '#0369a1' }}>
                        <strong>1st January Automatic Renewal Rule:</strong> Every Indirect employee receives a fresh annual leave allotment on Jan 1 of each year. Unused leaves from the prior year automatically expire (zero carry-forward). Paid Leaves (&apos;L&apos;) marked in Staff Attendance automatically deduct from Remaining Leaves.
                    </div>
                    <div style={{ background: 'var(--color-surface)', borderRadius: '10px', border: '1px solid var(--color-border)', overflowX: 'auto' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                            <thead>
                                <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                                    <th style={{ padding: '10px 14px' }}>Employee</th>
                                    <th style={{ padding: '10px 14px' }}>Designation</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'center' }}>Year</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'center' }}>Annual Allotment</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'center' }}>Used (&apos;L&apos;)</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'center' }}>Remaining</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'right' }}>Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                {quotas.length === 0 ? (
                                    <tr>
                                        <td colSpan={7} style={{ padding: '24px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                            No Indirect Staff employees found. Set employee Classification = INDIRECT to manage annual leaves here.
                                        </td>
                                    </tr>
                                ) : quotas.map((q) => (
                                    <tr key={q.employee_id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                        <td style={{ padding: '10px 14px' }}>
                                            <div style={{ fontWeight: 700 }}>{q.employee_name}</div>
                                            <div style={{ fontSize: '0.74rem', color: 'var(--color-text-muted)' }}>{q.employee_code}</div>
                                        </td>
                                        <td style={{ padding: '10px 14px' }}>{q.designation_name || '—'}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 600 }}>{q.year}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center' }}>
                                            <input
                                                type="number"
                                                min="0"
                                                step="1"
                                                value={quotaEdits[q.employee_id] ?? String(q.annual_allotment)}
                                                onChange={(e) => setQuotaEdits((prev) => ({ ...prev, [q.employee_id]: e.target.value }))}
                                                style={{ width: '72px', padding: '4px 8px', textAlign: 'center', borderRadius: '6px', border: '1px solid var(--color-border)' }}
                                            />
                                        </td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 700, color: '#0284c7' }}>{q.used_leaves}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 800, color: q.remaining_leaves <= 0 ? '#dc2626' : '#16a34a' }}>
                                            {q.remaining_leaves}
                                        </td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right' }}>
                                            <Button
                                                size="sm"
                                                variant="primary"
                                                disabled={savingQuotaEmpId === q.employee_id}
                                                onClick={() => handleSaveQuota(q)}
                                            >
                                                {savingQuotaEmpId === q.employee_id ? 'Saving...' : 'Update Quota'}
                                            </Button>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}

            <LeaveRequestModal
                isOpen={isModalOpen}
                onClose={() => setIsModalOpen(false)}
                onSave={fetchData}
                leaveRequest={selectedRequest}
            />
        </div>
    );
};
