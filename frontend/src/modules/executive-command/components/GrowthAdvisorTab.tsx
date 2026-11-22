import React, { useState } from 'react';
import type { GrowthAdvisorRecommendation } from '../types';

interface GrowthAdvisorTabProps {
    recommendations: GrowthAdvisorRecommendation[];
}

export const GrowthAdvisorTab: React.FC<GrowthAdvisorTabProps> = ({ recommendations }) => {
    const [selectedPillar, setSelectedPillar] = useState<string>('ALL');

    const filtered = selectedPillar === 'ALL'
        ? recommendations
        : recommendations.filter(r => r.pillar === selectedPillar);

    const totalValueUnlocked = recommendations.reduce((acc, r) => acc + (r.estimated_impact_amount || 0), 0);

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
            {/* Executive Growth Banner */}
            <div style={{
                background: 'linear-gradient(135deg, #1e1b4b 0%, #312e81 100%)',
                borderRadius: '16px',
                padding: '24px 28px',
                color: '#ffffff',
                boxShadow: '0 10px 25px -5px rgba(30, 27, 75, 0.3)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '20px'
            }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '18px' }}>
                    <div style={{
                        width: '56px',
                        height: '56px',
                        borderRadius: '14px',
                        background: 'linear-gradient(135deg, #f59e0b 0%, #d97706 100%)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        fontSize: '1.8rem',
                        boxShadow: '0 4px 14px rgba(245, 158, 11, 0.4)'
                    }}>
                        <i className="bx bx-trending-up"></i>
                    </div>
                    <div>
                        <h3 style={{ margin: 0, fontSize: '1.4rem', fontWeight: 900 }}>AI Strategic Growth Engine</h3>
                        <p style={{ margin: '4px 0 0 0', fontSize: '0.88rem', opacity: 0.85 }}>
                            Automated algorithmic diagnostics pinpointing revenue escalation, overtime cost containment, and margin expansion.
                        </p>
                    </div>
                </div>

                <div style={{ background: 'rgba(255, 255, 255, 0.12)', borderRadius: '12px', padding: '12px 20px', textAlign: 'right' }}>
                    <div style={{ fontSize: '0.75rem', textTransform: 'uppercase', opacity: 0.8, fontWeight: 700 }}>Potential Margin Expansion</div>
                    <div style={{ fontSize: '1.5rem', fontWeight: 900, color: '#38bdf8', marginTop: '2px' }}>
                        +₨ {totalValueUnlocked.toLocaleString()} <span style={{ fontSize: '0.8rem', opacity: 0.8 }}>/mo</span>
                    </div>
                </div>
            </div>

            {/* Pillar Filter Pills */}
            <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                {[
                    { id: 'ALL', label: 'All Growth Opportunities' },
                    { id: 'COST_EFFICIENCY', label: 'Cost Efficiency & Overtime' },
                    { id: 'REVENUE_OPTIMIZATION', label: 'Contract Rate Escalation' },
                    { id: 'WORKING_CAPITAL', label: 'Cash Flow & AR Recovery' },
                    { id: 'PRODUCTIVITY', label: 'Productivity & RPG' },
                    { id: 'RISK_MANAGEMENT', label: 'Client Risk Mitigation' }
                ].map(p => (
                    <button
                        key={p.id}
                        type="button"
                        onClick={() => setSelectedPillar(p.id)}
                        style={{
                            background: selectedPillar === p.id ? '#092453' : '#ffffff',
                            color: selectedPillar === p.id ? '#ffffff' : '#475569',
                            border: '1px solid ' + (selectedPillar === p.id ? '#092453' : '#cbd5e1'),
                            padding: '8px 14px',
                            borderRadius: '8px',
                            fontSize: '0.82rem',
                            fontWeight: 700,
                            cursor: 'pointer',
                            boxShadow: selectedPillar === p.id ? '0 2px 6px rgba(9, 36, 83, 0.2)' : 'none'
                        }}
                    >
                        {p.label}
                    </button>
                ))}
            </div>

            {/* Diagnostic Cards Grid */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: '20px' }}>
                {filtered.map((rec) => (
                    <div
                        key={rec.id}
                        style={{
                            background: '#ffffff',
                            borderRadius: '16px',
                            border: '1px solid #e2e8f0',
                            padding: '24px',
                            boxShadow: '0 4px 6px -1px rgba(0,0,0,0.03)',
                            display: 'flex',
                            flexDirection: 'column',
                            justifyContent: 'space-between',
                            position: 'relative'
                        }}
                    >
                        <div>
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px' }}>
                                <span style={{
                                    fontSize: '0.72rem',
                                    fontWeight: 800,
                                    padding: '3px 8px',
                                    borderRadius: '6px',
                                    background: rec.priority === 'CRITICAL' ? '#fee2e2' : rec.priority === 'HIGH' ? '#fef3c7' : '#ecfdf5',
                                    color: rec.priority === 'CRITICAL' ? '#b91c1c' : rec.priority === 'HIGH' ? '#b45309' : '#059669'
                                }}>
                                    {rec.priority} PRIORITY
                                </span>
                                <span style={{ fontSize: '0.75rem', fontWeight: 800, color: '#4f46e5', background: '#eef2ff', padding: '3px 8px', borderRadius: '6px' }}>
                                    {rec.badge}
                                </span>
                            </div>

                            <h4 style={{ margin: '0 0 8px 0', fontSize: '1.12rem', fontWeight: 800, color: '#0f172a' }}>
                                {rec.title}
                            </h4>

                            <div style={{
                                fontSize: '0.92rem',
                                fontWeight: 800,
                                color: '#059669',
                                background: '#f0fdf4',
                                padding: '8px 12px',
                                borderRadius: '8px',
                                marginBottom: '14px',
                                border: '1px solid #bbf7d0'
                            }}>
                                💡 {rec.impact_headline}
                            </div>

                            <div style={{ marginBottom: '12px' }}>
                                <div style={{ fontSize: '0.75rem', fontWeight: 800, color: '#64748b', textTransform: 'uppercase' }}>Diagnostic Finding</div>
                                <p style={{ margin: '4px 0 0 0', fontSize: '0.84rem', color: '#334155', lineHeight: '1.5' }}>
                                    {rec.diagnostic}
                                </p>
                            </div>

                            <div>
                                <div style={{ fontSize: '0.75rem', fontWeight: 800, color: '#64748b', textTransform: 'uppercase' }}>Recommended Executive Action</div>
                                <p style={{ margin: '4px 0 0 0', fontSize: '0.84rem', color: '#092453', fontWeight: 600, lineHeight: '1.5' }}>
                                    {rec.recommended_action}
                                </p>
                            </div>
                        </div>

                        {rec.estimated_impact_amount > 0 && (
                            <div style={{ marginTop: '18px', paddingTop: '14px', borderTop: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                                <span style={{ fontSize: '0.78rem', color: '#64748b' }}>Estimated Impact Value:</span>
                                <span style={{ fontSize: '1.1rem', fontWeight: 900, color: '#059669' }}>
                                    +₨ {rec.estimated_impact_amount.toLocaleString()}
                                </span>
                            </div>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
};
