import React, { useState } from 'react';
import type { ApprovalsQueueItem } from '../types';
import { executeExecutiveApproval } from '../api';
import { useToastStore } from '../../../stores/toastStore';

interface ApprovalsHubTabProps {
    approvals: ApprovalsQueueItem[];
    onRefresh: () => void;
}

export const ApprovalsHubTab: React.FC<ApprovalsHubTabProps> = ({ approvals, onRefresh }) => {
    const { addToast } = useToastStore();
    const [executingId, setExecutingId] = useState<string | null>(null);

    const handleAction = async (item: ApprovalsQueueItem, action: 'APPROVE' | 'REJECT') => {
        const unitLabel = item.category === 'LEAVE_REQUEST'
            ? `${item.amount} Day(s)`
            : `₨ ${item.amount.toLocaleString()}`;
        const confirmMsg = `${action === 'APPROVE' ? 'Approve' : 'Reject'} request "${item.title}" (${item.reference_number}) — ${unitLabel}?`;
        if (!window.confirm(confirmMsg)) return;

        setExecutingId(item.id);
        try {
            const res = await executeExecutiveApproval(item.id, item.category, action);
            addToast('success', res.message || `Successfully executed ${action.toLowerCase()} action.`);
            onRefresh();
        } catch (err: any) {
            console.error('Failed executing approval action:', err);
            addToast('error', err?.response?.data?.error || 'Failed executing approval action.');
        } finally {
            setExecutingId(null);
        }
    };

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            <div style={{ background: '#ffffff', borderRadius: '16px', border: '1px solid #e2e8f0', padding: '24px', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px', flexWrap: 'wrap', gap: '10px' }}>
                    <div>
                        <h4 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800, color: '#0f172a' }}>
                            Executive Governance & Approvals Console
                        </h4>
                        <div style={{ fontSize: '0.82rem', color: '#64748b', marginTop: '2px' }}>
                            Direct CEO sign-off on vendor purchase orders, temporary deployments, and cross-departmental expenditures
                        </div>
                    </div>
                    <span style={{
                        background: approvals.length > 0 ? '#fee2e2' : '#ecfdf5',
                        color: approvals.length > 0 ? '#b91c1c' : '#059669',
                        fontWeight: 800,
                        padding: '4px 12px',
                        borderRadius: '8px',
                        fontSize: '0.8rem'
                    }}>
                        {approvals.length} Requests Awaiting CEO Action
                    </span>
                </div>

                {approvals.length === 0 ? (
                    <div style={{ padding: '60px 20px', textAlign: 'center', color: '#64748b' }}>
                        <i className="bx bx-check-circle" style={{ fontSize: '3rem', color: '#10b981', display: 'block', marginBottom: '12px' }}></i>
                        <div style={{ fontSize: '1.1rem', fontWeight: 800, color: '#0f172a' }}>All Clear! No Pending Approvals</div>
                        <div style={{ fontSize: '0.85rem', marginTop: '4px' }}>
                            Every purchase order, operational exception, and payroll advance has been sanctioned.
                        </div>
                    </div>
                ) : (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                        {approvals.map((item) => {
                            const isBusy = executingId === item.id;
                            return (
                                <div
                                    key={item.id}
                                    style={{
                                        border: '1px solid #e2e8f0',
                                        borderRadius: '12px',
                                        padding: '16px 20px',
                                        background: '#f8fafc',
                                        display: 'flex',
                                        alignItems: 'center',
                                        justifyContent: 'space-between',
                                        flexWrap: 'wrap',
                                        gap: '16px'
                                    }}
                                >
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                                        <div style={{
                                            width: '42px',
                                            height: '42px',
                                            borderRadius: '10px',
                                            background: item.category === 'PROCUREMENT' ? '#eff6ff' : '#ecfdf5',
                                            color: item.category === 'PROCUREMENT' ? '#2563eb' : '#059669',
                                            display: 'flex',
                                            alignItems: 'center',
                                            justifyContent: 'center',
                                            fontSize: '1.3rem'
                                        }}>
                                            <i className={`bx ${item.icon}`}></i>
                                        </div>
                                        <div>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                                <h5 style={{ margin: 0, fontSize: '0.98rem', fontWeight: 800, color: '#0f172a' }}>
                                                    {item.title}
                                                </h5>
                                                <span style={{ fontSize: '0.7rem', fontWeight: 700, background: '#e2e8f0', color: '#334155', padding: '1px 6px', borderRadius: '4px' }}>
                                                    {item.reference_number}
                                                </span>
                                            </div>
                                            <div style={{ fontSize: '0.78rem', color: '#64748b', marginTop: '3px' }}>
                                                {item.description} • Initiated by <strong>{item.requested_by}</strong> on {item.date}
                                            </div>
                                        </div>
                                    </div>

                                    <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                                        <div style={{ textAlign: 'right' }}>
                                            <div style={{ fontSize: '1.15rem', fontWeight: 900, color: '#0f172a' }}>
                                                {item.category === 'LEAVE_REQUEST'
                                                    ? `${item.amount} Day${item.amount === 1 ? '' : 's'}`
                                                    : `₨ ${item.amount.toLocaleString()}`}
                                            </div>
                                            <span style={{ fontSize: '0.7rem', fontWeight: 800, color: '#64748b', textTransform: 'uppercase' }}>
                                                {item.category_label}
                                            </span>
                                        </div>

                                        <div style={{ display: 'flex', gap: '8px' }}>
                                            <button
                                                type="button"
                                                disabled={isBusy}
                                                onClick={() => handleAction(item, 'APPROVE')}
                                                style={{
                                                    background: '#059669',
                                                    color: '#ffffff',
                                                    border: 'none',
                                                    padding: '8px 16px',
                                                    borderRadius: '8px',
                                                    fontWeight: 800,
                                                    fontSize: '0.85rem',
                                                    cursor: isBusy ? 'not-allowed' : 'pointer',
                                                    display: 'inline-flex',
                                                    alignItems: 'center',
                                                    gap: '5px'
                                                }}
                                            >
                                                <i className="bx bx-check"></i> Sanction / Approve
                                            </button>
                                            <button
                                                type="button"
                                                disabled={isBusy}
                                                onClick={() => handleAction(item, 'REJECT')}
                                                style={{
                                                    background: '#fee2e2',
                                                    color: '#b91c1c',
                                                    border: '1px solid #fca5a5',
                                                    padding: '8px 14px',
                                                    borderRadius: '8px',
                                                    fontWeight: 700,
                                                    fontSize: '0.85rem',
                                                    cursor: isBusy ? 'not-allowed' : 'pointer'
                                                }}
                                            >
                                                Reject
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>
        </div>
    );
};
