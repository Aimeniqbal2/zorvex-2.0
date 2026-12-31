import React, { useState } from 'react';
import { OperationsControlCenter } from './components/OperationsControlCenter';
import { SecurityOverview } from './components/SecurityOverview';
import { SitesView } from './components/SitesView';
import { DeploymentsView } from './components/DeploymentsView';
import { DutyAssignmentsView } from './components/DutyAssignmentsView';
import { ExtraDutyView } from './components/ExtraDutyView';
import { RosterView } from './components/RosterView';
import { AttendanceView } from './components/AttendanceView';
import { DailyPayReviewView } from './components/DailyPayReviewView';
import { PayrollPreparationView } from './components/PayrollPreparationView';
import { PayrollRunsView } from './components/PayrollRunsView';
import { SecurityInventoryWorkspace } from './components/SecurityInventoryWorkspace';
import { AdvancedOperationsWorkspace } from './components/AdvancedOperationsWorkspace';
import { IncidentsView } from './components/IncidentsView';
import { DailyActivityReportsView } from './components/DailyActivityReportsView';
import { ServiceInvoicesView } from './components/ServiceInvoicesView';
import { TemporaryServicesView } from './components/TemporaryServicesView';
import { QAInspectionsView } from './components/QAInspectionsView';
import { CorrectiveActionsView } from './components/CorrectiveActionsView';
import { SecurityReportsWorkspace } from './components/SecurityReportsWorkspace';
import { MonthlyMusterSheetTab } from './components/MonthlyMusterSheetTab';
import { AttendanceRegisterView } from './components/AttendanceRegisterView';
import { AttendanceRegisterView as MasterAttendanceRegistryView } from '../hr/components/AttendanceRegisterView';
import { EmployeeInfoView } from './components/EmployeeInfoView';
import { OperationsAdvanceSheetTab } from './components/OperationsAdvanceSheetTab';
import { useWorkspaceStore } from '../../stores/workspaceStore';
import './styles/securityOperations.css';

type Tab = 'monthly_muster' | 'attendance_register' | 'attendance_registry' | 'advance_sheets' | 'overview' | 'advanced_ops' | 'sites' | 'contracts' | 'deployments' | 'employee_info' | 'duties' | 'roster' | 'attendance' | 'daily_pay' | 'payroll_prep' | 'payroll_runs' | 'extra_duties' | 'equipment_issues' | 'incidents' | 'daily_activity' | 'billing' | 'staffing' | 'temporary_services' | 'qa_inspections' | 'qa_actions' | 'reports';

const TABS: { id: Tab, label: string, icon: string }[] = [
    { id: 'monthly_muster', label: 'Monthly Duty Muster', icon: 'bx-spreadsheet' },
    { id: 'attendance_register', label: 'Attendance Register & Ledger', icon: 'bx-history' },
    { id: 'attendance_registry', label: 'Attendance Registry', icon: 'bx-calendar-check' },
    { id: 'advance_sheets', label: 'Advance Sheets', icon: 'bx-wallet' },
    { id: 'employee_info', label: 'Employee Info', icon: 'bx-id-card' },
    { id: 'overview', label: 'Control Center', icon: 'bx-radar' },
    { id: 'sites', label: 'Sites', icon: 'bx-building-house' },
    { id: 'deployments', label: 'Deployments', icon: 'bx-map-pin' },
    { id: 'incidents', label: 'Incidents', icon: 'bx-error' },
];

export const SecurityOperationsModule: React.FC = () => {
    const { openTab, pendingTarget, consumePendingTarget } = useWorkspaceStore();
    const [activeTab, setActiveTab] = useState<Tab>('overview');
    const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(true);
    const [selectedSiteId, setSelectedSiteId] = useState<string | undefined>(undefined);
    const [tabRefreshKeys, setTabRefreshKeys] = useState<Record<string, number>>({});

    const handleNavigate = (tabId: Tab) => {
        if (tabId === 'monthly_muster') {
            openTab({
                code: 'monthly_muster',
                name: 'Monthly Duty Muster',
                icon: 'bx-spreadsheet',
                route: '/monthly-muster',
                category: 'Operations',
                minRole: 'manager',
                engine: 'security_ops'
            });
            return;
        }
        if (tabId === 'attendance_register') {
            openTab({
                code: 'attendance_register',
                name: 'Attendance Register & Ledger',
                icon: 'bx-history',
                route: '/attendance-register',
                category: 'Operations',
                minRole: 'manager',
                engine: 'security_ops'
            });
            return;
        }
        if (tabId === 'attendance_registry') {
            openTab({
                code: 'attendance_registry',
                name: 'Attendance Registry',
                icon: 'bx-calendar-check',
                route: '/attendance-registry',
                category: 'Operations',
                minRole: 'manager',
                engine: 'security_ops',
            });
            return;
        }
        setActiveTab(tabId);
    };

    React.useEffect(() => {
        if (!pendingTarget) return;
        const target = consumePendingTarget('operations');
        if (!target || !target.tab) return;
        handleNavigate(target.tab.toLowerCase() as Tab);
    }, [pendingTarget, consumePendingTarget]);

    const renderContent = () => {
        switch (activeTab) {
            case 'monthly_muster':
                return <MonthlyMusterSheetTab onBack={() => setActiveTab('overview')} />;
            case 'attendance_register':
                return <AttendanceRegisterView onBack={() => setActiveTab('overview')} />;
            case 'attendance_registry':
                return (
                    <MasterAttendanceRegistryView
                        onBack={() => setActiveTab('overview')}
                        onOpenStandaloneTab={() =>
                            openTab({
                                code: 'attendance_registry',
                                name: 'Attendance Registry',
                                icon: 'bx-calendar-check',
                                route: '/attendance-registry',
                                category: 'Operations',
                                minRole: 'manager',
                                engine: 'security_ops',
                            })
                        }
                    />
                );
            case 'overview':
                return <SecurityOverview onNavigate={(tab: Tab) => handleNavigate(tab)} />;
            case 'advanced_ops':
                return <AdvancedOperationsWorkspace onNavigateTab={(tab: any) => setActiveTab(tab)} />;
            case 'sites':
                return (
                    <SitesView 
                        onNavigate={(tab, siteId) => {
                            if (siteId) setSelectedSiteId(siteId);
                            setActiveTab(tab as Tab);
                        }} 
                    />
                );
            case 'contracts':
                return (
                    <SitesView 
                        onNavigate={(tab, siteId) => {
                            if (siteId) setSelectedSiteId(siteId);
                            setActiveTab(tab as Tab);
                        }} 
                    />
                );
            case 'deployments':
                return <DeploymentsView />;
            case 'employee_info':
                return <EmployeeInfoView />;
            case 'advance_sheets':
                return <OperationsAdvanceSheetTab />;
            case 'duties':
                return <DutyAssignmentsView />;
            case 'roster':
                return <RosterView />;
            case 'attendance':
                return <AttendanceView initialSiteId={selectedSiteId} />;
            case 'daily_pay':
                return <DailyPayReviewView />;
            case 'payroll_prep':
                return <PayrollPreparationView />;
            case 'payroll_runs':
                return <PayrollRunsView />;
            case 'extra_duties':
                return <ExtraDutyView />;
            case 'equipment_issues':
                return <SecurityInventoryWorkspace />;
            case 'incidents':
                return <IncidentsView />;
            case 'daily_activity':
                return <DailyActivityReportsView />;
            case 'billing':
                return <ServiceInvoicesView />;
            case 'staffing':
                return <DeploymentsView />;
            case 'temporary_services':
                return <TemporaryServicesView onNavigateToMuster={() => handleNavigate('monthly_muster')} />;
            case 'qa_inspections':
                return <QAInspectionsView />;
            case 'qa_actions':
                return <CorrectiveActionsView />;
            case 'reports':
                return <SecurityReportsWorkspace />;
            case 'overview':
            default:
                return <OperationsControlCenter onNavigate={(tab: Tab) => handleNavigate(tab)} />;
        }
    };

    return (
        <div className="security-operations-module">
            <div className="security-ops-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap' }}>
                <div className="header-content">
                    <button className="sidebar-toggle-btn" onClick={() => setIsSidebarOpen(!isSidebarOpen)}>
                        <i className={`bx ${isSidebarOpen ? 'bx-menu-alt-left' : 'bx-menu'}`}></i>
                    </button>
                    <div className="header-text">
                        <h1>Security Operations</h1>
                        <p>Manage sites, service contracts, workforce deployments and daily operations.</p>
                    </div>
                </div>
                <button
                    type="button"
                    onClick={() => setTabRefreshKeys(prev => ({ ...prev, [activeTab]: (prev[activeTab] || 0) + 1 }))}
                    title="Refresh current tab data"
                    style={{
                        padding: '7px 14px',
                        borderRadius: '8px',
                        border: '1px solid var(--color-border, #e2e8f0)',
                        background: 'var(--color-surface, #ffffff)',
                        color: 'var(--color-text, #0f172a)',
                        fontSize: '12.5px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        whiteSpace: 'nowrap',
                    }}
                >
                    <i className="bx bx-refresh" style={{ fontSize: '15px' }}></i>
                    <span>Refresh Tab</span>
                </button>
            </div>

            <div className="security-ops-body-layout">
                <div className={`security-ops-sidebar ${isSidebarOpen ? 'open' : 'closed'}`}>
                    <div className="sidebar-nav">
                        {TABS.map(tab => (
                            <button 
                                key={tab.id}
                                className={`sidebar-nav-btn ${activeTab === tab.id ? 'active' : ''}`}
                                onClick={() => handleNavigate(tab.id)}
                            >
                                <i className={`bx ${tab.icon}`}></i>
                                <span>{tab.label}</span>
                            </button>
                        ))}
                    </div>
                </div>
                
                <div className="security-ops-main">
                    <div 
                        key={`${activeTab}-${tabRefreshKeys[activeTab] || 0}`}
                        className="security-ops-content"
                        style={activeTab === 'attendance_registry' ? { padding: 0, overflow: 'hidden', height: '100%', display: 'flex', flexDirection: 'column' } : undefined}
                    >
                        {renderContent()}
                    </div>
                </div>
            </div>
        </div>
    );
};
