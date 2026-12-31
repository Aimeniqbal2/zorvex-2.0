import React, { useEffect, useState } from 'react';
import { EmployeeList } from '../../hr/components/EmployeeList';
import { useAuthStore } from '../../../auth/authStore';
import { useAppStore } from '../../../stores/appStore';
import { useWorkspaceStore } from '../../../stores/workspaceStore';

interface EmployeeInfoViewProps {
    hideOslAction?: boolean;
}

export const EmployeeInfoView: React.FC<EmployeeInfoViewProps> = ({ hideOslAction }) => {
    const { user } = useAuthStore();
    const { enabledModules } = useAppStore();
    const { pendingTarget, consumePendingTarget } = useWorkspaceStore();
    const [pendingFilter, setPendingFilter] = useState<{ filter?: string; search?: string; nonce: number } | null>(null);

    useEffect(() => {
        if (!pendingTarget) return;
        const target = consumePendingTarget('employee_info');
        if (!target) return;
        if (target.filter || target.search) {
            setPendingFilter({ filter: target.filter, search: target.search, nonce: target.nonce });
        }
    }, [pendingTarget, consumePendingTarget]);

    const canReportOsl = Boolean(
        user?.is_superuser ||
        (user as any)?.access_mode !== 'CUSTOM' ||
        enabledModules.operations ||
        enabledModules.security_ops ||
        enabledModules.hr ||
        enabledModules.guards_staff
    );

    const effectiveHideOsl = hideOslAction !== undefined ? hideOslAction : !canReportOsl;

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            <EmployeeList 
                isSecurity={true} 
                isReadOnly={true}
                hideOslAction={effectiveHideOsl}
                title="Workforce & Guard Information"
                subtitle="Employee Directory • Read-only view for site deployments, credentials, and CNIC status"
                externalFilter={pendingFilter}
                onExternalFilterConsumed={() => setPendingFilter(null)}
            />
        </div>
    );
};
