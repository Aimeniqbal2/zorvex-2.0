import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuthStore } from '../../auth/authStore';
import { useWorkspaceStore } from '../../stores/workspaceStore';
import { useAppStore } from '../../stores/appStore';
import { MODULE_REGISTRY, ROLE_LEVELS } from '../../config/modules';
import { SECURITY_NAVIGATION } from '../../industries/security/navigation';
import { MOBILE_NAVIGATION } from '../../industries/mobile/navigation';
import { AppLauncher } from './AppLauncher';
import { apiClient, API_HOST_URL } from '../../api/client';

// ─── Greeting Banner ────────────────────────────────────────────────
const GreetingBanner: React.FC = () => {
    const { user } = useAuthStore();
    const [time, setTime] = useState(new Date());

    useEffect(() => {
        const timer = setInterval(() => setTime(new Date()), 1000);
        return () => clearInterval(timer);
    }, []);

    const hour = time.getHours();
    const greeting = (hour >= 5 && hour < 12) ? 'Good Morning' : (hour >= 12 && hour < 17) ? 'Good Afternoon' : (hour >= 17 && hour < 21) ? 'Good Evening' : 'Good Night';

    const dateStr = time.toLocaleDateString('en-US', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' });
    const timeStr = time.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit', second: '2-digit' });

    const companyName = user?.company_name || 'Zorvex';
    const companyLogo = user?.company_logo
        ? (user.company_logo.startsWith('http') ? user.company_logo : `${API_HOST_URL}${user.company_logo}`)
        : null;

    return (
        <div className="dd-greeting-banner">
            <div className="dd-greeting-left">
                {companyLogo && (
                    <img src={companyLogo} alt={companyName} className="dd-greeting-company-logo" />
                )}
                <div>
                    <h2 className="dd-greeting-title">{greeting}, {companyName}!</h2>
                    <p className="dd-greeting-sub">Welcome back to your command center.</p>
                </div>
            </div>
            <div className="dd-greeting-right">
                <div className="dd-clock">{timeStr}</div>
                <div className="dd-date">{dateStr}</div>
            </div>
        </div>
    );
};

// ─── KPI Card ────────────────────────────────────────────────────────
interface KpiCardProps {
    icon: string;
    label: string;
    value: string | number;
    sub: string;
    color: string;
    trend?: 'up' | 'down' | 'neutral';
}

const KpiCard: React.FC<KpiCardProps> = ({ icon, label, value, sub, color, trend }) => (
    <div className="dd-kpi-card">
        <div className="dd-kpi-icon" style={{ background: color }}>
            <i className={`bx ${icon}`}></i>
        </div>
        <div className="dd-kpi-body">
            <div className="dd-kpi-value">{value}</div>
            <div className="dd-kpi-label">{label}</div>
            <div className="dd-kpi-sub">
                {trend === 'up' && <i className="bx bx-trending-up" style={{ color: '#22c55e' }}></i>}
                {trend === 'down' && <i className="bx bx-trending-down" style={{ color: '#ef4444' }}></i>}
                <span>{sub}</span>
            </div>
        </div>
    </div>
);

interface DashboardStats {
    company_name: string;
    total_employees?: number;
    active_employees: number;
    inactive_employees?: number;
    direct_staff_total?: number;
    direct_staff_active?: number;
    indirect_staff_total?: number;
    indirect_staff_active?: number;
    osl_count?: number;
    suspended_count?: number;
    terminated_count?: number;
    resigned_count?: number;
    discharged_count?: number;
    restricted_count?: number;
    active_sites?: number;
    active_deployments: number;
    active_contracts: number;
    crm_clients: number;
    inventory_items: number;
    equipment_in_custody: number;
    total_invoiced: number;
    pending_pos: number;
    currency: string;
}

export const DesktopDashboard: React.FC = () => {
    const navigate = useNavigate();
    const { openTab } = useWorkspaceStore();
    const { user } = useAuthStore();
    const { industry, company } = useAppStore();

    const [stats, setStats] = useState<DashboardStats | null>(null);
    const [loadingStats, setLoadingStats] = useState(true);

    const isSecurityIndustry = company?.business_type
        ? company.business_type.toLowerCase() === 'security'
        : (industry?.code === 'security' || user?.business_type === 'security');

    const isMobileIndustry = company?.business_type
        ? company.business_type.toLowerCase() === 'mobile'
        : (industry?.code === 'mobile' || user?.business_type === 'mobile');

    const userRole = (user?.role || '').toLowerCase();
    const isExecutive = Boolean(
        user && (
            ['owner', 'ceo', 'company_admin', 'super_admin', 'admin'].includes(userRole) ||
            (ROLE_LEVELS[user.role || ''] || 0) >= 4 ||
            user.is_superuser
        )
    );

    useEffect(() => {
        let isMounted = true;
        const fetchStats = async () => {
            try {
                const res = await apiClient.get('/api/platform/dashboard-stats/');
                if (isMounted && res.data) {
                    setStats(res.data);
                }
            } catch (err) {
                console.error('Failed to load dashboard statistics', err);
            } finally {
                if (isMounted) {
                    setLoadingStats(false);
                }
            }
        };
        fetchStats();
        return () => {
            isMounted = false;
        };
    }, []);

    const openModule = (code: string) => {
        const registryToUse = isSecurityIndustry
            ? SECURITY_NAVIGATION
            : isMobileIndustry
                ? MOBILE_NAVIGATION
                : MODULE_REGISTRY;
        const codeMap: Record<string, string> = {
            'executive_command': 'executive_command',
            'hr': isSecurityIndustry ? 'guards_staff' : isMobileIndustry ? 'technicians_staff' : 'hr',
            'guards_staff': 'guards_staff',
            'technicians_staff': 'technicians_staff',
            'purchasing': isSecurityIndustry ? 'vendors_purchasing' : 'purchasing',
            'vendors_purchasing': 'vendors_purchasing',
            'security_ops': isSecurityIndustry ? 'operations' : 'security_ops',
            'operations': 'operations',
            'finance': 'finance',
            'inventory': isSecurityIndustry ? 'store_equipment' : 'inventory',
            'store_equipment': 'store_equipment',
            'crm': isSecurityIndustry ? 'clients_contracts' : 'crm',
            'clients_contracts': 'clients_contracts',
            'fast_costing': 'fast_costing',
            'monthly_muster': 'monthly_muster',
            'attendance_register': 'attendance_register',
            'attendance_registry': 'attendance_registry',
            'reports': 'reports',
            'settings': 'settings'
        };
        const targetCode = codeMap[code] || code;
        const mod = registryToUse.find(m => m.code === targetCode) || MODULE_REGISTRY.find(m => m.code === targetCode);
        if (mod) {
            openTab(mod);
            navigate(mod.route);
        }
    };

    return (
        <div className="dd-container">
            {/* Top Greeting Banner */}
            <div style={{ marginBottom: isExecutive ? '32px' : '80px' }}>
                <GreetingBanner />
            </div>

            {/* Executive Command & Strategic Intelligence (Visible exclusively to CEO / Company Admin) */}
            {isExecutive && (
                <div className="dd-section dd-executive-command-section" style={{ marginBottom: '40px' }}>
                    <div className="dd-section-title" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '14px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <i className="bx bxs-crown" style={{ color: '#f59e0b', fontSize: '1.25rem' }}></i>
                            <span style={{ fontWeight: 700, fontSize: '0.98rem' }}>Executive Command & Strategic Intelligence</span>
                            <span style={{
                                fontSize: '0.65rem',
                                fontWeight: 800,
                                background: 'linear-gradient(135deg, #fef3c7, #fde68a)',
                                color: '#92400e',
                                padding: '2px 8px',
                                borderRadius: '4px',
                                border: '1px solid #fcd34d',
                                textTransform: 'uppercase',
                                letterSpacing: '0.4px'
                            }}>
                                CEO & Admin Only
                            </span>
                        </div>
                        <span style={{ fontSize: '0.78rem', color: 'var(--color-text-muted)', fontWeight: 600 }}>
                            C-Suite Strategic Control Center
                        </span>
                    </div>

                    <div style={{
                        background: 'linear-gradient(135deg, #092453 0%, #0d1e3d 60%, #152e5a 100%)',
                        borderRadius: '16px',
                        border: '1px solid rgba(245, 158, 11, 0.35)',
                        boxShadow: '0 10px 25px -5px rgba(9, 36, 83, 0.35)',
                        padding: '20px 24px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        flexWrap: 'wrap',
                        gap: '20px',
                        color: '#ffffff'
                    }}>
                        {/* App Icon Tile & Title */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: '20px' }}>
                            <div
                                onClick={() => openModule('executive_command')}
                                title="Click to open Executive Command & BI"
                                style={{
                                    width: '74px',
                                    height: '74px',
                                    borderRadius: '16px',
                                    background: 'linear-gradient(135deg, #1e3a8a 0%, #0f172a 100%)',
                                    border: '2px solid #f59e0b',
                                    boxShadow: '0 6px 18px rgba(245, 158, 11, 0.35)',
                                    display: 'flex',
                                    flexDirection: 'column',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    cursor: 'pointer',
                                    transition: 'all 0.2s ease',
                                    flexShrink: 0
                                }}
                                onMouseEnter={(e) => {
                                    e.currentTarget.style.transform = 'translateY(-3px) scale(1.04)';
                                    e.currentTarget.style.boxShadow = '0 10px 24px rgba(245, 158, 11, 0.5)';
                                }}
                                onMouseLeave={(e) => {
                                    e.currentTarget.style.transform = 'none';
                                    e.currentTarget.style.boxShadow = '0 6px 18px rgba(245, 158, 11, 0.35)';
                                }}
                            >
                                <i className="bx bxs-crown" style={{ fontSize: '2rem', color: '#facc15' }}></i>
                                <span style={{ fontSize: '0.58rem', fontWeight: 800, color: '#fef3c7', marginTop: '2px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
                                    Executive
                                </span>
                            </div>

                            <div>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                    <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 800, color: '#ffffff' }}>
                                        Executive Command & BI
                                    </h3>
                                    <span style={{
                                        background: 'rgba(245, 158, 11, 0.2)',
                                        color: '#fbbf24',
                                        border: '1px solid rgba(245, 158, 11, 0.4)',
                                        padding: '1px 8px',
                                        borderRadius: '10px',
                                        fontSize: '0.68rem',
                                        fontWeight: 800
                                    }}>
                                        Core Suite
                                    </span>
                                </div>
                                <p style={{ margin: '4px 0 0 0', fontSize: '0.84rem', color: 'rgba(255, 255, 255, 0.8)', maxWidth: '520px', lineHeight: '1.4' }}>
                                    Live profit margins, uncollected debt tracking, workforce deployment telemetry, CEO approvals hub, and AI growth diagnostic engine.
                                </p>
                            </div>
                        </div>

                        {/* Executive Highlights & Launch CTAs */}
                        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                            <div style={{
                                background: 'rgba(255, 255, 255, 0.08)',
                                borderRadius: '10px',
                                padding: '10px 14px',
                                display: 'flex',
                                flexDirection: 'column',
                                gap: '3px'
                            }}>
                                <span style={{ fontSize: '0.68rem', opacity: 0.7, textTransform: 'uppercase', fontWeight: 700 }}>Strategic Focus</span>
                                <span style={{ fontSize: '0.82rem', fontWeight: 700, color: '#38bdf8', display: 'flex', alignItems: 'center', gap: '5px' }}>
                                    <i className="bx bx-check-shield"></i> Margins & Governance
                                </span>
                            </div>

                            <button
                                type="button"
                                onClick={() => openModule('executive_command')}
                                style={{
                                    background: 'linear-gradient(135deg, #f59e0b 0%, #d97706 100%)',
                                    color: '#0f172a',
                                    border: 'none',
                                    borderRadius: '10px',
                                    padding: '12px 20px',
                                    fontWeight: 800,
                                    fontSize: '0.86rem',
                                    cursor: 'pointer',
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '8px',
                                    boxShadow: '0 4px 12px rgba(245, 158, 11, 0.35)',
                                    transition: 'all 0.2s ease'
                                }}
                                onMouseEnter={(e) => e.currentTarget.style.transform = 'translateY(-2px)'}
                                onMouseLeave={(e) => e.currentTarget.style.transform = 'none'}
                            >
                                <i className="bx bx-tachometer" style={{ fontSize: '1.1rem' }}></i>
                                <span>Launch Executive Cockpit</span>
                                <i className="bx bx-right-arrow-alt" style={{ fontSize: '1.2rem' }}></i>
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Applications Grid */}
            <div className="dd-section" style={{ marginBottom: '130px' }}>
                <div className="dd-section-title">
                    <i className="bx bx-grid-alt"></i> Applications
                </div>
                <AppLauncher />
            </div>

            {/* Live Operational Metrics (Dynamic Real-Time KPI Cards) */}
            <div className="dd-section" style={{ marginBottom: '32px' }}>
                <div className="dd-section-title">
                    <i className="bx bx-pulse"></i> Live Operational Metrics
                </div>
                <div className="dd-kpi-row" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                    <KpiCard
                        icon="bx-group"
                        label={isSecurityIndustry ? "Total Workforce" : "Total Employees"}
                        value={loadingStats ? '...' : (stats?.total_employees ?? stats?.active_employees ?? 0)}
                        sub={loadingStats ? '...' : `Active: ${stats?.active_employees ?? 0} • Inactive: ${stats?.inactive_employees ?? 0}`}
                        color="#092453"
                        trend="up"
                    />
                    <KpiCard
                        icon="bx-user-check"
                        label="Active Employees"
                        value={loadingStats ? '...' : (stats?.active_employees ?? 0)}
                        sub={loadingStats ? '...' : `Inactive: ${stats?.inactive_employees ?? 0} • Restricted: ${stats?.restricted_count ?? 0}`}
                        color="#059669"
                        trend="up"
                    />
                    <KpiCard
                        icon="bx-shield-alt-2"
                        label="Direct Staff (Guards)"
                        value={loadingStats ? '...' : (stats?.direct_staff_total ?? 0)}
                        sub={loadingStats ? '...' : `Active Direct: ${stats?.direct_staff_active ?? 0}`}
                        color="#1d4ed8"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-id-card"
                        label="Indirect Staff"
                        value={loadingStats ? '...' : (stats?.indirect_staff_total ?? 0)}
                        sub={loadingStats ? '...' : `Active Indirect: ${stats?.indirect_staff_active ?? 0}`}
                        color="#0284c7"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-user-x"
                        label="OSL & Suspended"
                        value={loadingStats ? '...' : ((stats?.osl_count ?? 0) + (stats?.suspended_count ?? 0))}
                        sub={loadingStats ? '...' : `OSL: ${stats?.osl_count ?? 0} • Suspended: ${stats?.suspended_count ?? 0}`}
                        color="#d97706"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-user-minus"
                        label="Discharged & Terminated"
                        value={loadingStats ? '...' : ((stats?.discharged_count ?? 0) + (stats?.terminated_count ?? 0) + (stats?.resigned_count ?? 0))}
                        sub={loadingStats ? '...' : `Discharged: ${stats?.discharged_count ?? 0} • Terminated: ${stats?.terminated_count ?? 0} • Resigned: ${stats?.resigned_count ?? 0}`}
                        color="#dc2626"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-shield-quarter"
                        label="Active Deployments"
                        value={loadingStats ? '...' : (stats?.active_deployments ?? 0)}
                        sub={loadingStats ? '...' : `Active Sites: ${stats?.active_sites ?? 0}`}
                        color="#2563eb"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-briefcase"
                        label="Client Contracts"
                        value={loadingStats ? '...' : (stats?.active_contracts ?? 0)}
                        sub={loadingStats ? '...' : `${stats?.crm_clients ?? 0} CRM Client Accounts`}
                        color="#7c3aed"
                        trend="neutral"
                    />
                    <KpiCard
                        icon="bx-box"
                        label="Equipment in Custody"
                        value={loadingStats ? '...' : (stats?.equipment_in_custody ?? 0)}
                        sub={loadingStats ? '...' : `${stats?.inventory_items ?? 0} Tracked Items in Store`}
                        color="#0f766e"
                        trend="neutral"
                    />
                </div>
            </div>

            {/* Bottom spacer to guarantee comfortable scrolling clearance */}
            <div style={{ height: '32px', flexShrink: 0 }} aria-hidden="true" />
        </div>
    );
};
