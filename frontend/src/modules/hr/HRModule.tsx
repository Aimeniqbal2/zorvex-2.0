import React, { useState } from 'react';
import { Card } from '../../components/ui/Card';
import { useIndustry, useAppStore } from '../../stores/appStore';
import { useWorkspaceStore } from '../../stores/workspaceStore';
import { EmployeeList } from './components/EmployeeList';
import { DesignationList } from './components/DesignationList';
import { DepartmentList } from './components/DepartmentList';
import { RecruitmentList } from './components/RecruitmentList';
import { AttendanceList } from './components/AttendanceList';
import { LeaveList } from './components/LeaveList';
import { PayrollList } from './components/PayrollList';
import { ShiftList } from './components/ShiftList';
import { PayslipList } from './components/PayslipList';
import { SalaryStructureList } from './components/SalaryStructureList';
import { SalaryComponentList } from './components/SalaryComponentList';
import { PayrollPeriodList } from './components/PayrollPeriodList';
import { EmployeeSalaryAssignmentList } from './components/EmployeeSalaryAssignmentList';
import { StatutorySchemeList } from './components/StatutorySchemeList';
import { PayrollDisbursementList } from './components/PayrollDisbursementList';
import { OvertimeList } from './components/OvertimeList';
import { CompanyPayrollPolicyForm } from './components/CompanyPayrollPolicyForm';
import { AttendanceRegisterView } from './components/AttendanceRegisterView';
import { PayslipReportView } from './components/PayslipReportView';
import { FullAndFinalWorkspace } from './components/FullAndFinalWorkspace';
import { SalaryHoldsTab } from '../../industries/security/finance/components/SalaryHoldsTab';
import { StaffAttendanceTab } from './components/StaffAttendanceTab';
import { StaffSalarySheetHRTab } from './components/StaffSalarySheetHRTab';
import { OperationsAdvanceSheetTab } from '../security-operations/components/OperationsAdvanceSheetTab';

type TabId = 
    | 'EMPLOYEES'
    | 'STAFF_ATTENDANCE'
    | 'STAFF_SALARY_SHEET'
    | 'ADVANCE_SHEETS'
    | 'FULL_AND_FINAL'
    | 'HOLD_SALARIES'
    | 'RECRUITMENT'
    | 'DESIGNATIONS'
    | 'DEPARTMENTS'
    | 'ATTENDANCE_REGISTER'
    | 'ATTENDANCE'
    | 'SHIFTS'
    | 'LEAVE'
    | 'OVERTIME'
    | 'SALARY_COMPONENTS'
    | 'SALARY_STRUCTURES'
    | 'ASSIGNMENTS'
    | 'PAYROLL_PERIODS'
    | 'PAYROLL'
    | 'PAYSLIP_REPORT'
    | 'PAYSLIPS'
    | 'STATUTORY'
    | 'DISBURSEMENTS'
    | 'SETTINGS';

interface HRModuleProps {
    isSecurity?: boolean;
}

export const HRModule: React.FC<HRModuleProps> = ({ isSecurity: propIsSecurity }) => {
    const { isSecurity: storeIsSecurity } = useIndustry();
    const isSecurity = propIsSecurity !== undefined ? propIsSecurity : storeIsSecurity;
    const { company } = useAppStore();
    const { openTab, pendingTarget, consumePendingTarget } = useWorkspaceStore();

    const [activeTab, setActiveTab] = useState<TabId>('EMPLOYEES');
    const [isSidebarOpen, setIsSidebarOpen] = useState(true);
    const [tabRefreshKeys, setTabRefreshKeys] = useState<Record<string, number>>({});
    const [pendingEmployeeFilter, setPendingEmployeeFilter] = useState<{ filter?: string; search?: string; nonce: number } | null>(null);

    React.useEffect(() => {
        if (!pendingTarget) return;
        const target = consumePendingTarget(isSecurity ? 'guards_staff' : 'hr');
        if (!target) return;
        if (target.tab) {
            setActiveTab(target.tab.toUpperCase() as TabId);
        }
        if ((target.filter || target.search) && (!target.tab || target.tab.toUpperCase() === 'EMPLOYEES')) {
            setPendingEmployeeFilter({ filter: target.filter, search: target.search, nonce: target.nonce });
        }
    }, [pendingTarget, consumePendingTarget, isSecurity]);

    const renderContent = () => {
        switch (activeTab) {
            case 'EMPLOYEES':
                return (
                    <EmployeeList
                        key={`${company?.id || 'emp'}-${isSecurity ? 'sec' : 'univ'}`}
                        isSecurity={isSecurity}
                        externalFilter={pendingEmployeeFilter}
                        onExternalFilterConsumed={() => setPendingEmployeeFilter(null)}
                    />
                );
            case 'STAFF_ATTENDANCE':
                return <StaffAttendanceTab />;
            case 'STAFF_SALARY_SHEET':
                return <StaffSalarySheetHRTab />;
            case 'ADVANCE_SHEETS':
                return <OperationsAdvanceSheetTab mode="INDIRECT" />;
            case 'FULL_AND_FINAL':
                return <FullAndFinalWorkspace />;
            case 'HOLD_SALARIES':
                return <SalaryHoldsTab readOnly={true} />;
            case 'RECRUITMENT':
                return <RecruitmentList />;
            case 'DESIGNATIONS':
                return <DesignationList />;
            case 'DEPARTMENTS':
                return <DepartmentList />;
            case 'ATTENDANCE_REGISTER':
                return (
                    <AttendanceRegisterView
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
            case 'ATTENDANCE':
                return <AttendanceList />;
            case 'SHIFTS':
                return <ShiftList />;
            case 'LEAVE':
                return <LeaveList />;
            case 'OVERTIME':
                return <OvertimeList />;
            case 'SALARY_COMPONENTS':
                return <SalaryComponentList />;
            case 'SALARY_STRUCTURES':
                return <SalaryStructureList />;
            case 'ASSIGNMENTS':
                return <EmployeeSalaryAssignmentList />;
            case 'PAYROLL_PERIODS':
                return <PayrollPeriodList />;
            case 'PAYROLL':
                return <PayrollList />;
            case 'PAYSLIP_REPORT':
                return <PayslipReportView />;
            case 'PAYSLIPS':
                return <PayslipList />;
            case 'STATUTORY':
                return <StatutorySchemeList />;
            case 'DISBURSEMENTS':
                return <PayrollDisbursementList />;
            case 'SETTINGS':
                return <CompanyPayrollPolicyForm />;
            default:
                return null;
        }
    };

    // Build tabs based on company industry context
    const tabs: Array<{ id: TabId; label: string; icon: string }> = isSecurity
        ? [
            { id: 'EMPLOYEES', label: 'Guards & Staff', icon: 'bx-group' },
            { id: 'STAFF_ATTENDANCE', label: 'Staff Attendance (Indirect)', icon: 'bx-calendar-check' },
            { id: 'STAFF_SALARY_SHEET', label: 'Staff Salary Sheet (Indirect)', icon: 'bx-spreadsheet' },
            { id: 'ADVANCE_SHEETS', label: 'Advance Sheets (Indirect)', icon: 'bx-wallet-alt' },
            { id: 'FULL_AND_FINAL', label: 'Full & Final Settlement', icon: 'bx-check-double' },
            { id: 'HOLD_SALARIES', label: 'Hold Salaries (View Only)', icon: 'bx-lock-alt' },
            { id: 'ATTENDANCE_REGISTER', label: 'Attendance Register', icon: 'bx-calendar-event' },
            { id: 'PAYSLIP_REPORT', label: 'Pay Slips Report', icon: 'bx-receipt' },
            { id: 'RECRUITMENT', label: 'Recruitment', icon: 'bx-user-plus' },
            { id: 'DESIGNATIONS', label: 'Designations', icon: 'bx-badge-check' },
            { id: 'DEPARTMENTS', label: 'Departments', icon: 'bx-buildings' },
            { id: 'LEAVE', label: 'Leave', icon: 'bx-calendar-x' },
        ]
        : [
            { id: 'EMPLOYEES', label: 'Employees', icon: 'bx-group' },
            { id: 'ATTENDANCE_REGISTER', label: 'Attendance Register', icon: 'bx-calendar-event' },
            { id: 'PAYSLIP_REPORT', label: 'Pay Slips Report', icon: 'bx-receipt' },
            { id: 'RECRUITMENT', label: 'Recruitment', icon: 'bx-user-plus' },
            { id: 'DESIGNATIONS', label: 'Designations', icon: 'bx-badge-check' },
            { id: 'DEPARTMENTS', label: 'Departments', icon: 'bx-buildings' },
            { id: 'ATTENDANCE', label: 'Attendance', icon: 'bx-time-five' },
            { id: 'SHIFTS', label: 'Shifts', icon: 'bx-transfer' },
            { id: 'LEAVE', label: 'Leave', icon: 'bx-calendar-x' },
            { id: 'OVERTIME', label: 'Overtime', icon: 'bx-time' },
            { id: 'SALARY_COMPONENTS', label: 'Salary Components', icon: 'bx-layer' },
            { id: 'SALARY_STRUCTURES', label: 'Salary Structures', icon: 'bx-money' },
            { id: 'ASSIGNMENTS', label: 'Salary Assignments', icon: 'bx-user-pin' },
            { id: 'PAYROLL_PERIODS', label: 'Payroll Periods', icon: 'bx-calendar' },
            { id: 'PAYROLL', label: 'Payroll', icon: 'bx-calculator' },
            { id: 'PAYSLIPS', label: 'Payslips', icon: 'bx-receipt' },
            { id: 'STATUTORY', label: 'Statutory Deductions', icon: 'bx-shield' },
            { id: 'DISBURSEMENTS', label: 'Disbursements', icon: 'bx-wallet' },
            { id: 'SETTINGS', label: 'Settings', icon: 'bx-cog' }
        ];

    return (
        <div className="module-container">
            <div className="module-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', flexWrap: 'wrap' }}>
                <div className="header-content">
                    <button className="sidebar-toggle-btn" onClick={() => setIsSidebarOpen(!isSidebarOpen)}>
                        <i className={`bx ${isSidebarOpen ? 'bx-menu-alt-left' : 'bx-menu'}`}></i>
                    </button>
                    <div>
                        <h1>{isSecurity ? 'Guards & Staff — Security Workforce & HR' : 'Human Resources'}</h1>
                        <p>
                            {isSecurity 
                                ? 'Manage workforce master records, attendance register, leave, and payroll policies.' 
                                : 'Manage employee records, departments, designations, attendance, leave, and payroll.'}
                        </p>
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

            <div className="module-body-layout">
                <div className={`module-sidebar ${isSidebarOpen ? 'open' : 'closed'}`}>
                    <div className="module-sidebar-nav">
                        {tabs.map(tab => (
                            <button 
                                key={tab.id}
                                className={`sidebar-nav-btn ${activeTab === tab.id ? 'active' : ''}`}
                                onClick={() => setActiveTab(tab.id)}
                            >
                                <i className={`bx ${tab.icon}`}></i>
                                <span>{tab.label}</span>
                            </button>
                        ))}
                    </div>
                </div>

                <div className="module-main">
                    <div 
                        key={`${activeTab}-${tabRefreshKeys[activeTab] || 0}`}
                        className="module-content"
                        style={activeTab === 'ATTENDANCE_REGISTER' ? { padding: 0, overflow: 'hidden', height: '100%', minHeight: 0, flex: 1, display: 'flex', flexDirection: 'column' } : undefined}
                    >
                        {activeTab === 'ATTENDANCE_REGISTER' ? (
                            renderContent()
                        ) : (
                            <Card>
                                <div style={{ padding: '24px' }}>
                                    {renderContent()}
                                </div>
                            </Card>
                        )}
                    </div>
                </div>
            </div>
        </div>
    );
};
