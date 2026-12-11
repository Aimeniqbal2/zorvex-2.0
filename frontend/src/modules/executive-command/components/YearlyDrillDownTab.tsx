import React, { useState } from 'react';
import type { ExecutiveCommandData } from '../types';

interface YearlyDrillDownTabProps {
    data: ExecutiveCommandData;
}

type ReportSubTab = 'pnl' | 'clients' | 'sites' | 'payroll' | 'workforce';

export const YearlyDrillDownTab: React.FC<YearlyDrillDownTabProps> = ({ data }) => {
    const {
        company_profile,
        kpis,
        trajectory_12m,
        contracts_profitability = [],
        site_profitability = [],
        duty_verification_summary,
        restricted_guards_list = [],
    } = data;

    const [subTab, setSubTab] = useState<ReportSubTab>('pnl');

    const totalBilled = trajectory_12m.reduce((acc, m) => acc + m.billed, 0);
    const totalPayroll = trajectory_12m.reduce((acc, m) => acc + m.payroll, 0);
    const totalMargin = totalBilled - totalPayroll;
    const avgMarginPct = totalBilled > 0 ? (totalMargin / totalBilled * 100) : 0;

    const getExportRows = (): { filename: string; headers: string[]; rows: (string | number)[][] } => {
        const periodTag = `${company_profile.active_period.year}-${String(company_profile.active_period.month).padStart(2, '0')}`;
        if (subTab === 'pnl') {
            return {
                filename: `executive_12m_pnl_${periodTag}`,
                headers: ['Period', 'Total Billed (PKR)', 'Duty Payroll Cost (PKR)', 'Gross Margin (PKR)', 'Margin %'],
                rows: trajectory_12m.map(m => [m.month_label, m.billed, m.payroll, m.gross_margin, `${m.margin_pct}%`]),
            };
        }
        if (subTab === 'clients') {
            return {
                filename: `executive_client_profitability_${periodTag}`,
                headers: ['Contract Code', 'Client Name', 'Guards', 'Billed (PKR)', 'Collected (PKR)', 'Payroll Cost (PKR)', 'Gross Profit (PKR)', 'Margin %', 'Tier'],
                rows: contracts_profitability.map(c => [
                    c.contract_code, c.client_name, c.deployed_guards, c.billed_amount, c.collected_amount ?? 0, c.payroll_cost, c.gross_profit, `${c.margin_pct}%`, c.health_badge
                ]),
            };
        }
        if (subTab === 'sites') {
            return {
                filename: `executive_site_profitability_${periodTag}`,
                headers: ['Site Name', 'Client', 'Active', 'Guards', 'Billed (PKR)', 'Payroll Cost (PKR)', 'Gross Profit (PKR)', 'Margin %'],
                rows: site_profitability.map(s => [
                    s.site_name, s.client_name, s.is_active ? 'Yes' : 'No', s.deployed_guards, s.billed_amount, s.payroll_cost, s.gross_profit, `${s.margin_pct}%`
                ]),
            };
        }
        if (subTab === 'payroll') {
            return {
                filename: `executive_payroll_breakdown_${periodTag}`,
                headers: ['Attendance Status', 'Shift / Day Count', 'Verified Wages (PKR)'],
                rows: (duty_verification_summary?.by_status || []).map(r => [r.status, r.count, r.amount]),
            };
        }
        return {
            filename: `executive_workforce_restricted_${periodTag}`,
            headers: ['OSS Code', 'Full Name', 'Designation', 'Department', 'Status'],
            rows: restricted_guards_list.map(g => [g.employee_code, g.full_name, g.designation, g.department, g.status]),
        };
    };

    const handleExportCSV = () => {
        const { filename, headers, rows } = getExportRows();
        const escape = (v: string | number) => `"${String(v ?? '').replace(/"/g, '""')}"`;
        const csv = [headers.map(escape).join(','), ...rows.map(r => r.map(escape).join(','))].join('\n');
        const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${filename}.csv`;
        a.click();
        URL.revokeObjectURL(url);
    };

    const handleExportExcel = () => {
        const { filename, headers, rows } = getExportRows();
        const ths = headers.map(h => `<th style="background:#092453;color:#ffffff;padding:6px;border:1px solid #cbd5e1;">${h}</th>`).join('');
        const trs = rows.map(r => `<tr>${r.map(c => `<td style="padding:5px;border:1px solid #cbd5e1;">${c}</td>`).join('')}</tr>`).join('');
        const html = `<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel"><head><meta charset="utf-8" /></head><body><table><thead><tr>${ths}</tr></thead><tbody>${trs}</tbody></table></body></html>`;
        const blob = new Blob([html], { type: 'application/vnd.ms-excel' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${filename}.xls`;
        a.click();
        URL.revokeObjectURL(url);
    };

    const REPORT_TABS: Array<{ id: ReportSubTab; label: string; icon: string }> = [
        { id: 'pnl', label: '12M P&L Trajectory', icon: 'bx-line-chart' },
        { id: 'clients', label: `Client Profitability (${contracts_profitability.length})`, icon: 'bx-buildings' },
        { id: 'sites', label: `Location / Site Margins (${site_profitability.length})`, icon: 'bx-map-pin' },
        { id: 'payroll', label: 'Payroll & Overtime Audit', icon: 'bx-wallet' },
        { id: 'workforce', label: 'Workforce & Restricted Audit', icon: 'bx-group' },
    ];

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
            {/* Top Report Selector & Multi-Format Export Bar */}
            <div style={{ background: '#ffffff', borderRadius: '14px', border: '1px solid #e2e8f0', padding: '16px 20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    {REPORT_TABS.map(t => (
                        <button
                            key={t.id}
                            type="button"
                            onClick={() => setSubTab(t.id)}
                            style={{
                                display: 'inline-flex', alignItems: 'center', gap: '6px',
                                padding: '8px 14px', borderRadius: '8px', border: '1px solid',
                                borderColor: subTab === t.id ? '#092453' : '#e2e8f0',
                                background: subTab === t.id ? '#092453' : '#f8fafc',
                                color: subTab === t.id ? '#ffffff' : '#334155',
                                fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer'
                            }}
                        >
                            <i className={`bx ${t.icon}`}></i> {t.label}
                        </button>
                    ))}
                </div>

                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    <button type="button" onClick={handleExportCSV} style={{ background: '#ecfdf5', color: '#047857', border: '1px solid #a7f3d0', padding: '7px 12px', borderRadius: '8px', fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer' }}>
                        <i className="bx bx-download"></i> Export CSV
                    </button>
                    <button type="button" onClick={handleExportExcel} style={{ background: '#eff6ff', color: '#1d4ed8', border: '1px solid #bfdbfe', padding: '7px 12px', borderRadius: '8px', fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer' }}>
                        <i className="bx bx-spreadsheet"></i> Export Excel (.xls)
                    </button>
                    <button type="button" onClick={() => window.print()} style={{ background: '#f8fafc', color: '#0f172a', border: '1px solid #cbd5e1', padding: '7px 12px', borderRadius: '8px', fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer' }}>
                        <i className="bx bx-printer"></i> Print / PDF
                    </button>
                </div>
            </div>

            {/* Report Content */}
            <div style={{ background: '#ffffff', borderRadius: '16px', border: '1px solid #e2e8f0', overflow: 'hidden', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)' }}>
                {subTab === 'pnl' && (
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
                                        <td style={{ padding: '12px 16px', fontWeight: 800, color: '#0f172a' }}>{m.month_label}</td>
                                        <td style={{ padding: '12px 16px', textAlign: 'right', fontWeight: 800, color: '#0f172a' }}>₨ {m.billed.toLocaleString()}</td>
                                        <td style={{ padding: '12px 16px', textAlign: 'right', color: '#dc2626', fontWeight: 700 }}>₨ {m.payroll.toLocaleString()}</td>
                                        <td style={{ padding: '12px 16px', textAlign: 'right', color: m.gross_margin >= 0 ? '#059669' : '#dc2626', fontWeight: 800 }}>₨ {m.gross_margin.toLocaleString()}</td>
                                        <td style={{ padding: '12px 16px', textAlign: 'center', fontWeight: 800, color: m.margin_pct >= 25 ? '#059669' : '#dc2626' }}>{m.margin_pct}%</td>
                                        <td style={{ padding: '12px 16px', textAlign: 'center' }}>
                                            <span style={{ fontSize: '0.72rem', fontWeight: 800, padding: '2px 8px', borderRadius: '4px', background: m.margin_pct >= 25 ? '#ecfdf5' : '#fef2f2', color: m.margin_pct >= 25 ? '#059669' : '#dc2626' }}>
                                                {m.margin_pct >= 25 ? 'STRONG' : 'MODERATE'}
                                            </span>
                                        </td>
                                    </tr>
                                ))}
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
                )}

                {subTab === 'clients' && (
                    <div style={{ overflowX: 'auto' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                            <thead>
                                <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', color: '#475569', textAlign: 'left' }}>
                                    <th style={{ padding: '12px 14px' }}>Contract / Client</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'center' }}>Guards</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Billed</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Collected</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Payroll Cost</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Gross Profit</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'center' }}>Margin %</th>
                                </tr>
                            </thead>
                            <tbody>
                                {contracts_profitability.map((c) => (
                                    <tr key={c.contract_id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                        <td style={{ padding: '10px 14px' }}>
                                            <div style={{ fontWeight: 700, color: '#0f172a' }}>{c.client_name}</div>
                                            <div style={{ fontSize: '0.72rem', color: '#64748b' }}>{c.contract_code}</div>
                                        </td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 700 }}>{c.deployed_guards}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', fontWeight: 700 }}>₨ {c.billed_amount.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', color: '#059669' }}>₨ {(c.collected_amount ?? 0).toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', color: '#dc2626' }}>₨ {c.payroll_cost.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', fontWeight: 800, color: c.gross_profit >= 0 ? '#059669' : '#dc2626' }}>₨ {c.gross_profit.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 800 }}>{c.margin_pct}%</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}

                {subTab === 'sites' && (
                    <div style={{ overflowX: 'auto' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                            <thead>
                                <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', color: '#475569', textAlign: 'left' }}>
                                    <th style={{ padding: '12px 14px' }}>Location / Site</th>
                                    <th style={{ padding: '12px 14px' }}>Client</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'center' }}>Guards</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Billed</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Payroll Cost</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'right' }}>Gross Profit</th>
                                    <th style={{ padding: '12px 14px', textAlign: 'center' }}>Margin %</th>
                                </tr>
                            </thead>
                            <tbody>
                                {site_profitability.map((s) => (
                                    <tr key={s.site_id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#0f172a' }}>{s.site_name}</td>
                                        <td style={{ padding: '10px 14px', color: '#475569' }}>{s.client_name}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 700 }}>{s.deployed_guards}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', fontWeight: 700 }}>₨ {s.billed_amount.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', color: '#dc2626' }}>₨ {s.payroll_cost.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', fontWeight: 800, color: s.gross_profit >= 0 ? '#059669' : '#dc2626' }}>₨ {s.gross_profit.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'center', fontWeight: 800 }}>{s.margin_pct}%</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}

                {subTab === 'payroll' && (
                    <div style={{ padding: '20px' }}>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px', marginBottom: '16px' }}>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>TOTAL PAYROLL</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#0f172a' }}>₨ {kpis.total_guard_payroll.toLocaleString()}</div>
                            </div>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>OVERTIME COST</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#b45309' }}>₨ {kpis.overtime_cost.toLocaleString()} ({kpis.overtime_ratio_pct}%)</div>
                            </div>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>REVENUE PER GUARD</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#2563eb' }}>₨ {kpis.revenue_per_guard.toLocaleString()}</div>
                            </div>
                        </div>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                            <thead>
                                <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
                                    <th style={{ padding: '10px 14px' }}>Duty / Attendance Status</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'right' }}>Total Shifts / Days</th>
                                    <th style={{ padding: '10px 14px', textAlign: 'right' }}>Verified Wages (PKR)</th>
                                </tr>
                            </thead>
                            <tbody>
                                {(duty_verification_summary?.by_status || []).map((r) => (
                                    <tr key={r.status} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                        <td style={{ padding: '10px 14px', fontWeight: 700 }}>{r.status.replace(/_/g, ' ')}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right' }}>{r.count.toLocaleString()}</td>
                                        <td style={{ padding: '10px 14px', textAlign: 'right', fontWeight: 700, color: '#059669' }}>₨ {r.amount.toLocaleString()}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}

                {subTab === 'workforce' && (
                    <div style={{ padding: '20px' }}>
                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px', marginBottom: '16px' }}>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>ACTIVE WORKFORCE</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#0f172a' }}>{kpis.active_workforce_count} Guards</div>
                            </div>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>FULFILLMENT / VACANCIES</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#059669' }}>{kpis.fulfillment_rate_pct}% ({kpis.vacancies_count} vacant)</div>
                            </div>
                            <div style={{ padding: '14px', borderRadius: '10px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 700, color: '#64748b' }}>HR RESTRICTED GUARDS</div>
                                <div style={{ fontSize: '1.3rem', fontWeight: 900, color: '#e11d48' }}>{kpis.restricted_guards_count}</div>
                            </div>
                        </div>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                            <thead>
                                <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
                                    <th style={{ padding: '10px 14px' }}>OSS Code</th>
                                    <th style={{ padding: '10px 14px' }}>Guard Name</th>
                                    <th style={{ padding: '10px 14px' }}>Designation</th>
                                    <th style={{ padding: '10px 14px' }}>Department</th>
                                    <th style={{ padding: '10px 14px' }}>Status</th>
                                </tr>
                            </thead>
                            <tbody>
                                {restricted_guards_list.map((g) => (
                                    <tr key={g.id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                        <td style={{ padding: '10px 14px', fontWeight: 700, color: '#1d4ed8' }}>{g.employee_code || '-'}</td>
                                        <td style={{ padding: '10px 14px', fontWeight: 600 }}>{g.full_name}</td>
                                        <td style={{ padding: '10px 14px' }}>{g.designation || '-'}</td>
                                        <td style={{ padding: '10px 14px' }}>{g.department || '-'}</td>
                                        <td style={{ padding: '10px 14px' }}>{g.status}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </div>
        </div>
    );
};
