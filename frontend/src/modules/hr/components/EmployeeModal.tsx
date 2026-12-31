import React, { useState, useEffect, useRef } from 'react';
import { Modal } from '../../../components/ui/Modal';
import { Button } from '../../../components/ui/Button';
import { Input } from '../../../components/ui/Input';
import { apiClient } from '../api';
import type { Employee, Designation, Department, EmployeeNextOfKin, EmployeeDocument, EmployeeTraining, EmployeeReference } from '../types';
import { EmployeeLifecycleWorkspace } from './EmployeeLifecycleWorkspace';
import { EmployeeProfilePrintModal } from './EmployeeProfilePrintModal';
import { useIndustry } from '../../../stores/appStore';
import { useToastStore } from '../../../stores/toastStore';

interface EmployeeModalProps {
    isOpen: boolean;
    onClose: () => void;
    employee: Employee | null;
    onSave: () => void;
    isSecurity?: boolean;
}

type ModalTabId = 
    | 'GENERAL' 
    | 'VERIFICATION' 
    | 'DOCS_TRAINING' 
    | 'STATUTORY' 
    | 'COMPENSATION' 
    | 'PAYMENT' 
    | 'DEPLOYMENT' 
    | 'LIFECYCLE';

export const EmployeeModal: React.FC<EmployeeModalProps> = ({ 
    isOpen, 
    onClose, 
    employee, 
    onSave,
    isSecurity: isSecurityProp
}) => {
    const { isSecurity: industryIsSecurity } = useIndustry();
    const isSecurity = isSecurityProp ?? industryIsSecurity;

    const [activeModalTab, setActiveModalTab] = useState<ModalTabId>('GENERAL');
    const [currentDeployment, setCurrentDeployment] = useState<any | null>(null);
    const [activeDeployments, setActiveDeployments] = useState<any[]>([]);
    const [deploymentHistory, setDeploymentHistory] = useState<any[]>([]);
    const [deploymentsLoaded, setDeploymentsLoaded] = useState<boolean>(false);
    const [operationalSites, setOperationalSites] = useState<any[]>([]);
    const [isAssignModalOpen, setIsAssignModalOpen] = useState(false);
    const [assignSiteId, setAssignSiteId] = useState('');
    const [assignPostId, setAssignPostId] = useState('');
    const [assignSalary, setAssignSalary] = useState<string>('');
    const [assignStartDate, setAssignStartDate] = useState(new Date().toISOString().split('T')[0]);
    const [assignNotes, setAssignNotes] = useState('');
    const [isAssigning, setIsAssigning] = useState(false);
    const [isProfilePrintOpen, setIsProfilePrintOpen] = useState(false);
    
    // Photograph State
    const [photoFile, setPhotoFile] = useState<File | null>(null);
    const [photoPreview, setPhotoPreview] = useState<string | null>(null);
    const [photoError, setPhotoError] = useState(false);
    const [photoFallback, setPhotoFallback] = useState(false);
    const [photoRemoved, setPhotoRemoved] = useState(false);
    const photoFileInputRef = useRef<HTMLInputElement>(null);

    const normalizeHrmMediaUrl = (rawUrl: string): string => {
        // Production nginx marks /media/ as internal (404). Route HRM media through /api/hrm/ (proxied to Django).
        return rawUrl
            .replace('/media/hrm/employee_documents/', '/api/hrm/employee_documents/')
            .replace('/media/hrm/training_certificates/', '/api/hrm/training_certificates/')
            .replace('/media/hrm/employee_photos/', '/api/hrm/employee_photos/');
    };

    const getPhotoUrl = (photo: string | null | undefined): string | null => {
        if (!photo || photo === 'null' || photo === 'undefined' || photo === 'None' || photo === '1') return null;
        if (photo.startsWith('http://') || photo.startsWith('https://') || photo.startsWith('data:')) return normalizeHrmMediaUrl(photo);
        if (photo.startsWith('/')) return normalizeHrmMediaUrl(photo);
        return normalizeHrmMediaUrl(`/media/${photo}`);
    };

    const getFileUrl = (filePath: string | null | undefined): string | null => {
        if (!filePath || filePath === 'null' || filePath === 'undefined' || filePath === 'None' || filePath === '1') return null;
        if (filePath.startsWith('http://') || filePath.startsWith('https://') || filePath.startsWith('blob:') || filePath.startsWith('data:')) return normalizeHrmMediaUrl(filePath);
        if (filePath.startsWith('/')) return normalizeHrmMediaUrl(filePath);
        return normalizeHrmMediaUrl(`/media/${filePath}`);
    };

    // Form Data
    const [formData, setFormData] = useState<Partial<Employee>>({
        first_name: '',
        last_name: '',
        employee_code: '',
        previous_employee_code: '',
        father_name: '',
        gender: 'MALE',
        date_of_birth: '',
        place_of_birth: '',
        marital_status: 'SINGLE',
        children_male: 0,
        children_female: 0,
        caste: '',
        cnic_number: '',
        cnic_issue_date: '',
        cnic_expiry_date: '',
        phone: '',
        telephone_number: '',
        email: '',
        current_address: '',
        permanent_address: '',
        joining_date: '',
        hire_date: '',
        confirmation_date: '',
        designation: '',
        department: '',
        city: 'KHI',
        classification: isSecurity ? 'DIRECT' : 'INDIRECT',
        background_type: 'CIVILIAN',
        employment_status: 'ACTIVE',
        is_active: true,
        eobi_number: '',
        sessi_number: '',
        insurance_policy_number: '',
        ntn_number: '',
        is_guard_vaccine: false,
        is_guard_apsa_verified: false,
        is_restricted: false,
        restricted_site_id: '',
        restricted_post_id: '',
        restricted_pay_rate: '',
        visible_for_activity: true,
        doc_charges_enabled: false,
        doc_charges_amount: '0',
        doc_charges_month: new Date().toISOString().slice(0, 7),
        doc_charges_paid: false,
        payment_method: 'BANK_TRANSFER',
        bank_name: '',
        account_title: '',
        account_number: '',
        iban: '',
        wallet_provider: '',
        wallet_number: ''
    });

    const [designations, setDesignations] = useState<Designation[]>([]);
    const [departments, setDepartments] = useState<Department[]>([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState<any>(null);

    // Child Data States
    const [nextOfKinList, setNextOfKinList] = useState<EmployeeNextOfKin[]>([]);
    const [documentsList, setDocumentsList] = useState<EmployeeDocument[]>([]);
    const [referencesList, setReferencesList] = useState<EmployeeReference[]>([]);
    const [trainingsList, setTrainingsList] = useState<EmployeeTraining[]>([]);

    // Form inputs for inline creation
    const [newKin, setNewKin] = useState({ name: '', relationship: '', contact_number: '', cnic_number: '', is_primary: true });
    const [newDoc, setNewDoc] = useState({ document_type: 'POLICE_VERIFICATION', document_number: '', notes: '' });
    const [docFile, setDocFile] = useState<File | null>(null);
    const [isSubmittingDoc, setIsSubmittingDoc] = useState(false);
    const docFileInputRef = useRef<HTMLInputElement>(null);

    const [newRef, setNewRef] = useState({ name: '', relationship: '', contact_number: '', cnic_number: '', address: '', remarks: '' });
    const [newTraining, setNewTraining] = useState({ training_type: 'Basic Guard & Fire Safety', training_date: new Date().toISOString().split('T')[0], institute_or_trainer: '', status: 'COMPLETED' });
    const [trainingCertFile, setTrainingCertFile] = useState<File | null>(null);
    const [isSubmittingTraining, setIsSubmittingTraining] = useState(false);
    const trainingCertFileInputRef = useRef<HTMLInputElement>(null);

    const [compData, setCompData] = useState({
        base_salary: '35000.00',
        house_rent_allowance: '0.00',
        conveyance_allowance: '0.00',
        maintenance_allowance: '0.00',
        disturbance_allowance: '0.00',
        income_tax: '0.00',
        eobi_amount: '0.00',
        preferred_payment_mode: '',
        single_ot_rate: '200.00',
        double_ot_rate: '400.00',
        effective_from: new Date().toISOString().split('T')[0],
    });
    const [compDirty, setCompDirty] = useState(false);
    const [savingComp, setSavingComp] = useState(false);
    const [salaryHistory, setSalaryHistory] = useState<any[]>([]);

    // Real-time Field Validation & Uniqueness States
    const [codeDuplicateError, setCodeDuplicateError] = useState<string | null>(null);
    const [isCheckingCode, setIsCheckingCode] = useState(false);
    const [cnicDuplicateError, setCnicDuplicateError] = useState<string | null>(null);
    const [cnicFormatError, setCnicFormatError] = useState<string | null>(null);
    const [isCheckingCnic, setIsCheckingCnic] = useState(false);
    const [phoneError, setPhoneError] = useState<string | null>(null);

    useEffect(() => {
        if (employee) {
            const prefPay = employee.preferred_payment_destination;
            let bgType = employee?.background_type || 'CIVILIAN';
            if (['EX_ARMY', 'MILITARY', 'ARMY', 'POLICE', 'EX_POLICE', 'RANGERS', 'EX_RANGERS', 'MUJAHID', 'EX_MUJAHID'].includes(bgType)) {
                bgType = 'EX_ARMY';
            } else {
                bgType = 'CIVILIAN';
            }

            const empName = (employee.first_name || (employee as any).full_name || (employee as any).name || '').trim();

            setFormData({
                ...employee,
                first_name: empName,
                full_name: empName,
                city: employee?.city || 'KHI',
                background_type: bgType,
                designation: employee?.designation || '',
                department: employee?.department || '',
                joining_date: employee?.joining_date || employee?.hire_date || '',
                hire_date: employee?.hire_date || employee?.joining_date || '',
                payment_method: prefPay?.payment_method || 'BANK_TRANSFER',
                bank_name: prefPay?.bank_name || '',
                account_title: prefPay?.account_title || '',
                account_number: prefPay?.account_number || '',
                iban: prefPay?.iban || '',
                wallet_provider: prefPay?.wallet_provider || '',
                wallet_number: prefPay?.wallet_number || '',
                is_restricted: !!employee?.is_restricted,
                restricted_site_id: '',
                restricted_post_id: '',
                restricted_pay_rate: ''
            });
            setPhotoRemoved(false);
            setPhotoFile(null);
            setPhotoPreview(getPhotoUrl(employee.photograph));
            setPhotoError(false);
            setPhotoFallback(false);
            setDeploymentsLoaded(false);
            const ac = (employee as any).active_compensation;
            if (ac) {
                setCompData({
                    base_salary: String(ac.base_salary ?? '0'),
                    house_rent_allowance: String(ac.house_rent_allowance ?? '0'),
                    conveyance_allowance: String(ac.conveyance_allowance ?? '0'),
                    maintenance_allowance: String(ac.maintenance_allowance ?? '0'),
                    disturbance_allowance: String(ac.disturbance_allowance ?? '0'),
                    income_tax: String(ac.income_tax ?? '0'),
                    eobi_amount: String(ac.eobi_amount ?? '0'),
                    preferred_payment_mode: ac.preferred_payment_mode || '',
                    single_ot_rate: String(ac.single_ot_rate ?? '0'),
                    double_ot_rate: String(ac.double_ot_rate ?? '0'),
                    effective_from: ac.effective_from || new Date().toISOString().split('T')[0],
                });
            } else {
                setCompData({
                    base_salary: '0',
                    house_rent_allowance: '0',
                    conveyance_allowance: '0',
                    maintenance_allowance: '0',
                    disturbance_allowance: '0',
                    income_tax: '0',
                    eobi_amount: '0',
                    preferred_payment_mode: '',
                    single_ot_rate: '200.00',
                    double_ot_rate: '400.00',
                    effective_from: employee?.hire_date || new Date().toISOString().split('T')[0],
                });
            }
            setCompDirty(false);
            fetchChildData(employee.id);
        } else {
            setFormData({
                first_name: '',
                last_name: '',
                employee_code: '',
                previous_employee_code: '',
                father_name: '',
                gender: 'MALE',
                date_of_birth: '',
                place_of_birth: '',
                marital_status: 'SINGLE',
                children_male: 0,
                children_female: 0,
                caste: '',
                cnic_number: '',
                cnic_issue_date: '',
                cnic_expiry_date: '',
                phone: '',
                telephone_number: '',
                email: '',
                current_address: '',
                permanent_address: '',
                joining_date: new Date().toISOString().split('T')[0],
                hire_date: new Date().toISOString().split('T')[0],
                confirmation_date: '',
                designation: '',
                department: '',
                city: 'KHI',
                classification: isSecurity ? 'DIRECT' : 'INDIRECT',
                background_type: 'CIVILIAN',
                employment_status: 'ACTIVE',
                is_active: true,
                eobi_number: '',
                sessi_number: '',
                insurance_policy_number: '',
                ntn_number: '',
                is_guard_vaccine: false,
                is_guard_apsa_verified: false,
                is_restricted: false,
                restricted_site_id: '',
                restricted_post_id: '',
                restricted_pay_rate: '',
                visible_for_activity: true,
                doc_charges_enabled: false,
                doc_charges_amount: '0',
                doc_charges_month: new Date().toISOString().slice(0, 7),
                doc_charges_paid: false,
                payment_method: 'BANK_TRANSFER',
                bank_name: '',
                account_title: '',
                account_number: '',
                iban: '',
                wallet_provider: '',
                wallet_number: ''
            });
            setPhotoRemoved(false);
            setPhotoFile(null);
            setPhotoPreview(null);
            setNextOfKinList([]);
            setDocumentsList([]);
            setReferencesList([]);
            setTrainingsList([]);
            setCurrentDeployment(null);
            setActiveDeployments([]);
            setDeploymentHistory([]);
            setDeploymentsLoaded(false);
            setSalaryHistory([]);
            setCompData({
                base_salary: '0',
                house_rent_allowance: '0',
                conveyance_allowance: '0',
                maintenance_allowance: '0',
                disturbance_allowance: '0',
                income_tax: '0',
                eobi_amount: '0',
                preferred_payment_mode: '',
                single_ot_rate: '200.00',
                double_ot_rate: '400.00',
                effective_from: new Date().toISOString().split('T')[0],
            });
            setCompDirty(false);
        }
        setError(null);
        setCodeDuplicateError(null);
        setCnicDuplicateError(null);
        setCnicFormatError(null);
        setPhoneError(null);
        setActiveModalTab('GENERAL');
        setIsProfilePrintOpen(false);
    }, [employee, isOpen, isSecurity]);

    useEffect(() => {
        if (!isSecurity && activeModalTab === 'DEPLOYMENT') {
            setActiveModalTab('GENERAL');
        }
    }, [isSecurity, activeModalTab]);

    useEffect(() => {
        if (isOpen && isSecurity && employee?.id && (activeModalTab === 'GENERAL' || activeModalTab === 'DEPLOYMENT')) {
            apiClient
                .get(`/api/hrm/employees/${employee.id}/deployments/`)
                .then((depRes) => {
                    const activeList = depRes.data?.active_deployments || (depRes.data?.current ? [depRes.data.current] : []);
                    setCurrentDeployment(depRes.data?.current || activeList[0] || null);
                    setActiveDeployments(activeList);
                    setDeploymentHistory(depRes.data?.history || []);
                    setDeploymentsLoaded(true);
                })
                .catch(() => {
                    setDeploymentsLoaded(true);
                });
        }
    }, [isOpen, isSecurity, employee?.id, activeModalTab]);

    useEffect(() => {
        if (isOpen) {
            apiClient.get('/api/hrm/designations/').then(res => setDesignations(res.data.results || (Array.isArray(res.data) ? res.data : []))).catch(() => setDesignations([]));
            apiClient.get('/api/hrm/departments/').then(res => setDepartments(res.data.results || (Array.isArray(res.data) ? res.data : []))).catch(() => setDepartments([]));
            if (isSecurity) {
                apiClient.get('/api/hrm/employees/operational-sites/').then(res => setOperationalSites(res.data || [])).catch(() => setOperationalSites([]));
            }
        }
    }, [isOpen, isSecurity]);

    const fetchChildData = async (empId: string) => {
        try {
            const promises: Promise<any>[] = [
                apiClient.get(`/api/hrm/employee-next-of-kin/?employee=${empId}`),
                apiClient.get(`/api/hrm/employee-documents/?employee=${empId}`),
                apiClient.get(`/api/hrm/employee-references/?employee=${empId}`),
                apiClient.get(`/api/hrm/employee-trainings/?employee=${empId}`),
                apiClient.get(`/api/hrm/employee-salary-assignments/?employee=${empId}`).catch(() => ({ data: [] })),
            ];
            if (isSecurity) {
                promises.push(apiClient.get(`/api/hrm/employees/${empId}/deployments/`).catch(() => ({ data: { current: null, active_deployments: [], history: [] } })));
                promises.push(apiClient.get('/api/hrm/employees/operational-sites/').catch(() => ({ data: [] })));
            }
            const results = await Promise.all(promises);
            setNextOfKinList(results[0].data.results || results[0].data || []);
            setDocumentsList(results[1].data.results || results[1].data || []);
            setReferencesList(results[2].data.results || results[2].data || []);
            setTrainingsList(results[3].data.results || results[3].data || []);
            setSalaryHistory(results[4].data.results || results[4].data || []);
            if (isSecurity && results[5]) {
                const activeList = results[5].data?.active_deployments || (results[5].data?.current ? [results[5].data.current] : []);
                setCurrentDeployment(results[5].data?.current || activeList[0] || null);
                setActiveDeployments(activeList);
                setDeploymentHistory(results[5].data?.history || []);
                setDeploymentsLoaded(true);
            } else {
                setCurrentDeployment(null);
                setActiveDeployments([]);
                setDeploymentHistory([]);
                setDeploymentsLoaded(true);
            }
            if (isSecurity && results[6]) {
                setOperationalSites(results[6].data || []);
            }
        } catch (e) {
            console.error("Failed to load employee details", e);
        }
    };

    const handleAssignDeployment = async () => {
        if (!employee?.id) return;
        if (!assignSiteId) {
            useToastStore.getState().error('Please select an operational location.');
            return;
        }
        setIsAssigning(true);
        try {
            await apiClient.post(`/api/hrm/employees/${employee.id}/assign-deployment/`, {
                site_id: assignSiteId,
                post_id: assignPostId || null,
                monthly_pay_rate: assignSalary ? Number(assignSalary) : null,
                start_date: assignStartDate,
                notes: assignNotes,
                is_restricted: !!formData.is_restricted,
            });
            useToastStore.getState().success('Guard successfully assigned to location!');
            setIsAssignModalOpen(false);
            setAssignSiteId('');
            setAssignPostId('');
            setAssignSalary('');
            setAssignNotes('');
            // Refetch deployments safely without aborting onSave if assignment succeeded
            try {
                const depRes = await apiClient.get(`/api/hrm/employees/${employee.id}/deployments/`);
                const activeList = depRes.data?.active_deployments || (depRes.data?.current ? [depRes.data.current] : []);
                setCurrentDeployment(depRes.data?.current || activeList[0] || null);
                setActiveDeployments(activeList);
                setDeploymentHistory(depRes.data?.history || []);
                setDeploymentsLoaded(true);
            } catch (refetchErr) {
                console.warn('Deployments refetch notice:', refetchErr);
            }
            onSave();
        } catch (err: any) {
            console.error('Failed to assign deployment:', err);
            useToastStore.getState().error(err.response?.data?.error || err.response?.data?.detail || 'Failed to assign guard to location.');
        } finally {
            setIsAssigning(false);
        }
    };

    const handleRelieveDeployment = async (depId: string, siteName: string) => {
        if (!employee?.id) return;
        if (!window.confirm(`Are you sure you want to relieve ${formData.first_name || 'this guard'} from ${siteName}?`)) {
            return;
        }
        try {
            await apiClient.post(`/api/hrm/employees/${employee.id}/relieve-deployment/`, {
                deployment_id: depId,
                relieved_date: new Date().toISOString().split('T')[0],
                relief_reason: 'Relieved by HR'
            });
            useToastStore.getState().success(`Guard relieved from ${siteName} successfully.`);
            try {
                const depRes = await apiClient.get(`/api/hrm/employees/${employee.id}/deployments/`);
                const activeList = depRes.data?.active_deployments || (depRes.data?.current ? [depRes.data.current] : []);
                setCurrentDeployment(depRes.data?.current || activeList[0] || null);
                setActiveDeployments(activeList);
                setDeploymentHistory(depRes.data?.history || []);
                setDeploymentsLoaded(true);
            } catch (refetchErr) {
                console.warn('Deployments refetch notice:', refetchErr);
            }
            onSave();
        } catch (err: any) {
            console.error('Failed to relieve deployment:', err);
            useToastStore.getState().error(err.response?.data?.error || err.response?.data?.detail || 'Failed to relieve guard.');
        }
    };

    const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
        const value = e.target.type === 'checkbox' ? (e.target as HTMLInputElement).checked : e.target.value;
        setFormData({ ...formData, [e.target.name]: value });
    };

    const formatCnic = (val: string) => {
        const digits = val.replace(/\D/g, '').slice(0, 13);
        if (digits.length <= 5) return digits;
        if (digits.length <= 12) return `${digits.slice(0, 5)}-${digits.slice(5)}`;
        return `${digits.slice(0, 5)}-${digits.slice(5, 12)}-${digits.slice(12)}`;
    };

    const handleCnicChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
        const raw = e.target.value;
        const formatted = formatCnic(raw);
        setFormData(prev => ({ ...prev, cnic_number: formatted }));

        const digits = formatted.replace(/\D/g, '');
        if (digits.length === 0) {
            setCnicFormatError(null);
            setCnicDuplicateError(null);
            return;
        }
        if (digits.length < 13) {
            setCnicFormatError(`CNIC must be 13 digits in standard format (XXXXX-XXXXXXX-X). Entered: ${digits.length}/13`);
            setCnicDuplicateError(null);
            return;
        }

        setCnicFormatError(null);
        setIsCheckingCnic(true);
        try {
            const res = await apiClient.get('/api/hrm/employees/check-duplicate/', {
                params: {
                    field: 'cnic',
                    value: formatted,
                    exclude_id: employee?.id || ''
                }
            });
            if (res.data?.exists) {
                setCnicDuplicateError(res.data.message || 'This CNIC is already registered to another employee.');
            } else {
                setCnicDuplicateError(null);
            }
        } catch {
            // Silently ignore network check fail
        } finally {
            setIsCheckingCnic(false);
        }
    };

    const handleCodeChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
        const val = e.target.value;
        setFormData(prev => ({ ...prev, previous_employee_code: val }));

        const trimmed = val.trim();
        if (!trimmed) {
            setCodeDuplicateError(null);
            return;
        }

        setIsCheckingCode(true);
        try {
            const res = await apiClient.get('/api/hrm/employees/check-duplicate/', {
                params: {
                    field: 'code',
                    value: trimmed,
                    exclude_id: employee?.id || ''
                }
            });
            if (res.data?.exists) {
                setCodeDuplicateError(res.data.message || `Employee code '${trimmed}' is already assigned.`);
            } else {
                setCodeDuplicateError(null);
            }
        } catch {
            // Silently ignore
        } finally {
            setIsCheckingCode(false);
        }
    };

    const handlePhoneChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
        const raw = e.target.value;
        const digits = raw.replace(/\D/g, '').slice(0, 11);
        setFormData(prev => ({ ...prev, phone: digits }));

        if (digits.length === 0) {
            setPhoneError(null);
        } else if (digits.length < 11) {
            setPhoneError(`Mobile number must be exactly 11 digits (e.g. 03001234567). Current: ${digits.length}/11`);
        } else {
            setPhoneError(null);
            // Check Enterprise Blacklist for mobile number
            try {
                const res = await apiClient.get('/api/hrm/employees/check-duplicate/', {
                    params: {
                        field: 'phone',
                        value: digits,
                        exclude_id: employee?.id || ''
                    }
                });
                if (res.data?.is_blacklisted) {
                    setPhoneError(res.data.message || 'This mobile number is linked to a BLACKLISTED individual.');
                }
            } catch {
                // Silently ignore network fail
            }
        }
    };

    const getCnicExpiryStatus = (dateStr?: string | null) => {
        if (!dateStr) return null;
        const expiry = new Date(dateStr);
        if (isNaN(expiry.getTime())) return null;
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        expiry.setHours(0, 0, 0, 0);
        const diffTime = expiry.getTime() - today.getTime();
        const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24));
        if (diffDays < 0) {
            return {
                isExpired: true,
                isExpiringSoon: false,
                message: `⚠️ CNIC EXPIRED ${Math.abs(diffDays)} days ago on ${dateStr}. Renewal required immediately!`
            };
        } else if (diffDays <= 183) {
            return {
                isExpired: false,
                isExpiringSoon: true,
                message: `⚠️ CNIC expires in ${diffDays} days on ${dateStr} (within 6 months). Please request updated CNIC.`
            };
        }
        return null;
    };

    const handlePhotoChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        if (e.target.files && e.target.files[0]) {
            const file = e.target.files[0];
            setPhotoFile(file);
            setPhotoPreview(URL.createObjectURL(file));
            setPhotoError(false);
            setPhotoFallback(false);
            setPhotoRemoved(false);
        }
    };

    const handleRemovePhoto = async () => {
        setPhotoFile(null);
        setPhotoPreview(null);
        setPhotoError(false);
        setPhotoFallback(false);
        setPhotoRemoved(true);
        setFormData(prev => ({ ...prev, photograph: null }));
        if (photoFileInputRef.current) photoFileInputRef.current.value = '';

        if (employee?.id) {
            try {
                await apiClient.post(`/api/hrm/employees/${employee.id}/remove-photo/`);
                useToastStore.getState().success('Profile photo removed');
                onSave();
            } catch (e) {
                console.warn('Direct remove-photo call failed, will clear on form save:', e);
                useToastStore.getState().success('Photo removed. Save record to persist.');
            }
        } else {
            useToastStore.getState().success('Photo removed');
        }
    };

    const isCanvasCompressibleImage = (file: File) => {
        const name = (file.name || '').toLowerCase();
        const extMatch = /\.(jpg|jpeg|jfif|jpe|jif|pjpeg|pjp|png|webp)$/i.test(name);
        if (file.type === 'image/gif' || file.type === 'image/svg+xml' || /\.(gif|svg|tif|tiff|heic|heif|ico|bmp|dib)$/i.test(name)) {
            return false;
        }
        return file.type.startsWith('image/') || extMatch;
    };

    const compressImage = (file: File, maxWidth = 800, maxHeight = 800, quality = 0.85): Promise<File> => {
        return new Promise((resolve) => {
            if (!isCanvasCompressibleImage(file)) {
                resolve(file);
                return;
            }
            const img = new Image();
            const reader = new FileReader();
            reader.onload = (e) => {
                img.src = e.target?.result as string;
            };
            img.onload = () => {
                let width = img.width;
                let height = img.height;
                if (width > maxWidth || height > maxHeight) {
                    if (width > height) {
                        height = Math.round((height * maxWidth) / width);
                        width = maxWidth;
                    } else {
                        width = Math.round((width * maxHeight) / height);
                        height = maxHeight;
                    }
                }
                const canvas = document.createElement('canvas');
                canvas.width = width;
                canvas.height = height;
                const ctx = canvas.getContext('2d');
                if (!ctx) {
                    resolve(file);
                    return;
                }
                ctx.drawImage(img, 0, 0, width, height);
                canvas.toBlob(
                    (blob) => {
                        if (!blob) {
                            resolve(file);
                            return;
                        }
                        const cleanName = file.name.replace(/\.[^/.]+$/, "") + ".jpg";
                        const compressedFile = new File([blob], cleanName, {
                            type: 'image/jpeg',
                            lastModified: Date.now()
                        });
                        resolve(compressedFile);
                    },
                    'image/jpeg',
                    quality
                );
            };
            img.onerror = () => resolve(file);
            reader.readAsDataURL(file);
        });
    };

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();

        // 1. Guard against duplicate badge/employee code
        if (codeDuplicateError) {
            setError(codeDuplicateError);
            useToastStore.getState().error(codeDuplicateError);
            setActiveModalTab('GENERAL');
            return;
        }

        // 2. Guard against CNIC format and duplicate errors
        if (cnicFormatError || cnicDuplicateError) {
            const cnicMsg = cnicDuplicateError || cnicFormatError || 'Invalid CNIC number';
            setError(cnicMsg);
            useToastStore.getState().error(cnicMsg);
            setActiveModalTab('GENERAL');
            return;
        }
        if (formData.cnic_number) {
            const cnicDigits = formData.cnic_number.replace(/\D/g, '');
            if (cnicDigits.length > 0 && cnicDigits.length !== 13) {
                const msg = `CNIC must be exactly 13 digits in standard format (XXXXX-XXXXXXX-X). Currently ${cnicDigits.length}/13 digits.`;
                setCnicFormatError(msg);
                setError(msg);
                useToastStore.getState().error(msg);
                setActiveModalTab('GENERAL');
                return;
            }
        }

        // 3. Guard against mobile number format (must be 11 digits)
        if (phoneError) {
            setError(phoneError);
            useToastStore.getState().error(phoneError);
            setActiveModalTab('GENERAL');
            return;
        }
        if (formData.phone) {
            const phoneDigits = formData.phone.replace(/\D/g, '');
            if (phoneDigits.length > 0 && phoneDigits.length !== 11) {
                const msg = `Mobile number must be exactly 11 digits (e.g. 03XXXXXXXXX). Currently ${phoneDigits.length}/11 digits.`;
                setPhoneError(msg);
                setError(msg);
                useToastStore.getState().error(msg);
                setActiveModalTab('GENERAL');
                return;
            }
        }

        setLoading(true);
        setError(null);
        try {
            const payload: any = { ...formData };
            const fullNameVal = (payload.first_name || (payload as any).full_name || (payload as any).name || '').trim();
            payload.first_name = fullNameVal;
            payload.last_name = '';

            // Clean read-only, nested relation, and calculated fields from payload
            delete payload.full_name;
            delete payload.name;
            delete payload.id;
            delete payload.company;
            delete payload.employee_code;
            delete payload.system_id;
            delete payload.display_code;
            delete payload.deployed_site_name;
            delete payload.deployment_status;
            delete payload.city_display;
            delete payload.department_name;
            delete payload.designation_name;
            delete payload.age;
            delete payload.training_completed;
            delete payload.legacy_record;
            delete payload.documents;
            delete payload.trainings;
            delete payload.next_of_kin;
            delete payload.references;
            delete payload.history_logs;
            delete payload.architecture_state;
            delete payload.preferred_payment_destination;
            delete payload.salary_assignments;
            delete payload.statutory_enrollments;
            delete payload.user;
            delete payload.crm_entity;
            delete payload.branch;
            delete payload.doc_charges_status;
            delete payload.doc_charges_paid;
            delete payload.doc_charges_paid_at;

            if (!payload.doc_charges_enabled) {
                payload.doc_charges_amount = '0';
                payload.doc_charges_month = '';
            } else {
                payload.doc_charges_amount = String(Number(payload.doc_charges_amount || 0));
                payload.doc_charges_month = String(payload.doc_charges_month || '').slice(0, 7);
            }

            if (photoRemoved && !photoFile) {
                payload.photograph = null;
            } else {
                delete payload.photograph;
            }

            // Normalize date fields: if empty string or undefined, send null so DRF accepts it cleanly
            const dateFields = [
                'date_of_birth', 'hire_date', 'joining_date', 'confirmation_date',
                'cnic_issue_date', 'cnic_expiry_date', 'resignation_date', 'termination_date',
                'last_working_date', 'rehire_date'
            ];
            dateFields.forEach(f => {
                if (payload[f] === '' || payload[f] === undefined) {
                    payload[f] = null;
                }
            });

            if (payload.designation === '' || payload.designation === undefined) payload.designation = null;
            if (payload.department === '' || payload.department === undefined) payload.department = null;

            let createdEmpId: string | null = null;

            // Handle multipart form if photo is selected
            if (photoFile) {
                // Compress image down to ~80KB-120KB so Nginx client_max_body_size is never exceeded
                const fileToUpload = await compressImage(photoFile);

                const fd = new FormData();
                Object.entries(payload).forEach(([k, v]) => {
                    if (v !== undefined && v !== null && v !== '') {
                        fd.append(k, String(v));
                    }
                });
                fd.append('photograph', fileToUpload);

                if (employee?.id) {
                    await apiClient.patch(`/api/hrm/employees/${employee.id}/`, fd);
                    useToastStore.getState().success('Employee record updated successfully!');
                } else {
                    const res = await apiClient.post('/api/hrm/employees/', fd);
                    createdEmpId = res.data?.id;
                    useToastStore.getState().success('New employee registered successfully!');
                }
            } else {
                if (employee?.id) {
                    await apiClient.patch(`/api/hrm/employees/${employee.id}/`, payload);
                    useToastStore.getState().success('Employee record updated successfully!');
                } else {
                    const res = await apiClient.post('/api/hrm/employees/', payload);
                    createdEmpId = res.data?.id;
                    useToastStore.getState().success('New employee registered successfully!');
                }
            }

            const shouldPersistComp =
                compDirty ||
                (!employee?.id && formData.classification === 'INDIRECT' && Number(compData.base_salary || 0) > 0);
            if (shouldPersistComp && !compData.effective_from) {
                const effErr = 'Effective Date is mandatory when setting or updating Compensation.';
                setError(effErr);
                useToastStore.getState().error(effErr);
                setActiveModalTab('COMPENSATION');
                setLoading(false);
                return;
            }

            const targetEmpId = employee?.id || createdEmpId;
            if (targetEmpId && shouldPersistComp) {
                await apiClient.post(`/api/hrm/employees/${targetEmpId}/revise-salary/`, {
                    base_salary: Number(compData.base_salary || 0),
                    house_rent_allowance: Number(compData.house_rent_allowance || 0),
                    conveyance_allowance: Number(compData.conveyance_allowance || 0),
                    maintenance_allowance: Number(compData.maintenance_allowance || 0),
                    disturbance_allowance: Number(compData.disturbance_allowance || 0),
                    income_tax: Number(compData.income_tax || 0),
                    eobi_amount: Number(compData.eobi_amount || 0),
                    preferred_payment_mode: compData.preferred_payment_mode || '',
                    single_ot_rate: Number(compData.single_ot_rate || 0),
                    double_ot_rate: Number(compData.double_ot_rate || 0),
                    effective_date: compData.effective_from,
                    reason: 'Compensation updated via HR Employee Info',
                });
                setCompDirty(false);
            }

            // Auto-persist Next of Kin for newly registered employee
            if (createdEmpId && nextOfKinList.length > 0) {
                for (const kin of nextOfKinList) {
                    try {
                        await apiClient.post('/api/hrm/employee-next-of-kin/', {
                            employee: createdEmpId,
                            name: kin.name,
                            relationship: kin.relationship || '',
                            contact_number: kin.contact_number,
                            cnic_number: kin.cnic_number || '',
                            is_primary: !!kin.is_primary,
                            notes: kin.notes || ''
                        });
                    } catch (kinErr) {
                        console.error('Failed to auto-save next of kin contact:', kinErr);
                    }
                }
            }

            onSave();
            onClose();
        } catch (err: any) {
            console.error("Failed to save employee record:", err);
            const errData = err.response?.data;
            let msg = 'Failed to save employee record';
            if (typeof errData === 'string') {
                msg = errData;
            } else if (errData && typeof errData === 'object') {
                if (errData.cnic_number) {
                    const cnicMsg = Array.isArray(errData.cnic_number) ? errData.cnic_number[0] : String(errData.cnic_number);
                    setCnicDuplicateError(cnicMsg);
                    msg = cnicMsg;
                    setActiveModalTab('GENERAL');
                } else if (errData.previous_employee_code) {
                    const codeMsg = Array.isArray(errData.previous_employee_code) ? errData.previous_employee_code[0] : String(errData.previous_employee_code);
                    setCodeDuplicateError(codeMsg);
                    msg = codeMsg;
                    setActiveModalTab('GENERAL');
                } else if (errData.phone) {
                    const phoneMsg = Array.isArray(errData.phone) ? errData.phone[0] : String(errData.phone);
                    setPhoneError(phoneMsg);
                    msg = phoneMsg;
                    setActiveModalTab('GENERAL');
                } else if (errData.background_type) {
                    const bgMsg = Array.isArray(errData.background_type) ? errData.background_type[0] : String(errData.background_type);
                    msg = `Background Type: ${bgMsg}`;
                    setActiveModalTab('GENERAL');
                } else {
                    const firstKey = Object.keys(errData)[0];
                    if (firstKey && Array.isArray(errData[firstKey])) {
                        msg = `${firstKey.replace(/_/g, ' ')}: ${errData[firstKey][0]}`;
                    } else if (firstKey && typeof errData[firstKey] === 'string') {
                        msg = `${firstKey.replace(/_/g, ' ')}: ${errData[firstKey]}`;
                    } else {
                        msg = errData.detail || errData.photograph || JSON.stringify(errData);
                    }
                }
            } else if (err.message) {
                msg = err.message;
            }
            setError(msg);
            useToastStore.getState().error(msg || 'Failed to save employee record');
        } finally {
            setLoading(false);
        }
    };

    // Reference handler
    const handleAddReference = async () => {
        if (!employee?.id || !newRef.name) return;
        try {
            await apiClient.post('/api/hrm/employee-references/', {
                ...newRef,
                employee: employee.id
            });
            setNewRef({ name: '', relationship: '', contact_number: '', cnic_number: '', address: '', remarks: '' });
            useToastStore.getState().success('Reference contact added successfully!');
            fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to add reference person');
        }
    };

    const handleVerifyReference = async (refId: string) => {
        try {
            await apiClient.post(`/api/hrm/employee-references/${refId}/verify/`, {
                remarks: 'Verified by HR security vetting department'
            });
            useToastStore.getState().success('Reference verified successfully!');
            if (employee) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to verify reference person');
        }
    };

    // Document handlers
    const handleAddDoc = async () => {
        if (!employee?.id) return;
        setIsSubmittingDoc(true);
        try {
            const formData = new FormData();
            formData.append('employee', employee.id);
            formData.append('document_type', newDoc.document_type);
            formData.append('verification_status', docFile ? 'UPLOADED' : 'PENDING');
            if (newDoc.document_number) formData.append('document_number', newDoc.document_number);
            if (newDoc.notes) formData.append('notes', newDoc.notes);
            if (docFile) {
                formData.append('file', docFile);
            }

            await apiClient.post('/api/hrm/employee-documents/', formData, {
                headers: {
                    'Content-Type': 'multipart/form-data'
                }
            });
            setNewDoc({ document_type: 'POLICE_VERIFICATION', document_number: '', notes: '' });
            setDocFile(null);
            if (docFileInputRef.current) docFileInputRef.current.value = '';
            useToastStore.getState().success('Document uploaded successfully!');
            fetchChildData(employee.id);
        } catch (e: any) {
            console.error('Failed to upload document record:', e);
            const errData = e?.response?.data;
            const msg = errData?.detail || errData?.file || (typeof errData === 'object' ? JSON.stringify(errData) : 'Failed to upload document record');
            useToastStore.getState().error(`Document upload error: ${msg}`);
        } finally {
            setIsSubmittingDoc(false);
        }
    };

    const handleVerifyDoc = async (docId: string) => {
        try {
            await apiClient.post(`/api/hrm/employee-documents/${docId}/verify/`, {
                verification_status: 'VERIFIED',
                notes: 'Verified by HR Security Vetting Officer'
            });
            useToastStore.getState().success('Document verified successfully!');
            if (employee) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to verify document');
        }
    };

    const handleAddKin = async () => {
        if (!newKin.name || !newKin.contact_number) {
            useToastStore.getState().error('Please enter Full Name and Phone / Contact for Next of Kin.');
            return;
        }
        if (employee?.id) {
            try {
                await apiClient.post('/api/hrm/employee-next-of-kin/', {
                    ...newKin,
                    employee: employee.id
                });
                setNewKin({ name: '', relationship: '', contact_number: '', cnic_number: '', is_primary: nextOfKinList.length === 0 });
                useToastStore.getState().success('Next of kin added successfully!');
                fetchChildData(employee.id);
            } catch (e) {
                useToastStore.getState().error('Failed to add next of kin');
            }
        } else {
            // Adding Next of Kin during new employee registration (before record is saved)
            const tempKin = {
                id: `temp_${Date.now()}`,
                name: newKin.name,
                relationship: newKin.relationship || '',
                contact_number: newKin.contact_number,
                cnic_number: newKin.cnic_number || '',
                is_primary: nextOfKinList.length === 0,
                address: ''
            };
            setNextOfKinList(prev => [...prev, tempKin as any]);
            setNewKin({ name: '', relationship: '', contact_number: '', cnic_number: '', is_primary: false });
            useToastStore.getState().success('Emergency contact added!');
        }
    };

    const handleDeleteKin = async (kinId: string) => {
        if (!confirm('Are you sure you want to remove this emergency contact?')) return;
        if (String(kinId).startsWith('temp_') || !employee?.id) {
            setNextOfKinList(prev => prev.filter(k => k.id !== kinId));
            useToastStore.getState().success('Emergency contact removed');
            return;
        }
        try {
            await apiClient.delete(`/api/hrm/employee-next-of-kin/${kinId}/`);
            useToastStore.getState().success('Emergency contact removed');
            if (employee?.id) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to delete next of kin contact');
        }
    };

    const handleDeleteReference = async (refId: string) => {
        if (!confirm('Are you sure you want to remove this reference person?')) return;
        try {
            await apiClient.delete(`/api/hrm/employee-references/${refId}/`);
            useToastStore.getState().success('Reference person removed');
            if (employee?.id) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to delete reference');
        }
    };

    const handleDeleteDoc = async (docId: string) => {
        if (!confirm('Are you sure you want to delete this document?')) return;
        try {
            await apiClient.delete(`/api/hrm/employee-documents/${docId}/`);
            useToastStore.getState().success('Document deleted');
            if (employee?.id) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to delete document');
        }
    };

    const handleAddTraining = async () => {
        if (!employee?.id || !newTraining.training_type) return;
        setIsSubmittingTraining(true);
        try {
            const formData = new FormData();
            formData.append('employee', employee.id);
            formData.append('training_type', newTraining.training_type);
            formData.append('training_date', newTraining.training_date);
            if (newTraining.institute_or_trainer) formData.append('institute_or_trainer', newTraining.institute_or_trainer);
            if (newTraining.status) formData.append('status', newTraining.status);
            if (trainingCertFile) {
                formData.append('certificate', trainingCertFile);
            }

            await apiClient.post('/api/hrm/employee-trainings/', formData, {
                headers: {
                    'Content-Type': 'multipart/form-data'
                }
            });
            setNewTraining({ training_type: 'Basic Guard & Fire Safety', training_date: new Date().toISOString().split('T')[0], institute_or_trainer: '', status: 'COMPLETED' });
            setTrainingCertFile(null);
            if (trainingCertFileInputRef.current) trainingCertFileInputRef.current.value = '';
            useToastStore.getState().success('Training record added successfully!');
            fetchChildData(employee.id);
        } catch (e: any) {
            console.error('Failed to add training record:', e);
            const errData = e?.response?.data;
            const msg = errData?.detail || errData?.certificate || (typeof errData === 'object' ? JSON.stringify(errData) : 'Failed to add training record');
            useToastStore.getState().error(`Training record error: ${msg}`);
        } finally {
            setIsSubmittingTraining(false);
        }
    };

    const handleDeleteTraining = async (trainId: string) => {
        if (!confirm('Are you sure you want to delete this training record?')) return;
        try {
            await apiClient.delete(`/api/hrm/employee-trainings/${trainId}/`);
            useToastStore.getState().success('Training record removed');
            if (employee?.id) fetchChildData(employee.id);
        } catch (e) {
            useToastStore.getState().error('Failed to delete training record');
        }
    };

    const tabsList: { id: ModalTabId; label: string; icon: string; badge?: number | string }[] = [
        { id: 'GENERAL', label: 'General & Personal Details', icon: 'bx-user-pin' },
        { id: 'VERIFICATION', label: 'Verification & References', icon: 'bx-shield-quarter', badge: referencesList.length },
        { id: 'DOCS_TRAINING', label: 'Training & Documents', icon: 'bx-file', badge: documentsList.length + trainingsList.length },
        { id: 'STATUTORY', label: 'Statutory & Insurance', icon: 'bx-building' },
        { id: 'COMPENSATION', label: 'Compensation', icon: 'bx-dollar-circle' },
        { id: 'PAYMENT', label: 'Payment Details', icon: 'bx-credit-card' },
        ...(isSecurity ? [{ id: 'DEPLOYMENT' as ModalTabId, label: 'Deployment & Shift', icon: 'bx-map-pin', badge: activeDeployments.length > 0 ? `${activeDeployments.length} Active` : (currentDeployment ? 'Active' : 'Unassigned') }] : []),
        ...(employee ? [{ id: 'LIFECYCLE' as ModalTabId, label: 'Lifecycle & History', icon: 'bx-history' }] : [])
    ];

    const renderError = () => {
        if (!error) return null;
        if (typeof error === 'string') return <div style={{ color: 'var(--color-danger)', fontSize: '13px', marginBottom: '14px', padding: '10px 14px', background: 'rgba(239, 68, 68, 0.1)', borderRadius: '6px', border: '1px solid rgba(239, 68, 68, 0.2)' }}>{error}</div>;
        return (
            <div style={{ color: 'var(--color-danger)', fontSize: '13px', marginBottom: '14px', background: 'rgba(239, 68, 68, 0.1)', padding: '10px 14px', borderRadius: '6px', border: '1px solid rgba(239, 68, 68, 0.2)' }}>
                {Object.entries(error).map(([k, v]) => (
                    <div key={k}><strong>{k}:</strong> {Array.isArray(v) ? v.join(' ') : String(v)}</div>
                ))}
            </div>
        );
    };

    return (
        <Modal 
            isOpen={isOpen} 
            onClose={onClose} 
            width="min(1340px, 95vw)" 
            maxHeight="92vh"
            closeOnOverlayClick={false}
            title={
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '12px', width: '100%', paddingRight: '10px', flexWrap: 'wrap' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                        <div style={{ 
                            width: '38px', 
                            height: '38px', 
                            borderRadius: '8px', 
                            background: 'rgba(37, 99, 235, 0.1)', 
                            color: 'var(--color-primary)', 
                            display: 'flex', 
                            alignItems: 'center', 
                            justifyContent: 'center',
                            fontSize: '20px'
                        }}>
                            <i className={isSecurity ? 'bx bx-shield-quarter' : 'bx bx-user'}></i>
                        </div>
                        <div>
                            <div style={{ fontSize: '16.5px', fontWeight: 700, color: 'var(--color-text)', lineHeight: 1.2, display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                                <span>
                                    {isSecurity 
                                        ? (employee ? `One Security Workforce Master — ${employee.full_name || employee.first_name} (${employee.previous_employee_code || employee.employee_code})` : 'Register New Guard / Staff — Master Profile')
                                        : (employee ? `Employee Details — ${employee.full_name || employee.first_name} (${employee.employee_code})` : 'Add New Employee')
                                    }
                                </span>
                                {formData.is_restricted && (
                                    <span style={{
                                        display: 'inline-flex',
                                        alignItems: 'center',
                                        gap: '4px',
                                        padding: '2px 8px',
                                        borderRadius: '4px',
                                        fontSize: '11px',
                                        fontWeight: 700,
                                        background: '#fef2f2',
                                        color: '#b91c1c',
                                        border: '1px solid #fca5a5'
                                    }}>
                                        🔒 Restricted Guard
                                    </span>
                                )}
                            </div>
                            <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', fontWeight: 400, marginTop: '2px' }}>
                                {employee 
                                    ? `Code: ${employee.previous_employee_code || employee.employee_code} • Station: ${employee.city || 'KHI'} • Dept: ${employee.department_name || 'Operations'} • Site: ${employee.deployed_site_name || 'Undeployed'}` 
                                    : 'Complete mandatory workforce details marked with red asterisk (*)'
                                }
                            </div>
                        </div>
                    </div>
                    {employee?.id && (
                        <button
                            type="button"
                            onClick={() => setIsProfilePrintOpen(true)}
                            title="Preview and Print / Save Client-Ready PDF Profile with Photo & Uploaded Documents"
                            style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '6px',
                                padding: '7px 14px',
                                borderRadius: '7px',
                                border: '1px solid #1d4ed8',
                                background: '#eff6ff',
                                color: '#1d4ed8',
                                fontSize: '12.5px',
                                fontWeight: 700,
                                cursor: 'pointer',
                                whiteSpace: 'nowrap',
                            }}
                        >
                            <i className="bx bxs-file-pdf" style={{ fontSize: '16px' }}></i>
                            Print Profile (PDF)
                        </button>
                    )}
                </div>
            }
        >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', width: '100%', boxSizing: 'border-box' }}>
                {/* Segmented Tabs Navigation */}
                <div style={{
                    display: 'flex',
                    gap: '8px',
                    borderBottom: '1px solid var(--color-border)',
                    paddingBottom: '10px',
                    overflowX: 'auto',
                    scrollbarWidth: 'thin'
                }}>
                    {tabsList.map((t, idx) => {
                        const isActive = activeModalTab === t.id;
                        return (
                            <button
                                key={t.id}
                                type="button"
                                onClick={() => setActiveModalTab(t.id)}
                                style={{
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '7px',
                                    padding: '8px 14px',
                                    borderRadius: '8px',
                                    border: isActive ? '1px solid var(--color-primary)' : '1px solid var(--color-border)',
                                    cursor: 'pointer',
                                    fontSize: '12.5px',
                                    fontWeight: isActive ? 600 : 500,
                                    background: isActive ? 'var(--color-primary)' : 'var(--color-surface)',
                                    color: isActive ? '#ffffff' : 'var(--color-text)',
                                    whiteSpace: 'nowrap',
                                    transition: 'all 0.15s ease',
                                    boxShadow: isActive ? '0 2px 8px rgba(37, 99, 235, 0.28)' : 'none',
                                    outline: 'none'
                                }}
                            >
                                <i className={`bx ${t.icon}`} style={{ fontSize: '15px' }}></i>
                                <span>{idx + 1}. {t.label}</span>
                                {t.badge !== undefined && (
                                    <span style={{
                                        marginLeft: '4px',
                                        fontSize: '11px',
                                        padding: '1.5px 7px',
                                        borderRadius: '10px',
                                        background: isActive ? 'rgba(255, 255, 255, 0.28)' : 'var(--color-surface-secondary)',
                                        color: isActive ? '#ffffff' : 'var(--color-primary)',
                                        fontWeight: 600
                                    }}>
                                        {t.badge}
                                    </span>
                                )}
                            </button>
                        );
                    })}
                </div>

                {renderError()}

                <form id="employee-master-form" onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                    {/* UNIFIED TAB: GENERAL & PERSONAL DETAILS */}
                    {activeModalTab === 'GENERAL' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                            {/* Card 1: Official Photograph & Avatar (Top of Tab) */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-camera"></i> Official Photograph & Avatar
                                </div>
                                <div style={{ display: 'flex', gap: '24px', alignItems: 'center', flexWrap: 'wrap' }}>
                                    <div style={{ width: '100px', height: '110px', border: '2px solid var(--color-border)', borderRadius: '8px', overflow: 'hidden', background: 'var(--color-surface-secondary)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                                        {photoPreview && !photoError ? (
                                            <img
                                                src={
                                                    photoFallback && photoPreview.includes('/media/hrm/employee_photos/')
                                                        ? photoPreview.replace('/media/hrm/employee_photos/', '/api/hrm/employee_photos/')
                                                        : photoPreview
                                                }
                                                alt={formData.first_name || 'Guard Photo'}
                                                onError={() => {
                                                    if (!photoFallback && photoPreview.includes('/media/hrm/employee_photos/')) {
                                                        setPhotoFallback(true);
                                                    } else {
                                                        setPhotoError(true);
                                                    }
                                                }}
                                                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                                            />
                                        ) : (
                                            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: '#94a3b8' }}>
                                                <i className="bx bx-user" style={{ fontSize: '46px' }}></i>
                                                <span style={{ fontSize: '10.5px', marginTop: '2px', color: 'var(--color-text-muted)' }}>No Photo</span>
                                            </div>
                                        )}
                                    </div>
                                    <div style={{ flex: 1, minWidth: '220px' }}>
                                        <label style={{ display: 'block', fontSize: '13px', fontWeight: 600, marginBottom: '6px' }}>
                                            Upload High-Resolution Profile Photo
                                        </label>
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', flexWrap: 'wrap' }}>
                                            <input 
                                                ref={photoFileInputRef}
                                                type="file" 
                                                accept="image/*,.jpg,.jpeg,.jfif,.jpe,.jif,.pjpeg,.pjp,.png,.webp,.gif,.bmp,.dib,.tif,.tiff,.avif,.heic,.heif" 
                                                onChange={handlePhotoChange} 
                                                style={{ fontSize: '12.5px', padding: '6px 0' }} 
                                            />
                                            {(photoPreview || photoFile || employee?.photograph) && !photoRemoved && (
                                                <button
                                                    type="button"
                                                    onClick={handleRemovePhoto}
                                                    style={{
                                                        display: 'inline-flex',
                                                        alignItems: 'center',
                                                        gap: '6px',
                                                        padding: '6px 12px',
                                                        borderRadius: '6px',
                                                        border: '1px solid rgba(239, 68, 68, 0.3)',
                                                        background: 'rgba(239, 68, 68, 0.08)',
                                                        color: '#ef4444',
                                                        fontSize: '12px',
                                                        fontWeight: 600,
                                                        cursor: 'pointer'
                                                    }}
                                                >
                                                    <i className="bx bx-trash"></i> Remove Photo
                                                </button>
                                            )}
                                        </div>
                                        <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', marginTop: '6px' }}>
                                            Used across workforce badges, security rosters, attendance records, and printable reports. Formats: JPG, JPEG, JFIF, PNG, WEBP, GIF, BMP, TIFF, AVIF, HEIC.
                                        </div>
                                    </div>
                                </div>
                            </div>

                            {/* Card 2: Employee Identification & Category (Shifted right after photo) */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-barcode"></i> Employee Identification & Category
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                            <span>System ID (Auto)</span>
                                            <span style={{ fontSize: '10.5px', color: 'var(--color-primary)', background: 'rgba(37, 99, 235, 0.08)', padding: '1px 6px', borderRadius: '4px', fontWeight: 600 }}>System Generated (Read-Only)</span>
                                        </label>
                                        <input 
                                            className="modal-input" 
                                            value={formData.system_id || employee?.system_id || (employee?.employee_code?.startsWith('EMP-') ? employee.employee_code : '') || 'Auto-generated on save (EMP-XXXXXX)'} 
                                            readOnly 
                                            disabled 
                                            style={{ background: 'var(--color-surface-secondary, rgba(0,0,0,0.03))', cursor: 'not-allowed', color: 'var(--color-text-muted)', fontFamily: 'monospace', fontWeight: 600 }} 
                                        />
                                    </div>
                                    <div className="form-field">
                                        <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px' }}>
                                                <span>Station</span>
                                                <span style={{ color: 'var(--color-text-muted)', fontSize: '11px' }}>&amp;</span>
                                                <span>Employee Code</span>
                                            </div>
                                            {isCheckingCode && <span style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>Checking uniqueness...</span>}
                                        </label>
                                        <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                                            <select
                                                name="city"
                                                value={formData.city || 'KHI'}
                                                onChange={handleChange}
                                                className="modal-select"
                                                style={{
                                                    width: '92px',
                                                    flexShrink: 0,
                                                    fontWeight: 700,
                                                    fontFamily: 'monospace',
                                                    padding: '0 8px',
                                                    height: '38px',
                                                    background: 'var(--color-surface)',
                                                    border: '1px solid var(--color-border)',
                                                    borderRadius: '6px',
                                                    color: 'var(--color-text)',
                                                    cursor: 'pointer'
                                                }}
                                                title="Select Workforce Station / City"
                                            >
                                                <option value="KHI">KHI (Karachi)</option>
                                                <option value="LHR">LHR (Lahore)</option>
                                                <option value="ISB">ISB (Islamabad)</option>
                                                <option value="RAW">RAW (Rawalpindi)</option>
                                                <option value="MUL">MUL (Multan)</option>
                                                <option value="FSD">FSD (Faisalabad)</option>
                                                <option value="PEW">PEW (Peshawar)</option>
                                                <option value="QTA">QTA (Quetta)</option>
                                            </select>
                                            <input
                                                className="modal-input"
                                                name="previous_employee_code"
                                                value={formData.previous_employee_code || ''}
                                                onChange={handleCodeChange}
                                                placeholder="e.g. 10600 (Unique per company)"
                                                style={{
                                                    flex: 1,
                                                    minWidth: 0,
                                                    ...(codeDuplicateError ? { borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.04)' } : {})
                                                }}
                                            />
                                        </div>
                                        {codeDuplicateError && (
                                            <div style={{ color: '#ef4444', fontSize: '11.5px', marginTop: '4px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                                                <i className="bx bx-error-circle"></i> {codeDuplicateError}
                                            </div>
                                        )}
                                    </div>
                                    <div className="form-field">
                                        <label className="form-label">{isSecurity ? 'Workforce Classification' : 'Classification'} <span className="required">*</span></label>
                                        <select 
                                            className="modal-select"
                                            name="classification" 
                                            value={formData.classification || (isSecurity ? 'DIRECT' : 'INDIRECT')} 
                                            onChange={handleChange}
                                        >
                                            <option value="DIRECT">DIRECT (Field Guard / Supervisor / CPO)</option>
                                            <option value="INDIRECT">INDIRECT (Office Staff / Management)</option>
                                        </select>
                                    </div>
                                </div>
                            </div>

                            {/* Card 3: Personnel Profile & National Identity (NADRA) */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-user-pin"></i> Personnel Profile & National Identity (NADRA)
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: '16px', marginBottom: '14px' }}>
                                    <Input 
                                        label="Full Name" 
                                        name="first_name" 
                                        value={formData.first_name || ''} 
                                        onChange={(e) => {
                                            const val = e.target.value;
                                            setFormData(prev => ({
                                                ...prev,
                                                first_name: val,
                                                full_name: val,
                                                last_name: ''
                                            }));
                                        }} 
                                        required 
                                        placeholder="e.g. Aamir Khan / Saif ur Rehman" 
                                    />
                                    <Input 
                                        label="Father / Husband Name" 
                                        name="father_name" 
                                        value={formData.father_name || ''} 
                                        onChange={handleChange} 
                                        placeholder="Father or husband name" 
                                    />
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                            <span>CNIC Number (13 Digits)</span>
                                            {isCheckingCnic && <span style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>Checking uniqueness...</span>}
                                        </label>
                                        <input
                                            className="modal-input"
                                            name="cnic_number"
                                            value={formData.cnic_number || ''}
                                            onChange={handleCnicChange}
                                            placeholder="XXXXX-XXXXXXX-X"
                                            maxLength={15}
                                            style={(cnicFormatError || cnicDuplicateError) ? { borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.04)' } : {}}
                                        />
                                        {(cnicFormatError || cnicDuplicateError) && (
                                            <div style={{ color: '#ef4444', fontSize: '11.5px', marginTop: '4px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                                                <i className="bx bx-error-circle"></i> {cnicDuplicateError || cnicFormatError}
                                            </div>
                                        )}
                                    </div>
                                    <Input label="CNIC Issue Date" type="date" name="cnic_issue_date" value={formData.cnic_issue_date || ''} onChange={handleChange} />
                                    <div>
                                        <Input label="CNIC Expiry Date" type="date" name="cnic_expiry_date" value={formData.cnic_expiry_date || ''} onChange={handleChange} />
                                        {(() => {
                                            const status = getCnicExpiryStatus(formData.cnic_expiry_date);
                                            if (!status) return null;
                                            return (
                                                <div style={{
                                                    marginTop: '6px',
                                                    padding: '6px 10px',
                                                    borderRadius: '4px',
                                                    fontSize: '11.5px',
                                                    fontWeight: 600,
                                                    display: 'flex',
                                                    alignItems: 'center',
                                                    gap: '6px',
                                                    background: status.isExpired ? 'rgba(239, 68, 68, 0.1)' : 'rgba(245, 158, 11, 0.1)',
                                                    color: status.isExpired ? '#ef4444' : '#d97706',
                                                    border: `1px solid ${status.isExpired ? 'rgba(239, 68, 68, 0.25)' : 'rgba(245, 158, 11, 0.25)'}`
                                                }}>
                                                    <i className={`bx ${status.isExpired ? 'bx-error-circle' : 'bx-time-five'}`}></i>
                                                    <span>{status.message}</span>
                                                </div>
                                            );
                                        })()}
                                    </div>
                                </div>
                            </div>

                            {/* Card 4: Organization & Tenure */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-buildings"></i> Organization & Tenure
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px', marginBottom: '14px' }}>
                                    <div className="form-field">
                                        <label className="form-label">Designation <span className="required">*</span></label>
                                        <select 
                                            className="modal-select"
                                            name="designation" 
                                            value={formData.designation || ''} 
                                            onChange={handleChange} 
                                            required
                                        >
                                            <option value="">-- Select Designation --</option>
                                            {designations.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
                                        </select>
                                    </div>
                                    <div className="form-field">
                                        <label className="form-label">Department</label>
                                        <select 
                                            className="modal-select"
                                            name="department" 
                                            value={formData.department || ''} 
                                            onChange={handleChange}
                                        >
                                            <option value="">-- Select Department --</option>
                                            {departments.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
                                        </select>
                                    </div>
                                    <div className="form-field">
                                        <label className="form-label">Background Type</label>
                                        <select 
                                            className="modal-select"
                                            name="background_type" 
                                            value={formData.background_type || 'CIVILIAN'} 
                                            onChange={handleChange}
                                        >
                                            <option value="CIVILIAN">Civil</option>
                                            <option value="EX_ARMY">Ex-Army</option>
                                        </select>
                                    </div>
                                </div>

                                {/* Current Deployed Client Site - Read-Only / Managed via Operations */}
                                <div style={{
                                    background: 'var(--color-surface-secondary, rgba(0,0,0,0.02))',
                                    border: '1px solid var(--color-border)',
                                    borderRadius: '8px',
                                    padding: '12px 14px',
                                    marginBottom: '14px'
                                }}>
                                    <div className="form-field" style={{ margin: 0 }}>
                                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                                            <label className="form-label" style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 600 }}>
                                                <i className="bx bx-map-pin" style={{ color: 'var(--color-primary)', fontSize: '15px' }}></i>
                                                <span>Current Deployed Client Site</span>
                                            </label>
                                            <span style={{
                                                fontSize: '11px',
                                                color: 'var(--color-text-muted)',
                                                background: 'var(--color-surface)',
                                                padding: '2px 8px',
                                                borderRadius: '4px',
                                                border: '1px solid var(--color-border)',
                                                display: 'inline-flex',
                                                alignItems: 'center',
                                                gap: '4px',
                                                fontWeight: 500
                                            }}>
                                                <i className="bx bx-lock-alt"></i> Read-Only (Managed via Operations)
                                            </span>
                                        </div>
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                            {(() => {
                                                const liveActiveLabels = activeDeployments.map((d: any) =>
                                                    d.crm_entity_name || d.client_name
                                                        ? `${d.crm_entity_name || d.client_name} — ${d.site_name}${d.post_name ? ` (${d.post_name})` : ''}`
                                                        : `${d.site_name}${d.post_name ? ` (${d.post_name})` : ''}`
                                                );
                                                const resolvedText = deploymentsLoaded
                                                    ? (liveActiveLabels.length > 0 ? liveActiveLabels.join('  •  ') : 'Undeployed')
                                                    : (currentDeployment?.site_name
                                                        ? (currentDeployment.crm_entity_name
                                                            ? `${currentDeployment.crm_entity_name} — ${currentDeployment.site_name}${currentDeployment.post_name ? ` (${currentDeployment.post_name})` : ''}`
                                                            : currentDeployment.site_name)
                                                        : (employee?.deployed_site_name && employee.deployed_site_name !== 'Undeployed'
                                                            ? employee.deployed_site_name
                                                            : 'Undeployed'));
                                                const isActivelyDeployed = deploymentsLoaded
                                                    ? activeDeployments.length > 0
                                                    : resolvedText !== 'Undeployed';
                                                return (
                                                    <>
                                                        <input
                                                            className="modal-input"
                                                            readOnly
                                                            disabled
                                                            value={resolvedText}
                                                            style={{
                                                                flex: 1,
                                                                background: 'var(--color-surface)',
                                                                cursor: 'not-allowed',
                                                                color: 'var(--color-text)',
                                                                fontWeight: 600,
                                                                fontFamily: 'system-ui, sans-serif'
                                                            }}
                                                        />
                                                        {isActivelyDeployed ? (
                                                            <span style={{
                                                                background: 'rgba(34, 197, 94, 0.1)',
                                                                color: '#16a34a',
                                                                border: '1px solid rgba(34, 197, 94, 0.25)',
                                                                padding: '7px 12px',
                                                                borderRadius: '6px',
                                                                fontSize: '12px',
                                                                fontWeight: 700,
                                                                display: 'inline-flex',
                                                                alignItems: 'center',
                                                                gap: '5px',
                                                                whiteSpace: 'nowrap'
                                                            }}>
                                                                <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#16a34a' }}></span>
                                                                {activeDeployments.length > 1 ? `${activeDeployments.length} Active Deployments` : 'Active Deployment'}
                                                            </span>
                                                        ) : (
                                                            <span style={{
                                                                background: 'rgba(245, 158, 11, 0.1)',
                                                                color: '#d97706',
                                                                border: '1px solid rgba(245, 158, 11, 0.25)',
                                                                padding: '7px 12px',
                                                                borderRadius: '6px',
                                                                fontSize: '12px',
                                                                fontWeight: 700,
                                                                display: 'inline-flex',
                                                                alignItems: 'center',
                                                                gap: '5px',
                                                                whiteSpace: 'nowrap'
                                                            }}>
                                                                <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#d97706' }}></span>
                                                                Undeployed
                                                            </span>
                                                        )}
                                                    </>
                                                );
                                            })()}
                                        </div>
                                        <div style={{ fontSize: '11px', color: 'var(--color-text-muted)', marginTop: '4px' }}>
                                            Live deployment synced in real time with Operations. Use the "Deployment &amp; Shift" tab to relieve or reassign sites.
                                        </div>
                                    </div>
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '16px' }}>
                                    <Input label="Enrollment / Joining Date" type="date" name="joining_date" value={formData.joining_date || ''} onChange={handleChange} required />
                                    <Input label="Confirmation Date" type="date" name="confirmation_date" value={formData.confirmation_date || ''} onChange={handleChange} />
                                    <div className="form-field">
                                        <label className="form-label" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                                            <span>Employment Status</span>
                                            <span style={{ fontSize: '11px', color: 'var(--color-text-secondary)', fontWeight: 'normal' }}>
                                                Governed via Tab 8
                                            </span>
                                        </label>
                                        <div style={{
                                            padding: '8px 12px',
                                            borderRadius: '6px',
                                            background: 'var(--color-surface)',
                                            border: '1px solid var(--color-border)',
                                            display: 'flex',
                                            alignItems: 'center',
                                            justifyContent: 'space-between',
                                            minHeight: '38px'
                                        }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                                <span className={`badge ${
                                                    formData.employment_status === 'ACTIVE' ? 'badge-success' :
                                                    formData.employment_status === 'DISCHARGED' ? 'badge-secondary' :
                                                    ['RESIGNED', 'TERMINATED', 'OSL_CONFIRMED'].includes(formData.employment_status || '') ? 'badge-danger' :
                                                    ['OSL', 'JUMP', 'SUSPENDED'].includes(formData.employment_status || '') ? 'badge-warning' : 'badge-secondary'
                                                }`} style={{ fontSize: '12px', fontWeight: 600, padding: '3px 8px' }}>
                                                    {formData.employment_status || (formData.is_active ? 'ACTIVE' : 'INACTIVE')}
                                                </span>
                                                {(employee as any)?.is_blacklisted && (
                                                    <span className="badge badge-danger" style={{ fontSize: '11px', background: '#991b1b', color: '#fff' }}>
                                                        <i className="bx bx-shield-x"></i> BLACKLISTED
                                                    </span>
                                                )}
                                            </div>
                                            <span style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                                                Read-only
                                            </span>
                                        </div>
                                    </div>
                                </div>

                                {/* Doc Charges Payroll Deduction Switch */}
                                <div style={{
                                    marginTop: '14px',
                                    padding: '12px 14px',
                                    borderRadius: '8px',
                                    border: `1px solid ${formData.doc_charges_enabled ? '#f59e0b' : 'var(--color-border)'}`,
                                    background: formData.doc_charges_enabled ? 'rgba(245, 158, 11, 0.05)' : 'var(--color-surface-secondary)',
                                    display: 'flex',
                                    flexDirection: 'column',
                                    gap: '12px'
                                }}>
                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px' }}>
                                        <div>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700, fontSize: '13px' }}>
                                                <i className="bx bx-receipt" style={{ color: '#d97706' }}></i>
                                                <span>Documentation Charges Deduction (Payroll)</span>
                                                {formData.doc_charges_enabled && (
                                                    <span style={{
                                                        fontSize: '11px',
                                                        fontWeight: 700,
                                                        padding: '2px 8px',
                                                        borderRadius: '99px',
                                                        background: (formData.doc_charges_paid || (employee as any)?.doc_charges_paid) ? '#dcfce7' : '#fef3c7',
                                                        color: (formData.doc_charges_paid || (employee as any)?.doc_charges_paid) ? '#15803d' : '#b45309',
                                                        border: `1px solid ${(formData.doc_charges_paid || (employee as any)?.doc_charges_paid) ? '#86efac' : '#fde68a'}`
                                                    }}>
                                                        {(formData.doc_charges_paid || (employee as any)?.doc_charges_paid) ? 'PAID IN PAYROLL' : 'PENDING DEDUCTION'}
                                                    </span>
                                                )}
                                            </div>
                                            <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                                                When enabled, deducts the specified Doc Charges automatically ONLY in the selected payroll month.
                                            </div>
                                        </div>

                                        <button
                                            type="button"
                                            onClick={() => setFormData({
                                                ...formData,
                                                doc_charges_enabled: !formData.doc_charges_enabled,
                                                doc_charges_month: formData.doc_charges_month || new Date().toISOString().slice(0, 7)
                                            })}
                                            style={{
                                                display: 'inline-flex',
                                                alignItems: 'center',
                                                gap: '8px',
                                                padding: '6px 12px',
                                                borderRadius: '99px',
                                                border: '1px solid var(--color-border)',
                                                cursor: 'pointer',
                                                fontWeight: 700,
                                                fontSize: '12px',
                                                background: formData.doc_charges_enabled ? '#059669' : 'var(--color-surface)',
                                                color: formData.doc_charges_enabled ? '#fff' : 'var(--color-text-muted)',
                                            }}
                                        >
                                            <span>{formData.doc_charges_enabled ? 'ON' : 'OFF'}</span>
                                        </button>
                                    </div>

                                    {formData.doc_charges_enabled && (
                                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
                                            <div className="form-field">
                                                <label className="form-label">Deduction Month *</label>
                                                <input
                                                    type="month"
                                                    className="input-base"
                                                    value={(formData.doc_charges_month || '').slice(0, 7)}
                                                    onChange={(e) => setFormData({ ...formData, doc_charges_month: e.target.value })}
                                                    required={!!formData.doc_charges_enabled}
                                                />
                                            </div>
                                            <div className="form-field">
                                                <label className="form-label">Doc Charges Amount (PKR) *</label>
                                                <input
                                                    type="number"
                                                    min="0"
                                                    step="1"
                                                    className="input-base"
                                                    placeholder="e.g. 2000"
                                                    value={formData.doc_charges_amount ?? ''}
                                                    onChange={(e) => setFormData({ ...formData, doc_charges_amount: e.target.value })}
                                                    required={!!formData.doc_charges_enabled}
                                                />
                                            </div>
                                        </div>
                                    )}
                                </div>
                            </div>

                            {/* Card 5: Demographics & Family Details */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-id-card"></i> Demographics & Family Details
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px', marginBottom: '14px' }}>
                                    <div className="form-field">
                                        <label className="form-label">Gender</label>
                                        <select className="modal-select" name="gender" value={formData.gender || 'MALE'} onChange={handleChange}>
                                            <option value="MALE">Male</option>
                                            <option value="FEMALE">Female</option>
                                            <option value="OTHER">Other</option>
                                        </select>
                                    </div>
                                    <Input label="Date of Birth" type="date" name="date_of_birth" value={formData.date_of_birth || ''} onChange={handleChange} />
                                    <Input label="Place of Birth" name="place_of_birth" value={formData.place_of_birth || ''} onChange={handleChange} placeholder="e.g. Abbottabad / Karachi" />
                                    <Input label="Caste / Ethnicity" name="caste" value={formData.caste || ''} onChange={handleChange} placeholder="e.g. Jadoon / Rajput" />
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label">Marital Status</label>
                                        <select className="modal-select" name="marital_status" value={formData.marital_status || 'SINGLE'} onChange={handleChange}>
                                            <option value="SINGLE">Single</option>
                                            <option value="MARRIED">Married</option>
                                            <option value="DIVORCED">Divorced</option>
                                            <option value="WIDOWED">Widowed</option>
                                        </select>
                                    </div>
                                    <Input label="Children (Male Count)" type="number" name="children_male" value={formData.children_male ?? 0} onChange={handleChange} />
                                    <Input label="Children (Female Count)" type="number" name="children_female" value={formData.children_female ?? 0} onChange={handleChange} />
                                </div>
                            </div>

                            {/* Card 6: Contact & Communications */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-phone-call"></i> Contact & Communications
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                            <span>Primary Mobile / Cell</span>
                                            <span style={{ fontSize: '10.5px', color: 'var(--color-text-muted)' }}>11 Digits</span>
                                        </label>
                                        <input
                                            className="modal-input"
                                            name="phone"
                                            value={formData.phone || ''}
                                            onChange={handlePhoneChange}
                                            placeholder="03XXXXXXXXX"
                                            maxLength={11}
                                            style={phoneError ? { borderColor: '#ef4444', backgroundColor: 'rgba(239, 68, 68, 0.04)' } : {}}
                                        />
                                        {phoneError && (
                                            <div style={{ color: '#ef4444', fontSize: '11.5px', marginTop: '4px', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '4px' }}>
                                                <i className="bx bx-error-circle"></i> {phoneError}
                                            </div>
                                        )}
                                    </div>
                                    <Input label="Secondary Landline / Tel" name="telephone_number" value={formData.telephone_number || ''} onChange={handleChange} placeholder="021-XXXXXXX" />
                                    <Input label="Email Address" type="email" name="email" value={formData.email || ''} onChange={handleChange} placeholder="guard@zorvexsecurity.com" />
                                </div>
                            </div>

                            {/* Card 7: Residential Addresses */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-map-pin"></i> Residential Addresses
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label">Current / Correspondence Address</label>
                                        <textarea className="modal-textarea" name="current_address" rows={3} value={formData.current_address || ''} onChange={handleChange} placeholder="Current residential address..." />
                                    </div>
                                    <div className="form-field">
                                        <label className="form-label">Permanent Home Address</label>
                                        <textarea className="modal-textarea" name="permanent_address" rows={3} value={formData.permanent_address || ''} onChange={handleChange} placeholder="Permanent home / village address..." />
                                    </div>
                                </div>
                            </div>

                            {/* Card 8: Next of Kin / Emergency Contacts (Always Active & Available) */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                    <span><i className="bx bx-group"></i> Next of Kin / Emergency Contacts ({nextOfKinList.length})</span>
                                    <span style={{ fontSize: '11.5px', color: 'var(--color-text-muted)', fontWeight: 400 }}>Immediate Family / Emergency Contact List</span>
                                </div>
                                
                                {nextOfKinList.length > 0 ? (
                                    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '14px' }}>
                                        {nextOfKinList.map(k => (
                                            <div key={k.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 14px', background: 'var(--color-surface-secondary)', border: '1px solid var(--color-border)', borderRadius: '6px', fontSize: '13px' }}>
                                                <div>
                                                    <strong>{k.name}</strong> <span style={{ color: 'var(--color-text-muted)' }}>({k.relationship || 'Relative'})</span>
                                                    <span style={{ marginLeft: '12px', color: 'var(--color-primary)', fontWeight: 500 }}>📞 {k.contact_number}</span>
                                                    {k.cnic_number && <span style={{ marginLeft: '12px', color: 'var(--color-text-muted)', fontSize: '12px' }}>CNIC: {k.cnic_number}</span>}
                                                </div>
                                                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                                    {k.is_primary ? <span className="badge badge-success">Primary Emergency Contact</span> : ''}
                                                    <button
                                                        type="button"
                                                        onClick={() => handleDeleteKin(k.id)}
                                                        style={{ background: 'none', border: 'none', color: 'var(--color-danger, #ef4444)', cursor: 'pointer', padding: '4px 6px', fontSize: '16px', display: 'flex', alignItems: 'center', borderRadius: '4px' }}
                                                        title="Delete Contact"
                                                    >
                                                        <i className="bx bx-trash"></i>
                                                    </button>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                ) : (
                                    <div style={{ padding: '12px 14px', background: 'var(--color-surface-secondary)', borderRadius: '6px', border: '1px dashed var(--color-border)', marginBottom: '14px', color: 'var(--color-text-muted)', fontSize: '12.5px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                                        <i className="bx bx-info-circle" style={{ fontSize: '16px', color: 'var(--color-primary)' }}></i>
                                        <span>No emergency contacts recorded yet. Add Next of Kin below (at least one contact recommended).</span>
                                    </div>
                                )}

                                {/* Always Active Add Next of Kin Inline Form */}
                                <div style={{ padding: '14px', background: 'var(--color-surface-secondary)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                    <div style={{ fontWeight: 600, fontSize: '12.5px', marginBottom: '10px' }}>Add Next of Kin Record</div>
                                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr)) auto', gap: '10px' }}>
                                        <input placeholder="Full Name *" value={newKin.name} onChange={e => setNewKin({ ...newKin, name: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '13px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                        <input placeholder="Relationship (e.g. Brother, Wife)" value={newKin.relationship} onChange={e => setNewKin({ ...newKin, relationship: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '13px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                        <input placeholder="Phone / Contact *" value={newKin.contact_number} onChange={e => setNewKin({ ...newKin, contact_number: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '13px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                        <Button type="button" variant="primary" size="sm" onClick={handleAddKin}>Add Kin</Button>
                                    </div>
                                </div>
                            </div>

                            {/* Card 9 (At Last, After All): Security Clearances & Deployment Availability */}
                            {isSecurity && (
                                <div className="modal-form-card" style={{ background: 'rgba(37, 99, 235, 0.02)' }}>
                                    <div className="modal-form-card-title">
                                        <i className="bx bx-check-shield"></i> Security Clearances & Deployment Availability
                                    </div>
                                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '14px' }}>
                                        <label style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 14px', background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '6px', cursor: 'pointer' }}>
                                            <input type="checkbox" name="is_guard_vaccine" checked={!!formData.is_guard_vaccine} onChange={handleChange} style={{ width: '16px', height: '16px', accentColor: 'var(--color-primary)' }} />
                                            <div>
                                                <div style={{ fontWeight: 600, fontSize: '13px' }}>COVID / Medical Vaccine</div>
                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Verified immunization record</div>
                                            </div>
                                        </label>
                                        <label style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 14px', background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '6px', cursor: 'pointer' }}>
                                            <input type="checkbox" name="is_guard_apsa_verified" checked={!!formData.is_guard_apsa_verified} onChange={handleChange} style={{ width: '16px', height: '16px', accentColor: 'var(--color-primary)' }} />
                                            <div>
                                                <div style={{ fontWeight: 600, fontSize: '13px' }}>APSA Guard Verification</div>
                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Security Association vetted</div>
                                            </div>
                                        </label>
                                        <label style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 14px', background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: '6px', cursor: 'pointer' }}>
                                            <input type="checkbox" name="visible_for_activity" checked={formData.visible_for_activity !== false} onChange={handleChange} style={{ width: '16px', height: '16px', accentColor: 'var(--color-primary)' }} />
                                            <div>
                                                <div style={{ fontWeight: 600, fontSize: '13px' }}>Visible For Operations</div>
                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Eligible for shift & site deployments</div>
                                            </div>
                                        </label>
                                        <label style={{ 
                                            display: 'flex', 
                                            alignItems: 'center', 
                                            gap: '10px', 
                                            padding: '12px 14px', 
                                            background: formData.is_restricted ? '#fef2f2' : 'var(--color-surface)', 
                                            border: formData.is_restricted ? '1.5px solid #ef4444' : '1px solid var(--color-border)', 
                                            borderRadius: '6px', 
                                            cursor: 'pointer',
                                            transition: 'all 0.15s ease'
                                        }}>
                                            <input 
                                                type="checkbox" 
                                                name="is_restricted" 
                                                checked={!!formData.is_restricted} 
                                                onChange={handleChange} 
                                                style={{ width: '16px', height: '16px', accentColor: '#dc2626' }} 
                                            />
                                            <div>
                                                <div style={{ fontWeight: 700, fontSize: '13px', color: formData.is_restricted ? '#b91c1c' : 'inherit', display: 'flex', alignItems: 'center', gap: '6px' }}>
                                                    <span>Restricted Guard (HR Lock)</span>
                                                    <span style={{ fontSize: '9.5px', background: '#fee2e2', color: '#991b1b', padding: '1px 6px', borderRadius: '4px' }}>🔒 HR ONLY</span>
                                                </div>
                                                <div style={{ fontSize: '11px', color: formData.is_restricted ? '#991b1b' : 'var(--color-text-muted)' }}>
                                                    Operations & CRM cannot remove or reassign this guard from location.
                                                </div>
                                            </div>
                                        </label>
                                    </div>

                                    {/* Initial Site Assignment for Newly Registered Restricted Guard */}
                                    {!employee && formData.is_restricted && (
                                        <div style={{
                                            marginTop: '16px',
                                            padding: '16px',
                                            borderRadius: '8px',
                                            background: '#fef2f2',
                                            border: '1.5px solid #fca5a5'
                                        }}>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '12px' }}>
                                                <i className="bx bx-lock-alt" style={{ fontSize: '20px', color: '#b91c1c' }}></i>
                                                <div>
                                                    <div style={{ fontWeight: 700, fontSize: '13.5px', color: '#991b1b' }}>
                                                        Initial Location Deployment for Restricted Guard
                                                    </div>
                                                    <div style={{ fontSize: '11.5px', color: '#b91c1c' }}>
                                                        This guard will be immediately deployed and restricted to this location upon registration.
                                                    </div>
                                                </div>
                                            </div>

                                            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
                                                <div>
                                                    <label className="form-label" style={{ fontSize: '12px', fontWeight: 600, color: '#7f1d1d' }}>
                                                        Operational Site / Location <span style={{ color: '#dc2626' }}>*</span>
                                                    </label>
                                                    <select
                                                        value={formData.restricted_site_id || ''}
                                                        onChange={(e) => {
                                                            const sId = e.target.value;
                                                            const siteObj = operationalSites.find(s => s.id === sId);
                                                            const firstPost = siteObj?.posts?.[0];
                                                            setFormData(prev => ({
                                                                ...prev,
                                                                restricted_site_id: sId,
                                                                restricted_post_id: firstPost ? firstPost.id : '',
                                                                restricted_pay_rate: firstPost ? firstPost.monthly_pay_rate : ''
                                                            }));
                                                        }}
                                                        className="input-base"
                                                        style={{ background: '#fff' }}
                                                    >
                                                        <option value="">Select Operational Site</option>
                                                        {operationalSites.map(s => (
                                                            <option key={s.id} value={s.id}>
                                                                {s.name} ({s.client_name})
                                                            </option>
                                                        ))}
                                                    </select>
                                                </div>

                                                <div>
                                                    <label className="form-label" style={{ fontSize: '12px', fontWeight: 600, color: '#7f1d1d' }}>
                                                        Position / Post Requirement
                                                    </label>
                                                    <select
                                                        value={formData.restricted_post_id || ''}
                                                        onChange={(e) => {
                                                            const pId = e.target.value;
                                                            const siteObj = operationalSites.find(s => s.id === formData.restricted_site_id);
                                                            const pObj = siteObj?.posts?.find((p: any) => p.id === pId);
                                                            setFormData(prev => ({
                                                                ...prev,
                                                                restricted_post_id: pId,
                                                                restricted_pay_rate: pObj ? pObj.monthly_pay_rate : prev.restricted_pay_rate
                                                            }));
                                                        }}
                                                        className="input-base"
                                                        style={{ background: '#fff' }}
                                                        disabled={!formData.restricted_site_id}
                                                    >
                                                        <option value="">Default Site Requirement</option>
                                                        {(operationalSites.find(s => s.id === formData.restricted_site_id)?.posts || []).map((p: any) => (
                                                            <option key={p.id} value={p.id}>
                                                                {p.post_name} — {p.designation_name} (PKR {Number(p.monthly_pay_rate).toLocaleString()}/mo)
                                                            </option>
                                                        ))}
                                                    </select>
                                                </div>

                                                <div>
                                                    <label className="form-label" style={{ fontSize: '12px', fontWeight: 600, color: '#7f1d1d' }}>
                                                        Location Monthly Salary (PKR)
                                                    </label>
                                                    <input
                                                        type="number"
                                                        value={formData.restricted_pay_rate || ''}
                                                        onChange={(e) => setFormData(prev => ({ ...prev, restricted_pay_rate: e.target.value }))}
                                                        placeholder="e.g. 45000"
                                                        className="input-base"
                                                        style={{ background: '#fff' }}
                                                    />
                                                </div>
                                            </div>
                                        </div>
                                    )}
                                </div>
                            )}
                        </div>
                    )}

                    {/* TAB 3: VERIFICATION & REFERENCES */}
                    {activeModalTab === 'VERIFICATION' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                            {/* Card 1: Security Vetting Status Bar */}
                            <div className="modal-form-card" style={{ background: 'rgba(37, 99, 235, 0.03)' }}>
                                <div className="modal-form-card-title">
                                    <i className="bx bx-shield-quarter"></i> Security Vetting & Clearance Overview
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '14px' }}>
                                    <div style={{ padding: '12px', background: 'var(--color-surface)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ fontSize: '11px', textTransform: 'uppercase', color: 'var(--color-text-muted)', fontWeight: 600 }}>Police Verification</div>
                                        <div style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '4px' }}>{documentsList.find(d => d.document_type === 'POLICE_VERIFICATION')?.verification_status || 'NOT SUBMITTED'}</div>
                                    </div>
                                    <div style={{ padding: '12px', background: 'var(--color-surface)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ fontSize: '11px', textTransform: 'uppercase', color: 'var(--color-text-muted)', fontWeight: 600 }}>CRO Check</div>
                                        <div style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '4px' }}>{documentsList.find(d => d.document_type === 'CRO')?.verification_status || 'NOT SUBMITTED'}</div>
                                    </div>
                                    <div style={{ padding: '12px', background: 'var(--color-surface)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ fontSize: '11px', textTransform: 'uppercase', color: 'var(--color-text-muted)', fontWeight: 600 }}>NADRA Verification</div>
                                        <div style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '4px' }}>{documentsList.find(d => d.document_type === 'NADRA_VERIFICATION')?.verification_status || 'PENDING'}</div>
                                    </div>
                                    <div style={{ padding: '12px', background: 'var(--color-surface)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ fontSize: '11px', textTransform: 'uppercase', color: 'var(--color-text-muted)', fontWeight: 600 }}>APSA Guard Status</div>
                                        <div style={{ fontSize: '13.5px', fontWeight: 700, marginTop: '4px', color: formData.is_guard_apsa_verified ? 'var(--color-success)' : 'inherit' }}>
                                            {formData.is_guard_apsa_verified ? 'VERIFIED' : 'PENDING'}
                                        </div>
                                    </div>
                                </div>
                            </div>

                            {/* Card 2: Reference Persons */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-user-check"></i> Reference Persons ({referencesList.length})
                                </div>
                                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', marginBottom: '16px' }}>
                                    <thead>
                                        <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', background: 'var(--color-surface-secondary)' }}>
                                            <th style={{ padding: '10px 12px' }}>Name</th>
                                            <th style={{ padding: '10px 12px' }}>Relationship</th>
                                            <th style={{ padding: '10px 12px' }}>Contact</th>
                                            <th style={{ padding: '10px 12px' }}>CNIC</th>
                                            <th style={{ padding: '10px 12px' }}>Status</th>
                                            <th style={{ padding: '10px 12px', textAlign: 'center' }}>Action</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {referencesList.map(ref => (
                                            <tr key={ref.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                <td style={{ padding: '10px 12px', fontWeight: 600 }}>{ref.name}</td>
                                                <td style={{ padding: '10px 12px' }}>{ref.relationship || '—'}</td>
                                                <td style={{ padding: '10px 12px' }}>{ref.contact_number}</td>
                                                <td style={{ padding: '10px 12px' }}>{ref.cnic_number || '—'}</td>
                                                <td style={{ padding: '10px 12px' }}>
                                                    <span className={`badge ${ref.is_verified ? 'badge-success' : 'badge-warning'}`}>
                                                        {ref.is_verified ? `✓ Verified by ${ref.verified_by_name || 'HR'}` : 'Pending Verification'}
                                                    </span>
                                                </td>
                                                <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}>
                                                        {!ref.is_verified && (
                                                            <Button type="button" variant="secondary" size="sm" onClick={() => handleVerifyReference(ref.id)}>
                                                                Verify
                                                            </Button>
                                                        )}
                                                        <button
                                                            type="button"
                                                            onClick={() => handleDeleteReference(ref.id)}
                                                            style={{ background: 'none', border: 'none', color: 'var(--color-danger, #ef4444)', cursor: 'pointer', padding: '4px', fontSize: '16px', display: 'flex', alignItems: 'center' }}
                                                            title="Delete Reference"
                                                        >
                                                            <i className="bx bx-trash"></i>
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                        ))}
                                        {referencesList.length === 0 && (
                                            <tr>
                                                <td colSpan={6} style={{ padding: '20px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                                    No reference persons recorded yet.
                                                </td>
                                            </tr>
                                        )}
                                    </tbody>
                                </table>

                                {employee && (
                                    <div style={{ padding: '16px', background: 'var(--color-surface-secondary)', borderRadius: '6px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ fontWeight: 600, fontSize: '13px', marginBottom: '12px' }}>Add Reference Person</div>
                                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px', marginBottom: '10px' }}>
                                            <input placeholder="Full Name *" value={newRef.name} onChange={e => setNewRef({ ...newRef, name: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            <input placeholder="Relationship" value={newRef.relationship} onChange={e => setNewRef({ ...newRef, relationship: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            <input placeholder="Contact Number" value={newRef.contact_number} onChange={e => setNewRef({ ...newRef, contact_number: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            <input placeholder="CNIC Number" value={newRef.cnic_number} onChange={e => setNewRef({ ...newRef, cnic_number: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                        </div>
                                        <div style={{ display: 'flex', gap: '10px' }}>
                                            <input placeholder="Residential Address" value={newRef.address} onChange={e => setNewRef({ ...newRef, address: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', flex: 1, background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            <input placeholder="Vetting Remarks / Notes" value={newRef.remarks} onChange={e => setNewRef({ ...newRef, remarks: e.target.value })} style={{ padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', flex: 1, background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            <Button type="button" variant="primary" size="sm" onClick={handleAddReference}>Save Reference</Button>
                                        </div>
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    {/* TAB 4: TRAINING & DOCUMENTS */}
                    {activeModalTab === 'DOCS_TRAINING' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                            {/* Card 1: Documents */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-file"></i> Verification Documents & Credentials ({documentsList.length})
                                </div>
                                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', marginBottom: '16px' }}>
                                    <thead>
                                        <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', background: 'var(--color-surface-secondary)' }}>
                                            <th style={{ padding: '10px 12px' }}>Document Type</th>
                                            <th style={{ padding: '10px 12px' }}>Ref / Number</th>
                                            <th style={{ padding: '10px 12px' }}>Attachment / Scan</th>
                                            <th style={{ padding: '10px 12px' }}>Status</th>
                                            <th style={{ padding: '10px 12px' }}>Verified By</th>
                                            <th style={{ padding: '10px 12px', textAlign: 'center' }}>Action</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {documentsList.map(doc => (
                                            <tr key={doc.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                <td style={{ padding: '10px 12px', fontWeight: 600 }}>{doc.document_type_display || doc.document_type}</td>
                                                <td style={{ padding: '10px 12px' }}>{doc.document_number || '—'}</td>
                                                <td style={{ padding: '10px 12px' }}>
                                                    {doc.file ? (
                                                        <a
                                                            href={getFileUrl(doc.file) || '#'}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            style={{
                                                                display: 'inline-flex',
                                                                alignItems: 'center',
                                                                gap: '6px',
                                                                padding: '4px 10px',
                                                                background: 'rgba(16, 185, 129, 0.1)',
                                                                color: '#059669',
                                                                borderRadius: '6px',
                                                                fontSize: '12px',
                                                                fontWeight: 600,
                                                                textDecoration: 'none',
                                                                border: '1px solid rgba(16, 185, 129, 0.25)',
                                                                transition: 'all 0.15s ease'
                                                            }}
                                                            title="Click to view/download scanned document in new tab"
                                                        >
                                                            <i className="bx bx-file" style={{ fontSize: '14px' }}></i>
                                                            <span>View Scan</span>
                                                            <i className="bx bx-link-external" style={{ fontSize: '11px', opacity: 0.7 }}></i>
                                                        </a>
                                                    ) : (
                                                        <span style={{ color: 'var(--color-text-muted)', fontSize: '12px', fontStyle: 'italic' }}>
                                                            No scan attached
                                                        </span>
                                                    )}
                                                </td>
                                                <td style={{ padding: '10px 12px' }}>
                                                    <span className={`badge ${doc.verification_status === 'VERIFIED' ? 'badge-success' : 'badge-warning'}`}>
                                                        {doc.verification_status}
                                                    </span>
                                                </td>
                                                <td style={{ padding: '10px 12px' }}>{doc.verified_by_name || '—'}</td>
                                                <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}>
                                                        {doc.verification_status !== 'VERIFIED' && (
                                                            <Button type="button" variant="secondary" size="sm" onClick={() => handleVerifyDoc(doc.id)}>
                                                                Verify
                                                            </Button>
                                                        )}
                                                        <button
                                                            type="button"
                                                            onClick={() => handleDeleteDoc(doc.id)}
                                                            style={{ background: 'none', border: 'none', color: 'var(--color-danger, #ef4444)', cursor: 'pointer', padding: '4px', fontSize: '16px', display: 'flex', alignItems: 'center' }}
                                                            title="Delete Document"
                                                        >
                                                            <i className="bx bx-trash"></i>
                                                        </button>
                                                    </div>
                                                </td>
                                            </tr>
                                        ))}
                                        {documentsList.length === 0 && (
                                            <tr>
                                                <td colSpan={6} style={{ padding: '24px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                                    No documents registered yet.
                                                </td>
                                            </tr>
                                        )}
                                    </tbody>
                                </table>

                                {employee && (
                                    <div style={{ padding: '16px', background: 'var(--color-surface-secondary)', borderRadius: '8px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
                                            <div style={{ fontWeight: 600, fontSize: '13px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                                                <i className="bx bx-scan" style={{ color: 'var(--color-primary, #0d9488)', fontSize: '17px' }}></i>
                                                Register & Upload Scanned Document Record
                                            </div>
                                            <span style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                                                Supported: PDF, JPG, JPEG, JFIF, PNG, WEBP, GIF, BMP, TIFF, AVIF, HEIC, DOC/DOCX, XLS/XLSX, CSV, TXT (Max 15MB)
                                            </span>
                                        </div>

                                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '10px', marginBottom: '12px' }}>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Document Type *</label>
                                                <select className="modal-select" style={{ width: '100%' }} value={newDoc.document_type} onChange={e => setNewDoc({ ...newDoc, document_type: e.target.value })}>
                                                    <option value="POLICE_VERIFICATION">Police Verification</option>
                                                    <option value="CRO">Criminal Records Office (CRO)</option>
                                                    <option value="CNIC">CNIC Copy</option>
                                                    <option value="NADRA_VERIFICATION">NADRA Verification Slip (Manual)</option>
                                                    <option value="FINGERPRINT">Fingerprint Record</option>
                                                    <option value="EMPLOYMENT_CONTRACT">Employment Contract</option>
                                                    <option value="TERMS_AND_CONDITIONS">Terms & Conditions</option>
                                                    <option value="TRAINING_CERTIFICATE">Training Certificate</option>
                                                    <option value="EX_ARMY_DOCUMENT">Ex-Army Discharge Record</option>
                                                    <option value="EX_RANGERS_DOCUMENT">Ex-Rangers Discharge Record</option>
                                                    <option value="EX_MUJAHID_DOCUMENT">Ex-Mujahid Force Discharge Record</option>
                                                    <option value="EDUCATION_DOCUMENT">Education Document</option>
                                                    <option value="OTHER_VERIFICATION">Other Verification</option>
                                                    <option value="OTHER">Other Document</option>
                                                </select>
                                            </div>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Document # / Ref</label>
                                                <input placeholder="e.g. PV-2024-8841" value={newDoc.document_number} onChange={e => setNewDoc({ ...newDoc, document_number: e.target.value })} style={{ width: '100%', padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            </div>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Notes / Issuing Authority</label>
                                                <input placeholder="e.g. SSP Operations / Police Station" value={newDoc.notes} onChange={e => setNewDoc({ ...newDoc, notes: e.target.value })} style={{ width: '100%', padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            </div>
                                        </div>

                                        {/* File Attachment / Scan Upload Section */}
                                        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px', background: 'var(--color-surface)', padding: '12px', borderRadius: '6px', border: '1px dashed var(--color-border)', marginBottom: '12px' }}>
                                            <input
                                                type="file"
                                                ref={docFileInputRef}
                                                style={{ display: 'none' }}
                                                accept=".pdf,.jpg,.jpeg,.jfif,.jpe,.jif,.pjpeg,.pjp,.png,.webp,.gif,.bmp,.dib,.tif,.tiff,.avif,.heic,.heif,.ico,.svg,.doc,.docx,.xls,.xlsx,.csv,.txt,image/*"
                                                onChange={e => {
                                                    if (e.target.files && e.target.files[0]) {
                                                        const file = e.target.files[0];
                                                        if (file.size > 15 * 1024 * 1024) {
                                                            alert('Selected file exceeds the 15MB limit. Please choose a smaller or compressed file.');
                                                            return;
                                                        }
                                                        setDocFile(file);
                                                    }
                                                }}
                                            />

                                            {!docFile ? (
                                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', flexWrap: 'wrap', gap: '10px' }}>
                                                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                                        <div style={{ width: '38px', height: '38px', borderRadius: '6px', background: 'var(--color-surface-secondary)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--color-text-muted)', fontSize: '20px' }}>
                                                            <i className="bx bx-upload"></i>
                                                        </div>
                                                        <div>
                                                            <div style={{ fontSize: '12.5px', fontWeight: 600, color: 'var(--color-text)' }}>Scan or Select Document File</div>
                                                            <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>Attach scanned paper document, camera snapshot, or digital PDF for employee record</div>
                                                        </div>
                                                    </div>
                                                    <button
                                                        type="button"
                                                        onClick={() => docFileInputRef.current?.click()}
                                                        style={{
                                                            padding: '6px 14px',
                                                            background: 'var(--color-surface-secondary)',
                                                            border: '1px solid var(--color-border)',
                                                            borderRadius: '6px',
                                                            fontSize: '12px',
                                                            fontWeight: 600,
                                                            color: 'var(--color-text)',
                                                            cursor: 'pointer',
                                                            display: 'flex',
                                                            alignItems: 'center',
                                                            gap: '6px'
                                                        }}
                                                    >
                                                        <i className="bx bx-scan"></i> Browse / Scan Document
                                                    </button>
                                                </div>
                                            ) : (
                                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', flexWrap: 'wrap', gap: '10px' }}>
                                                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                                        <div style={{ width: '38px', height: '38px', borderRadius: '6px', background: 'rgba(16, 185, 129, 0.12)', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#059669', fontSize: '22px' }}>
                                                            <i className={
                                                                docFile.type.includes('pdf') || /\.pdf$/i.test(docFile.name)
                                                                    ? 'bx bxs-file-pdf'
                                                                    : (docFile.type.startsWith('image/') || /\.(jpg|jpeg|jfif|jpe|jif|pjpeg|pjp|png|webp|gif|bmp|dib|tif|tiff|avif|heic|heif|ico|svg)$/i.test(docFile.name))
                                                                        ? 'bx bx-image'
                                                                        : 'bx bx-file'
                                                            }></i>
                                                        </div>
                                                        <div>
                                                            <div style={{ fontSize: '12.5px', fontWeight: 600, color: 'var(--color-text)', maxWidth: '350px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                                                {docFile.name}
                                                            </div>
                                                            <div style={{ fontSize: '11px', color: '#059669', fontWeight: 500 }}>
                                                                {(docFile.size / (1024 * 1024)).toFixed(2)} MB • Scanned file attached
                                                            </div>
                                                        </div>
                                                    </div>
                                                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                                        <button
                                                            type="button"
                                                            onClick={() => docFileInputRef.current?.click()}
                                                            style={{
                                                                padding: '4px 10px',
                                                                background: 'none',
                                                                border: '1px solid var(--color-border)',
                                                                borderRadius: '4px',
                                                                fontSize: '11.5px',
                                                                cursor: 'pointer',
                                                                color: 'var(--color-text)'
                                                            }}
                                                        >
                                                            Change
                                                        </button>
                                                        <button
                                                            type="button"
                                                            onClick={() => {
                                                                setDocFile(null);
                                                                if (docFileInputRef.current) docFileInputRef.current.value = '';
                                                            }}
                                                            style={{
                                                                padding: '4px 10px',
                                                                background: 'rgba(239, 68, 68, 0.1)',
                                                                border: '1px solid rgba(239, 68, 68, 0.25)',
                                                                borderRadius: '4px',
                                                                fontSize: '11.5px',
                                                                color: '#ef4444',
                                                                cursor: 'pointer',
                                                                display: 'flex',
                                                                alignItems: 'center',
                                                                gap: '4px'
                                                            }}
                                                        >
                                                            <i className="bx bx-trash"></i> Remove
                                                        </button>
                                                    </div>
                                                </div>
                                            )}
                                        </div>

                                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                                            <Button
                                                type="button"
                                                variant="primary"
                                                size="sm"
                                                onClick={handleAddDoc}
                                                disabled={isSubmittingDoc}
                                                loading={isSubmittingDoc}
                                                icon={docFile ? 'bx-cloud-upload' : 'bx-plus'}
                                            >
                                                {docFile ? 'Upload & Register Document' : 'Add Doc Record'}
                                            </Button>
                                        </div>
                                    </div>
                                )}
                            </div>

                            {/* Card 2: Training Log */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-award"></i> Guard Training History ({trainingsList.length})
                                </div>
                                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', marginBottom: '16px' }}>
                                    <thead>
                                        <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', background: 'var(--color-surface-secondary)' }}>
                                            <th style={{ padding: '10px 12px' }}>Course / Training</th>
                                            <th style={{ padding: '10px 12px' }}>Date</th>
                                            <th style={{ padding: '10px 12px' }}>Trainer / Institute</th>
                                            <th style={{ padding: '10px 12px' }}>Certificate Scan</th>
                                            <th style={{ padding: '10px 12px' }}>Status</th>
                                            <th style={{ padding: '10px 12px', textAlign: 'center' }}>Action</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {trainingsList.map(t => (
                                            <tr key={t.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                <td style={{ padding: '10px 12px', fontWeight: 600 }}>{t.training_type}</td>
                                                <td style={{ padding: '10px 12px' }}>{t.training_date}</td>
                                                <td style={{ padding: '10px 12px' }}>{t.institute_or_trainer || '—'}</td>
                                                <td style={{ padding: '10px 12px' }}>
                                                    {t.certificate ? (
                                                        <a
                                                            href={getFileUrl(t.certificate) || '#'}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            style={{
                                                                display: 'inline-flex',
                                                                alignItems: 'center',
                                                                gap: '6px',
                                                                padding: '4px 10px',
                                                                background: 'rgba(16, 185, 129, 0.1)',
                                                                color: '#059669',
                                                                borderRadius: '6px',
                                                                fontSize: '12px',
                                                                fontWeight: 600,
                                                                textDecoration: 'none',
                                                                border: '1px solid rgba(16, 185, 129, 0.25)',
                                                                transition: 'all 0.15s ease'
                                                            }}
                                                            title="Click to view/download training certificate in new tab"
                                                        >
                                                            <i className="bx bx-award" style={{ fontSize: '14px' }}></i>
                                                            <span>View Certificate</span>
                                                            <i className="bx bx-link-external" style={{ fontSize: '11px', opacity: 0.7 }}></i>
                                                        </a>
                                                    ) : (
                                                        <span style={{ color: 'var(--color-text-muted)', fontSize: '12px', fontStyle: 'italic' }}>
                                                            No certificate scan
                                                        </span>
                                                    )}
                                                </td>
                                                <td style={{ padding: '10px 12px' }}><span className="badge badge-success">{t.status}</span></td>
                                                <td style={{ padding: '10px 12px', textAlign: 'center' }}>
                                                    <button
                                                        type="button"
                                                        onClick={() => handleDeleteTraining(t.id)}
                                                        style={{ background: 'none', border: 'none', color: 'var(--color-danger, #ef4444)', cursor: 'pointer', padding: '4px', fontSize: '16px', display: 'flex', alignItems: 'center', margin: '0 auto' }}
                                                        title="Delete Training"
                                                    >
                                                        <i className="bx bx-trash"></i>
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                        {trainingsList.length === 0 && (
                                            <tr>
                                                <td colSpan={6} style={{ padding: '24px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
                                                    No training history logged yet.
                                                </td>
                                            </tr>
                                        )}
                                    </tbody>
                                </table>

                                {employee && (
                                    <div style={{ padding: '16px', background: 'var(--color-surface-secondary)', borderRadius: '8px', border: '1px solid var(--color-border)' }}>
                                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
                                            <div style={{ fontWeight: 600, fontSize: '13px', display: 'flex', alignItems: 'center', gap: '6px' }}>
                                                <i className="bx bx-award" style={{ color: 'var(--color-primary, #0d9488)', fontSize: '17px' }}></i>
                                                Log Completed Training & Certificate
                                            </div>
                                            <span style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                                                Upload training certificate scan (PDF, JPG, JPEG, JFIF, PNG, WEBP, GIF, BMP, TIFF, AVIF, HEIC, DOC/DOCX)
                                            </span>
                                        </div>

                                        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '10px', marginBottom: '12px' }}>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Course / Training *</label>
                                                <input placeholder="e.g. Weapon Safety / Fire Drill" value={newTraining.training_type} onChange={e => setNewTraining({ ...newTraining, training_type: e.target.value })} style={{ width: '100%', padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            </div>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Training Date *</label>
                                                <input type="date" value={newTraining.training_date} onChange={e => setNewTraining({ ...newTraining, training_date: e.target.value })} style={{ width: '100%', padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            </div>
                                            <div>
                                                <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>Trainer / Academy Name</label>
                                                <input placeholder="e.g. APSAA Training School" value={newTraining.institute_or_trainer} onChange={e => setNewTraining({ ...newTraining, institute_or_trainer: e.target.value })} style={{ width: '100%', padding: '8px 10px', borderRadius: '4px', border: '1px solid var(--color-border)', fontSize: '12.5px', background: 'var(--color-surface)', color: 'var(--color-text)' }} />
                                            </div>
                                        </div>

                                        {/* Certificate Attachment */}
                                        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px', background: 'var(--color-surface)', padding: '10px 12px', borderRadius: '6px', border: '1px dashed var(--color-border)', marginBottom: '12px' }}>
                                            <input
                                                type="file"
                                                ref={trainingCertFileInputRef}
                                                style={{ display: 'none' }}
                                                accept=".pdf,.jpg,.jpeg,.jfif,.jpe,.jif,.pjpeg,.pjp,.png,.webp,.gif,.bmp,.dib,.tif,.tiff,.avif,.heic,.heif,.ico,.svg,.doc,.docx,.xls,.xlsx,.csv,.txt,image/*"
                                                onChange={e => {
                                                    if (e.target.files && e.target.files[0]) {
                                                        const file = e.target.files[0];
                                                        if (file.size > 15 * 1024 * 1024) {
                                                            alert('Selected certificate file exceeds 15MB limit.');
                                                            return;
                                                        }
                                                        setTrainingCertFile(file);
                                                    }
                                                }}
                                            />
                                            {!trainingCertFile ? (
                                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', flexWrap: 'wrap', gap: '8px' }}>
                                                    <span style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                                                        <i className="bx bx-paperclip" style={{ marginRight: '4px' }}></i> Optional: Attach Certificate Scan or Image
                                                    </span>
                                                    <button
                                                        type="button"
                                                        onClick={() => trainingCertFileInputRef.current?.click()}
                                                        style={{ padding: '5px 12px', background: 'var(--color-surface-secondary)', border: '1px solid var(--color-border)', borderRadius: '4px', fontSize: '11.5px', fontWeight: 600, cursor: 'pointer', color: 'var(--color-text)' }}
                                                    >
                                                        Attach Certificate
                                                    </button>
                                                </div>
                                            ) : (
                                                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', flexWrap: 'wrap', gap: '8px' }}>
                                                    <span style={{ fontSize: '12px', color: '#059669', fontWeight: 500, display: 'flex', alignItems: 'center', gap: '6px' }}>
                                                        <i className="bx bx-check-circle"></i> {trainingCertFile.name} ({(trainingCertFile.size / (1024 * 1024)).toFixed(2)} MB)
                                                    </span>
                                                    <button
                                                        type="button"
                                                        onClick={() => {
                                                            setTrainingCertFile(null);
                                                            if (trainingCertFileInputRef.current) trainingCertFileInputRef.current.value = '';
                                                        }}
                                                        style={{ padding: '3px 8px', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.25)', borderRadius: '4px', fontSize: '11px', color: '#ef4444', cursor: 'pointer' }}
                                                    >
                                                        Remove
                                                    </button>
                                                </div>
                                            )}
                                        </div>

                                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                                            <Button
                                                type="button"
                                                variant="primary"
                                                size="sm"
                                                onClick={handleAddTraining}
                                                disabled={isSubmittingTraining}
                                                loading={isSubmittingTraining}
                                                icon="bx-award"
                                            >
                                                Log Training Record
                                            </Button>
                                        </div>
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    {/* TAB 5: STATUTORY & INSURANCE */}
                    {activeModalTab === 'STATUTORY' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-building"></i> Statutory Registrations & Social Security
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
                                    <Input label="EOBI Registration Number" name="eobi_number" value={formData.eobi_number || ''} onChange={handleChange} placeholder="e.g. EOBI-12345678" />
                                    <Input label="SESSI / PESSI Registration Number" name="sessi_number" value={formData.sessi_number || ''} onChange={handleChange} placeholder="e.g. SESSI-87654321" />
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                                    <Input label="Group Insurance Policy Number" name="insurance_policy_number" value={formData.insurance_policy_number || ''} onChange={handleChange} placeholder="e.g. INS-POL-99221" />
                                    <Input label="NTN Number (National Tax)" name="ntn_number" value={formData.ntn_number || ''} onChange={handleChange} placeholder="e.g. 1234567-8" />
                                </div>
                            </div>
                        </div>
                    )}

                    {/* TAB 6: COMPENSATION */}
                    {activeModalTab === 'COMPENSATION' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                            <div className="modal-form-card">
                                <div className="modal-form-card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                    <span><i className="bx bx-money"></i> Salary Structure, Allowances &amp; Effective Date</span>
                                    {employee?.id && (
                                        <Button
                                            type="button"
                                            size="sm"
                                            variant="primary"
                                            loading={savingComp}
                                            onClick={async () => {
                                                if (!compData.effective_from) {
                                                    useToastStore.getState().error('Effective Date is required.');
                                                    return;
                                                }
                                                setSavingComp(true);
                                                try {
                                                    await apiClient.post(`/api/hrm/employees/${employee.id}/revise-salary/`, {
                                                        base_salary: Number(compData.base_salary || 0),
                                                        house_rent_allowance: Number(compData.house_rent_allowance || 0),
                                                        conveyance_allowance: Number(compData.conveyance_allowance || 0),
                                                        maintenance_allowance: Number(compData.maintenance_allowance || 0),
                                                        disturbance_allowance: Number(compData.disturbance_allowance || 0),
                                                        income_tax: Number(compData.income_tax || 0),
                                                        eobi_amount: Number(compData.eobi_amount || 0),
                                                        preferred_payment_mode: compData.preferred_payment_mode || '',
                                                        single_ot_rate: Number(compData.single_ot_rate || 0),
                                                        double_ot_rate: Number(compData.double_ot_rate || 0),
                                                        effective_date: compData.effective_from,
                                                        reason: 'Compensation updated via Compensation tab',
                                                    });
                                                    setCompDirty(false);
                                                    useToastStore.getState().success(`Compensation saved effective ${compData.effective_from}!`);
                                                    await fetchChildData(employee.id);
                                                    onSave();
                                                } catch (err: any) {
                                                    useToastStore.getState().error(err?.response?.data?.detail || 'Failed to update compensation.');
                                                } finally {
                                                    setSavingComp(false);
                                                }
                                            }}
                                        >
                                            Save / Update Compensation
                                        </Button>
                                    )}
                                </div>

                                <div style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(2, 132, 199, 0.08)', border: '1px solid rgba(2, 132, 199, 0.25)', fontSize: '12.5px', color: '#0369a1', marginBottom: '14px' }}>
                                    <strong>Effective Date Rule:</strong> Every salary start or revision requires an Effective Date. Per-day Staff Attendance &amp; Indirect Salary Sheet automatically prorate each day by the active compensation effective on that date.
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '14px', marginBottom: '14px' }}>
                                    <Input
                                        label="Basic Salary (PKR) *"
                                        type="number"
                                        value={compData.base_salary}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, base_salary: e.target.value }); }}
                                        placeholder="e.g. 55000"
                                    />
                                    <Input
                                        label="Effective Date *"
                                        type="date"
                                        required
                                        value={compData.effective_from}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, effective_from: e.target.value }); }}
                                    />
                                    <Input
                                        label="Mode of Payment (e.g. HBL / Chq / Cash)"
                                        value={compData.preferred_payment_mode}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, preferred_payment_mode: e.target.value }); }}
                                        placeholder="HBL / Chq / Cash"
                                    />
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: '14px', marginBottom: '14px' }}>
                                    <Input
                                        label="House Rent Allowance"
                                        type="number"
                                        value={compData.house_rent_allowance}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, house_rent_allowance: e.target.value }); }}
                                    />
                                    <Input
                                        label="Conveyance Allowance"
                                        type="number"
                                        value={compData.conveyance_allowance}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, conveyance_allowance: e.target.value }); }}
                                    />
                                    <Input
                                        label="Maintenance Allowance"
                                        type="number"
                                        value={compData.maintenance_allowance}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, maintenance_allowance: e.target.value }); }}
                                    />
                                    <Input
                                        label="Disturbance Allowance"
                                        type="number"
                                        value={compData.disturbance_allowance}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, disturbance_allowance: e.target.value }); }}
                                    />
                                </div>

                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr 1fr', gap: '14px', marginBottom: '14px' }}>
                                    <Input
                                        label="Income Tax (Monthly Ded.)"
                                        type="number"
                                        value={compData.income_tax}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, income_tax: e.target.value }); }}
                                    />
                                    <Input
                                        label="EOBI (Monthly Ded.)"
                                        type="number"
                                        value={compData.eobi_amount}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, eobi_amount: e.target.value }); }}
                                    />
                                    <Input
                                        label="Single OT Hourly Rate"
                                        type="number"
                                        value={compData.single_ot_rate}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, single_ot_rate: e.target.value }); }}
                                    />
                                    <Input
                                        label="Double OT Hourly Rate"
                                        type="number"
                                        value={compData.double_ot_rate}
                                        onChange={e => { setCompDirty(true); setCompData({ ...compData, double_ot_rate: e.target.value }); }}
                                    />
                                </div>

                                {(() => {
                                    const grossPkg =
                                        Number(compData.base_salary || 0) +
                                        Number(compData.house_rent_allowance || 0) +
                                        Number(compData.conveyance_allowance || 0) +
                                        Number(compData.maintenance_allowance || 0) +
                                        Number(compData.disturbance_allowance || 0);
                                    const stdDed = Number(compData.income_tax || 0) + Number(compData.eobi_amount || 0);
                                    return (
                                        <div style={{ display: 'flex', gap: '18px', flexWrap: 'wrap', padding: '10px 14px', borderRadius: '8px', background: 'var(--color-surface-secondary)', border: '1px solid var(--color-border)', fontSize: '13px' }}>
                                            <div>Gross Monthly Package: <strong>PKR {grossPkg.toLocaleString()}</strong></div>
                                            <div>Tax + EOBI: <strong style={{ color: '#dc2626' }}>PKR {stdDed.toLocaleString()}</strong></div>
                                            <div>Est. Monthly Net (Full Month): <strong style={{ color: '#059669' }}>PKR {(grossPkg - stdDed).toLocaleString()}</strong></div>
                                        </div>
                                    );
                                })()}
                            </div>

                            {salaryHistory.length > 0 && (
                                <div className="modal-form-card">
                                    <div className="modal-form-card-title">
                                        <i className="bx bx-history"></i> Effective Compensation History
                                    </div>
                                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px' }}>
                                        <thead>
                                            <tr style={{ background: 'var(--color-surface-secondary)', textAlign: 'left', borderBottom: '1px solid var(--color-border)' }}>
                                                <th style={{ padding: '6px 8px' }}>Effective From</th>
                                                <th style={{ padding: '6px 8px' }}>Effective To</th>
                                                <th style={{ padding: '6px 8px', textAlign: 'right' }}>Basic</th>
                                                <th style={{ padding: '6px 8px', textAlign: 'right' }}>Allowances</th>
                                                <th style={{ padding: '6px 8px', textAlign: 'right' }}>Tax + EOBI</th>
                                                <th style={{ padding: '6px 8px' }}>Mode</th>
                                                <th style={{ padding: '6px 8px' }}>Status</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {salaryHistory.map((h: any) => {
                                                const allow =
                                                    Number(h.house_rent_allowance || 0) +
                                                    Number(h.conveyance_allowance || 0) +
                                                    Number(h.maintenance_allowance || 0) +
                                                    Number(h.disturbance_allowance || 0);
                                                const taxEobi = Number(h.income_tax || 0) + Number(h.eobi_amount || 0);
                                                return (
                                                    <tr key={h.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                        <td style={{ padding: '6px 8px', fontWeight: 600 }}>{h.effective_from}</td>
                                                        <td style={{ padding: '6px 8px' }}>{h.effective_to || 'Current'}</td>
                                                        <td style={{ padding: '6px 8px', textAlign: 'right' }}>PKR {Number(h.base_salary || 0).toLocaleString()}</td>
                                                        <td style={{ padding: '6px 8px', textAlign: 'right' }}>PKR {allow.toLocaleString()}</td>
                                                        <td style={{ padding: '6px 8px', textAlign: 'right', color: '#dc2626' }}>PKR {taxEobi.toLocaleString()}</td>
                                                        <td style={{ padding: '6px 8px' }}>{h.preferred_payment_mode || '-'}</td>
                                                        <td style={{ padding: '6px 8px' }}>{h.status}</td>
                                                    </tr>
                                                );
                                            })}
                                        </tbody>
                                    </table>
                                </div>
                            )}
                        </div>
                    )}

                    {/* TAB 7: PAYMENT DETAILS (S-4G Finance Sync) */}
                    {activeModalTab === 'PAYMENT' && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '0' }}>
                            <div className="modal-form-card">
                                <div className="modal-form-card-title">
                                    <i className="bx bx-credit-card"></i> Disbursement Destination (S-4G Finance)
                                </div>
                                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
                                    <div className="form-field">
                                        <label className="form-label">Disbursement Mode</label>
                                        <select className="modal-select" name="payment_method" value={formData.payment_method || 'BANK_TRANSFER'} onChange={handleChange}>
                                            <option value="BANK_TRANSFER">Bank Transfer</option>
                                            <option value="WALLET">Mobile Wallet (Easypaisa / JazzCash)</option>
                                            <option value="CASH">Cash Counter / Field Disbursal</option>
                                            <option value="CHEQUE">Cheque</option>
                                        </select>
                                    </div>
                                    <Input label="Account Title" name="account_title" value={formData.account_title || ''} onChange={handleChange} placeholder="e.g. Saad Khan Jadoon" />
                                </div>

                                {formData.payment_method === 'BANK_TRANSFER' && (
                                    <>
                                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
                                            <Input label="Bank Name" name="bank_name" value={formData.bank_name || ''} onChange={handleChange} placeholder="e.g. Habib Bank Limited" />
                                            <Input label="Account Number" name="account_number" value={formData.account_number || ''} onChange={handleChange} placeholder="e.g. 01234567890123" />
                                        </div>
                                        <Input label="IBAN (24 Characters)" name="iban" value={formData.iban || ''} onChange={handleChange} placeholder="PK36HABB0000123456789012" />
                                    </>
                                )}

                                {formData.payment_method === 'WALLET' && (
                                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                                        <div className="form-field">
                                            <label className="form-label">Wallet Provider</label>
                                            <select className="modal-select" name="wallet_provider" value={formData.wallet_provider || 'JAZZCASH'} onChange={handleChange}>
                                                <option value="JAZZCASH">JazzCash</option>
                                                <option value="EASYPAISA">Easypaisa</option>
                                                <option value="NAYAPAY">NayaPay</option>
                                                <option value="SADAPAY">SadaPay</option>
                                                <option value="OTHER">Other Wallet</option>
                                            </select>
                                        </div>
                                        <Input label="Wallet Mobile Number" name="wallet_number" value={formData.wallet_number || ''} onChange={handleChange} placeholder="03XXXXXXXXX" />
                                    </div>
                                )}

                                {formData.payment_method === 'CASH' && (
                                    <div style={{ padding: '14px', background: 'rgba(245, 158, 11, 0.1)', borderRadius: '6px', fontSize: '13px', color: '#b45309', border: '1px solid rgba(245, 158, 11, 0.2)' }}>
                                        Salary disbursed directly via cash counter or field site supervisor with signed paper receipt.
                                    </div>
                                )}
                            </div>
                        </div>
                    )}

                    {/* TAB 8: DEPLOYMENT & SHIFT (Security Only) */}
                    {activeModalTab === 'DEPLOYMENT' && isSecurity && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
                            {/* Card 1: Authority & Restricted Policy Banner */}
                            <div style={{
                                padding: '14px 16px',
                                borderRadius: '8px',
                                background: formData.is_restricted ? '#fef2f2' : 'rgba(37, 99, 235, 0.04)',
                                border: formData.is_restricted ? '1.5px solid #f87171' : '1px solid var(--color-border)',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'space-between',
                                gap: '14px'
                            }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                                    <div style={{
                                        width: '40px',
                                        height: '40px',
                                        borderRadius: '8px',
                                        background: formData.is_restricted ? '#dc2626' : 'var(--color-primary)',
                                        color: '#ffffff',
                                        display: 'flex',
                                        alignItems: 'center',
                                        justifyContent: 'center',
                                        fontSize: '20px'
                                    }}>
                                        <i className={formData.is_restricted ? 'bx bx-lock-alt' : 'bx bx-shield-alt'}></i>
                                    </div>
                                    <div>
                                        <div style={{ fontWeight: 700, fontSize: '14px', color: formData.is_restricted ? '#991b1b' : 'var(--color-text)' }}>
                                            {formData.is_restricted ? '🔒 RESTRICTED WORKFORCE — EXCLUSIVE HR CONTROL' : '🔓 OPEN WORKFORCE DEPLOYMENT'}
                                        </div>
                                        <div style={{ fontSize: '11.5px', color: formData.is_restricted ? '#b91c1c' : 'var(--color-text-muted)', marginTop: '2px' }}>
                                            {formData.is_restricted
                                                ? 'This guard is restricted exclusively by HR. Operations and CRM operators are blocked from removing or reassigning them from their post.'
                                                : 'This guard is in the open pool. Operations and HR can both schedule and transfer them. Check "Restricted Guard" in General Details to lock.'
                                            }
                                        </div>
                                    </div>
                                </div>

                                {employee?.id && (
                                    <Button
                                        type="button"
                                        variant="primary"
                                        onClick={() => {
                                            setAssignSiteId('');
                                            setAssignPostId('');
                                            setAssignSalary('');
                                            setAssignStartDate(new Date().toISOString().split('T')[0]);
                                            setAssignNotes('');
                                            setIsAssignModalOpen(true);
                                        }}
                                        icon="bx-shield-plus"
                                    >
                                        Assign Guard to Location
                                    </Button>
                                )}
                            </div>

                            {/* Card 2: Active Deployments List */}
                            <div className="modal-form-card">
                                <div className="modal-form-card-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                        <i className="bx bx-map-pin"></i>
                                        <span>Current Active Site Deployments</span>
                                        <span style={{
                                            fontSize: '11px',
                                            padding: '2px 8px',
                                            borderRadius: '10px',
                                            background: activeDeployments.length > 0 ? 'rgba(16, 185, 129, 0.15)' : 'var(--color-surface-secondary)',
                                            color: activeDeployments.length > 0 ? '#10b981' : 'var(--color-text-muted)',
                                            fontWeight: 600
                                        }}>
                                            {activeDeployments.length} Active
                                        </span>
                                    </div>
                                    {employee?.id && (
                                        <button
                                            type="button"
                                            onClick={() => {
                                                setAssignSiteId('');
                                                setAssignPostId('');
                                                setAssignSalary('');
                                                setAssignStartDate(new Date().toISOString().split('T')[0]);
                                                setAssignNotes('');
                                                setIsAssignModalOpen(true);
                                            }}
                                            style={{
                                                background: 'none',
                                                border: 'none',
                                                color: 'var(--color-primary)',
                                                fontWeight: 600,
                                                fontSize: '12px',
                                                cursor: 'pointer',
                                                display: 'flex',
                                                alignItems: 'center',
                                                gap: '4px'
                                            }}
                                        >
                                            <i className="bx bx-plus"></i> Add Another Location
                                        </button>
                                    )}
                                </div>

                                {activeDeployments.length > 0 ? (
                                    <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                                        {activeDeployments.map((d: any) => (
                                            <div
                                                key={d.id}
                                                style={{
                                                    background: 'var(--color-surface)',
                                                    border: '1px solid var(--color-border)',
                                                    borderRadius: '8px',
                                                    padding: '14px 16px',
                                                    display: 'flex',
                                                    alignItems: 'center',
                                                    justifyContent: 'space-between',
                                                    gap: '16px',
                                                    flexWrap: 'wrap'
                                                }}
                                            >
                                                <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                                                    <div style={{
                                                        width: '38px',
                                                        height: '38px',
                                                        borderRadius: '6px',
                                                        background: 'rgba(16, 185, 129, 0.15)',
                                                        color: '#10b981',
                                                        display: 'flex',
                                                        alignItems: 'center',
                                                        justifyContent: 'center',
                                                        fontSize: '18px'
                                                    }}>
                                                        <i className="bx bx-check-shield"></i>
                                                    </div>
                                                    <div>
                                                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                                            <span style={{ fontWeight: 700, fontSize: '14px', color: 'var(--color-text)' }}>
                                                                {d.site_name}
                                                            </span>
                                                            <span style={{
                                                                fontSize: '10.5px',
                                                                padding: '1px 6px',
                                                                borderRadius: '4px',
                                                                fontWeight: 600,
                                                                background: 'rgba(16, 185, 129, 0.15)',
                                                                color: '#10b981'
                                                            }}>
                                                                ACTIVE
                                                            </span>
                                                        </div>
                                                        <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', marginTop: '2px' }}>
                                                            Client: <strong style={{ color: 'var(--color-text)' }}>{d.client_name || '—'}</strong> • Post: <strong style={{ color: 'var(--color-primary)' }}>{d.post_name || 'General Post'}</strong> • Desig: {d.designation_name || 'Security Guard'}
                                                        </div>
                                                    </div>
                                                </div>

                                                <div style={{ display: 'flex', alignItems: 'center', gap: '18px' }}>
                                                    <div style={{ textAlign: 'right' }}>
                                                        <div style={{ fontWeight: 700, fontSize: '14px', color: 'var(--color-primary)' }}>
                                                            {d.location_monthly_salary ? `PKR ${Number(d.location_monthly_salary).toLocaleString()}` : '—'}
                                                            <span style={{ fontSize: '11px', fontWeight: 400, color: 'var(--color-text-muted)' }}>/mo</span>
                                                        </div>
                                                        <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                                                            Since: {d.start_date || '—'}
                                                        </div>
                                                    </div>

                                                    <button
                                                        type="button"
                                                        onClick={() => handleRelieveDeployment(d.id, d.site_name)}
                                                        style={{
                                                            padding: '6px 12px',
                                                            borderRadius: '6px',
                                                            border: '1px solid #fca5a5',
                                                            background: '#fef2f2',
                                                            color: '#b91c1c',
                                                            fontSize: '12px',
                                                            fontWeight: 600,
                                                            cursor: 'pointer',
                                                            display: 'flex',
                                                            alignItems: 'center',
                                                            gap: '4px'
                                                        }}
                                                        title="Relieve guard from this location"
                                                    >
                                                        <i className="bx bx-log-out-circle"></i> Relieve from Site
                                                    </button>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                ) : (
                                    <div style={{ padding: '24px', background: 'var(--color-surface-secondary)', borderRadius: '6px', border: '1px dashed var(--color-border)', textAlign: 'center', color: 'var(--color-text-muted)', fontSize: '13px' }}>
                                        <i className="bx bx-info-circle" style={{ fontSize: '24px', color: 'var(--color-primary)', display: 'block', marginBottom: '8px' }}></i>
                                        No active deployment currently assigned. Click <strong>"Assign Guard to Location"</strong> above to deploy this guard.
                                    </div>
                                )}
                            </div>

                            {/* Card 3: Deployment History */}
                            {deploymentHistory.length > 0 && (
                                <div className="modal-form-card">
                                    <div className="modal-form-card-title">
                                        <i className="bx bx-history"></i> Deployment History
                                    </div>
                                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                                        <thead>
                                            <tr style={{ borderBottom: '1px solid var(--color-border)', textAlign: 'left', background: 'var(--color-surface-secondary)' }}>
                                                <th style={{ padding: '8px 12px' }}>Period</th>
                                                <th style={{ padding: '8px 12px' }}>Site</th>
                                                <th style={{ padding: '8px 12px' }}>Post</th>
                                                <th style={{ padding: '8px 12px' }}>Salary</th>
                                                <th style={{ padding: '8px 12px' }}>Relief Reason</th>
                                                <th style={{ padding: '8px 12px' }}>Status</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {deploymentHistory.map((d: any) => (
                                                <tr key={d.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                                                    <td style={{ padding: '8px 12px' }}>{d.start_date} {d.end_date ? `to ${d.end_date}` : ''}</td>
                                                    <td style={{ padding: '8px 12px', fontWeight: 600 }}>{d.site_name}</td>
                                                    <td style={{ padding: '8px 12px' }}>{d.post_name || '—'}</td>
                                                    <td style={{ padding: '8px 12px' }}>{d.location_monthly_salary ? `PKR ${Number(d.location_monthly_salary).toLocaleString()}` : '—'}</td>
                                                    <td style={{ padding: '8px 12px', color: 'var(--color-text-muted)' }}>{d.relief_reason || '—'}</td>
                                                    <td style={{ padding: '8px 12px' }}><span className="badge badge-secondary">{d.status}</span></td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            )}

                            {/* SUB-MODAL: HR ASSIGN GUARD TO LOCATION */}
                            {isAssignModalOpen && (
                                <Modal
                                    isOpen={isAssignModalOpen}
                                    onClose={() => setIsAssignModalOpen(false)}
                                    title={
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                                            <div style={{
                                                width: '34px',
                                                height: '34px',
                                                borderRadius: '8px',
                                                background: 'rgba(37, 99, 235, 0.1)',
                                                color: 'var(--color-primary)',
                                                display: 'flex',
                                                alignItems: 'center',
                                                justifyContent: 'center',
                                                fontSize: '18px'
                                            }}>
                                                <i className="bx bx-shield-plus"></i>
                                            </div>
                                            <div>
                                                <div style={{ fontSize: '15.5px', fontWeight: 700, color: 'var(--color-text)' }}>
                                                    Assign Guard to Location & Position — HR Deployment
                                                </div>
                                                <div style={{ fontSize: '11.5px', color: 'var(--color-text-muted)' }}>
                                                    Select operational location and specific post requirement for this guard
                                                </div>
                                            </div>
                                        </div>
                                    }
                                    width="650px"
                                >
                                    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                                        {/* Guard Summary Banner */}
                                        <div style={{
                                            padding: '10px 14px',
                                            borderRadius: '6px',
                                            background: 'var(--color-surface-secondary)',
                                            border: '1px solid var(--color-border)',
                                            display: 'flex',
                                            alignItems: 'center',
                                            justifyContent: 'space-between'
                                        }}>
                                            <div>
                                                <div style={{ fontWeight: 700, fontSize: '13.5px' }}>
                                                    {formData.first_name || employee?.full_name || 'Guard'}
                                                </div>
                                                <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                                                    Code: {formData.employee_code || employee?.employee_code || '—'} • CNIC: {formData.cnic_number || '—'}
                                                </div>
                                            </div>
                                            {formData.is_restricted && (
                                                <span style={{
                                                    display: 'inline-flex',
                                                    alignItems: 'center',
                                                    gap: '3px',
                                                    padding: '2px 8px',
                                                    borderRadius: '4px',
                                                    fontSize: '11px',
                                                    fontWeight: 700,
                                                    background: '#fef2f2',
                                                    color: '#b91c1c',
                                                    border: '1px solid #fca5a5'
                                                }}>
                                                    🔒 Restricted Guard
                                                </span>
                                            )}
                                        </div>

                                        {/* Step 1: Select Operational Location */}
                                        <div>
                                            <label className="form-label" style={{ fontWeight: 600, fontSize: '12.5px' }}>
                                                Operational Location / Site <span style={{ color: 'var(--color-danger)' }}>*</span>
                                            </label>
                                            <select
                                                value={assignSiteId}
                                                onChange={(e) => {
                                                    const sId = e.target.value;
                                                    setAssignSiteId(sId);
                                                    const siteObj = operationalSites.find(s => s.id === sId);
                                                    const firstPost = siteObj?.posts?.[0];
                                                    if (firstPost) {
                                                        setAssignPostId(firstPost.id);
                                                        setAssignSalary(String(firstPost.monthly_pay_rate || ''));
                                                    } else {
                                                        setAssignPostId('');
                                                        setAssignSalary('');
                                                    }
                                                }}
                                                className="input-base"
                                            >
                                                <option value="">Select Operational Location</option>
                                                {operationalSites.map(s => (
                                                    <option key={s.id} value={s.id}>
                                                        {s.name} — {s.client_name} ({s.posts?.length || 0} posts)
                                                    </option>
                                                ))}
                                            </select>
                                        </div>

                                        {/* Step 2: Location Requirements & Posts List */}
                                        {assignSiteId && (
                                            <div>
                                                <label className="form-label" style={{ fontWeight: 600, fontSize: '12.5px', marginBottom: '6px' }}>
                                                    Select Post / Position Requirement
                                                </label>
                                                {(!operationalSites.find(s => s.id === assignSiteId)?.posts || operationalSites.find(s => s.id === assignSiteId)!.posts.length === 0) ? (
                                                    <div style={{ padding: '12px', background: 'var(--color-surface-secondary)', borderRadius: '6px', fontSize: '12px', color: 'var(--color-text-muted)' }}>
                                                        No explicit posts defined for this site. A general deployment will be created.
                                                    </div>
                                                ) : (
                                                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', maxHeight: '180px', overflowY: 'auto' }}>
                                                        {operationalSites.find(s => s.id === assignSiteId)!.posts.map((p: any) => {
                                                            const isSelected = assignPostId === p.id;
                                                            return (
                                                                <div
                                                                    key={p.id}
                                                                    onClick={() => {
                                                                        setAssignPostId(p.id);
                                                                        setAssignSalary(String(p.monthly_pay_rate || ''));
                                                                    }}
                                                                    style={{
                                                                        display: 'flex',
                                                                        justifyContent: 'space-between',
                                                                        alignItems: 'center',
                                                                        padding: '8px 12px',
                                                                        borderRadius: '6px',
                                                                        border: isSelected ? '1.5px solid var(--color-primary)' : '1px solid var(--color-border)',
                                                                        background: isSelected ? 'rgba(59, 130, 246, 0.08)' : 'var(--color-surface)',
                                                                        cursor: 'pointer'
                                                                    }}
                                                                >
                                                                    <div>
                                                                        <div style={{ fontWeight: isSelected ? 700 : 600, fontSize: '13px' }}>
                                                                            {p.post_name}
                                                                        </div>
                                                                        <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                                                                            Required: <strong>{p.designation_name}</strong> • Headcount: {p.required_headcount}
                                                                        </div>
                                                                    </div>
                                                                    <div style={{ textAlign: 'right' }}>
                                                                        <div style={{ fontWeight: 700, fontSize: '13px', color: 'var(--color-primary)' }}>
                                                                            PKR {Number(p.monthly_pay_rate).toLocaleString()}
                                                                            <span style={{ fontSize: '10px', color: 'var(--color-text-muted)', fontWeight: 400 }}> /mo</span>
                                                                        </div>
                                                                        {isSelected && (
                                                                            <span style={{ fontSize: '10px', color: '#10b981', fontWeight: 600 }}>✓ Selected</span>
                                                                        )}
                                                                    </div>
                                                                </div>
                                                            );
                                                        })}
                                                    </div>
                                                )}
                                            </div>
                                        )}

                                        {/* Step 3: Dates & Financials */}
                                        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                                            <div>
                                                <label className="form-label" style={{ fontWeight: 600, fontSize: '12.5px' }}>
                                                    Effective Start Date <span style={{ color: 'var(--color-danger)' }}>*</span>
                                                </label>
                                                <input
                                                    type="date"
                                                    value={assignStartDate}
                                                    onChange={e => setAssignStartDate(e.target.value)}
                                                    className="input-base"
                                                />
                                            </div>
                                            <div>
                                                <label className="form-label" style={{ fontWeight: 600, fontSize: '12.5px' }}>
                                                    Monthly Salary Rate (PKR)
                                                </label>
                                                <input
                                                    type="number"
                                                    value={assignSalary}
                                                    onChange={e => setAssignSalary(e.target.value)}
                                                    placeholder="e.g. 45000"
                                                    className="input-base"
                                                />
                                            </div>
                                        </div>

                                        <div>
                                            <label className="form-label" style={{ fontWeight: 600, fontSize: '12.5px' }}>
                                                Notes / Remarks (Optional)
                                            </label>
                                            <input
                                                type="text"
                                                value={assignNotes}
                                                onChange={e => setAssignNotes(e.target.value)}
                                                placeholder="e.g. Direct HR assignment"
                                                className="input-base"
                                            />
                                        </div>

                                        {/* Actions */}
                                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '8px' }}>
                                            <Button type="button" variant="secondary" onClick={() => setIsAssignModalOpen(false)}>
                                                Cancel
                                            </Button>
                                            <Button
                                                type="button"
                                                variant="primary"
                                                onClick={handleAssignDeployment}
                                                loading={isAssigning}
                                                disabled={isAssigning || !assignSiteId}
                                                icon="bx-shield-plus"
                                            >
                                                Confirm & Deploy Guard
                                            </Button>
                                        </div>
                                    </div>
                                </Modal>
                            )}
                        </div>
                    )}
                </form>

                    {/* TAB 9: LIFECYCLE & HISTORY */}
                    {activeModalTab === 'LIFECYCLE' && employee && (
                        <div className="modal-form-card">
                            <EmployeeLifecycleWorkspace
                                employee={employee}
                                designations={designations}
                                departments={departments}
                                isSecurity={isSecurity}
                                onRefresh={() => {
                                    if (employee?.id) fetchChildData(employee.id);
                                    onSave();
                                }}
                            />
                        </div>
                    )}

                {/* Pinned Modal Form Footer */}
                <div style={{ 
                    display: 'flex', 
                    justifyContent: 'space-between', 
                    alignItems: 'center', 
                    marginTop: '16px', 
                    paddingTop: '16px', 
                    borderTop: '1px solid var(--color-border)' 
                }}>
                    <div style={{ fontSize: '12px', color: 'var(--color-text-muted)' }}>
                        {activeModalTab === 'LIFECYCLE'
                            ? 'Lifecycle Management: Select and execute career actions from the workspace above.'
                            : '* Fields marked with red asterisk are required.'
                        }
                    </div>
                    <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                        {employee?.id && (
                            <Button
                                type="button"
                                variant="secondary"
                                onClick={() => setIsProfilePrintOpen(true)}
                                title="Open A4 printable PDF profile with photo and uploaded documents"
                            >
                                <i className="bx bxs-file-pdf"></i> Print Profile (PDF)
                            </Button>
                        )}
                        <Button type="button" variant="secondary" onClick={onClose}>
                            <i className="bx bx-x"></i> Close
                        </Button>
                        {activeModalTab !== 'LIFECYCLE' && (
                            <Button type="submit" form="employee-master-form" variant="primary" loading={loading}>
                                <i className="bx bx-save"></i> {isSecurity ? 'Save Workforce Record' : 'Save Employee Details'}
                            </Button>
                        )}
                    </div>
                </div>
            </div>

            {employee && isProfilePrintOpen && (
                <EmployeeProfilePrintModal
                    isOpen={isProfilePrintOpen}
                    onClose={() => setIsProfilePrintOpen(false)}
                    employee={employee}
                    formData={formData}
                    photoPreview={photoPreview}
                    designations={designations}
                    departments={departments}
                    documents={documentsList}
                    trainings={trainingsList}
                    references={referencesList}
                    nextOfKin={nextOfKinList}
                    activeDeployments={activeDeployments}
                    deploymentHistory={deploymentHistory}
                    isSecurity={isSecurity}
                />
            )}
        </Modal>
    );
};
