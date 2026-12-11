import React from 'react';
import type { ExecutiveCommandData } from '../types';

interface OperationsPerformanceTabProps {
    data: ExecutiveCommandData;
}

export const OperationsPerformanceTab: React.FC<OperationsPerformanceTabProps> = ({ data }) => {
    const { kpis, restricted_guards_list = [], duty_verification_summary } = data;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* Top Operational Delivery Metrics */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Active Guarded Sites</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#092453', marginTop: '4px' }}>
                        {kpis.active_sites_count} Sites
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Across all operating stations</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Guarded Post Fulfillment</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: kpis.fulfillment_rate_pct >= 95 ? '#059669' : '#dc2626', marginTop: '4px' }}>
                        {kpis.fulfillment_rate_pct}%
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>{kpis.vacancies_count} Vacancies across posts</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Total Active Workforce</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#2563eb', marginTop: '4px' }}>
                        {kpis.active_workforce_count} Guards
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>{kpis.restricted_guards_count} Restricted by HR</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Incident Severity Radar</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: kpis.incident_count === 0 ? '#059669' : '#e11d48', marginTop: '4px' }}>
                        {kpis.incident_count} Incidents
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Reported in selected period</div>
                </div>
            </div>

            {/* Live Restricted Guards & Duty Verification Data Panels */}
            <div style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
                gap: '20px'
            }}>
                {/* HR Restricted Guards List */}
                <div style={{ background: '#ffffff', borderRadius: '14px', padding: '20px', border: '1px solid #e2e8f0', boxShadow: '0 2px 6px rgba(0,0,0,0.02)' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <i className="bx bx-lock-alt" style={{ fontSize: '1.4rem', color: '#e11d48' }}></i>
                            <h4 style={{ margin: 0, fontSize: '1rem', fontWeight: 800, color: '#0f172a' }}>HR Restricted Guards ({kpis.restricted_guards_count})</h4>
                        </div>
                        <span style={{ fontSize: '0.72rem', fontWeight: 700, background: '#fee2e2', color: '#b91c1c', padding: '2px 8px', borderRadius: '6px' }}>
                            Protected Roster
                        </span>
                    </div>
                    {restricted_guards_list.length === 0 ? (
                        <div style={{ padding: '24px', textAlign: 'center', color: '#64748b', fontSize: '0.85rem' }}>
                            No guards are currently under HR site restriction.
                        </div>
                    ) : (
                        <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid #f1f5f9', borderRadius: '8px' }}>
                            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                                <thead>
                                    <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
                                        <th style={{ padding: '8px 10px' }}>OSS #</th>
                                        <th style={{ padding: '8px 10px' }}>Guard Name</th>
                                        <th style={{ padding: '8px 10px' }}>Designation</th>
                                        <th style={{ padding: '8px 10px' }}>Status</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {restricted_guards_list.map((g) => (
                                        <tr key={g.id} style={{ borderBottom: '1px solid #f1f5f9' }}>
                                            <td style={{ padding: '8px 10px', fontWeight: 700, color: '#1d4ed8' }}>{g.employee_code || '-'}</td>
                                            <td style={{ padding: '8px 10px', fontWeight: 600, color: '#0f172a' }}>{g.full_name}</td>
                                            <td style={{ padding: '8px 10px', color: '#64748b' }}>{g.designation || '-'}</td>
                                            <td style={{ padding: '8px 10px' }}>
                                                <span style={{ fontSize: '0.7rem', fontWeight: 700, background: '#ecfdf5', color: '#059669', padding: '2px 6px', borderRadius: '4px' }}>
                                                    {g.status}
                                                </span>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>

                {/* Duty Verification & Muster Breakdown */}
                <div style={{ background: '#ffffff', borderRadius: '14px', padding: '20px', border: '1px solid #e2e8f0', boxShadow: '0 2px 6px rgba(0,0,0,0.02)' }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <i className="bx bx-check-shield" style={{ fontSize: '1.4rem', color: '#059669' }}></i>
                            <h4 style={{ margin: 0, fontSize: '1rem', fontWeight: 800, color: '#0f172a' }}>Duty Verification &amp; Muster Breakdown</h4>
                        </div>
                        <span style={{ fontSize: '0.72rem', fontWeight: 700, background: '#ecfdf5', color: '#059669', padding: '2px 8px', borderRadius: '6px' }}>
                            {duty_verification_summary?.total_records || 0} Duty Logs
                        </span>
                    </div>
                    {!duty_verification_summary || duty_verification_summary.by_status.length === 0 ? (
                        <div style={{ padding: '24px', textAlign: 'center', color: '#64748b', fontSize: '0.85rem' }}>
                            No duty pay verification records logged for the selected period.
                        </div>
                    ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                            <div style={{ maxHeight: '220px', overflowY: 'auto', border: '1px solid #f1f5f9', borderRadius: '8px' }}>
                                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
                                    <thead>
                                        <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
                                            <th style={{ padding: '8px 10px' }}>Attendance Status</th>
                                            <th style={{ padding: '8px 10px', textAlign: 'right' }}>Shifts / Days</th>
                                            <th style={{ padding: '8px 10px', textAlign: 'right' }}>Verified Wages (PKR)</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {duty_verification_summary.by_status.map((row) => (
                                            <tr key={row.status} style={{ borderBottom: '1px solid #f1f5f9' }}>
                                                <td style={{ padding: '8px 10px', fontWeight: 700, color: '#0f172a' }}>{row.status.replace(/_/g, ' ')}</td>
                                                <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 600 }}>{row.count.toLocaleString()}</td>
                                                <td style={{ padding: '8px 10px', textAlign: 'right', fontWeight: 700, color: '#059669' }}>₨ {row.amount.toLocaleString()}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', paddingTop: '6px', borderTop: '1px solid #f1f5f9' }}>
                                <span style={{ color: '#64748b' }}>Regular Wages: <strong style={{ color: '#0f172a' }}>₨ {duty_verification_summary.regular_wages.toLocaleString()}</strong></span>
                                <span style={{ color: '#64748b' }}>Overtime Wages: <strong style={{ color: '#b45309' }}>₨ {duty_verification_summary.overtime_wages.toLocaleString()}</strong></span>
                            </div>
                        </div>
                    )}
                </div>
            </div>
        </div>
    );
};
