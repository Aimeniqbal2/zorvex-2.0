import React, { useState, useEffect, useRef } from 'react';
import { apiClient } from '../api';
import type { Employee } from '../types';
import { Button } from '../../../components/ui/Button';
import { DataTable, type Column } from '../../../components/tables/DataTable';
import { LoadingState } from '../../../components/ui/LoadingState';
import { ErrorState } from '../../../components/ui/ErrorState';
import { Modal } from '../../../components/ui/Modal';
import { EmployeeModal } from './EmployeeModal';
import { useIndustry, useAppStore } from '../../../stores/appStore';
import { useToastStore } from '../../../stores/toastStore';
import { useAuthStore } from '../../../auth/authStore';

const isCeoCooOrAdminUser = (user: any): boolean => {
    if (!user) return false;
    if (user.is_superuser) return true;
    const roleVal = String(user.role || '').trim().toLowerCase();
    if (['super_admin', 'admin', 'company_admin', 'ceo', 'coo', 'owner'].includes(roleVal)) {
        return true;
    }
    const cCode = String(user.company_role_code || '').trim().toLowerCase();
    const cName = String(user.company_role_name || '').trim().toLowerCase();
    const execSet = new Set([
        'ceo', 'coo', 'admin', 'company_admin', 'company admin',
        'super_admin', 'super admin', 'owner',
        'chief executive officer', 'chief operating officer', 'managing director',
    ]);
    return execSet.has(cCode) || execSet.has(cName);
};

interface EmployeeListProps {
    isSecurity?: boolean;
    isReadOnly?: boolean;
    hideOslAction?: boolean;
    title?: string;
    subtitle?: string;
    externalFilter?: { filter?: string; search?: string; nonce: number } | null;
    onExternalFilterConsumed?: () => void;
}

const EmployeePhotoAvatar: React.FC<{ employee: Employee }> = ({ employee }) => {
    const [imgFailed, setImgFailed] = useState(false);
    const [photoFallback, setPhotoFallback] = useState(false);

    const photoUrl = React.useMemo(() => {
        const photo = employee.photograph;
        if (!photo || photo === 'null' || photo === 'undefined' || photo === 'None' || photo === '1') return null;
        if (photo.startsWith('http://') || photo.startsWith('https://') || photo.startsWith('data:')) return photo;
        if (photo.startsWith('/')) return photo;
        return `/media/${photo}`;
    }, [employee.photograph]);

    const initial = (employee.full_name || employee.first_name || employee.last_name || 'G').trim().charAt(0).toUpperCase();

    if (photoUrl && !imgFailed) {
        const src = (photoFallback && photoUrl.includes('/media/hrm/employee_photos/'))
            ? photoUrl.replace('/media/hrm/employee_photos/', '/api/hrm/employee_photos/')
            : photoUrl;

        return (
            <div style={{
                width: '36px',
                height: '36px',
                borderRadius: '50%',
                overflow: 'hidden',
                border: '1.5px solid var(--color-border)',
                background: 'var(--color-surface-hover, #f1f5f9)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                flexShrink: 0
            }}>
                <img
                    src={src}
                    alt={employee.first_name || 'Guard'}
                    onError={() => {
                        if (!photoFallback && photoUrl.includes('/media/hrm/employee_photos/')) {
                            setPhotoFallback(true);
                        } else {
                            setImgFailed(true);
                        }
                    }}
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                />
            </div>
        );
    }

    return (
        <div style={{
            width: '36px',
            height: '36px',
            borderRadius: '50%',
            background: employee.classification === 'DIRECT' ? 'rgba(37, 99, 235, 0.12)' : 'rgba(100, 116, 139, 0.12)',
            color: employee.classification === 'DIRECT' ? 'var(--color-primary, #2563eb)' : 'var(--color-text-muted, #64748b)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontWeight: 700,
            fontSize: '13px',
            border: '1.5px solid var(--color-border)',
            flexShrink: 0
        }}>
            {initial}
        </div>
    );
};

export const EmployeeList: React.FC<EmployeeListProps> = ({ 
    isSecurity: propIsSecurity,
    isReadOnly = false,
    hideOslAction = false,
    title,
    subtitle,
    externalFilter,
    onExternalFilterConsumed,
}) => {
    const { isSecurity: storeIsSecurity } = useIndustry();
    const isSecurity = propIsSecurity !== undefined ? propIsSecurity : storeIsSecurity;
    const { company } = useAppStore();

    const [employees, setEmployees] = useState<Employee[]>([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [selectedEmployee, setSelectedEmployee] = useState<Employee | null>(null);
    const [filterTab, setFilterTab] = useState<string>('ALL');
    const [selectedCity, setSelectedCity] = useState<string>('ALL');
    const [searchField, setSearchField] = useState<string>('ALL');
    const [searchQuery, setSearchQuery] = useState('');
    const [dateFrom, setDateFrom] = useState('');
    const [dateTo, setDateTo] = useState('');
    const [cnicAlerts, setCnicAlerts] = useState<{ total_alerts: number; expired_count: number; expiring_soon_count: number } | null>(null);

    const [totalCount, setTotalCount] = useState<number>(0);
    const [currentPage, setCurrentPage] = useState<number>(1);
    const [pageSize, setPageSize] = useState<number>(100);

    // Import Modal State
    const [isImportModalOpen, setIsImportModalOpen] = useState(false);
    const [importFile, setImportFile] = useState<File | null>(null);
    const [importPreview, setImportPreview] = useState<any | null>(null);
    const [importLoading, setImportLoading] = useState(false);
    const [importError, setImportError] = useState<string | null>(null);
    const [importSuccess, setImportSuccess] = useState<any | null>(null);
    const [updateExisting, setUpdateExisting] = useState(false);

    // OSL Reporting & Actions State
    const [isOslReportModalOpen, setIsOslReportModalOpen] = useState(false);
    const [oslTargetEmployee, setOslTargetEmployee] = useState<Employee | null>(null);
    const [oslModalDate, setOslModalDate] = useState('');
    const [oslModalReason, setOslModalReason] = useState('');
    const [oslSubmitting, setOslSubmitting] = useState(false);

    // Blacklist Modal State
    const authUser = useAuthStore((s) => s.user);
    const [isBlacklistModalOpen, setIsBlacklistModalOpen] = useState(false);
    const [blacklistRecords, setBlacklistRecords] = useState<any[]>([]);
    const [loadingBlacklist, setLoadingBlacklist] = useState(false);
    const [blacklistFilter, setBlacklistFilter] = useState<'ACTIVE' | 'DELISTED' | 'ALL'>('ACTIVE');
    const [blacklistSearch, setBlacklistSearch] = useState('');
    const [canDelistBlacklist, setCanDelistBlacklist] = useState<boolean>(() => isCeoCooOrAdminUser(authUser));
    const [delistTargetId, setDelistTargetId] = useState<string | null>(null);
    const [delistReason, setDelistReason] = useState('');
    const [delisting, setDelisting] = useState(false);
    const [lastSelectedEmployeeId, setLastSelectedEmployeeId] = useState<string | null>(() => {
        try {
            return sessionStorage.getItem(`emp_last_selected_${isReadOnly ? 'ro' : 'rw'}`);
        } catch {
            return null;
        }
    });
    const markSelectedEmployee = (empId: string) => {
        const idStr = String(empId);
        setLastSelectedEmployeeId(idStr);
        try {
            sessionStorage.setItem(`emp_last_selected_${isReadOnly ? 'ro' : 'rw'}`, idStr);
        } catch {
            // ignore
        }
    };
    const rootRef = useRef<HTMLDivElement>(null);

    const captureScrollPositions = () => {
        const positions: Array<{ el: HTMLElement; top: number; left: number }> = [];
        let node: HTMLElement | null = rootRef.current;
        while (node) {
            if (node.scrollHeight > node.clientHeight || node.scrollWidth > node.clientWidth) {
                positions.push({ el: node, top: node.scrollTop, left: node.scrollLeft });
            }
            node = node.parentElement;
        }
        return { windowX: window.scrollX, windowY: window.scrollY, positions };
    };

    const restoreScrollPositions = (saved: ReturnType<typeof captureScrollPositions>) => {
        requestAnimationFrame(() => {
            requestAnimationFrame(() => {
                saved.positions.forEach(({ el, top, left }) => {
                    el.scrollTop = top;
                    el.scrollLeft = left;
                });
                window.scrollTo(saved.windowX, saved.windowY);
            });
        });
    };

    const fetchEmployees = async (page = currentPage, size = pageSize, silent = false, overrides?: { filterTab?: string; searchQuery?: string }) => {
        const savedScroll = silent ? captureScrollPositions() : null;
        if (!silent) {
            setLoading(true);
        }
        try {
            const effFilterTab = overrides?.filterTab ?? filterTab;
            const effSearch = overrides?.searchQuery ?? searchQuery;
            const params = new URLSearchParams();
            if (effFilterTab === 'DEPLOYED') params.append('deployment_status', 'DEPLOYED');
            if (effFilterTab === 'UNDEPLOYED') params.append('deployment_status', 'UNDEPLOYED');
            if (effFilterTab === 'DIRECT') params.append('classification', 'DIRECT');
            if (effFilterTab === 'INDIRECT') params.append('classification', 'INDIRECT');
            if (effFilterTab === 'OSL' || effFilterTab === 'JUMP') params.append('employment_status', 'OSL');
            if (effFilterTab === 'ACTIVE') params.append('is_active', 'true');
            if (effFilterTab === 'INACTIVE') params.append('is_active', 'false');
            if (effFilterTab === 'CNIC_ALERTS') params.append('cnic_expiring', 'true');
            if (selectedCity && selectedCity !== 'ALL') params.append('city', selectedCity);
            if (effSearch.trim()) {
                params.append('search', effSearch.trim());
                if (searchField !== 'ALL') {
                    params.append('search_field', searchField);
                }
            }
            if (dateFrom) params.append('joining_date_from', dateFrom);
            if (dateTo) params.append('joining_date_to', dateTo);
            params.append('page', String(page));
            params.append('page_size', String(size));

            const res = await apiClient.get(`/api/hrm/employees/?${params.toString()}`);
            if (res.data && res.data.results !== undefined) {
                setEmployees(res.data.results || []);
                setTotalCount(res.data.count || 0);
            } else if (Array.isArray(res.data)) {
                setEmployees(res.data);
                setTotalCount(res.data.length);
            } else {
                setEmployees([]);
                setTotalCount(0);
            }
            setError(null);
            fetchCnicAlerts();
            if (savedScroll) {
                restoreScrollPositions(savedScroll);
            }
        } catch (err: any) {
            setError(err.response?.data?.detail || err.message || 'Failed to load workforce directory');
        } finally {
            if (!silent) {
                setLoading(false);
            }
        }
    };

    const fetchCnicAlerts = async () => {
        try {
            const res = await apiClient.get('/api/hrm/employees/cnic-alerts-summary/');
            setCnicAlerts(res.data);
        } catch {
            // Silently ignore
        }
    };

    useEffect(() => {
        setEmployees([]);
        setSelectedEmployee(null);
        setIsModalOpen(false);
        setFilterTab('ALL');
        setSelectedCity('ALL');
        setSearchQuery('');
        setDateFrom('');
        setDateTo('');
        setCurrentPage(1);
        fetchEmployees(1, pageSize);
        fetchCnicAlerts();
    }, [company?.id, isSecurity]);

    const handleTabChange = (tab: string) => {
        setFilterTab(tab);
        setCurrentPage(1);
    };

    const hasActiveFilters = filterTab !== 'ALL' || selectedCity !== 'ALL' || !!searchQuery.trim() || !!dateFrom || !!dateTo || searchField !== 'ALL';

    const handleResetAllFilters = () => {
        setFilterTab('ALL');
        setSelectedCity('ALL');
        setSearchQuery('');
        setSearchField('ALL');
        setDateFrom('');
        setDateTo('');
        setCurrentPage(1);
        if (filterTab === 'ALL' && selectedCity === 'ALL' && !dateFrom && !dateTo) {
            fetchEmployees(1, pageSize);
        }
    };

    useEffect(() => {
        setCurrentPage(1);
        fetchEmployees(1, pageSize);
    }, [filterTab, selectedCity, dateFrom, dateTo]);

    useEffect(() => {
        if (!externalFilter) return;
        const nextTab = externalFilter.filter ? externalFilter.filter.toUpperCase() : filterTab;
        const nextSearch = externalFilter.search !== undefined ? externalFilter.search : searchQuery;
        if (externalFilter.filter) setFilterTab(nextTab);
        if (externalFilter.search !== undefined) {
            setSearchField('ALL');
            setSearchQuery(nextSearch);
        }
        setCurrentPage(1);
        fetchEmployees(1, pageSize, false, { filterTab: nextTab, searchQuery: nextSearch });
        onExternalFilterConsumed?.();
    }, [externalFilter?.nonce]);

    const handleSearchSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        setCurrentPage(1);
        fetchEmployees(1, pageSize);
    };

    const handlePageChange = (newPage: number) => {
        setCurrentPage(newPage);
        fetchEmployees(newPage, pageSize);
    };

    const handlePageSizeChange = (newSize: number) => {
        setPageSize(newSize);
        setCurrentPage(1);
        fetchEmployees(1, newSize);
    };

    const handleExportCSV = () => {
        const params = new URLSearchParams();
        if (filterTab === 'DEPLOYED') params.append('deployment_status', 'DEPLOYED');
        if (filterTab === 'UNDEPLOYED') params.append('deployment_status', 'UNDEPLOYED');
        if (filterTab === 'DIRECT') params.append('classification', 'DIRECT');
        if (filterTab === 'INDIRECT') params.append('classification', 'INDIRECT');
        if (filterTab === 'OSL' || filterTab === 'JUMP') params.append('employment_status', 'OSL');
        if (filterTab === 'ACTIVE') params.append('is_active', 'true');
        if (filterTab === 'INACTIVE') params.append('is_active', 'false');
        if (filterTab === 'CNIC_ALERTS') params.append('cnic_expiring', 'true');
        if (selectedCity && selectedCity !== 'ALL') params.append('city', selectedCity);
        if (searchQuery.trim()) {
            params.append('search', searchQuery.trim());
            if (searchField !== 'ALL') {
                params.append('search_field', searchField);
            }
        }
        if (dateFrom) params.append('joining_date_from', dateFrom);
        if (dateTo) params.append('joining_date_to', dateTo);

        window.open(`/api/hrm/employees/export-register/?${params.toString()}`, '_blank');
    };

    // Import Handlers

    const handleCancelOsl = async (emp: Employee) => {
        if (!window.confirm(`Are you sure you want to cancel OSL for ${emp.full_name || emp.first_name}? They will be restored to ACTIVE status with no penalty.`)) return;
        try {
            await apiClient.post(`/api/hrm/employees/${emp.id}/cancel-osl/`, {
                reason: 'Guard returned to duty / reported in error'
            });
            useToastStore.getState().addToast('success', `OSL cancelled for ${emp.full_name || emp.first_name}. Guard restored to ACTIVE.`);
            fetchEmployees(currentPage, pageSize, true);
        } catch (err: any) {
            useToastStore.getState().addToast('error', err.response?.data?.error || 'Failed to cancel OSL');
        }
    };

    const handleConfirmOsl = async (emp: Employee) => {
        const reason = window.prompt(`Confirm OSL for ${emp.full_name || emp.first_name} (bhag gaya / absconded):\nEnter reason (or leave default):`, 'Absent without notice / bhag gaya');
        if (reason === null) return;
        try {
            await apiClient.post(`/api/hrm/employees/${emp.id}/confirm-osl/`, {
                reason: reason || 'Absent without notice / bhag gaya'
            });
            useToastStore.getState().addToast('success', `OSL confirmed for ${emp.full_name || emp.first_name}. Guard marked INACTIVE.`);
            fetchEmployees(currentPage, pageSize, true);
        } catch (err: any) {
            useToastStore.getState().addToast('error', err.response?.data?.error || 'Failed to confirm OSL');
        }
    };

    const handleReportOslSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!oslTargetEmployee) return;
        setOslSubmitting(true);
        try {
            await apiClient.post(`/api/hrm/employees/${oslTargetEmployee.id}/report-osl/`, {
                reported_by_department: isReadOnly ? 'OPERATIONS' : 'HR',
                effective_date: oslModalDate || new Date().toISOString().split('T')[0],
                reason: oslModalReason || 'Absent from assigned post without notice / uncontactable'
            });
            useToastStore.getState().addToast('success', `Guard ${oslTargetEmployee.full_name || oslTargetEmployee.first_name} reported as OSL. Placed under review.`);
            setIsOslReportModalOpen(false);
            setOslTargetEmployee(null);
            fetchEmployees(currentPage, pageSize, true);
        } catch (err: any) {
            const errData = err?.response?.data;
            const detailMsg = typeof errData?.detail === 'string' ? errData.detail : errData?.detail?.detail;
            useToastStore.getState().addToast('error', errData?.error || detailMsg || 'Failed to report OSL');
        } finally {
            setOslSubmitting(false);
        }
    };

    const fetchBlacklistRecords = async (filterMode: 'ACTIVE' | 'DELISTED' | 'ALL' = blacklistFilter) => {
        setLoadingBlacklist(true);
        try {
            const params = new URLSearchParams({ page_size: '250' });
            if (filterMode === 'ACTIVE') params.append('is_active', 'true');
            if (filterMode === 'DELISTED') params.append('is_active', 'false');
            const [res, accessRes] = await Promise.all([
                apiClient.get(`/api/hrm/blacklist/?${params.toString()}`),
                apiClient.get('/api/hrm/blacklist/access/').catch(() => ({ data: { can_delist: isCeoCooOrAdminUser(authUser) } })),
            ]);
            setBlacklistRecords(res.data?.results || res.data || []);
            setCanDelistBlacklist(Boolean(accessRes?.data?.can_delist));
        } catch (err) {
            console.error('Failed to fetch blacklist records', err);
        } finally {
            setLoadingBlacklist(false);
        }
    };

    const handleDelistSubmit = async (entryId: string) => {
        if (!delistReason.trim()) {
            alert('A detailed removal reason is required to delist this individual.');
            return;
        }
        setDelisting(true);
        try {
            await apiClient.post(`/api/hrm/blacklist/${entryId}/delist/`, {
                removal_reason: delistReason.trim()
            });
            useToastStore.getState().addToast('success', 'Individual has been delisted from the Blacklist and is now eligible for rehire.');
            setDelistTargetId(null);
            setDelistReason('');
            fetchBlacklistRecords();
            fetchEmployees(currentPage, pageSize, true);
        } catch (err: any) {
            useToastStore.getState().addToast('error', err.response?.data?.error || err.response?.data?.detail || 'Failed to delist record');
        } finally {
            setDelisting(false);
        }
    };

    const handleDownloadTemplate = () => {
        window.open('/api/hrm/employees/import-template/', '_blank');
    };

    const handlePreviewImport = async () => {
        if (!importFile) {
            alert('Please select a CSV file first');
            return;
        }
        setImportLoading(true);
        setImportError(null);
        setImportSuccess(null);
        try {
            const fd = new FormData();
            fd.append('file', importFile);
            const res = await apiClient.post('/api/hrm/employees/import-preview/', fd, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            setImportPreview(res.data);
        } catch (e: any) {
            setImportError(e.response?.data?.error || 'Failed to parse import preview');
        } finally {
            setImportLoading(false);
        }
    };

    const handleExecuteImport = async () => {
        if (!importFile) return;
        setImportLoading(true);
        setImportError(null);
        try {
            const fd = new FormData();
            fd.append('file', importFile);
            fd.append('update_existing', String(updateExisting));
            const res = await apiClient.post('/api/hrm/employees/import-execute/', fd, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            setImportSuccess(res.data);
            setImportPreview(null);
            setCurrentPage(1);
            fetchEmployees(1, pageSize);
        } catch (e: any) {
            setImportError(e.response?.data?.error || 'Failed to execute import');
        } finally {
            setImportLoading(false);
        }
    };

    const getCnicExpiryInfo = (expiryDateStr?: string | null) => {
        if (!expiryDateStr) return null;
        const expiry = new Date(expiryDateStr);
        if (isNaN(expiry.getTime())) return null;
        const now = new Date();
        now.setHours(0, 0, 0, 0);
        expiry.setHours(0, 0, 0, 0);
        const diffTime = expiry.getTime() - now.getTime();
        const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
        if (diffDays < 0) {
            return { isExpired: true, isExpiringSoon: false, days: Math.abs(diffDays) };
        } else if (diffDays <= 183) {
            return { isExpired: false, isExpiringSoon: true, days: diffDays };
        }
        return { isExpired: false, isExpiringSoon: false, days: diffDays };
    };

    const columns: Column<Employee>[] = [
        {
            key: 'photo',
            header: 'Photo',
            width: '56px',
            align: 'center',
            render: (e: Employee) => <EmployeePhotoAvatar employee={e} />
        },
        { 
            key: 'employee_code', 
            header: (
                <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }} onClick={(ev) => ev.stopPropagation()}>
                    <span>Code</span>
                    <select
                        value={selectedCity}
                        onChange={(ev) => setSelectedCity(ev.target.value)}
                        style={{
                            fontSize: '10.5px',
                            fontWeight: 700,
                            padding: '1px 4px',
                            borderRadius: '4px',
                            border: selectedCity !== 'ALL' ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                            background: selectedCity !== 'ALL' ? 'var(--color-primary)' : 'var(--color-surface)',
                            color: selectedCity !== 'ALL' ? '#ffffff' : 'var(--color-text)',
                            cursor: 'pointer',
                            outline: 'none',
                            fontFamily: 'monospace'
                        }}
                        title="Filter guards by Station / City (KHI / LHR)"
                    >
                        <option value="ALL" style={{ background: 'var(--color-surface)', color: 'var(--color-text)' }}>ALL</option>
                        <option value="KHI" style={{ background: 'var(--color-surface)', color: 'var(--color-text)' }}>KHI</option>
                        <option value="LHR" style={{ background: 'var(--color-surface)', color: 'var(--color-text)' }}>LHR</option>
                        <option value="ISB" style={{ background: 'var(--color-surface)', color: 'var(--color-text)' }}>ISB</option>
                        <option value="RAW" style={{ background: 'var(--color-surface)', color: 'var(--color-text)' }}>RAW</option>
                    </select>
                </div>
            ), 
            width: '125px',
            render: (e: Employee) => (
                <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                    <span style={{
                        fontSize: '10px',
                        fontWeight: 700,
                        padding: '1.5px 5px',
                        borderRadius: '3px',
                        background: e.city === 'LHR' ? 'rgba(168, 85, 247, 0.12)' : 'rgba(37, 99, 235, 0.1)',
                        color: e.city === 'LHR' ? '#7e22ce' : 'var(--color-primary)',
                        fontFamily: 'monospace'
                    }}>
                        {e.city || 'KHI'}
                    </span>
                    <strong style={{ color: 'var(--color-primary)', fontFamily: 'monospace', fontSize: '13px' }}>
                        {e.previous_employee_code || e.employee_code || '—'}
                    </strong>
                </div>
            ) 
        },
        { 
            key: 'joining_date', 
            header: 'Enrolled', 
            width: '95px',
            render: (e: Employee) => (
                <span style={{ fontSize: '12px' }}>
                    {e.joining_date || e.hire_date || '—'}
                </span>
            ) 
        },
        { 
            key: 'Name', 
            header: 'Full Name',  
            minWidth: '150px',
            render: (e: Employee) => {
                const exp = getCnicExpiryInfo(e.cnic_expiry_date);
                return (
                    <div>
                        <div style={{ fontWeight: 600, display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                            <span>{e.full_name || `${e.first_name} ${e.last_name}`}</span>
                            {e.is_restricted && (
                                <span
                                    style={{
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        gap: '2px',
                                        fontSize: '0.62rem',
                                        fontWeight: 800,
                                        padding: '1px 5px',
                                        borderRadius: '3px',
                                        background: '#fff1f2',
                                        color: '#e11d48',
                                        border: '1px solid #fecdd3',
                                        textTransform: 'uppercase',
                                        letterSpacing: '0.3px'
                                    }}
                                    title="Restricted Guard: Location locked exclusively by HR"
                                >
                                    <i className='bx bx-lock-alt' style={{ fontSize: '0.7rem' }}></i> Restricted
                                </span>
                            )}
                        </div>
                        <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', display: 'flex', alignItems: 'center', gap: '4px', marginTop: '2px', flexWrap: 'wrap' }}>
                            <span>{e.cnic_number || 'No CNIC'}</span>
                            {e.doc_charges_enabled && (
                                <span
                                    title={`Doc Charges (${e.doc_charges_month || ''}): Rs ${Number(e.doc_charges_amount || 0).toLocaleString()}`}
                                    style={{
                                        background: e.doc_charges_paid ? '#ecfdf5' : '#fffbeb',
                                        color: e.doc_charges_paid ? '#15803d' : '#b45309',
                                        border: `1px solid ${e.doc_charges_paid ? '#bbf7d0' : '#fde68a'}`,
                                        padding: '0 4px',
                                        borderRadius: '3px',
                                        fontSize: '9.5px',
                                        fontWeight: 700,
                                    }}
                                >
                                    DOC: {e.doc_charges_paid ? 'PAID' : `PENDING (${e.doc_charges_month || ''})`}
                                </span>
                            )}
                            {exp?.isExpired && (
                                <span style={{ background: '#fef2f2', color: '#dc2626', border: '1px solid #fecaca', padding: '0 4px', borderRadius: '3px', fontSize: '9.5px', fontWeight: 700 }}>
                                    EXPIRED
                                </span>
                            )}
                            {exp?.isExpiringSoon && (
                                <span style={{ background: '#fffbeb', color: '#d97706', border: '1px solid #fde68a', padding: '0 4px', borderRadius: '3px', fontSize: '9.5px', fontWeight: 700 }}>
                                    EXPIRING ({exp.days}d)
                                </span>
                            )}
                        </div>
                    </div>
                );
            } 
        },
        { 
            key: 'father_name', 
            header: 'Father / Husband', 
            minWidth: '135px',
            render: (e: Employee) => e.father_name || '—' 
        },
        { 
            key: 'Classification', 
            header: 'Type',  
            width: '105px',
            render: (e: Employee) => (
                <span className={`badge ${e.classification === 'DIRECT' ? 'badge-primary' : 'badge-secondary'}`} style={{ fontSize: '11px', padding: '3px 8px', borderRadius: '4px' }}>
                    {e.classification === 'DIRECT' ? 'Direct (Guard)' : 'Indirect (Staff)'}
                </span>
            ) 
        },
        { key: 'Designation', header: 'Designation', minWidth: '110px', render: (e: Employee) => e.designation_name || '—' },
        { key: 'Department', header: 'Department', minWidth: '115px', render: (e: Employee) => e.department_name || 'Operations' },
        {
            key: 'deployed_site',
            header: 'Deployed Site',
            minWidth: '160px',
            render: (e: Employee) => {
                const siteName = e.deployed_site_name;
                if (!siteName || siteName === 'Undeployed') {
                    return (
                        <span style={{
                            fontSize: '11px',
                            fontWeight: 600,
                            color: '#d97706',
                            background: 'rgba(245, 158, 11, 0.1)',
                            border: '1px solid rgba(245, 158, 11, 0.25)',
                            padding: '2px 7px',
                            borderRadius: '4px',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px'
                        }}>
                            <span style={{ width: '5px', height: '5px', borderRadius: '50%', background: '#d97706' }}></span>
                            Undeployed
                        </span>
                    );
                }
                return (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '6.5px', height: '6.5px', borderRadius: '50%', background: '#16a34a', flexShrink: 0 }}></span>
                        <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text)' }}>
                            {siteName}
                        </span>
                    </div>
                );
            }
        },
        {
            key: 'cnic_expiry',
            header: 'CNIC Expiry',
            width: '145px',
            render: (e: Employee) => {
                if (!e.cnic_expiry_date) {
                    return <span style={{ color: 'var(--color-text-muted)', fontSize: '11.5px' }}>Not recorded</span>;
                }
                const exp = getCnicExpiryInfo(e.cnic_expiry_date);
                if (exp?.isExpired) {
                    return (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                            <span style={{ fontSize: '12px', fontWeight: 600, color: '#dc2626' }}>{e.cnic_expiry_date}</span>
                            <span style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '3px',
                                background: 'rgba(239, 68, 68, 0.1)',
                                color: '#ef4444',
                                border: '1px solid rgba(239, 68, 68, 0.25)',
                                padding: '1px 5px',
                                borderRadius: '4px',
                                fontSize: '10px',
                                fontWeight: 700,
                                width: 'fit-content'
                            }}>
                                <i className="bx bx-error-circle"></i> Expired {exp.days}d ago
                            </span>
                        </div>
                    );
                }
                if (exp?.isExpiringSoon) {
                    return (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '2px' }}>
                            <span style={{ fontSize: '12px', fontWeight: 600, color: '#d97706' }}>{e.cnic_expiry_date}</span>
                            <span style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '3px',
                                background: 'rgba(245, 158, 11, 0.1)',
                                color: '#b45309',
                                border: '1px solid rgba(245, 158, 11, 0.3)',
                                padding: '1px 5px',
                                borderRadius: '4px',
                                fontSize: '10px',
                                fontWeight: 700,
                                width: 'fit-content'
                            }}>
                                <i className="bx bx-time-five"></i> In {exp.days} days
                            </span>
                        </div>
                    );
                }
                return (
                    <span style={{ fontSize: '12px', color: 'var(--color-text)' }}>
                        {e.cnic_expiry_date}
                    </span>
                );
            }
        },
        { 
            key: 'Phone', 
            header: 'Contact', 
            width: '135px', 
            render: (e: Employee) => {
                const phoneNum = e.phone || e.telephone_number;
                if (!phoneNum) return <span style={{ color: 'var(--color-text-muted)' }}>—</span>;
                return (
                    <a
                        href={`tel:${phoneNum}`}
                        onClick={(ev) => ev.stopPropagation()}
                        style={{
                            color: 'var(--color-primary)',
                            textDecoration: 'none',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '4px',
                            fontWeight: 600,
                            fontSize: '11.5px',
                            background: 'rgba(37, 99, 235, 0.06)',
                            padding: '3px 7px',
                            borderRadius: '4px',
                            border: '1px solid rgba(37, 99, 235, 0.15)'
                        }}
                        title={`Click to call ${phoneNum}`}
                    >
                        <i className="bx bx-phone-call" style={{ fontSize: '13px' }}></i>
                        <span>{phoneNum}</span>
                    </a>
                );
            } 
        },
        { 
            key: 'Status', 
            header: 'Status',  
            width: '110px',
            align: 'center',
            render: (e: Employee) => {
                let badgeClass = 'badge-success';
                let customStyle: React.CSSProperties = { fontSize: '11px', padding: '3px 8px', borderRadius: '4px' };
                if (e.employment_status === 'SUSPENDED' || e.employment_status === 'JUMP' || e.employment_status === 'OSL') {
                    badgeClass = 'badge-warning';
                } else if (e.employment_status === 'TERMINATED' || e.employment_status === 'RESIGNED' || e.employment_status === 'OSL_CONFIRMED') {
                    badgeClass = 'badge-danger';
                } else if (e.employment_status === 'DISCHARGED') {
                    badgeClass = 'badge-secondary';
                    customStyle = { ...customStyle, background: 'rgba(124, 58, 237, 0.14)', color: '#7c3aed', border: '1px solid rgba(124, 58, 237, 0.3)', fontWeight: 700 };
                }
                return (
                    <span className={`badge ${badgeClass}`} style={customStyle}>
                        {e.employment_status || (e.is_active ? 'ACTIVE' : 'INACTIVE')}
                    </span>
                );
            } 
        }
    ];

    if (!isReadOnly) {
        columns.push({
            key: 'actions', 
            header: 'Action',
            width: '180px',
            align: 'center',
            sticky: 'right',
            render: (e: Employee) => (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}>
                    {(e.employment_status === 'JUMP' || e.employment_status === 'OSL') && (
                        <>
                            <button
                                type="button"
                                onClick={(evt) => {
                                    evt.stopPropagation();
                                    handleConfirmOsl(e);
                                }}
                                style={{
                                    padding: '3px 7px',
                                    background: '#fee2e2',
                                    color: '#991b1b',
                                    border: '1px solid #fca5a5',
                                    borderRadius: '4px',
                                    fontSize: '11px',
                                    fontWeight: 700,
                                    cursor: 'pointer'
                                }}
                                title="Confirm OSL: Employee has absconded"
                            >
                                Confirm
                            </button>
                            <button
                                type="button"
                                onClick={(evt) => {
                                    evt.stopPropagation();
                                    handleCancelOsl(e);
                                }}
                                style={{
                                    padding: '3px 7px',
                                    background: '#ecfdf5',
                                    color: '#065f46',
                                    border: '1px solid #a7f3d0',
                                    borderRadius: '4px',
                                    fontSize: '11px',
                                    fontWeight: 700,
                                    cursor: 'pointer'
                                }}
                                title="Cancel OSL: Restore to active"
                            >
                                Cancel
                            </button>
                        </>
                    )}
                    <button
                        type="button"
                        className="btn-action-edit"
                        onClick={(evt) => { 
                            evt.stopPropagation(); 
                            setSelectedEmployee(e); 
                            setIsModalOpen(true); 
                        }}
                        title="View & Edit Employee Profile"
                    >
                        <i className="bx bx-edit-alt" style={{ fontSize: '13.5px' }}></i>
                        <span>View / Edit</span>
                    </button>
                </div>
            )
        });
    }

    if (isReadOnly && !hideOslAction) {
        columns.push({
            key: 'actions',
            header: 'Action',
            width: '90px',
            align: 'center',
            sticky: 'right',
            render: (e: Employee) => (
                <button
                    type="button"
                    onClick={(evt) => {
                        evt.stopPropagation();
                        markSelectedEmployee(e.id);
                        setOslTargetEmployee(e);
                        setOslModalDate(new Date().toISOString().split('T')[0]);
                        setOslModalReason('');
                        setIsOslReportModalOpen(true);
                    }}
                    style={{
                        padding: '4px 8px',
                        background: '#fef3c7',
                        color: '#92400e',
                        border: '1px solid #fde68a',
                        borderRadius: '4px',
                        fontSize: '11.5px',
                        fontWeight: 700,
                        cursor: 'pointer',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '4px'
                    }}
                    title="Report employee as OSL / absent without notice"
                >
                    <i className="bx bx-run"></i> OSL
                </button>
            )
        });
    }

    const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
    const startIndex = totalCount === 0 ? 0 : (currentPage - 1) * pageSize + 1;
    const endIndex = Math.min(totalCount, currentPage * pageSize);

    return (
        <div ref={rootRef} style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
            {/* Header with Search, Filter & Actions */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                <div>
                    <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 600 }}>
                        {title || (isSecurity ? 'One Security Workforce Register' : 'Employee Register')}
                    </h2>
                    <p style={{ margin: '2px 0 0', fontSize: '12.5px', color: 'var(--color-text-muted)' }}>
                        {subtitle || (totalCount > 0 ? `Showing ${startIndex}–${endIndex} of ${totalCount} employees` : '0 employees found')} • Preserves legacy codes with leading zeros (e.g. 000014)
                    </p>
                </div>
                <div style={{ display: 'flex', gap: '8px' }}>
                    <Button variant="secondary" size="sm" onClick={() => fetchEmployees(currentPage, pageSize, true)}>
                        <i className="bx bx-refresh"></i> Refresh
                    </Button>
                    <Button variant="secondary" size="sm" onClick={handleExportCSV}>
                        <i className="bx bx-download"></i> Export CSV
                    </Button>
                    {!isReadOnly && (
                        <>
                            <Button variant="secondary" size="sm" onClick={() => { setIsBlacklistModalOpen(true); fetchBlacklistRecords(); }}>
                                <i className="bx bx-shield-x"></i> Blacklist Register
                            </Button>
                            <Button variant="secondary" size="sm" onClick={() => setIsImportModalOpen(true)}>
                                <i className="bx bx-import"></i> Import Legacy Data
                            </Button>
                            <Button variant="primary" size="sm" onClick={() => { setSelectedEmployee(null); setIsModalOpen(true); }}>
                                <i className="bx bx-user-plus"></i> {isSecurity ? 'Register Guard / Staff' : 'Add Employee'}
                            </Button>
                        </>
                    )}
                </div>
            </div>

            {/* Executive Organized Filter & Search Toolbar */}
            <div style={{
                display: 'flex',
                flexDirection: 'column',
                gap: '12px',
                background: 'var(--color-surface)',
                padding: '12px 16px',
                borderRadius: '8px',
                border: '1px solid var(--color-border)',
                boxShadow: '0 1px 3px rgba(0, 0, 0, 0.03)',
                boxSizing: 'border-box',
                width: '100%'
            }}>
                {/* ROW 1: Status & Category Navigation Tabs + Station Quick Switcher */}
                <div style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: '10px'
                }}>
                    {/* Left: Category Navigation Tabs */}
                    <div style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '4px',
                        flexWrap: 'wrap',
                        background: 'var(--color-surface-secondary, rgba(0,0,0,0.02))',
                        padding: '4px 6px',
                        borderRadius: '6px',
                        border: '1px solid var(--color-border)'
                    }}>
                        {['ALL', ...(isSecurity ? ['DEPLOYED', 'UNDEPLOYED'] : []), 'DIRECT', 'INDIRECT', 'ACTIVE', 'INACTIVE', ...(isSecurity ? ['OSL'] : []), 'CNIC_ALERTS'].map(t => {
                            const isAlertsTab = t === 'CNIC_ALERTS';
                            const isSelected = filterTab === t;
                            let tabLabel = t;
                            if (t === 'CNIC_ALERTS') tabLabel = 'CNIC Alerts';
                            else if (t === 'DEPLOYED') tabLabel = 'Deployed';
                            else if (t === 'UNDEPLOYED') tabLabel = 'Undeployed';
                            else if (t === 'DIRECT') tabLabel = 'Direct (Guard)';
                            else if (t === 'INDIRECT') tabLabel = 'Indirect (Staff)';
                            else if (t === 'OSL' || t === 'JUMP') tabLabel = 'OSL (Absentee / Bhag gaya)';
                            else if (t === 'ACTIVE') tabLabel = 'Active';
                            else if (t === 'INACTIVE') tabLabel = 'Inactive';
                            else if (t === 'ALL') tabLabel = 'All Workforce';

                            return (
                                <button
                                    key={t}
                                    type="button"
                                    onClick={() => handleTabChange(t)}
                                    style={{
                                        padding: '5px 11px',
                                        borderRadius: '5px',
                                        border: isAlertsTab ? (isSelected ? 'none' : '1px solid rgba(239, 68, 68, 0.35)') : 'none',
                                        cursor: 'pointer',
                                        fontSize: '12px',
                                        fontWeight: isSelected ? 600 : 500,
                                        background: isSelected 
                                            ? (isAlertsTab ? '#ef4444' : 'var(--color-primary)') 
                                            : (isAlertsTab ? 'rgba(239, 68, 68, 0.08)' : 'transparent'),
                                        color: isSelected 
                                            ? '#ffffff' 
                                            : (isAlertsTab ? '#dc2626' : 'var(--color-text)'),
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        gap: '5px',
                                        whiteSpace: 'nowrap',
                                        transition: 'all 0.15s ease'
                                    }}
                                >
                                    {isAlertsTab && <i className="bx bx-bell" style={{ fontSize: '13px' }}></i>}
                                    <span>{tabLabel}</span>
                                    {isAlertsTab && (cnicAlerts?.total_alerts !== undefined && cnicAlerts.total_alerts > 0) && (
                                        <span style={{
                                            background: isSelected ? '#ffffff' : '#ef4444',
                                            color: isSelected ? '#ef4444' : '#ffffff',
                                            fontSize: '10px',
                                            fontWeight: 700,
                                            padding: '1px 5px',
                                            borderRadius: '10px',
                                            lineHeight: 1.2
                                        }}>
                                            {cnicAlerts.total_alerts}
                                        </span>
                                    )}
                                </button>
                            );
                        })}
                    </div>

                    {/* Right: Station / City Quick Filter Pills */}
                    <div style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        background: 'var(--color-surface-secondary, rgba(0,0,0,0.02))',
                        padding: '4px 6px',
                        borderRadius: '6px',
                        border: '1px solid var(--color-border)',
                        gap: '3px'
                    }}>
                        <span style={{ fontSize: '11.5px', fontWeight: 600, color: 'var(--color-text-muted)', padding: '0 6px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                            <i className="bx bx-buildings" style={{ fontSize: '13.5px' }}></i> Station:
                        </span>
                        {(['ALL', 'KHI', 'LHR', 'ISB'] as const).map(city => {
                            const isCityActive = selectedCity === city;
                            return (
                                <button
                                    key={city}
                                    type="button"
                                    onClick={() => setSelectedCity(city)}
                                    style={{
                                        border: 'none',
                                        borderRadius: '4px',
                                        padding: '4px 9px',
                                        fontSize: '11.5px',
                                        fontWeight: isCityActive ? 700 : 500,
                                        cursor: 'pointer',
                                        background: isCityActive ? 'var(--color-primary)' : 'transparent',
                                        color: isCityActive ? '#ffffff' : 'var(--color-text)',
                                        fontFamily: 'monospace',
                                        transition: 'all 0.15s ease'
                                    }}
                                >
                                    {city}
                                </button>
                            );
                        })}
                    </div>
                </div>

                {/* ROW 2: Prominent Search Box & Enrollment Date Range & Reset */}
                <div style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: '12px'
                }}>
                    {/* Left: Prominent Executive Search Box */}
                    <form onSubmit={handleSearchSubmit} style={{
                        display: 'flex',
                        alignItems: 'center',
                        flex: '1 1 420px',
                        maxWidth: '650px',
                        minWidth: '280px',
                        background: 'var(--color-surface)',
                        border: '1px solid var(--color-border)',
                        borderRadius: '6px',
                        padding: '2px',
                        boxShadow: '0 1px 2px rgba(0, 0, 0, 0.04)'
                    }}>
                        <select
                            value={searchField}
                            onChange={(e) => setSearchField(e.target.value)}
                            style={{
                                height: '34px',
                                padding: '0 8px',
                                border: 'none',
                                borderRight: '1px solid var(--color-border)',
                                background: 'transparent',
                                color: 'var(--color-text)',
                                fontSize: '12px',
                                fontWeight: 500,
                                cursor: 'pointer',
                                outline: 'none',
                                flexShrink: 0
                            }}
                        >
                            <option value="ALL">All Fields</option>
                            <option value="NAME">Name</option>
                            <option value="CODE">Employee Code / Badge</option>
                            <option value="CNIC">CNIC Number</option>
                            <option value="PHONE">Phone Number</option>
                        </select>

                        <i className="bx bx-search" style={{ fontSize: '17px', color: 'var(--color-text-muted)', margin: '0 6px 0 10px' }}></i>

                        <input
                            type="text"
                            placeholder="Search by guard name, code (009399 / 9399), CNIC, phone..."
                            value={searchQuery}
                            onChange={(e) => setSearchQuery(e.target.value)}
                            style={{
                                flex: 1,
                                minWidth: '0',
                                border: 'none',
                                background: 'transparent',
                                color: 'var(--color-text)',
                                fontSize: '12.5px',
                                height: '34px',
                                outline: 'none',
                                padding: '0 6px'
                            }}
                        />

                        {searchQuery && (
                            <button
                                type="button"
                                onClick={() => { setSearchQuery(''); setCurrentPage(1); fetchEmployees(1, pageSize); }}
                                style={{
                                    background: 'none',
                                    border: 'none',
                                    color: 'var(--color-text-muted)',
                                    cursor: 'pointer',
                                    padding: '0 6px',
                                    fontSize: '16px',
                                    display: 'flex',
                                    alignItems: 'center'
                                }}
                                title="Clear search text"
                            >
                                <i className="bx bx-x"></i>
                            </button>
                        )}

                        <Button
                            type="submit"
                            variant="primary"
                            size="sm"
                            style={{
                                height: '32px',
                                padding: '0 14px',
                                fontSize: '12px',
                                flexShrink: 0,
                                whiteSpace: 'nowrap',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '5px'
                            }}
                        >
                            <i className="bx bx-search"></i>
                            <span>Search</span>
                        </Button>
                    </form>

                    {/* Right: Enrollment Date Range & Reset Filters */}
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                        <div style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            background: 'var(--color-surface-secondary, rgba(0,0,0,0.02))',
                            padding: '3px 8px',
                            borderRadius: '6px',
                            border: '1px solid var(--color-border)',
                            fontSize: '11.5px',
                            color: 'var(--color-text-muted)'
                        }}>
                            <span style={{ fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
                                <i className="bx bx-calendar" style={{ fontSize: '13px' }}></i> Enrolled:
                            </span>
                            <input
                                type="date"
                                value={dateFrom}
                                onChange={(e) => setDateFrom(e.target.value)}
                                style={{ height: '26px', padding: '0 4px', width: '115px', borderRadius: '4px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '11px', outline: 'none' }}
                            />
                            <span style={{ fontSize: '10.5px' }}>to</span>
                            <input
                                type="date"
                                value={dateTo}
                                onChange={(e) => setDateTo(e.target.value)}
                                style={{ height: '26px', padding: '0 4px', width: '115px', borderRadius: '4px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '11px', outline: 'none' }}
                            />
                            {(dateFrom || dateTo) && (
                                <button
                                    type="button"
                                    onClick={() => { setDateFrom(''); setDateTo(''); setCurrentPage(1); fetchEmployees(1, pageSize); }}
                                    style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', fontSize: '14px', padding: '0 2px', display: 'flex', alignItems: 'center' }}
                                    title="Clear date range"
                                >
                                    <i className="bx bx-x"></i>
                                </button>
                            )}
                        </div>

                        {hasActiveFilters && (
                            <button
                                type="button"
                                onClick={handleResetAllFilters}
                                style={{
                                    height: '32px',
                                    padding: '0 10px',
                                    borderRadius: '5px',
                                    border: '1px solid rgba(239, 68, 68, 0.3)',
                                    background: 'rgba(239, 68, 68, 0.08)',
                                    color: '#ef4444',
                                    fontSize: '11.5px',
                                    fontWeight: 600,
                                    cursor: 'pointer',
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '4px',
                                    transition: 'all 0.15s ease'
                                }}
                                title="Reset all category, station, search, and date filters"
                            >
                                <i className="bx bx-reset" style={{ fontSize: '13.5px' }}></i>
                                <span>Reset All</span>
                            </button>
                        )}
                    </div>
                </div>
            </div>

            {/* CNIC Alerts Banner when on Alerts tab */}
            {filterTab === 'CNIC_ALERTS' && (
                <div style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: '12px',
                    padding: '12px 16px',
                    background: 'linear-gradient(135deg, rgba(239, 68, 68, 0.08) 0%, rgba(245, 158, 11, 0.06) 100%)',
                    border: '1px solid rgba(239, 68, 68, 0.25)',
                    borderRadius: '6px'
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                        <div style={{
                            width: '36px',
                            height: '36px',
                            borderRadius: '50%',
                            background: '#ef4444',
                            color: '#fff',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            fontSize: '18px'
                        }}>
                            <i className="bx bx-error-circle"></i>
                        </div>
                        <div>
                            <div style={{ fontWeight: 700, fontSize: '13.5px', color: '#b91c1c' }}>
                                CNIC Expiry Attention Register (Within 6 Months)
                            </div>
                            <div style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                                Showing workforce personnel whose CNIC is already expired or expiring within 180 days. Click phone numbers to call employees and request updated CNICs.
                            </div>
                        </div>
                    </div>
                    {cnicAlerts && (
                        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                            <span style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#dc2626', padding: '4px 10px', borderRadius: '4px', fontSize: '12px', fontWeight: 600 }}>
                                Already Expired: <strong>{cnicAlerts.expired_count}</strong>
                            </span>
                            <span style={{ background: '#fffbeb', border: '1px solid #fde68a', color: '#b45309', padding: '4px 10px', borderRadius: '4px', fontSize: '12px', fontWeight: 600 }}>
                                Expiring &le; 6 Months: <strong>{cnicAlerts.expiring_soon_count}</strong>
                            </span>
                        </div>
                    )}
                </div>
            )}

            {/* Employee Table */}
            {loading ? (
                <LoadingState message="Loading workforce records..." />
            ) : error ? (
                <ErrorState message={error} onRetry={() => fetchEmployees(currentPage, pageSize)} />
            ) : (
                <>
                    <DataTable<Employee>
                        columns={columns}
                        data={employees}
                        keyExtractor={(e) => e.id}
                        emptyMessage="No employees found matching the current filters."
                        getRowStyle={(e) =>
                            lastSelectedEmployeeId === String(e.id)
                                ? {
                                      backgroundColor: 'rgba(37, 99, 235, 0.11)',
                                      boxShadow: 'inset 4px 0 0 #2563eb',
                                  }
                                : undefined
                        }
                        onRowClick={(e) => {
                            markSelectedEmployee(e.id);
                            if (!isReadOnly) {
                                setSelectedEmployee(e);
                                setIsModalOpen(true);
                            }
                        }}
                    />

                    {/* Pagination Controls */}
                    <div style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        flexWrap: 'wrap',
                        gap: '12px',
                        padding: '12px 16px',
                        background: 'var(--color-surface)',
                        borderRadius: '6px',
                        border: '1px solid var(--color-border)',
                        fontSize: '12.5px'
                    }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                            <span>Rows per page:</span>
                            <select
                                value={pageSize}
                                onChange={(e) => handlePageSizeChange(Number(e.target.value))}
                                style={{
                                    height: '30px',
                                    padding: '0 8px',
                                    borderRadius: '4px',
                                    border: '1px solid var(--color-border)',
                                    background: 'var(--color-surface)',
                                    color: 'var(--color-text)',
                                    fontSize: '12px',
                                    fontWeight: 500
                                }}
                            >
                                <option value={25}>25</option>
                                <option value={50}>50</option>
                                <option value={100}>100</option>
                                <option value={250}>250</option>
                                <option value={500}>500</option>
                                <option value={1000}>1000 (All)</option>
                            </select>
                            <span style={{ color: 'var(--color-text-muted)', marginLeft: '6px' }}>
                                {totalCount > 0 ? `Showing ${startIndex}–${endIndex} of ${totalCount} records` : 'No records'}
                            </span>
                        </div>

                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={currentPage <= 1 || loading}
                                onClick={() => handlePageChange(1)}
                                title="First Page"
                            >
                                <i className="bx bx-chevrons-left"></i>
                            </Button>
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={currentPage <= 1 || loading}
                                onClick={() => handlePageChange(currentPage - 1)}
                                title="Previous Page"
                            >
                                <i className="bx bx-chevron-left"></i> Prev
                            </Button>

                            <span style={{ padding: '0 10px', fontWeight: 600, color: 'var(--color-text)' }}>
                                Page {currentPage} of {totalPages}
                            </span>

                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={currentPage >= totalPages || loading}
                                onClick={() => handlePageChange(currentPage + 1)}
                                title="Next Page"
                            >
                                Next <i className="bx bx-chevron-right"></i>
                            </Button>
                            <Button
                                variant="secondary"
                                size="sm"
                                disabled={currentPage >= totalPages || loading}
                                onClick={() => handlePageChange(totalPages)}
                                title="Last Page"
                            >
                                <i className="bx bx-chevrons-right"></i>
                            </Button>
                        </div>
                    </div>
                </>
            )}

            {/* Modals are only active when not read-only */}
            {!isReadOnly && (
                <>
                    <EmployeeModal
                        isOpen={isModalOpen}
                        onClose={() => setIsModalOpen(false)}
                        employee={selectedEmployee}
                        onSave={() => fetchEmployees(currentPage, pageSize, true)}
                        isSecurity={isSecurity}
                    />

                    {/* Legacy Data Migration Modal */}
                    <Modal
                        isOpen={isImportModalOpen}
                        onClose={() => setIsImportModalOpen(false)}
                        width="840px"
                        title="Legacy HRIS Data Migration — One Security Importer"
                    >
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                            <div style={{ padding: '12px', background: 'var(--color-surface-hover, #f8fafc)', borderRadius: '6px', fontSize: '13px', lineHeight: 1.5 }}>
                                <strong>Safe Multi-Tenant Importer:</strong> Import legacy employee records from CSV.
                                Leading zeros in codes (e.g. <code>000014</code>) are preserved. Duplicate checks prevent double-creation.
                            </div>

                            <div style={{ display: 'flex', gap: '12px', alignItems: 'center' }}>
                                <Button variant="secondary" size="sm" onClick={handleDownloadTemplate}>
                                    <i className="bx bx-download"></i> Download CSV Template
                                </Button>
                                <input
                                    type="file"
                                    accept=".csv"
                                    onChange={(e) => {
                                        if (e.target.files && e.target.files[0]) {
                                            setImportFile(e.target.files[0]);
                                        }
                                    }}
                                    style={{ fontSize: '12.5px' }}
                                />
                                <Button
                                    variant="primary"
                                    size="sm"
                                    onClick={handlePreviewImport}
                                    disabled={!importFile || importLoading}
                                    loading={importLoading}
                                >
                                    Preview & Validate
                                </Button>
                            </div>

                            {importError && (
                                <div style={{ color: 'var(--color-danger)', padding: '10px', background: 'rgba(239, 68, 68, 0.1)', borderRadius: '4px', fontSize: '13px' }}>
                                    {importError}
                                </div>
                            )}

                            {importSuccess && (
                                <div style={{ color: '#10b981', padding: '12px', background: 'rgba(16, 185, 129, 0.1)', borderRadius: '4px', fontSize: '13px' }}>
                                    <strong>Import Complete!</strong> Processed: {importSuccess.total_processed} | Created: {importSuccess.created} | Updated: {importSuccess.updated} | Skipped: {importSuccess.skipped}
                                </div>
                            )}

                            {/* Preview Table */}
                            {importPreview && (
                                <div>
                                    <div style={{ display: 'flex', gap: '16px', padding: '10px', background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '6px', fontSize: '12.5px', marginBottom: '10px' }}>
                                        <div>Total Rows: <strong>{importPreview.total_rows}</strong></div>
                                        <div>Valid: <strong style={{ color: '#10b981' }}>{importPreview.valid_rows}</strong></div>
                                        <div>Existing: <strong style={{ color: '#f59e0b' }}>{importPreview.existing_rows}</strong></div>
                                        <div>Invalid: <strong style={{ color: '#ef4444' }}>{importPreview.invalid_rows}</strong></div>
                                    </div>

                                    <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid var(--color-border)', borderRadius: '4px' }}>
                                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                                            <thead>
                                                <tr style={{ background: 'var(--color-surface-hover, #f1f5f9)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                                                    <th style={{ padding: '6px 8px' }}>#</th>
                                                    <th style={{ padding: '6px 8px' }}>Legacy Code</th>
                                                    <th style={{ padding: '6px 8px' }}>Full Name</th>
                                                    <th style={{ padding: '6px 8px' }}>CNIC</th>
                                                    <th style={{ padding: '6px 8px' }}>Status</th>
                                                    <th style={{ padding: '6px 8px' }}>Notes</th>
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {importPreview.preview?.map((p: any) => (
                                                    <tr key={p.row_number} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                        <td style={{ padding: '6px 8px' }}>{p.row_number}</td>
                                                        <td style={{ padding: '6px 8px', fontWeight: 600, color: 'var(--color-primary)' }}>{p.legacy_code}</td>
                                                        <td style={{ padding: '6px 8px' }}>{p.full_name}</td>
                                                        <td style={{ padding: '6px 8px' }}>{p.cnic || '—'}</td>
                                                        <td style={{ padding: '6px 8px' }}>
                                                            <span style={{
                                                                padding: '2px 6px',
                                                                borderRadius: '3px',
                                                                fontSize: '10.5px',
                                                                fontWeight: 600,
                                                                background: p.status === 'VALID' ? 'rgba(16, 185, 129, 0.15)' : p.status === 'EXISTING' ? 'rgba(245, 158, 11, 0.15)' : 'rgba(239, 68, 68, 0.15)',
                                                                color: p.status === 'VALID' ? '#10b981' : p.status === 'EXISTING' ? '#f59e0b' : '#ef4444'
                                                            }}>
                                                                {p.status}
                                                            </span>
                                                        </td>
                                                        <td style={{ padding: '6px 8px', color: p.errors?.length ? '#ef4444' : 'var(--color-text-muted)' }}>
                                                            {p.errors?.join(', ') || 'OK'}
                                                        </td>
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>

                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '16px' }}>
                                        <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', cursor: 'pointer' }}>
                                            <input
                                                type="checkbox"
                                                checked={updateExisting}
                                                onChange={(e) => setUpdateExisting(e.target.checked)}
                                            />
                                            Update existing employee records if code or CNIC matches
                                        </label>
                                        <Button
                                            variant="primary"
                                            onClick={handleExecuteImport}
                                            loading={importLoading}
                                            disabled={importPreview.valid_rows === 0 && !updateExisting}
                                        >
                                            Execute Import ({importPreview.valid_rows} records)
                                        </Button>
                                    </div>
                                </div>
                            )}
                        </div>
                    </Modal>

                    {/* Blacklist Register Modal */}
                    <Modal
                        isOpen={isBlacklistModalOpen}
                        onClose={() => {
                            setIsBlacklistModalOpen(false);
                            setDelistTargetId(null);
                            setDelistReason('');
                        }}
                        width="1040px"
                        title="Company Blacklist Register"
                    >
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px', maxHeight: '72vh', overflowY: 'auto', color: 'var(--color-text)' }}>
                            <div style={{
                                display: 'flex',
                                justifyContent: 'space-between',
                                alignItems: 'center',
                                flexWrap: 'wrap',
                                gap: '10px',
                                padding: '10px 14px',
                                borderRadius: '8px',
                                background: 'var(--color-surface-secondary)',
                                border: '1px solid var(--color-border)',
                            }}>
                                <p style={{ margin: 0, fontSize: '12.5px', color: 'var(--color-text-muted)', flex: '1 1 320px' }}>
                                    Individuals listed here are barred from recruitment. Only <strong>CEO, COO, or Admin</strong> level accounts can delist or allow rehire.
                                </p>
                                <div style={{ display: 'flex', gap: '6px', alignItems: 'center', flexWrap: 'wrap' }}>
                                    <input
                                        type="text"
                                        placeholder="Search name, code, CNIC, reason..."
                                        value={blacklistSearch}
                                        onChange={(e) => setBlacklistSearch(e.target.value)}
                                        style={{
                                            padding: '6px 10px',
                                            borderRadius: '6px',
                                            border: '1px solid var(--color-border)',
                                            background: 'var(--color-surface)',
                                            color: 'var(--color-text)',
                                            fontSize: '12px',
                                            minWidth: '200px',
                                        }}
                                    />
                                    {(['ACTIVE', 'DELISTED', 'ALL'] as const).map((fm) => (
                                        <button
                                            key={fm}
                                            type="button"
                                            onClick={() => {
                                                setBlacklistFilter(fm);
                                                fetchBlacklistRecords(fm);
                                            }}
                                            style={{
                                                padding: '6px 10px',
                                                borderRadius: '6px',
                                                border: blacklistFilter === fm ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                                                background: blacklistFilter === fm ? 'var(--color-primary)' : 'var(--color-surface)',
                                                color: blacklistFilter === fm ? '#ffffff' : 'var(--color-text)',
                                                fontSize: '11.5px',
                                                fontWeight: 600,
                                                cursor: 'pointer',
                                            }}
                                        >
                                            {fm === 'ACTIVE' ? 'Active' : fm === 'DELISTED' ? 'Delisted' : 'All'}
                                        </button>
                                    ))}
                                </div>
                            </div>

                            {loadingBlacklist ? (
                                <div style={{ padding: '24px', textAlign: 'center', color: 'var(--color-text-muted)' }}>Loading blacklist entries...</div>
                            ) : (() => {
                                const q = blacklistSearch.trim().toLowerCase();
                                const filteredBl = blacklistRecords.filter((b: any) => {
                                    if (!q) return true;
                                    const nm = (b.full_name || b.name || b.employee_name || '').toLowerCase();
                                    const cnic = (b.cnic_number || b.cnic || '').toLowerCase();
                                    const ph = (b.phone_number || '').toLowerCase();
                                    const cd = (b.previous_employee_code || '').toLowerCase();
                                    const rsn = (b.reason || b.blacklist_reason || '').toLowerCase();
                                    return nm.includes(q) || cnic.includes(q) || ph.includes(q) || cd.includes(q) || rsn.includes(q);
                                });
                                if (filteredBl.length === 0) {
                                    return (
                                        <div style={{ padding: '24px', textAlign: 'center', color: 'var(--color-text-muted)', border: '1px dashed var(--color-border)', borderRadius: '6px' }}>
                                            No blacklisted records found.
                                        </div>
                                    );
                                }
                                return (
                                    <div style={{ overflowX: 'auto', border: '1px solid var(--color-border)', borderRadius: '8px', background: 'var(--color-surface)' }}>
                                        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px' }}>
                                            <thead>
                                                <tr style={{ background: 'var(--color-surface-secondary)', borderBottom: '1px solid var(--color-border)', textAlign: 'left' }}>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Emp Code</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Name / Father Name</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>CNIC</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Phone</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Reason</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Blacklisted Date</th>
                                                    <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)' }}>Status</th>
                                                    {canDelistBlacklist && (
                                                        <th style={{ padding: '10px 10px', color: 'var(--color-text-muted)', textAlign: 'right' }}>Action</th>
                                                    )}
                                                </tr>
                                            </thead>
                                            <tbody>
                                                {filteredBl.map((b: any) => (
                                                    <tr key={b.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                        <td style={{ padding: '9px 10px', fontWeight: 700, color: 'var(--color-text)' }}>
                                                            {b.previous_employee_code || '—'}
                                                        </td>
                                                        <td style={{ padding: '9px 10px' }}>
                                                            <div style={{ fontWeight: 700, color: 'var(--color-text)' }}>
                                                                {b.full_name || b.name || b.employee_name || '—'}
                                                            </div>
                                                            {b.father_name && (
                                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                                                                    S/O {b.father_name}
                                                                </div>
                                                            )}
                                                        </td>
                                                        <td style={{ padding: '9px 10px', color: 'var(--color-text)' }}>
                                                            {b.cnic_number || b.cnic || '—'}
                                                        </td>
                                                        <td style={{ padding: '9px 10px', color: 'var(--color-text)' }}>
                                                            {b.phone_number || '—'}
                                                        </td>
                                                        <td style={{ padding: '9px 10px', color: '#dc2626', fontWeight: 600, maxWidth: '240px' }}>
                                                            {b.reason || b.blacklist_reason || '—'}
                                                        </td>
                                                        <td style={{ padding: '9px 10px', color: 'var(--color-text)' }}>
                                                            <div>{b.blacklisted_date || b.blacklisted_at?.split('T')[0] || b.created_at?.split('T')[0] || '—'}</div>
                                                            {b.blacklisted_by_name && (
                                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                                                                    By: {b.blacklisted_by_name}
                                                                </div>
                                                            )}
                                                        </td>
                                                        <td style={{ padding: '9px 10px' }}>
                                                            {b.is_active_blacklist ? (
                                                                <span style={{
                                                                    padding: '2px 8px',
                                                                    borderRadius: '99px',
                                                                    background: 'rgba(220, 38, 38, 0.14)',
                                                                    color: '#dc2626',
                                                                    fontSize: '11px',
                                                                    fontWeight: 700,
                                                                }}>
                                                                    ACTIVE
                                                                </span>
                                                            ) : (
                                                                <span style={{
                                                                    padding: '2px 8px',
                                                                    borderRadius: '99px',
                                                                    background: 'rgba(16, 185, 129, 0.14)',
                                                                    color: '#059669',
                                                                    fontSize: '11px',
                                                                    fontWeight: 700,
                                                                }}>
                                                                    DELISTED
                                                                </span>
                                                            )}
                                                        </td>
                                                        {canDelistBlacklist && (
                                                            <td style={{ padding: '9px 10px', textAlign: 'right' }}>
                                                                {b.is_active_blacklist ? (
                                                                    delistTargetId === b.id ? (
                                                                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', minWidth: '190px' }}>
                                                                            <input
                                                                                type="text"
                                                                                placeholder="Executive approval reason..."
                                                                                value={delistReason}
                                                                                onChange={(e) => setDelistReason(e.target.value)}
                                                                                style={{
                                                                                    fontSize: '11.5px',
                                                                                    padding: '4px 8px',
                                                                                    borderRadius: '4px',
                                                                                    border: '1px solid var(--color-border)',
                                                                                    background: 'var(--color-background)',
                                                                                    color: 'var(--color-text)',
                                                                                }}
                                                                            />
                                                                            <div style={{ display: 'flex', gap: '4px', justifyContent: 'flex-end' }}>
                                                                                <button
                                                                                    type="button"
                                                                                    onClick={() => handleDelistSubmit(b.id)}
                                                                                    disabled={delisting}
                                                                                    style={{ padding: '3px 8px', fontSize: '11px', background: '#10b981', color: '#fff', border: 'none', borderRadius: '4px', cursor: 'pointer', fontWeight: 600 }}
                                                                                >
                                                                                    {delisting ? '...' : 'Confirm Delist'}
                                                                                </button>
                                                                                <button
                                                                                    type="button"
                                                                                    onClick={() => { setDelistTargetId(null); setDelistReason(''); }}
                                                                                    style={{ padding: '3px 8px', fontSize: '11px', background: 'var(--color-surface-secondary)', color: 'var(--color-text)', border: '1px solid var(--color-border)', borderRadius: '4px', cursor: 'pointer' }}
                                                                                >
                                                                                    Cancel
                                                                                </button>
                                                                            </div>
                                                                        </div>
                                                                    ) : (
                                                                        <button
                                                                            type="button"
                                                                            onClick={() => { setDelistTargetId(b.id); setDelistReason(''); }}
                                                                            style={{ padding: '4px 9px', fontSize: '11.5px', background: 'rgba(245, 158, 11, 0.16)', color: '#b45309', border: '1px solid rgba(245, 158, 11, 0.4)', borderRadius: '5px', cursor: 'pointer', fontWeight: 700 }}
                                                                        >
                                                                            Delist / Allow Rehire
                                                                        </button>
                                                                    )
                                                                ) : (
                                                                    <span style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Cleared</span>
                                                                )}
                                                            </td>
                                                        )}
                                                    </tr>
                                                ))}
                                            </tbody>
                                        </table>
                                    </div>
                                );
                            })()}

                            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '10px' }}>
                                <Button
                                    type="button"
                                    variant="secondary"
                                    onClick={() => {
                                        setIsBlacklistModalOpen(false);
                                        setDelistTargetId(null);
                                        setDelistReason('');
                                    }}
                                >
                                    Close
                                </Button>
                            </div>
                        </div>
                    </Modal>
                </>
            )}

            {/* OSL Report Modal (Available for both HR and Operations) */}
            <Modal
                isOpen={isOslReportModalOpen}
                onClose={() => {
                    setIsOslReportModalOpen(false);
                    setOslTargetEmployee(null);
                }}
                title="Report Employee as OSL (Absent Without Leave)"
            >
                <form onSubmit={handleReportOslSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                    <div style={{ background: '#fef3c7', border: '1px solid #fde68a', borderRadius: '6px', padding: '10px 12px', fontSize: '13px', color: '#92400e' }}>
                        <strong>Employee: </strong> {oslTargetEmployee?.first_name} {oslTargetEmployee?.last_name} ({oslTargetEmployee?.employee_code || oslTargetEmployee?.previous_employee_code || '—'})
                        <div style={{ marginTop: '4px', fontSize: '12px' }}>
                            Reporting an employee as OSL will place them under review in the OSL category without terminating them immediately. HR can later Confirm or Cancel.
                        </div>
                    </div>

                    <div>
                        <label style={{ display: 'block', fontSize: '12.5px', fontWeight: 600, marginBottom: '4px' }}>
                            Effective Date of Absence:
                        </label>
                        <input
                            type="date"
                            value={oslModalDate}
                            onChange={(e) => setOslModalDate(e.target.value)}
                            required
                            style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)' }}
                        />
                    </div>

                    <div>
                        <label style={{ display: 'block', fontSize: '12.5px', fontWeight: 600, marginBottom: '4px' }}>
                            Reason / Field Notes:
                        </label>
                        <textarea
                            value={oslModalReason}
                            onChange={(e) => setOslModalReason(e.target.value)}
                            rows={3}
                            placeholder="e.g. Left duty post without notice, mobile powered off..."
                            style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', resize: 'vertical' }}
                        />
                    </div>

                    <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '10px' }}>
                        <Button
                            type="button"
                            variant="secondary"
                            onClick={() => {
                                setIsOslReportModalOpen(false);
                                setOslTargetEmployee(null);
                            }}
                        >
                            Cancel
                        </Button>
                        <Button
                            type="submit"
                            variant="primary"
                            loading={oslSubmitting}
                        >
                            Submit OSL Report
                        </Button>
                    </div>
                </form>
            </Modal>
        </div>
    );
};
