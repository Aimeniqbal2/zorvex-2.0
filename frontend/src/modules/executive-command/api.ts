import { apiClient } from '../../api/client';
import type { ExecutiveCommandData } from './types';

export const fetchExecutiveCommandData = async (
    year?: number,
    month?: number,
    viewMode: 'monthly' | 'yearly' = 'monthly'
): Promise<ExecutiveCommandData> => {
    const params: Record<string, any> = { view_mode: viewMode };
    if (year) params.year = year;
    if (month) params.month = month;
    const res = await apiClient.get<ExecutiveCommandData>('/api/reports/executive-command/', { params });
    return res.data;
};

export const executeExecutiveApproval = async (
    itemId: string,
    category: string,
    action: 'APPROVE' | 'REJECT',
    notes?: string
): Promise<{ status: string; message: string }> => {
    const res = await apiClient.post('/api/reports/executive-command/action/', {
        item_id: itemId,
        category,
        action,
        notes
    });
    return res.data;
};
