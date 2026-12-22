import type { ERPModule } from '../config/modules';
import { ROLE_LEVELS } from '../config/modules';
import type { AuthUser } from './authTypes';

export function isModuleAuthorized(
    module: ERPModule, 
    user: AuthUser | null, 
    enabledModules: Record<string, boolean>
): boolean {
    if (!user) return false;

    const userRole = user.role || 'staff';
    const isTechnician = ['hardware_technician', 'software_technician'].includes(userRole);
    const userLevel = ROLE_LEVELS[userRole] || 0;
    const minLevel = ROLE_LEVELS[module.minRole] || 0;

    const engineToCheck = module.engine || module.code;

    // 0. Executive Command Suite - restricted exclusively to CEO, Owner, Company Admin & Super Admin
    if (module.code === 'executive_command' || engineToCheck === 'executive_command') {
        const executiveRoles = ['owner', 'ceo', 'company_admin', 'super_admin', 'admin'];
        return Boolean(user.is_superuser || executiveRoles.includes(userRole.toLowerCase()) || userLevel >= 4);
    }

    // 1. Core platform/settings apps rely strictly on explicit role boundaries
    if (['platform', 'settings'].includes(engineToCheck)) {
        return userLevel >= minLevel;
    }

    // 2. Technician legacy logic
    if (isTechnician) {
        if (['pos', 'sales', 'finance'].includes(module.code)) return false;
    }

    // 3. Backend Module State - if the backend explicitly granted it via Custom Access or Full Company, allow it!
    if (module.code === 'attendance_registry') {
        if (enabledModules.security_ops || enabledModules.operations || enabledModules.hr || enabledModules.guards_staff) {
            return true;
        }
    }
    if (module.code === 'employee_info') {
        if (
            enabledModules.security_ops ||
            enabledModules.operations ||
            enabledModules.hr ||
            enabledModules.guards_staff ||
            enabledModules.inventory ||
            enabledModules.store_equipment ||
            enabledModules.purchasing ||
            enabledModules.vendors_purchasing
        ) {
            return true;
        }
    }
    if (enabledModules[engineToCheck]) {
        return true;
    }

    // 4. Default open for basic core apps like dashboard/reports, subject to legacy minRole
    if (['dashboard', 'reports', 'core'].includes(engineToCheck)) {
        return userLevel >= minLevel;
    }
    
    return false;
}
