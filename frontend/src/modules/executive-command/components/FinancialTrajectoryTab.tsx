import React, { useState, useMemo } from 'react';
import type { ExecutiveCommandData } from '../types';

interface FinancialTrajectoryTabProps {
    data: ExecutiveCommandData;
}

export const FinancialTrajectoryTab: React.FC<FinancialTrajectoryTabProps> = ({ data }) => {
    const { kpis, contracts_profitability, site_profitability = [] } = data;
    const [viewMode, setViewMode] = useState<'contracts' | 'sites'>('contracts');
    const [search, setSearch] = useState('');
    const [filterBadge, setFilterBadge] = useState<string>('ALL');

    const filteredContracts = useMemo(() => {
        return contracts_profitability.filter(c => {
            if (filterBadge !== 'ALL' && c.health_badge !== filterBadge) return false;
            if (search.trim()) {
                const q = search.toLowerCase();
                return c.client_name.toLowerCase().includes(q) || c.contract_code.toLowerCase().includes(q);
            }
            return true;
        });
    }, [contracts_profitability, search, filterBadge]);

    const filteredSites = useMemo(() => {
        return site_profitability.filter(s => {
            if (search.trim()) {
                const q = search.toLowerCase();
                return s.site_name.toLowerCase().includes(q) || s.client_name.toLowerCase().includes(q);
            }
            return true;
        });
    }, [site_profitability, search]);

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* Top Financial Health Metric Cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Gross Profit Margin</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: kpis.gross_profit_margin_pct >= 25 ? '#059669' : '#dc2626', marginTop: '4px' }}>
                        {kpis.gross_profit_margin_pct}%
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Target: 30.0% Security Avg</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Uncollected Invoices (AR)</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#e11d48', marginTop: '4px' }}>
                        ₨ {kpis.accounts_receivable.toLocaleString()}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Cash awaiting recovery</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Overtime Cost Leakage</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#b45309', marginTop: '4px' }}>
                        ₨ {kpis.overtime_cost.toLocaleString()}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>{kpis.overtime_ratio_pct}% of total payroll</div>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0', boxShadow: '0 2px 4px rgba(0,0,0,0.02)' }}>
                    <div style={{ fontSize: '0.78rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Revenue Per Guard (RPG)</div>
                    <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#2563eb', marginTop: '4px' }}>
                        ₨ {kpis.revenue_per_guard.toLocaleString()}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Industry Benchmark: ₨ 55,000</div>
                </div>
            </div>

            {/* Contract Profitability & Margin Analysis */}
            <div style={{ background: '#ffffff', borderRadius: '16px', border: '1px solid #e2e8f0', overflow: 'hidden', boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)' }}>
                <div style={{ padding: '20px 24px', borderBottom: '1px solid #e2e8f0', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '14px' }}>
                    <div>
                        <h4 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800, color: '#0f172a' }}>
                            {viewMode === 'contracts'
                                ? `All Clients & Contracts Profitability (${filteredContracts.length} / ${contracts_profitability.length})`
                                : `All Operational Locations Profitability (${filteredSites.length} / ${site_profitability.length})`}
                        </h4>
                        <div style={{ fontSize: '0.8rem', color: '#64748b', marginTop: '2px' }}>
                            Real-time period revenues vs effective-rate duty wages across every client and site
                        </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                        <div style={{ display: 'flex', gap: '4px', background: '#e2e8f0', padding: '3px', borderRadius: '8px' }}>
                            <button
                                type="button"
                                onClick={() => setViewMode('contracts')}
                                style={{
                                    background: viewMode === 'contracts' ? '#092453' : 'transparent',
                                    color: viewMode === 'contracts' ? '#ffffff' : '#475569',
                                    border: 'none', padding: '5px 12px', borderRadius: '6px', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer'
                                }}
                            >
                                Clients / Contracts ({contracts_profitability.length})
                            </button>
                            <button
                                type="button"
                                onClick={() => setViewMode('sites')}
                                style={{
                                    background: viewMode === 'sites' ? '#092453' : 'transparent',
                                    color: viewMode === 'sites' ? '#ffffff' : '#475569',
                                    border: 'none', padding: '5px 12px', borderRadius: '6px', fontSize: '0.78rem', fontWeight: 700, cursor: 'pointer'
                                }}
                            >
                                Locations / Sites ({site_profitability.length})
                            </button>
                        </div>

                        <div style={{ position: 'relative' }}>
                            <i className="bx bx-search" style={{ position: 'absolute', left: '10px', top: '50%', transform: 'translateY(-50%)', color: '#94a3b8' }}></i>
                            <input
                                type="text"
                                placeholder="Search client, contract, or site..."
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                                style={{ padding: '7px 12px 7px 32px', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '0.85rem', width: '220px' }}
                            />
                        </div>

                        {viewMode === 'contracts' && (
                            <div style={{ display: 'flex', gap: '4px', background: '#f1f5f9', padding: '3px', borderRadius: '8px', flexWrap: 'wrap' }}>
                                {['ALL', 'HIGH_MARGIN', 'HEALTHY', 'THIN_MARGIN', 'LOSS_MAKING', 'UNBILLED'].map((badge) => (
                                    <button
                                        key={badge}
                                        type="button"
                                        onClick={() => setFilterBadge(badge)}
                                        style={{
                                            background: filterBadge === badge ? '#ffffff' : 'transparent',
                                            color: filterBadge === badge ? '#0f172a' : '#64748b',
                                            border: 'none',
                                            padding: '5px 10px',
                                            borderRadius: '6px',
                                            fontSize: '0.75rem',
                                            fontWeight: 700,
                                            cursor: 'pointer'
                                        }}
                                    >
                                        {badge.replace('_', ' ')}
                                    </button>
                                ))}
                            </div>
                        )}
                    </div>
                </div>

                {viewMode === 'sites' ? (
                    <div style={{ overflowX: 'auto' }}>
                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                            <thead>
                                <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', color: '#475569', textAlign: 'left' }}>
                                    <th style={{ padding: '12px 16px', fontWeight: 800 }}>Operational Location / Site</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800 }}>Client</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Guards</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Billed Revenue</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Guard Payroll</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Gross Margin</th>
                                    <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Margin %</th>
                                </tr>
                            </thead>
                            <tbody>
                                {filteredSites.length === 0 ? (
                                    <tr><td colSpan={7} style={{ padding: '28px', textAlign: 'center', color: '#64748b' }}>No operational sites match your search.</td></tr>
                                ) : filteredSites.map((s) => (
                                    <tr key={s.site_id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                        <td style={{ padding: '11px 16px', fontWeight: 700, color: '#0f172a' }}>{s.site_name}</td>
                                        <td style={{ padding: '11px 16px', color: '#475569' }}>{s.client_name}</td>
                                        <td style={{ padding: '11px 16px', textAlign: 'center', fontWeight: 700 }}>{s.deployed_guards}</td>
                                        <td style={{ padding: '11px 16px', textAlign: 'right', fontWeight: 700 }}>₨ {s.billed_amount.toLocaleString()}</td>
                                        <td style={{ padding: '11px 16px', textAlign: 'right', color: '#dc2626', fontWeight: 600 }}>₨ {s.payroll_cost.toLocaleString()}</td>
                                        <td style={{ padding: '11px 16px', textAlign: 'right', color: s.gross_profit >= 0 ? '#059669' : '#dc2626', fontWeight: 800 }}>₨ {s.gross_profit.toLocaleString()}</td>
                                        <td style={{ padding: '11px 16px', textAlign: 'center', fontWeight: 800 }}>{s.margin_pct}%</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                ) : (

                <div style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.85rem' }}>
                        <thead>
                            <tr style={{ background: '#f8fafc', borderBottom: '2px solid #e2e8f0', color: '#475569', textAlign: 'left' }}>
                                <th style={{ padding: '12px 16px', fontWeight: 800 }}>Contract / Client</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Guards</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Billed Revenue</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Guard Payroll</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'right' }}>Gross Margin</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Margin %</th>
                                <th style={{ padding: '12px 16px', fontWeight: 800, textAlign: 'center' }}>Health Tier</th>
                            </tr>
                        </thead>
                        <tbody>
                            {filteredContracts.length === 0 ? (
                                <tr>
                                    <td colSpan={7} style={{ padding: '32px', textAlign: 'center', color: '#94a3b8' }}>
                                        No client contracts matched the filter criteria.
                                    </td>
                                </tr>
                            ) : (
                                filteredContracts.map((c) => {
                                    const isHealthy = c.margin_pct >= 25;
                                    const isThin = c.margin_pct < 20 && c.margin_pct > 0;
                                    const isLoss = c.margin_pct <= 0 && c.billed_amount > 0;

                                    return (
                                        <tr key={c.contract_id} style={{ borderBottom: '1px solid #e2e8f0' }}>
                                            <td style={{ padding: '12px 16px' }}>
                                                <div style={{ fontWeight: 800, color: '#0f172a' }}>{c.client_name}</div>
                                                <div style={{ fontSize: '0.75rem', color: '#64748b' }}>{c.contract_code}</div>
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'center', fontWeight: 700, color: '#475569' }}>
                                                {c.deployed_guards} Guards
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'right', fontWeight: 800, color: '#0f172a' }}>
                                                ₨ {c.billed_amount.toLocaleString()}
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'right', color: '#dc2626', fontWeight: 700 }}>
                                                ₨ {c.payroll_cost.toLocaleString()}
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'right', color: isHealthy ? '#059669' : isLoss ? '#dc2626' : '#2563eb', fontWeight: 800 }}>
                                                ₨ {c.gross_profit.toLocaleString()}
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'center', fontWeight: 900, color: isHealthy ? '#059669' : isThin ? '#b45309' : '#dc2626' }}>
                                                {c.margin_pct}%
                                            </td>
                                            <td style={{ padding: '12px 16px', textAlign: 'center' }}>
                                                <span style={{
                                                    fontSize: '0.72rem',
                                                    fontWeight: 800,
                                                    padding: '3px 8px',
                                                    borderRadius: '6px',
                                                    background: isHealthy ? '#ecfdf5' : isThin ? '#fef3c7' : isLoss ? '#fee2e2' : '#f1f5f9',
                                                    color: isHealthy ? '#059669' : isThin ? '#b45309' : isLoss ? '#dc2626' : '#64748b'
                                                }}>
                                                    {c.health_badge.replace('_', ' ')}
                                                </span>
                                            </td>
                                        </tr>
                                    );
                                })
                            )}
                        </tbody>
                    </table>
                </div>
                )}
            </div>
        </div>
    );
};
