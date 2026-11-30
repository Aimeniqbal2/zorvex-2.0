import React, { useMemo, useState } from 'react';
import type { BlacklistedEmployeeItem } from '../types';
import { apiClient } from '../../../api/client';
import { executeExecutiveApproval } from '../api';
import { useToastStore } from '../../../stores/toastStore';

interface BlacklistRegistryTabProps {
    records: BlacklistedEmployeeItem[];
    summary?: {
        active_count: number;
        delisted_count: number;
        can_manage_blacklist: boolean;
    };
    onRefresh: () => void;
}

export const BlacklistRegistryTab: React.FC<BlacklistRegistryTabProps> = ({
    records,
    summary,
    onRefresh,
}) => {
    const [searchQuery, setSearchQuery] = useState('');
    const [statusFilter, setStatusFilter] = useState<'ACTIVE' | 'DELISTED' | 'ALL'>('ACTIVE');

    // Delist dialog state
    const [delistingEntry, setDelistingEntry] = useState<BlacklistedEmployeeItem | null>(null);
    const [delistReason, setDelistReason] = useState('');
    const [delistSubmitting, setDelistSubmitting] = useState(false);

    // Rehire dialog state
    const [rehiringEntry, setRehiringEntry] = useState<BlacklistedEmployeeItem | null>(null);
    const [newCode, setNewCode] = useState('');
    const [rehireDate, setRehireDate] = useState(() => new Date().toISOString().split('T')[0]);
    const [rehireNotes, setRehireNotes] = useState('');
    const [rehireSubmitting, setRehireSubmitting] = useState(false);

    const canManage = Boolean(summary?.can_manage_blacklist);

    const filteredRecords = useMemo(() => {
        const q = searchQuery.trim().toLowerCase();
        return (records || []).filter((item) => {
            if (statusFilter === 'ACTIVE' && !item.is_active_blacklist) return false;
            if (statusFilter === 'DELISTED' && item.is_active_blacklist) return false;
            if (!q) return true;
            return (
                (item.full_name || '').toLowerCase().includes(q) ||
                (item.cnic_number || '').toLowerCase().includes(q) ||
                (item.phone_number || '').toLowerCase().includes(q) ||
                (item.previous_employee_code || '').toLowerCase().includes(q) ||
                (item.reason || '').toLowerCase().includes(q)
            );
        });
    }, [records, searchQuery, statusFilter]);

    const handleConfirmDelist = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!delistingEntry) return;
        if (!delistReason.trim()) {
            useToastStore.getState().error('Please provide an executive reason for delisting.');
            return;
        }
        setDelistSubmitting(true);
        try {
            const res = await executeExecutiveApproval(
                delistingEntry.id,
                'BLACKLIST_DELIST',
                'APPROVE',
                delistReason.trim()
            );
            useToastStore.getState().success(res.message || 'Individual delisted from Blacklist.');
            setDelistingEntry(null);
            setDelistReason('');
            onRefresh();
        } catch (err: any) {
            useToastStore.getState().error(err?.response?.data?.error || 'Failed to delist blacklisted individual.');
        } finally {
            setDelistSubmitting(false);
        }
    };

    const handleConfirmRehire = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!rehiringEntry || !rehiringEntry.employee) return;
        if (!newCode.trim()) {
            useToastStore.getState().error('A new distinct Employee Code is mandatory for rehire.');
            return;
        }
        setRehireSubmitting(true);
        try {
            await apiClient.post(`/api/hrm/employees/${rehiringEntry.employee}/rehire/`, {
                new_employee_code: newCode.trim(),
                rehire_date: rehireDate,
                notes: rehireNotes.trim() || 'Rehired from Executive Command Cockpit',
            });
            useToastStore.getState().success(`${rehiringEntry.full_name} rehired with new code ${newCode.trim()}.`);
            setRehiringEntry(null);
            setNewCode('');
            setRehireNotes('');
            onRefresh();
        } catch (err: any) {
            useToastStore.getState().error(
                err?.response?.data?.error || err?.response?.data?.detail || 'Failed to rehire employee.'
            );
        } finally {
            setRehireSubmitting(false);
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            {/* Top Executive Governance Banner + KPIs */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                <div style={{
                    background: 'var(--color-surface)',
                    border: '1px solid var(--color-border)',
                    borderRadius: '12px',
                    padding: '16px 20px',
                }}>
                    <div style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
                        Active Blacklisted
                    </div>
                    <div style={{ fontSize: '1.8rem', fontWeight: 900, color: '#dc2626', marginTop: '4px' }}>
                        {summary?.active_count ?? records.filter((r) => r.is_active_blacklist).length}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                        Barred from rehire &amp; deployment
                    </div>
                </div>

                <div style={{
                    background: 'var(--color-surface)',
                    border: '1px solid var(--color-border)',
                    borderRadius: '12px',
                    padding: '16px 20px',
                }}>
                    <div style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
                        Delisted (Cleared by Executive)
                    </div>
                    <div style={{ fontSize: '1.8rem', fontWeight: 900, color: '#059669', marginTop: '4px' }}>
                        {summary?.delisted_count ?? records.filter((r) => !r.is_active_blacklist).length}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                        Eligible for controlled rehire
                    </div>
                </div>

                <div style={{
                    background: 'var(--color-surface)',
                    border: '1px solid var(--color-border)',
                    borderRadius: '12px',
                    padding: '16px 20px',
                }}>
                    <div style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
                        Authorization Level
                    </div>
                    <div style={{ fontSize: '0.95rem', fontWeight: 800, color: canManage ? '#059669' : '#d97706', marginTop: '8px' }}>
                        {canManage ? 'CEO / COO / Admin Authorized' : 'Read-Only Governance View'}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                        Staff &amp; HR accounts cannot delist or rehire blacklisted records.
                    </div>
                </div>
            </div>

            {/* Filter Toolbar */}
            <div style={{
                background: 'var(--color-surface)',
                border: '1px solid var(--color-border)',
                borderRadius: '12px',
                padding: '14px 18px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                flexWrap: 'wrap',
                gap: '12px',
            }}>
                <input
                    type="text"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search by employee name, code, CNIC, phone, or blacklist reason..."
                    style={{
                        flex: '1 1 280px',
                        padding: '8px 12px',
                        borderRadius: '8px',
                        border: '1px solid var(--color-border)',
                        background: 'var(--color-background)',
                        color: 'var(--color-text)',
                        fontSize: '0.85rem',
                    }}
                />
                <div style={{ display: 'flex', gap: '8px' }}>
                    {(['ACTIVE', 'DELISTED', 'ALL'] as const).map((st) => (
                        <button
                            key={st}
                            type="button"
                            onClick={() => setStatusFilter(st)}
                            style={{
                                padding: '7px 14px',
                                borderRadius: '8px',
                                border: statusFilter === st ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                                background: statusFilter === st ? 'var(--color-primary)' : 'var(--color-background)',
                                color: statusFilter === st ? '#ffffff' : 'var(--color-text)',
                                fontSize: '0.8rem',
                                fontWeight: 700,
                                cursor: 'pointer',
                            }}
                        >
                            {st === 'ACTIVE' ? 'Active Blacklist' : st === 'DELISTED' ? 'Delisted' : 'All'}
                        </button>
                    ))}
                </div>
            </div>

            {/* Blacklist Table */}
            <div style={{
                background: 'var(--color-surface)',
                border: '1px solid var(--color-border)',
                borderRadius: '12px',
                overflowX: 'auto',
            }}>
                {filteredRecords.length === 0 ? (
                    <div style={{ padding: '42px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                        No blacklisted employees found matching the selected filter.
                    </div>
                ) : (
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                        <thead>
                            <tr style={{
                                background: 'var(--color-surface-secondary)',
                                borderBottom: '1px solid var(--color-border)',
                                textAlign: 'left',
                            }}>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>Code</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>Employee &amp; Father Name</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>CNIC / Phone</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>Reason for Blacklist</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>Blacklisted Date &amp; By</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)' }}>Status</th>
                                <th style={{ padding: '12px 14px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Executive Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filteredRecords.map((item) => {
                                const canRehireDelisted =
                                    canManage &&
                                    !item.is_active_blacklist &&
                                    Boolean(item.employee) &&
                                    item.employment_status !== 'ACTIVE';
                                return (
                                    <tr key={item.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                        <td style={{ padding: '12px 14px', fontWeight: 700, color: 'var(--color-text)' }}>
                                            {item.previous_employee_code || '—'}
                                        </td>
                                        <td style={{ padding: '12px 14px' }}>
                                            <div style={{ fontWeight: 700, color: 'var(--color-text)' }}>
                                                {item.full_name || '—'}
                                            </div>
                                            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                                                {item.father_name ? `S/O ${item.father_name}` : ''}
                                                {item.designation_name ? ` • ${item.designation_name}` : ''}
                                            </div>
                                        </td>
                                        <td style={{ padding: '12px 14px', color: 'var(--color-text)' }}>
                                            <div>{item.cnic_number || '—'}</div>
                                            <div style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                                                {item.phone_number || '—'}
                                            </div>
                                        </td>
                                        <td style={{ padding: '12px 14px', maxWidth: '280px' }}>
                                            <div style={{ color: '#dc2626', fontWeight: 600 }}>{item.reason || '—'}</div>
                                            {item.category && (
                                                <div style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                                                    Category: {item.category}
                                                </div>
                                            )}
                                        </td>
                                        <td style={{ padding: '12px 14px', color: 'var(--color-text)' }}>
                                            <div>{item.blacklisted_date || item.blacklisted_at?.split('T')[0] || '—'}</div>
                                            <div style={{ fontSize: '0.74rem', color: 'var(--color-text-muted)' }}>
                                                By: {item.blacklisted_by_name || 'HR / System'}
                                            </div>
                                        </td>
                                        <td style={{ padding: '12px 14px' }}>
                                            {item.is_active_blacklist ? (
                                                <span style={{
                                                    padding: '3px 9px',
                                                    borderRadius: '99px',
                                                    background: 'rgba(220, 38, 38, 0.14)',
                                                    color: '#dc2626',
                                                    fontWeight: 700,
                                                    fontSize: '0.74rem',
                                                }}>
                                                    BLACKLISTED
                                                </span>
                                            ) : (
                                                <div>
                                                    <span style={{
                                                        padding: '3px 9px',
                                                        borderRadius: '99px',
                                                        background: 'rgba(5, 150, 105, 0.14)',
                                                        color: '#059669',
                                                        fontWeight: 700,
                                                        fontSize: '0.74rem',
                                                    }}>
                                                        DELISTED
                                                    </span>
                                                    {item.removal_reason && (
                                                        <div style={{ fontSize: '0.72rem', color: 'var(--color-text-muted)', marginTop: '3px' }}>
                                                            {item.removal_reason} ({item.removed_by_name || 'Executive'})
                                                        </div>
                                                    )}
                                                </div>
                                            )}
                                        </td>
                                        <td style={{ padding: '12px 14px', textAlign: 'right' }}>
                                            {item.is_active_blacklist ? (
                                                canManage ? (
                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            setDelistingEntry(item);
                                                            setDelistReason('');
                                                        }}
                                                        style={{
                                                            padding: '6px 12px',
                                                            borderRadius: '6px',
                                                            border: '1px solid #f59e0b',
                                                            background: 'rgba(245, 158, 11, 0.15)',
                                                            color: '#b45309',
                                                            fontSize: '0.78rem',
                                                            fontWeight: 700,
                                                            cursor: 'pointer',
                                                        }}
                                                    >
                                                        Delist / Allow Rehire
                                                    </button>
                                                ) : (
                                                    <span style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                                                        CEO / COO / Admin Only
                                                    </span>
                                                )
                                            ) : canRehireDelisted ? (
                                                <button
                                                    type="button"
                                                    onClick={() => {
                                                        setRehiringEntry(item);
                                                        setNewCode('');
                                                        setRehireDate(new Date().toISOString().split('T')[0]);
                                                        setRehireNotes('');
                                                    }}
                                                    style={{
                                                        padding: '6px 12px',
                                                        borderRadius: '6px',
                                                        border: 'none',
                                                        background: '#059669',
                                                        color: '#ffffff',
                                                        fontSize: '0.78rem',
                                                        fontWeight: 700,
                                                        cursor: 'pointer',
                                                    }}
                                                >
                                                    Rehire Employee
                                                </button>
                                            ) : (
                                                <span style={{ fontSize: '0.75rem', color: 'var(--color-text-muted)' }}>
                                                    {item.employment_status === 'ACTIVE' ? 'Already Active' : 'Cleared'}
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

            {/* Delist Approval Modal */}
            {delistingEntry && (
                <div style={{
                    position: 'fixed',
                    inset: 0,
                    background: 'rgba(15, 23, 42, 0.6)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    zIndex: 1100,
                    padding: '20px',
                }}>
                    <form
                        onSubmit={handleConfirmDelist}
                        style={{
                            width: '100%',
                            maxWidth: '480px',
                            background: 'var(--color-surface)',
                            color: 'var(--color-text)',
                            border: '1px solid var(--color-border)',
                            borderRadius: '12px',
                            padding: '20px',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '14px',
                        }}
                    >
                        <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800 }}>
                            Executive Delist / Allow Rehire
                        </h3>
                        <div style={{
                            padding: '10px 12px',
                            borderRadius: '8px',
                            background: 'var(--color-surface-secondary)',
                            fontSize: '0.84rem',
                        }}>
                            <strong>{delistingEntry.full_name}</strong> ({delistingEntry.previous_employee_code || delistingEntry.cnic_number})
                            <div style={{ color: '#dc2626', marginTop: '4px' }}>
                                Original Blacklist Reason: {delistingEntry.reason}
                            </div>
                        </div>
                        <div>
                            <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: '6px' }}>
                                Executive Approval Reason for Delisting *
                            </label>
                            <textarea
                                rows={3}
                                required
                                value={delistReason}
                                onChange={(e) => setDelistReason(e.target.value)}
                                placeholder="Specify CEO/COO/Admin clearance remarks..."
                                style={{
                                    width: '100%',
                                    padding: '8px 10px',
                                    borderRadius: '8px',
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-background)',
                                    color: 'var(--color-text)',
                                    fontSize: '0.85rem',
                                }}
                            />
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                            <button
                                type="button"
                                onClick={() => setDelistingEntry(null)}
                                style={{
                                    padding: '8px 14px',
                                    borderRadius: '8px',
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
                                disabled={delistSubmitting}
                                style={{
                                    padding: '8px 16px',
                                    borderRadius: '8px',
                                    border: 'none',
                                    background: '#059669',
                                    color: '#ffffff',
                                    fontWeight: 700,
                                    cursor: 'pointer',
                                }}
                            >
                                {delistSubmitting ? 'Delisting...' : 'Confirm Delist & Allow Rehire'}
                            </button>
                        </div>
                    </form>
                </div>
            )}

            {/* Rehire Employee Modal */}
            {rehiringEntry && (
                <div style={{
                    position: 'fixed',
                    inset: 0,
                    background: 'rgba(15, 23, 42, 0.6)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    zIndex: 1100,
                    padding: '20px',
                }}>
                    <form
                        onSubmit={handleConfirmRehire}
                        style={{
                            width: '100%',
                            maxWidth: '480px',
                            background: 'var(--color-surface)',
                            color: 'var(--color-text)',
                            border: '1px solid var(--color-border)',
                            borderRadius: '12px',
                            padding: '20px',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: '14px',
                        }}
                    >
                        <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800 }}>
                            Executive Rehire — Assign New Code
                        </h3>
                        <div style={{
                            padding: '10px 12px',
                            borderRadius: '8px',
                            background: 'var(--color-surface-secondary)',
                            fontSize: '0.84rem',
                        }}>
                            Rehiring <strong>{rehiringEntry.full_name}</strong> (Old Code: {rehiringEntry.previous_employee_code || '—'})
                        </div>
                        <div>
                            <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: '4px' }}>
                                New Employee Code *
                            </label>
                            <input
                                type="text"
                                required
                                value={newCode}
                                onChange={(e) => setNewCode(e.target.value)}
                                placeholder="Must be a NEW distinct employee code"
                                style={{
                                    width: '100%',
                                    padding: '8px 10px',
                                    borderRadius: '8px',
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-background)',
                                    color: 'var(--color-text)',
                                    fontSize: '0.85rem',
                                }}
                            />
                        </div>
                        <div>
                            <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: '4px' }}>
                                Rehire Date *
                            </label>
                            <input
                                type="date"
                                required
                                value={rehireDate}
                                onChange={(e) => setRehireDate(e.target.value)}
                                style={{
                                    width: '100%',
                                    padding: '8px 10px',
                                    borderRadius: '8px',
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-background)',
                                    color: 'var(--color-text)',
                                    fontSize: '0.85rem',
                                }}
                            />
                        </div>
                        <div>
                            <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, marginBottom: '4px' }}>
                                Executive Rehire Notes
                            </label>
                            <input
                                type="text"
                                value={rehireNotes}
                                onChange={(e) => setRehireNotes(e.target.value)}
                                placeholder="Remarks..."
                                style={{
                                    width: '100%',
                                    padding: '8px 10px',
                                    borderRadius: '8px',
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-background)',
                                    color: 'var(--color-text)',
                                    fontSize: '0.85rem',
                                }}
                            />
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                            <button
                                type="button"
                                onClick={() => setRehiringEntry(null)}
                                style={{
                                    padding: '8px 14px',
                                    borderRadius: '8px',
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
                                disabled={rehireSubmitting}
                                style={{
                                    padding: '8px 16px',
                                    borderRadius: '8px',
                                    border: 'none',
                                    background: '#059669',
                                    color: '#ffffff',
                                    fontWeight: 700,
                                    cursor: 'pointer',
                                }}
                            >
                                {rehireSubmitting ? 'Processing...' : 'Confirm Rehire'}
                            </button>
                        </div>
                    </form>
                </div>
            )}
        </div>
    );
};
