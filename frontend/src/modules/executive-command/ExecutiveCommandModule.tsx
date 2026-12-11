import React, { useState, useEffect, useCallback } from 'react';
import { fetchExecutiveCommandData } from './api';
import type { ExecutiveCommandData } from './types';
import { ExecutiveOverviewTab } from './components/ExecutiveOverviewTab';
import { FinancialTrajectoryTab } from './components/FinancialTrajectoryTab';
import { OperationsPerformanceTab } from './components/OperationsPerformanceTab';
import { ApprovalsHubTab } from './components/ApprovalsHubTab';
import { GrowthAdvisorTab } from './components/GrowthAdvisorTab';
import { YearlyDrillDownTab } from './components/YearlyDrillDownTab';
import { BlacklistRegistryTab } from './components/BlacklistRegistryTab';
import { SalaryHoldsTab } from '../../industries/security/finance/components/SalaryHoldsTab';

export const ExecutiveCommandModule: React.FC = () => {
    const today = new Date();
    const [year, setYear] = useState<number>(today.getFullYear());
    const [month, setMonth] = useState<number>(today.getMonth() + 1);
    const [viewMode, setViewMode] = useState<'monthly' | 'yearly'>('monthly');
    const [activeTab, setActiveTab] = useState<string>('overview');
    const [data, setData] = useState<ExecutiveCommandData | null>(null);
    const [loading, setLoading] = useState<boolean>(true);
    const [error, setError] = useState<string | null>(null);

    const loadData = useCallback(async () => {
        setLoading(true);
        setError(null);
        try {
            const res = await fetchExecutiveCommandData(year, month, viewMode);
            setData(res);
        } catch (err: any) {
            console.error('Failed to load executive command data:', err);
            setError(err?.response?.data?.error || err?.message || 'Failed to connect to Executive Intelligence Engine.');
        } finally {
            setLoading(false);
        }
    }, [year, month, viewMode]);

    useEffect(() => {
        loadData();
    }, [loadData]);

    const tabs = [
        { id: 'overview', label: 'Overview & KPIs', subtitle: 'Vitality & Pulse', icon: 'bx-tachometer' },
        { id: 'financial', label: 'Financial Margins', subtitle: 'Contract Profitability', icon: 'bx-trending-up' },
        { id: 'operations', label: 'Workforce & Ops', subtitle: 'Deployments & Rosters', icon: 'bx-shield-quarter' },
        { id: 'approvals', label: 'Approvals', subtitle: 'Governance & Sanctions', icon: 'bx-check-double', badge: data?.approvals_queue?.length },
        { id: 'blacklist', label: 'Blacklisted Staff', subtitle: 'Delist & Rehire Control', icon: 'bx-shield-x', badge: data?.blacklist_summary?.active_count },
        { id: 'salary_holds', label: 'Salary Holds & Unhold', subtitle: 'Executive Release Control', icon: 'bx-lock-open-alt' },
        { id: 'growth_advisor', label: 'Growth Advisor', subtitle: 'AI Diagnostics', icon: 'bx-bulb', highlight: true, badge: data?.growth_advisor?.length ? `${data.growth_advisor.length}` : undefined },
        { id: 'yearly_matrix', label: 'Executive Reports & Exports', subtitle: 'Month-End & Year-End BI', icon: 'bx-file-blank' }
    ];

    return (
        <div style={{
            display: 'flex',
            flexDirection: 'column',
            height: '100%',
            width: '100%',
            background: 'var(--color-background, #f8fafc)',
            color: 'var(--color-text, #0f172a)',
            overflowY: 'auto',
            padding: '24px 32px',
            boxSizing: 'border-box'
        }}>
            {/* Top Executive Header Bar */}
            <div style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '16px',
                marginBottom: '24px'
            }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '14px' }}>
                    <div style={{
                        width: '48px',
                        height: '48px',
                        borderRadius: '12px',
                        background: 'linear-gradient(135deg, #092453 0%, #1e40af 100%)',
                        color: '#facc15',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        fontSize: '1.8rem',
                        boxShadow: '0 4px 12px rgba(9, 36, 83, 0.25)'
                    }}>
                        <i className="bx bx-crown"></i>
                    </div>
                    <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <h2 style={{ margin: 0, fontSize: '1.45rem', fontWeight: 900, color: '#092453', letterSpacing: '-0.3px' }}>
                                Executive Command & Intelligence Cockpit
                            </h2>
                            <span style={{
                                background: '#fef3c7',
                                color: '#b45309',
                                border: '1px solid #fde68a',
                                fontSize: '0.68rem',
                                fontWeight: 800,
                                padding: '2px 8px',
                                borderRadius: '4px',
                                textTransform: 'uppercase'
                            }}>
                                C-Suite Exclusive
                            </span>
                        </div>
                        <p style={{ margin: '2px 0 0 0', fontSize: '0.82rem', color: '#64748b' }}>
                            Strategic command, profit margins, multi-department governance, and automated growth diagnostics for {data?.company_profile?.name || 'Company CEO'}
                        </p>
                    </div>
                </div>

                {/* Period Controls & Refresh */}
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                    {/* View Mode Toggle */}
                    <div style={{ display: 'flex', background: '#e2e8f0', padding: '3px', borderRadius: '8px' }}>
                        <button
                            type="button"
                            onClick={() => setViewMode('monthly')}
                            style={{
                                background: viewMode === 'monthly' ? '#ffffff' : 'transparent',
                                color: viewMode === 'monthly' ? '#092453' : '#64748b',
                                border: 'none',
                                padding: '6px 12px',
                                borderRadius: '6px',
                                fontSize: '0.78rem',
                                fontWeight: 800,
                                cursor: 'pointer'
                            }}
                        >
                            Monthly
                        </button>
                        <button
                            type="button"
                            onClick={() => setViewMode('yearly')}
                            style={{
                                background: viewMode === 'yearly' ? '#ffffff' : 'transparent',
                                color: viewMode === 'yearly' ? '#092453' : '#64748b',
                                border: 'none',
                                padding: '6px 12px',
                                borderRadius: '6px',
                                fontSize: '0.78rem',
                                fontWeight: 800,
                                cursor: 'pointer'
                            }}
                        >
                            Full Year
                        </button>
                    </div>

                    {/* Month Selector */}
                    {viewMode === 'monthly' && (
                        <select
                            value={month}
                            onChange={(e) => setMonth(Number(e.target.value))}
                            style={{ padding: '7px 12px', borderRadius: '8px', border: '1px solid #cbd5e1', fontWeight: 700, fontSize: '0.82rem', background: '#ffffff', color: '#0f172a' }}
                        >
                            {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => (
                                <option key={m} value={m}>
                                    {new Date(2000, m - 1).toLocaleString('default', { month: 'long' })}
                                </option>
                            ))}
                        </select>
                    )}

                    {/* Year Selector */}
                    <select
                        value={year}
                        onChange={(e) => setYear(Number(e.target.value))}
                        style={{ padding: '7px 12px', borderRadius: '8px', border: '1px solid #cbd5e1', fontWeight: 700, fontSize: '0.82rem', background: '#ffffff', color: '#0f172a' }}
                    >
                        {[2024, 2025, 2026, 2027].map((y) => (
                            <option key={y} value={y}>{y}</option>
                        ))}
                    </select>

                    <button
                        type="button"
                        onClick={loadData}
                        style={{
                            background: '#092453',
                            color: '#ffffff',
                            border: 'none',
                            padding: '8px 14px',
                            borderRadius: '8px',
                            fontWeight: 700,
                            fontSize: '0.82rem',
                            cursor: 'pointer',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '5px'
                        }}
                    >
                        <i className={`bx bx-refresh ${loading ? 'bx-spin' : ''}`}></i> Refresh
                    </button>
                </div>
            </div>

            {/* Navigation Tabs Bar */}
            <div style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
                gap: '10px',
                marginBottom: '24px',
                background: 'var(--color-surface, #ffffff)',
                padding: '8px',
                borderRadius: '14px',
                border: '1px solid var(--color-border, #e2e8f0)',
                boxShadow: '0 2px 8px rgba(0,0,0,0.04)'
            }}>
                {tabs.map((tab) => {
                    const isActive = activeTab === tab.id;
                    return (
                        <button
                            key={tab.id}
                            type="button"
                            onClick={() => setActiveTab(tab.id)}
                            style={{
                                background: isActive 
                                    ? 'linear-gradient(135deg, #092453 0%, #1a4a96 100%)' 
                                    : 'transparent',
                                color: isActive ? '#ffffff' : 'var(--color-text, #334155)',
                                border: isActive ? '1px solid rgba(250, 204, 21, 0.4)' : '1px solid transparent',
                                padding: '10px 14px',
                                borderRadius: '10px',
                                cursor: 'pointer',
                                display: 'flex',
                                alignItems: 'center',
                                gap: '10px',
                                textAlign: 'left',
                                transition: 'all 0.2s ease',
                                boxShadow: isActive ? '0 4px 14px rgba(9, 36, 83, 0.35)' : 'none',
                                position: 'relative'
                            }}
                            onMouseEnter={(e) => {
                                if (!isActive) {
                                    e.currentTarget.style.background = 'var(--color-surface-secondary, rgba(0,0,0,0.04))';
                                }
                            }}
                            onMouseLeave={(e) => {
                                if (!isActive) {
                                    e.currentTarget.style.background = 'transparent';
                                }
                            }}
                        >
                            <div style={{
                                width: '36px',
                                height: '36px',
                                borderRadius: '8px',
                                background: isActive 
                                    ? 'rgba(255, 255, 255, 0.15)' 
                                    : (tab.highlight ? '#fef3c7' : 'var(--color-surface-secondary, #f1f5f9)'),
                                color: isActive 
                                    ? (tab.highlight ? '#fde047' : '#ffffff') 
                                    : (tab.highlight ? '#d97706' : 'var(--color-primary, #092453)'),
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                fontSize: '1.25rem',
                                flexShrink: 0
                            }}>
                                <i className={`bx ${tab.icon}`}></i>
                            </div>

                            <div style={{ flex: 1, minWidth: 0 }}>
                                <div style={{
                                    fontSize: '0.84rem',
                                    fontWeight: isActive ? 800 : 700,
                                    whiteSpace: 'nowrap',
                                    overflow: 'hidden',
                                    textOverflow: 'ellipsis',
                                    display: 'flex',
                                    alignItems: 'center',
                                    gap: '6px'
                                }}>
                                    <span>{tab.label}</span>
                                    {tab.highlight && (
                                        <span style={{
                                            fontSize: '0.62rem',
                                            padding: '1px 5px',
                                            borderRadius: '4px',
                                            background: isActive ? '#fef08a' : '#fef3c7',
                                            color: '#854d0e',
                                            fontWeight: 800,
                                            letterSpacing: '0.3px',
                                            textTransform: 'uppercase'
                                        }}>
                                            AI
                                        </span>
                                    )}
                                </div>
                                <div style={{
                                    fontSize: '0.68rem',
                                    opacity: isActive ? 0.85 : 0.65,
                                    whiteSpace: 'nowrap',
                                    overflow: 'hidden',
                                    textOverflow: 'ellipsis',
                                    marginTop: '1px'
                                }}>
                                    {tab.subtitle}
                                </div>
                            </div>

                            {tab.badge !== undefined && (
                                <span style={{
                                    background: isActive ? 'rgba(255,255,255,0.2)' : (tab.highlight ? '#fef3c7' : '#fee2e2'),
                                    color: isActive ? '#ffffff' : (tab.highlight ? '#b45309' : '#b91c1c'),
                                    border: '1px solid ' + (isActive ? 'rgba(255,255,255,0.3)' : (tab.highlight ? '#fde68a' : '#fca5a5')),
                                    borderRadius: '10px',
                                    padding: '1px 6px',
                                    fontSize: '0.7rem',
                                    fontWeight: 900
                                }}>
                                    {tab.badge}
                                </span>
                            )}
                        </button>
                    );
                })}
            </div>

            {/* Content Body */}
            {loading ? (
                <div style={{ padding: '80px', textAlign: 'center', color: '#64748b' }}>
                    <i className="bx bx-loader-alt bx-spin" style={{ fontSize: '2.5rem', color: '#092453', marginBottom: '14px' }}></i>
                    <div style={{ fontSize: '1rem', fontWeight: 700 }}>Aggregating Cross-Departmental Intelligence...</div>
                    <div style={{ fontSize: '0.8rem', marginTop: '4px' }}>Synthesizing billings, duty payroll, client contracts, and risk radar.</div>
                </div>
            ) : error ? (
                <div style={{ padding: '36px', background: '#fee2e2', borderRadius: '12px', border: '1px solid #fca5a5', color: '#b91c1c' }}>
                    <div style={{ fontWeight: 800, fontSize: '1.05rem', marginBottom: '6px' }}>Executive Engine Error</div>
                    <div>{error}</div>
                </div>
            ) : data ? (
                <div>
                    {activeTab === 'overview' && <ExecutiveOverviewTab data={data} onSwitchTab={setActiveTab} />}
                    {activeTab === 'financial' && <FinancialTrajectoryTab data={data} />}
                    {activeTab === 'operations' && <OperationsPerformanceTab data={data} />}
                    {activeTab === 'approvals' && <ApprovalsHubTab approvals={data.approvals_queue} onRefresh={loadData} />}
                    {activeTab === 'blacklist' && (
                        <BlacklistRegistryTab
                            records={data.blacklisted_employees || []}
                            summary={data.blacklist_summary}
                            onRefresh={loadData}
                        />
                    )}
                    {activeTab === 'salary_holds' && (
                        <SalaryHoldsTab readOnly={false} onHoldsChanged={loadData} />
                    )}
                    {activeTab === 'growth_advisor' && <GrowthAdvisorTab recommendations={data.growth_advisor} />}
                    {activeTab === 'yearly_matrix' && <YearlyDrillDownTab data={data} />}
                </div>
            ) : null}
        </div>
    );
};
