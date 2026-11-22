import React, { useState } from 'react';
import type { ExecutiveCommandData } from '../types';

interface ExecutiveOverviewTabProps {
    data: ExecutiveCommandData;
    onSwitchTab: (tabKey: string) => void;
}

export const ExecutiveOverviewTab: React.FC<ExecutiveOverviewTabProps> = ({ data, onSwitchTab }) => {
    const { kpis, strategic_health, trajectory_12m, growth_advisor, approvals_queue } = data;
    const [hoveredMonth, setHoveredMonth] = useState<number | null>(null);

    // Find max value in 12m trajectory for chart scaling
    const maxVal = Math.max(...trajectory_12m.map(m => Math.max(m.billed, m.payroll, m.gross_margin)), 100000);

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* Top Strategic Health Bar */}
            <div style={{
                background: 'linear-gradient(135deg, #092453 0%, #173878 100%)',
                borderRadius: '16px',
                padding: '24px 28px',
                color: '#ffffff',
                boxShadow: '0 10px 25px -5px rgba(9, 36, 83, 0.25)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '20px'
            }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '20px' }}>
                    {/* Radial Score Gauge */}
                    <div style={{
                        width: '76px',
                        height: '76px',
                        borderRadius: '50%',
                        background: 'conic-gradient(#10b981 0% ' + strategic_health.overall_score + '%, rgba(255,255,255,0.15) ' + strategic_health.overall_score + '% 100%)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        boxShadow: '0 4px 12px rgba(0,0,0,0.2)',
                        padding: '6px',
                        boxSizing: 'border-box'
                    }}>
                        <div style={{
                            width: '100%',
                            height: '100%',
                            borderRadius: '50%',
                            background: '#092453',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            justifyContent: 'center',
                            fontWeight: 900
                        }}>
                            <span style={{ fontSize: '1.25rem', lineHeight: '1', color: '#10b981' }}>{strategic_health.overall_score}</span>
                            <span style={{ fontSize: '0.58rem', opacity: 0.7, textTransform: 'uppercase' }}>Index</span>
                        </div>
                    </div>
                    <div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <h3 style={{ margin: 0, fontSize: '1.35rem', fontWeight: 800 }}>Corporate Vitality Index</h3>
                            <span style={{
                                background: strategic_health.overall_score >= 75 ? 'rgba(16, 185, 129, 0.25)' : 'rgba(245, 158, 11, 0.25)',
                                color: strategic_health.overall_score >= 75 ? '#34d399' : '#fbbf24',
                                border: '1px solid currentColor',
                                padding: '2px 10px',
                                borderRadius: '12px',
                                fontSize: '0.72rem',
                                fontWeight: 800,
                                letterSpacing: '0.5px'
                            }}>
                                {strategic_health.status}
                            </span>
                        </div>
                        <p style={{ margin: '4px 0 0 0', fontSize: '0.86rem', opacity: 0.85 }}>
                            Real-time corporate performance synthesis across profit margins, workforce readiness, and debt velocity.
                        </p>
                    </div>
                </div>

                {/* Sub-Pillar Health Badges */}
                <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
                    <div style={{ background: 'rgba(255, 255, 255, 0.08)', borderRadius: '10px', padding: '10px 16px', minWidth: '120px' }}>
                        <div style={{ fontSize: '0.72rem', opacity: 0.75, textTransform: 'uppercase', fontWeight: 700 }}>Financial Health</div>
                        <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#38bdf8', marginTop: '2px' }}>{strategic_health.financial_health}%</div>
                    </div>
                    <div style={{ background: 'rgba(255, 255, 255, 0.08)', borderRadius: '10px', padding: '10px 16px', minWidth: '120px' }}>
                        <div style={{ fontSize: '0.72rem', opacity: 0.75, textTransform: 'uppercase', fontWeight: 700 }}>Operations Delivery</div>
                        <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#4ade80', marginTop: '2px' }}>{strategic_health.operational_health}%</div>
                    </div>
                    <div style={{ background: 'rgba(255, 255, 255, 0.08)', borderRadius: '10px', padding: '10px 16px', minWidth: '120px' }}>
                        <div style={{ fontSize: '0.72rem', opacity: 0.75, textTransform: 'uppercase', fontWeight: 700 }}>Cash Runway</div>
                        <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#facc15', marginTop: '2px' }}>{strategic_health.cash_flow_health}%</div>
                    </div>
                    <div style={{ background: 'rgba(255, 255, 255, 0.08)', borderRadius: '10px', padding: '10px 16px', minWidth: '120px' }}>
                        <div style={{ fontSize: '0.72rem', opacity: 0.75, textTransform: 'uppercase', fontWeight: 700 }}>Guard Retention</div>
                        <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#c084fc', marginTop: '2px' }}>{strategic_health.retention_health}%</div>
                    </div>
                </div>
            </div>

            {/* Core Executive KPI Cards (Grid) */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
                {/* 1. Monthly Revenue */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '14px',
                    padding: '20px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.04)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    position: 'relative',
                    overflow: 'hidden'
                }}>
                    <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '4px', background: 'linear-gradient(90deg, #059669, #10b981)' }} />
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Monthly Billed</span>
                        <div style={{ width: '36px', height: '36px', borderRadius: '8px', background: '#ecfdf5', color: '#059669', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1.2rem' }}>
                            <i className="bx bx-receipt"></i>
                        </div>
                    </div>
                    <div>
                        <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#0f172a' }}>
                            ₨ {kpis.total_billed_revenue.toLocaleString()}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem', color: '#059669', marginTop: '6px', fontWeight: 700 }}>
                            <i className="bx bx-trending-up"></i>
                            <span>Collected: ₨ {kpis.total_collected_revenue.toLocaleString()}</span>
                        </div>
                    </div>
                </div>

                {/* 2. Guard Payroll Cost */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '14px',
                    padding: '20px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.04)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    position: 'relative',
                    overflow: 'hidden'
                }}>
                    <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '4px', background: 'linear-gradient(90deg, #dc2626, #f87171)' }} />
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Duty Payroll Cost</span>
                        <div style={{ width: '36px', height: '36px', borderRadius: '8px', background: '#fef2f2', color: '#dc2626', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1.2rem' }}>
                            <i className="bx bx-wallet"></i>
                        </div>
                    </div>
                    <div>
                        <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#0f172a' }}>
                            ₨ {kpis.total_guard_payroll.toLocaleString()}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem', color: '#e11d48', marginTop: '6px', fontWeight: 700 }}>
                            <i className="bx bx-time-five"></i>
                            <span>Overtime: ₨ {kpis.overtime_cost.toLocaleString()} ({kpis.overtime_ratio_pct}%)</span>
                        </div>
                    </div>
                </div>

                {/* 3. Gross Operating Profit */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '14px',
                    padding: '20px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.04)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    position: 'relative',
                    overflow: 'hidden'
                }}>
                    <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '4px', background: 'linear-gradient(90deg, #2563eb, #60a5fa)' }} />
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Gross Operating Profit</span>
                        <div style={{ width: '36px', height: '36px', borderRadius: '8px', background: '#eff6ff', color: '#2563eb', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1.2rem' }}>
                            <i className="bx bx-line-chart"></i>
                        </div>
                    </div>
                    <div>
                        <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#0f172a' }}>
                            ₨ {kpis.gross_operating_profit.toLocaleString()}
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem', color: '#2563eb', marginTop: '6px', fontWeight: 800 }}>
                            <i className="bx bx-check-shield"></i>
                            <span>Margin: {kpis.gross_profit_margin_pct}% (Target: &gt;30%)</span>
                        </div>
                    </div>
                </div>

                {/* 4. Active Deployments & Workforce */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '14px',
                    padding: '20px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.04)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    position: 'relative',
                    overflow: 'hidden'
                }}>
                    <div style={{ position: 'absolute', top: 0, left: 0, right: 0, height: '4px', background: 'linear-gradient(90deg, #7c3aed, #a78bfa)' }} />
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                        <span style={{ fontSize: '0.8rem', fontWeight: 700, color: '#64748b', textTransform: 'uppercase' }}>Guarded Post Fulfillment</span>
                        <div style={{ width: '36px', height: '36px', borderRadius: '8px', background: '#f5f3ff', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1.2rem' }}>
                            <i className="bx bx-shield-quarter"></i>
                        </div>
                    </div>
                    <div>
                        <div style={{ fontSize: '1.65rem', fontWeight: 900, color: '#0f172a' }}>
                            {kpis.fulfillment_rate_pct}%
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.8rem', color: '#7c3aed', marginTop: '6px', fontWeight: 700 }}>
                            <i className="bx bx-user-check"></i>
                            <span>{kpis.active_deployments_count} Posts ({kpis.active_workforce_count} Guards)</span>
                        </div>
                    </div>
                </div>
            </div>

            {/* 3D-Styled Trajectory Visualizer (12-Month Revenue & Margin Depth Chart) */}
            <div style={{
                background: '#ffffff',
                borderRadius: '16px',
                padding: '24px',
                border: '1px solid #e2e8f0',
                boxShadow: '0 4px 12px rgba(0,0,0,0.03)'
            }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '20px', flexWrap: 'wrap', gap: '12px' }}>
                    <div>
                        <h4 style={{ margin: 0, fontSize: '1.15rem', fontWeight: 800, color: '#0f172a' }}>
                            Financial Trajectory & Profit Margins (12-Month Performance)
                        </h4>
                        <div style={{ fontSize: '0.82rem', color: '#64748b', marginTop: '3px' }}>
                            Monthly comparison of Client Invoicing vs Guard Wages vs Operating Margin
                        </div>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '16px', fontSize: '0.8rem', fontWeight: 700 }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ width: '12px', height: '12px', borderRadius: '3px', background: '#059669' }}></span> Billed Revenue
                        </span>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ width: '12px', height: '12px', borderRadius: '3px', background: '#dc2626' }}></span> Payroll Cost
                        </span>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                            <span style={{ width: '12px', height: '12px', borderRadius: '3px', background: '#2563eb' }}></span> Gross Margin
                        </span>
                    </div>
                </div>

                {/* 3D Depth SVG Bar Chart */}
                <div style={{ width: '100%', overflowX: 'auto', paddingBottom: '10px' }}>
                    <div style={{ minWidth: '700px', height: '220px', display: 'flex', alignItems: 'flex-end', gap: '18px', padding: '10px 10px 30px 10px', position: 'relative', borderBottom: '2px solid #e2e8f0' }}>
                        {trajectory_12m.map((item, idx) => {
                            const billedH = Math.max(8, (item.billed / maxVal) * 160);
                            const payH = Math.max(8, (item.payroll / maxVal) * 160);
                            const marginH = Math.max(8, (item.gross_margin / maxVal) * 160);
                            const isHovered = hoveredMonth === idx;

                            return (
                                <div
                                    key={idx}
                                    onMouseEnter={() => setHoveredMonth(idx)}
                                    onMouseLeave={() => setHoveredMonth(null)}
                                    style={{
                                        flex: 1,
                                        display: 'flex',
                                        flexDirection: 'column',
                                        alignItems: 'center',
                                        height: '100%',
                                        justifyContent: 'flex-end',
                                        cursor: 'pointer',
                                        position: 'relative'
                                    }}
                                >
                                    {/* Tooltip */}
                                    {isHovered && (
                                        <div style={{
                                            position: 'absolute',
                                            bottom: '100%',
                                            marginBottom: '8px',
                                            background: '#0f172a',
                                            color: '#ffffff',
                                            padding: '8px 12px',
                                            borderRadius: '8px',
                                            fontSize: '0.75rem',
                                            zIndex: 20,
                                            boxShadow: '0 8px 16px rgba(0,0,0,0.2)',
                                            whiteSpace: 'nowrap',
                                            pointerEvents: 'none'
                                        }}>
                                            <div style={{ fontWeight: 800, borderBottom: '1px solid rgba(255,255,255,0.2)', paddingBottom: '3px', marginBottom: '4px' }}>{item.month_label}</div>
                                            <div>Billed: ₨ {item.billed.toLocaleString()}</div>
                                            <div>Payroll: ₨ {item.payroll.toLocaleString()}</div>
                                            <div style={{ color: '#38bdf8', fontWeight: 800 }}>Gross Margin: ₨ {item.gross_margin.toLocaleString()} ({item.margin_pct}%)</div>
                                        </div>
                                    )}

                                    {/* Group of 3D Bars */}
                                    <div style={{ display: 'flex', alignItems: 'flex-end', gap: '4px' }}>
                                        {/* Billed Bar (Green 3D) */}
                                        <div style={{
                                            width: '14px',
                                            height: `${billedH}px`,
                                            background: 'linear-gradient(180deg, #10b981 0%, #047857 100%)',
                                            borderRadius: '4px 4px 0 0',
                                            boxShadow: isHovered ? '0 4px 10px rgba(16, 185, 129, 0.4)' : 'none',
                                            transition: 'all 0.2s ease'
                                        }} />
                                        {/* Payroll Bar (Red 3D) */}
                                        <div style={{
                                            width: '14px',
                                            height: `${payH}px`,
                                            background: 'linear-gradient(180deg, #f87171 0%, #b91c1c 100%)',
                                            borderRadius: '4px 4px 0 0',
                                            boxShadow: isHovered ? '0 4px 10px rgba(239, 68, 68, 0.4)' : 'none',
                                            transition: 'all 0.2s ease'
                                        }} />
                                        {/* Gross Margin Bar (Blue 3D) */}
                                        <div style={{
                                            width: '14px',
                                            height: `${marginH}px`,
                                            background: 'linear-gradient(180deg, #60a5fa 0%, #1d4ed8 100%)',
                                            borderRadius: '4px 4px 0 0',
                                            boxShadow: isHovered ? '0 4px 10px rgba(37, 99, 235, 0.4)' : 'none',
                                            transition: 'all 0.2s ease'
                                        }} />
                                    </div>

                                    {/* Month Label */}
                                    <span style={{
                                        position: 'absolute',
                                        bottom: '-24px',
                                        fontSize: '0.72rem',
                                        fontWeight: isHovered ? 800 : 600,
                                        color: isHovered ? '#0f172a' : '#64748b'
                                    }}>
                                        {item.month_label}
                                    </span>
                                </div>
                            );
                        })}
                    </div>
                </div>
            </div>

            {/* Bottom Row: AI Growth Highlights & CEO Approvals Preview */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: '20px' }}>
                {/* AI Growth Teaser Card */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '16px',
                    padding: '22px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between'
                }}>
                    <div>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <div style={{ width: '32px', height: '32px', borderRadius: '8px', background: '#fef3c7', color: '#b45309', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                                    <i className="bx bx-bulb" style={{ fontSize: '1.2rem' }}></i>
                                </div>
                                <h4 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800, color: '#0f172a' }}>
                                    AI Growth Engine Diagnostics
                                </h4>
                            </div>
                            <span style={{ background: '#ecfdf5', color: '#059669', fontSize: '0.75rem', fontWeight: 800, padding: '3px 8px', borderRadius: '6px' }}>
                                {growth_advisor.length} Opportunities
                            </span>
                        </div>

                        {growth_advisor.slice(0, 2).map((rec, i) => (
                            <div key={rec.id} style={{
                                padding: '12px',
                                background: i % 2 === 0 ? '#f8fafc' : '#ffffff',
                                border: '1px solid #e2e8f0',
                                borderRadius: '10px',
                                marginBottom: '10px'
                            }}>
                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                                    <span style={{ fontSize: '0.85rem', fontWeight: 800, color: '#0f172a' }}>{rec.title}</span>
                                    <span style={{ fontSize: '0.68rem', fontWeight: 800, color: '#2563eb', background: '#eff6ff', padding: '2px 6px', borderRadius: '4px' }}>
                                        {rec.badge}
                                    </span>
                                </div>
                                <p style={{ margin: '4px 0 0 0', fontSize: '0.78rem', color: '#059669', fontWeight: 700 }}>
                                    {rec.impact_headline}
                                </p>
                            </div>
                        ))}
                    </div>

                    <button
                        type="button"
                        onClick={() => onSwitchTab('growth_advisor')}
                        style={{
                            marginTop: '12px',
                            background: '#092453',
                            color: '#ffffff',
                            border: 'none',
                            padding: '10px 16px',
                            borderRadius: '8px',
                            fontWeight: 700,
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: '6px'
                        }}
                    >
                        <span>Explore All Growth Diagnostics</span>
                        <i className="bx bx-right-arrow-alt"></i>
                    </button>
                </div>

                {/* CEO Approvals Hub Teaser */}
                <div style={{
                    background: '#ffffff',
                    borderRadius: '16px',
                    padding: '22px',
                    border: '1px solid #e2e8f0',
                    boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between'
                }}>
                    <div>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                <div style={{ width: '32px', height: '32px', borderRadius: '8px', background: '#eff6ff', color: '#2563eb', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                                    <i className="bx bx-check-double" style={{ fontSize: '1.2rem' }}></i>
                                </div>
                                <h4 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 800, color: '#0f172a' }}>
                                    CEO Approvals Hub
                                </h4>
                            </div>
                            <span style={{
                                background: approvals_queue.length > 0 ? '#fee2e2' : '#f1f5f9',
                                color: approvals_queue.length > 0 ? '#b91c1c' : '#64748b',
                                fontSize: '0.75rem',
                                fontWeight: 800,
                                padding: '3px 8px',
                                borderRadius: '6px'
                            }}>
                                {approvals_queue.length} Pending
                            </span>
                        </div>

                        {approvals_queue.length === 0 ? (
                            <div style={{ padding: '32px 16px', textAlign: 'center', color: '#64748b', fontSize: '0.85rem' }}>
                                <i className="bx bx-check-circle" style={{ fontSize: '2rem', color: '#10b981', display: 'block', marginBottom: '6px' }}></i>
                                All departmental requests are reviewed and approved. Zero pending governance backlog.
                            </div>
                        ) : (
                            approvals_queue.slice(0, 2).map((item) => (
                                <div key={item.id} style={{
                                    padding: '12px',
                                    background: '#f8fafc',
                                    border: '1px solid #e2e8f0',
                                    borderRadius: '10px',
                                    marginBottom: '10px'
                                }}>
                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                                        <span style={{ fontSize: '0.85rem', fontWeight: 800, color: '#0f172a' }}>{item.title}</span>
                                        <span style={{ fontSize: '0.85rem', fontWeight: 800, color: '#dc2626' }}>₨ {item.amount.toLocaleString()}</span>
                                    </div>
                                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>
                                        Requested by {item.requested_by} • {item.date}
                                    </div>
                                </div>
                            ))
                        )}
                    </div>

                    <button
                        type="button"
                        onClick={() => onSwitchTab('approvals')}
                        style={{
                            marginTop: '12px',
                            background: '#f8fafc',
                            color: '#0f172a',
                            border: '1px solid #cbd5e1',
                            padding: '10px 16px',
                            borderRadius: '8px',
                            fontWeight: 700,
                            fontSize: '0.85rem',
                            cursor: 'pointer',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: '6px'
                        }}
                    >
                        <span>Open Executive Approvals Console</span>
                        <i className="bx bx-right-arrow-alt"></i>
                    </button>
                </div>
            </div>
        </div>
    );
};
