export interface CompanyProfile {
    id: string;
    name: string;
    business_type: string;
    currency: string;
    active_period: {
        year: number;
        month: number;
        month_name: string;
        days_in_month: number;
        view_mode: 'monthly' | 'yearly';
    };
}

export interface StrategicHealth {
    overall_score: number;
    status: 'EXCELLENT' | 'STRONG' | 'MODERATE' | 'VULNERABLE';
    financial_health: number;
    operational_health: number;
    cash_flow_health: number;
    retention_health: number;
}

export interface ExecutiveKPIs {
    total_billed_revenue: number;
    total_collected_revenue: number;
    accounts_receivable: number;
    total_guard_payroll: number;
    gross_operating_profit: number;
    gross_profit_margin_pct: number;
    revenue_growth_pct: number;
    active_workforce_count: number;
    restricted_guards_count: number;
    active_deployments_count: number;
    active_sites_count: number;
    fulfillment_rate_pct: number;
    vacancies_count: number;
    overtime_cost: number;
    overtime_ratio_pct: number;
    incident_count: number;
    pending_approvals_count: number;
    revenue_per_guard: number;
    costing_monthly_sale?: number;
    costing_base_sale?: number;
    costing_service_charges?: number;
    costing_food_allowance?: number;
    costing_strength?: number;
}

export interface GrowthAdvisorRecommendation {
    id: string;
    pillar: 'COST_EFFICIENCY' | 'REVENUE_OPTIMIZATION' | 'WORKING_CAPITAL' | 'PRODUCTIVITY' | 'RISK_MANAGEMENT';
    priority: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
    title: string;
    impact_headline: string;
    estimated_impact_amount: number;
    diagnostic: string;
    recommended_action: string;
    badge: string;
}

export interface ContractProfitabilityItem {
    contract_id: string;
    contract_code: string;
    client_id?: string;
    client_name: string;
    status: string;
    sites_count?: number;
    deployed_guards: number;
    billed_amount: number;
    collected_amount?: number;
    payroll_cost: number;
    gross_profit: number;
    margin_pct: number;
    health_badge: 'HIGH_MARGIN' | 'HEALTHY' | 'THIN_MARGIN' | 'LOSS_MAKING' | 'UNBILLED';
}

export interface SiteProfitabilityItem {
    site_id: string;
    site_name: string;
    client_name: string;
    is_active: boolean;
    deployed_guards: number;
    billed_amount: number;
    payroll_cost: number;
    gross_profit: number;
    margin_pct: number;
}

export interface RestrictedGuardItem {
    id: string;
    employee_code: string;
    full_name: string;
    designation: string;
    department: string;
    status: string;
}

export interface DutyVerificationSummary {
    total_records: number;
    regular_wages: number;
    overtime_wages: number;
    by_status: Array<{ status: string; count: number; amount: number }>;
}

export interface Trajectory12mItem {
    month_label: string;
    year: number;
    month: number;
    billed: number;
    payroll: number;
    gross_margin: number;
    margin_pct: number;
}

export interface ApprovalsQueueItem {
    id: string;
    category: 'PROCUREMENT' | 'TEMPORARY_SERVICE' | 'ADVANCE' | 'LEAVE_REQUEST';
    category_label: string;
    icon: string;
    reference_number: string;
    title: string;
    amount: number;
    requested_by: string;
    date: string;
    status: string;
    urgency: 'HIGH' | 'NORMAL';
    description: string;
}

export interface BlacklistedEmployeeItem {
    id: string;
    employee: string | null;
    full_name: string;
    father_name?: string;
    cnic_number: string;
    phone_number: string;
    previous_employee_code: string;
    designation_name?: string;
    department_name?: string;
    employment_status?: string;
    reason: string;
    category: string;
    blacklisted_at: string;
    blacklisted_date?: string | null;
    blacklisted_by_name?: string | null;
    is_active_blacklist: boolean;
    removed_at?: string | null;
    removed_by_name?: string | null;
    removal_reason?: string;
}

export interface ExecutiveCommandData {
    company_profile: CompanyProfile;
    strategic_health: StrategicHealth;
    kpis: ExecutiveKPIs;
    growth_advisor: GrowthAdvisorRecommendation[];
    contracts_profitability: ContractProfitabilityItem[];
    site_profitability?: SiteProfitabilityItem[];
    restricted_guards_list?: RestrictedGuardItem[];
    duty_verification_summary?: DutyVerificationSummary;
    trajectory_12m: Trajectory12mItem[];
    approvals_queue: ApprovalsQueueItem[];
    blacklisted_employees?: BlacklistedEmployeeItem[];
    blacklist_summary?: {
        active_count: number;
        delisted_count: number;
        can_manage_blacklist: boolean;
    };
}
