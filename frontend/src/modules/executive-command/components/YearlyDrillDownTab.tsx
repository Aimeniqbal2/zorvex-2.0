import React from 'react';
import type { ExecutiveCommandData } from '../types';

interface YearlyDrillDownTabProps {
    data: ExecutiveCommandData;
}

export const YearlyDrillDownTab: React.FC<YearlyDrillDownTabProps> = ({ data }) => {
    const { trajectory_12m } = data;

    const totalBilled = trajectory_12m.reduce((acc, m) => acc + m.billed, 0);
    const totalPayroll = trajectory_12m.reduce((acc, m) => acc + m.payroll, 0);
    const totalMargin = totalBilled - totalPayroll;
    const avgMarginPct = totalBilled > 0 ? (totalMargin / totalBilled * 100) : 0;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* 12-Month Performance Matrix */}
            <div style={{ background: '#ffffff', borderRadius: '16px', border: '1px solid #e2e8f0', overflow: 'hidden', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)' }}>
                <div style={{ padding: '20px 24px', borderBottom: '1px solid #e2e8f0', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
                    <div>
                        <h4 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800, color: '#0f172a' }}>
                            12-Month Historical Trajectory & Audit Matrix
                        </h4>
                        <div style={{ fontSize: '0.8rem', color: '#64748b', marginTop: '2px' }}>
                            Audited monthly client revenues, guard payroll commitments, and gross operating margins
                        </div>
                    </div>
                    <button
                        type="button"
                        onClick={() => window.print()}
                        style={{
                            background: '#f8fafc',
                            color: '#0f172a',
                            border: '1px solid #cbd5e1',
                            padding: '7px 14px',
                            borderRadius: '8px',
                            fontWeight: 700,
                            fontSize: '0.82rem',
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px'
                        }}
                    >
                        <i className="bx bx-printer"></i> Print Executive Summary
                    </button>
                </div>

                <div style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                        <thead>
                            <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', color: '#475569', textAlign: 'left' }}>
                                <th style={{ padding: '12px 16px', fontWeight: 800 }}>Period / Month</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Total Billed</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Duty Payroll Cost</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Gross Margin</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Margin %</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Performance Tier</th>
                            </tr>
                        </thead>
                        <tbody>
                            {trajectory_12m.map((m, i) => (
                                <tr key={i} style={{ borderBottom: '1px solid #e2e8f0', background: i % 2 === 0 ? '#ffffff' : '#f8fafc' }}>
                                    <td style={{ padding: '12px 16px', fontWeight: 800, color: '#0f172a' }}>
                                        {m.month_label}
                                    </td>
                                    <td style={{ padding: '12px 16px', textAlign: 'right', fontWeight: 800, color: '#0f172a' }}>
                                        ₨ {m.billed.toLocaleString()}
                                    </td>
                                    <td style={{ padding: '12px 16px', textAlign: 'right', color: '#dc2626', fontWeight: 700 }}>
                                        ₨ {m.payroll.toLocaleString()}
                                    </td>
                                    <td style={{ padding: '12px 16px', textAlign: 'right', color: m.gross_margin >= 0 ? '#059669' : '#dc2626', fontWeight: 800 }}>
                                        ₨ {m.gross_margin.toLocaleString()}
                                    </td>
                                    <td style={{ padding: '12px 16px', textAlign: 'center', fontWeight: 800, color: m.margin_pct >= 25 ? '#059669' : '#dc2626' }}>
                                        {m.margin_pct}%
                                    </td>
                                    <td style={{ padding: '12px 16px', textAlign: 'center' }}>
                                        <span style={{
                                            fontSize: '0.72rem',
                                            fontWeight: 800,
                                            padding: '2px 8px',
                                            borderRadius: '4px',
                                            background: m.margin_pct >= 25 ? '#ecfdf5' : '#fef2f2',
                                            color: m.margin_pct >= 25 ? '#059669' : '#dc2626'
                                        }}>
                                            {m.margin_pct >= 25 ? 'STRONG' : 'MODERATE'}
                                        </span>
                                    </td>
                                </tr>
                            ))}
                            {/* Grand Totals */}
                            <tr style={{ background: '#092453', color: '#ffffff', fontWeight: 900 }}>
                                <td style={{ padding: '14px 16px' }}>12-Month Consolidated Total</td>
                                <td style={{ padding: '14px 16px', textAlign: 'right' }}>₨ {totalBilled.toLocaleString()}</td>
                                <td style={{ padding: '14px 16px', textAlign: 'right', color: '#fca5a5' }}>₨ {totalPayroll.toLocaleString()}</td>
                                <td style={{ padding: '14px 16px', textAlign: 'right', color: '#86efac' }}>₨ {totalMargin.toLocaleString()}</td>
                                <td style={{ padding: '14px 16px', textAlign: 'center' }}>{avgMarginPct.toFixed(1)}%</td>
                                <td style={{ padding: '14px 16px', textAlign: 'center' }}>ANNUAL TOTAL</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    );
};
