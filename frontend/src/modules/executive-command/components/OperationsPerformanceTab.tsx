import React from 'react';
import type { ExecutiveCommandData } from '../types';

interface OperationsPerformanceTabProps {
    data: ExecutiveCommandData;
}

export const OperationsPerformanceTab: React.FC<OperationsPerformanceTabProps> = ({ data }) => {
    const { kpis, strategic_health } = data;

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
                    <div style={{ fontSize: '0.75rem', color: '#64748b', marginTop: '4px' }}>Zero high-severity breaches</div>
                </div>
            </div>

            {/* Workforce Quality & Security Operations Integrity Banner */}
            <div style={{
                background: '#f8fafc',
                borderRadius: '16px',
                border: '1px solid #cbd5e1',
                padding: '24px',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
                gap: '20px'
            }}>
                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '12px' }}>
                        <i className="bx bx-lock-alt" style={{ fontSize: '1.4rem', color: '#e11d48' }}></i>
                        <h4 style={{ margin: 0, fontSize: '1rem', fontWeight: 800, color: '#0f172a' }}>HR Restricted Guards Control</h4>
                    </div>
                    <p style={{ margin: 0, fontSize: '0.85rem', color: '#475569', lineHeight: '1.5' }}>
                        {kpis.restricted_guards_count} guards are under exclusive HR site restriction lock. Operations and CRM staff cannot reassign them without CEO/HR authorization, guaranteeing contract stability on high-security locations.
                    </p>
                </div>

                <div style={{ background: '#ffffff', borderRadius: '12px', padding: '18px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '12px' }}>
                        <i className="bx bx-check-shield" style={{ fontSize: '1.4rem', color: '#059669' }}></i>
                        <h4 style={{ margin: 0, fontSize: '1rem', fontWeight: 800, color: '#0f172a' }}>Duty Verification & Muster Autonomy</h4>
                    </div>
                    <p style={{ margin: 0, fontSize: '0.85rem', color: '#475569', lineHeight: '1.5' }}>
                        All muster attendance entries operate with independent 2-day auto-lag verification. Editing historical records maintains data isolation, ensuring zero inadvertent cascading shifts across billing.
                    </p>
                </div>
            </div>
        </div>
    );
};
