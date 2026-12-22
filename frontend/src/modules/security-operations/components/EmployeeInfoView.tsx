import React from 'react';
import { EmployeeList } from '../../hr/components/EmployeeList';
import { useAuthStore } from '../../../auth/authStore';
import { useAppStore } from '../../../stores/appStore';

interface EmployeeInfoViewProps {
    hideOslAction?: boolean;
}

export const EmployeeInfoView: React.FC<EmployeeInfoViewProps> = ({ hideOslAction }) => {
    const { user } = useAuthStore();
    const { enabledModules } = useAppStore();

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
            />
        </div>
    );
};
