import React, { useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { apiClient } from '../api';
import { useAppStore } from '../../../stores/appStore';
import type {
    Department,
    Designation,
    Employee,
    EmployeeDocument,
    EmployeeNextOfKin,
    EmployeeReference,
    EmployeeTraining,
} from '../types';

interface CompanyBranding {
    company_name: string;
    logo_url: string;
    address: string;
    phone: string;
    email: string;
    website: string;
    ntn?: string;
    strn?: string;
}

export interface EmployeeProfilePrintModalProps {
    isOpen: boolean;
    onClose: () => void;
    employee: Employee;
    formData: Partial<Employee>;
    photoPreview: string | null;
    designations: Designation[];
    departments: Department[];
    documents: EmployeeDocument[];
    trainings: EmployeeTraining[];
    references: EmployeeReference[];
    nextOfKin: EmployeeNextOfKin[];
    activeDeployments: any[];
    deploymentHistory: any[];
    isSecurity: boolean;
}

interface AttachmentEntry {
    key: string;
    annexLabel: string;
    category: 'DOCUMENT' | 'CERTIFICATE';
    title: string;
    referenceNumber: string;
    status: string;
    dateLabel: string;
    verifiedBy: string;
    notes: string;
    url: string;
    fileName: string;
    isImage: boolean;
    isPdf: boolean;
}

const CITY_LABELS: Record<string, string> = {
    KHI: 'Karachi (KHI)',
    LHR: 'Lahore (LHR)',
    ISB: 'Islamabad (ISB)',
    RAW: 'Rawalpindi (RAW)',
    MUL: 'Multan (MUL)',
    FSD: 'Faisalabad (FSD)',
    PEW: 'Peshawar (PEW)',
    QTA: 'Quetta (QTA)',
};

const STATUS_STYLE_MAP: Record<string, { bg: string; color: string; border: string; label: string }> = {
    ACTIVE: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', label: 'ACTIVE' },
    VERIFIED: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', label: 'VERIFIED' },
    COMPLETED: { bg: '#ecfdf5', color: '#047857', border: '#a7f3d0', label: 'COMPLETED' },
    UPLOADED: { bg: '#eff6ff', color: '#1d4ed8', border: '#bfdbfe', label: 'UPLOADED' },
    PENDING: { bg: '#fffbeb', color: '#b45309', border: '#fde68a', label: 'PENDING' },
    IN_PROGRESS: { bg: '#eff6ff', color: '#1d4ed8', border: '#bfdbfe', label: 'IN PROGRESS' },
    SCHEDULED: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', label: 'SCHEDULED' },
    OSL: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'OSL' },
    OSL_CONFIRMED: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'OSL CONFIRMED' },
    SUSPENDED: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'SUSPENDED' },
    TERMINATED: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'TERMINATED' },
    RESIGNED: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', label: 'RESIGNED' },
    DISCHARGED: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', label: 'DISCHARGED' },
    REJECTED: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'REJECTED' },
    EXPIRED: { bg: '#fef2f2', color: '#b91c1c', border: '#fecaca', label: 'EXPIRED' },
    INACTIVE: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', label: 'INACTIVE' },
};

const normalizeHrmMediaUrl = (rawUrl: string): string =>
    rawUrl
        .replace('/media/hrm/employee_documents/', '/api/hrm/employee_documents/')
        .replace('/media/hrm/training_certificates/', '/api/hrm/training_certificates/')
        .replace('/media/hrm/employee_photos/', '/api/hrm/employee_photos/');

const getFileUrl = (filePath: string | null | undefined): string | null => {
    if (!filePath || filePath === 'null' || filePath === 'undefined' || filePath === 'None' || filePath === '1') {
        return null;
    }
    if (
        filePath.startsWith('http://') ||
        filePath.startsWith('https://') ||
        filePath.startsWith('blob:') ||
        filePath.startsWith('data:')
    ) {
        return normalizeHrmMediaUrl(filePath);
    }
    if (filePath.startsWith('/')) return normalizeHrmMediaUrl(filePath);
    return normalizeHrmMediaUrl(`/media/${filePath}`);
};

const getFileName = (url: string): string => {
    try {
        const clean = url.split('?')[0].split('#')[0];
        const parts = clean.split('/');
        return decodeURIComponent(parts[parts.length - 1] || 'document');
    } catch {
        return 'document';
    }
};

const IMAGE_EXT_REGEX = /\.(jpg|jpeg|jfif|jpe|jif|pjpeg|pjp|png|webp|gif|bmp|dib|tif|tiff|avif|heic|heif|ico|svg)$/i;

const IMAGE_MIME_BY_EXT: Record<string, string> = {
    jpg: 'image/jpeg',
    jpeg: 'image/jpeg',
    jfif: 'image/jpeg',
    jpe: 'image/jpeg',
    jif: 'image/jpeg',
    pjpeg: 'image/jpeg',
    pjp: 'image/jpeg',
    png: 'image/png',
    webp: 'image/webp',
    gif: 'image/gif',
    bmp: 'image/bmp',
    dib: 'image/bmp',
    tif: 'image/tiff',
    tiff: 'image/tiff',
    avif: 'image/avif',
    heic: 'image/heic',
    heif: 'image/heif',
    ico: 'image/x-icon',
    svg: 'image/svg+xml',
};

const getImageMimeFromUrl = (url: string): string => {
    const clean = url.split('?')[0].split('#')[0].toLowerCase();
    const match = clean.match(/\.([a-z0-9]+)$/);
    return (match && IMAGE_MIME_BY_EXT[match[1]]) || 'image/jpeg';
};

const isImageUrl = (url: string): boolean => {
    const clean = url.split('?')[0].split('#')[0].toLowerCase();
    return IMAGE_EXT_REGEX.test(clean) || url.startsWith('data:image/');
};

const isPdfUrl = (url: string): boolean => {
    const clean = url.split('?')[0].split('#')[0].toLowerCase();
    return /\.pdf$/i.test(clean) || url.startsWith('data:application/pdf');
};

const formatDisplayDate = (val?: string | null): string => {
    if (!val) return '—';
    const raw = String(val).slice(0, 10);
    const parts = raw.split('-');
    if (parts.length !== 3) return raw;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const mIdx = Number(parts[1]) - 1;
    if (mIdx < 0 || mIdx > 11) return raw;
    return `${parts[2]} ${months[mIdx]} ${parts[0]}`;
};

const computeAge = (dob?: string | null): string | null => {
    if (!dob) return null;
    const d = new Date(dob);
    if (Number.isNaN(d.getTime())) return null;
    const now = new Date();
    let age = now.getFullYear() - d.getFullYear();
    const m = now.getMonth() - d.getMonth();
    if (m < 0 || (m === 0 && now.getDate() < d.getDate())) age -= 1;
    return age >= 0 && age < 120 ? `${age} yrs` : null;
};

const toAnnexLetter = (index: number): string => {
    let n = index;
    let out = '';
    while (n >= 0) {
        out = String.fromCharCode((n % 26) + 65) + out;
        n = Math.floor(n / 26) - 1;
    }
    return `ANNEX ${out}`;
};

const StatusPill: React.FC<{ value?: string | null; overrideLabel?: string }> = ({ value, overrideLabel }) => {
    const key = String(value || 'PENDING').toUpperCase();
    const style = STATUS_STYLE_MAP[key] || { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1', label: key.replace(/_/g, ' ') };
    return (
        <span
            style={{
                display: 'inline-block',
                padding: '2px 8px',
                borderRadius: '999px',
                fontSize: '9.5px',
                fontWeight: 700,
                letterSpacing: '0.35px',
                background: style.bg,
                color: style.color,
                border: `1px solid ${style.border}`,
                textTransform: 'uppercase',
                whiteSpace: 'nowrap',
            }}
        >
            {overrideLabel || style.label}
        </span>
    );
};

const AnnexImage: React.FC<{ url: string; alt: string }> = ({ url, alt }) => {
    const [mode, setMode] = useState<'direct' | 'alt_url' | 'blob' | 'failed'>('direct');
    const [blobUrl, setBlobUrl] = useState<string | null>(null);

    const altUrl = useMemo(() => {
        if (url.includes('/api/hrm/')) return url.replace('/api/hrm/', '/media/hrm/');
        if (url.includes('/media/hrm/')) return url.replace('/media/hrm/', '/api/hrm/');
        return url;
    }, [url]);

    useEffect(() => {
        setMode('direct');
        setBlobUrl(null);
    }, [url]);

    useEffect(() => {
        if (mode !== 'blob') return;
        let active = true;
        let createdUrl: string | null = null;
        const mime = getImageMimeFromUrl(url);

        apiClient
            .get(url, { responseType: 'blob' })
            .then((res) => {
                if (!active) return;
                const serverType = String((res.data as Blob)?.type || '').toLowerCase();
                const finalType = serverType && serverType.startsWith('image/') ? serverType : mime;
                const typedBlob = new Blob([res.data], { type: finalType });
                createdUrl = window.URL.createObjectURL(typedBlob);
                setBlobUrl(createdUrl);
            })
            .catch(() => {
                if (active) setMode('failed');
            });

        return () => {
            active = false;
            if (createdUrl) {
                window.URL.revokeObjectURL(createdUrl);
            }
        };
    }, [mode, url]);

    if (mode === 'failed') {
        const extLabel = (url.split('?')[0].split('#')[0].split('.').pop() || 'file').toUpperCase();
        return (
            <div style={{ padding: '32px', textAlign: 'center', color: '#64748b', fontSize: '12px', border: '1px dashed #cbd5e1', borderRadius: '6px' }}>
                Preview not natively supported for <strong>.{extLabel.toLowerCase()}</strong> in this browser.{' '}
                <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: '#0f4c81', fontWeight: 600 }}>
                    Open Original File
                </a>
                <div style={{ marginTop: '6px', fontSize: '11px', color: '#94a3b8' }}>
                    Click <strong>Download Full PDF</strong> above to embed server-supported image scans directly inside the PDF.
                </div>
            </div>
        );
    }

    if (mode === 'blob' && !blobUrl) {
        return (
            <div style={{ padding: '28px', textAlign: 'center', color: '#64748b', fontSize: '12px' }}>
                Loading image scan...
            </div>
        );
    }

    const src = mode === 'blob' && blobUrl ? blobUrl : mode === 'alt_url' ? altUrl : url;

    return (
        <img
            src={src}
            alt={alt}
            onError={() => {
                if (mode === 'direct' && altUrl !== url) {
                    setMode('alt_url');
                } else if (mode === 'direct' || mode === 'alt_url') {
                    setMode('blob');
                } else {
                    setMode('failed');
                }
            }}
            style={{
                maxWidth: '100%',
                maxHeight: '215mm',
                width: 'auto',
                height: 'auto',
                objectFit: 'contain',
                display: 'block',
                margin: '0 auto',
                borderRadius: '4px',
            }}
        />
    );
};

const InlinePdfFrame: React.FC<{ url: string; title: string }> = ({ url, title }) => {
    const [blobUrl, setBlobUrl] = useState<string | null>(null);
    const [loading, setLoading] = useState(true);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
        let active = true;
        let createdUrl: string | null = null;
        setLoading(true);
        setFailed(false);

        apiClient
            .get(url, { responseType: 'blob' })
            .then((res) => {
                if (!active) return;
                const pdfBlob = new Blob([res.data], { type: 'application/pdf' });
                createdUrl = window.URL.createObjectURL(pdfBlob);
                setBlobUrl(createdUrl);
            })
            .catch(() => {
                if (!active) return;
                setBlobUrl(null);
                setFailed(true);
            })
            .finally(() => {
                if (active) setLoading(false);
            });

        return () => {
            active = false;
            if (createdUrl) {
                window.URL.revokeObjectURL(createdUrl);
            }
        };
    }, [url]);

    if (loading) {
        return (
            <div style={{ height: '235mm', display: 'flex', alignItems: 'center', justifyContent: 'center', border: '1px solid #cbd5e1', borderRadius: '4px', background: '#f8fafc', color: '#475569', fontSize: '12px' }}>
                Loading PDF preview...
            </div>
        );
    }

    if (failed && !blobUrl) {
        return (
            <div style={{ padding: '32px', textAlign: 'center', color: '#64748b', fontSize: '12px', border: '1px dashed #cbd5e1', borderRadius: '4px', background: '#f8fafc' }}>
                Unable to render inline PDF preview.{' '}
                <a href={url} target="_blank" rel="noopener noreferrer" style={{ color: '#0f4c81', fontWeight: 700 }}>
                    Open PDF ↗
                </a>
            </div>
        );
    }

    return (
        <iframe
            src={blobUrl || url}
            title={title}
            style={{
                width: '100%',
                height: '235mm',
                border: '1px solid #cbd5e1',
                borderRadius: '4px',
                background: '#f8fafc',
            }}
        />
    );
};

export const EmployeeProfilePrintModal: React.FC<EmployeeProfilePrintModalProps> = ({
    isOpen,
    onClose,
    employee,
    formData,
    photoPreview,
    designations,
    departments,
    documents,
    trainings,
    references,
    nextOfKin,
    activeDeployments,
    deploymentHistory,
    isSecurity,
}) => {
    const storeCompany = useAppStore((s) => s.company);
    const [branding, setBranding] = useState<CompanyBranding>({
        company_name: storeCompany?.name || 'Security Services',
        logo_url: '',
        address: '',
        phone: '',
        email: '',
        website: '',
        ntn: '',
        strn: '',
    });

    // Print options — tuned for clean client sharing by default
    const [clientSafeMode, setClientSafeMode] = useState(true);
    const [includePhoto, setIncludePhoto] = useState(true);
    const [includeDeployments, setIncludeDeployments] = useState(isSecurity);
    const [includeDocuments, setIncludeDocuments] = useState(true);
    const [includeReferences, setIncludeReferences] = useState(false);
    const [includeNextOfKin, setIncludeNextOfKin] = useState(false);

    const [photoFallback, setPhotoFallback] = useState(false);
    const [photoFailed, setPhotoFailed] = useState(false);
    const [downloadingPdf, setDownloadingPdf] = useState(false);

    useEffect(() => {
        if (!isOpen) return;
        setPhotoFallback(false);
        setPhotoFailed(false);
        setIncludeDeployments(isSecurity);
        document.body.classList.add('emp-profile-printing');

        apiClient
            .get(`/api/hrm/employees/${employee.id}/profile-branding/`)
            .then((res) => {
                if (res.data && typeof res.data === 'object') {
                    setBranding({
                        company_name: res.data.company_name || storeCompany?.name || 'Security Services',
                        logo_url: res.data.logo_url || '',
                        address: res.data.address || '',
                        phone: res.data.phone || '',
                        email: res.data.email || '',
                        website: res.data.website || '',
                        ntn: res.data.ntn || '',
                        strn: res.data.strn || '',
                    });
                }
            })
            .catch(() => {
                setBranding((prev) => ({
                    ...prev,
                    company_name: storeCompany?.name || prev.company_name,
                }));
            });

        return () => {
            document.body.classList.remove('emp-profile-printing');
        };
    }, [isOpen, employee.id, isSecurity, storeCompany?.name]);

    const resolvedPhotoUrl = useMemo(() => {
        const raw = photoPreview || getFileUrl(employee.photograph);
        if (!raw) return null;
        if (photoFallback && raw.includes('/media/hrm/employee_photos/')) {
            return raw.replace('/media/hrm/employee_photos/', '/api/hrm/employee_photos/');
        }
        return raw;
    }, [photoPreview, employee.photograph, photoFallback]);

    const merged = useMemo(() => ({ ...employee, ...formData }), [employee, formData]);

    const fullName = (merged.full_name || `${merged.first_name || ''} ${merged.last_name || ''}`).trim() || '—';
    const officialCode = (merged.previous_employee_code || merged.display_code || merged.employee_code || '—').trim();
    const designationName =
        designations.find((d) => String(d.id) === String(merged.designation))?.name ||
        merged.designation_name ||
        (isSecurity ? 'Security Guard' : 'Employee');
    const departmentName =
        departments.find((d) => String(d.id) === String(merged.department))?.name ||
        merged.department_name ||
        (isSecurity ? 'Security Operations' : '—');
    const cityLabel = CITY_LABELS[String(merged.city || '').toUpperCase()] || merged.city || '—';
    const bgLabel = String(merged.background_type || '').toUpperCase() === 'EX_ARMY' ? 'Ex-Army' : 'Civil';
    const clsLabel = merged.classification === 'INDIRECT' ? 'Indirect Staff' : 'Direct Field Guard';
    const ageLabel = computeAge(merged.date_of_birth);
    const joinDate = merged.hire_date || merged.joining_date || '';

    const cnicStatus = useMemo(() => {
        if (!merged.cnic_expiry_date) return null;
        const exp = new Date(merged.cnic_expiry_date);
        if (Number.isNaN(exp.getTime())) return null;
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        exp.setHours(0, 0, 0, 0);
        const days = Math.ceil((exp.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
        if (days < 0) return { label: 'CNIC Expired', bg: '#fef2f2', color: '#b91c1c', border: '#fecaca' };
        if (days <= 183) return { label: `CNIC Expiring (${days}d)`, bg: '#fffbeb', color: '#b45309', border: '#fde68a' };
        return { label: 'CNIC Valid', bg: '#ecfdf5', color: '#047857', border: '#a7f3d0' };
    }, [merged.cnic_expiry_date]);

    // Combine uploaded documents + training certificates into ordered Annex list
    const attachments = useMemo<AttachmentEntry[]>(() => {
        const list: AttachmentEntry[] = [];
        let idx = 0;

        documents.forEach((doc) => {
            const url = getFileUrl(doc.file);
            if (!url) return;
            list.push({
                key: `doc-${doc.id}`,
                annexLabel: toAnnexLetter(idx++),
                category: 'DOCUMENT',
                title: doc.document_type_display || String(doc.document_type || 'Document').replace(/_/g, ' '),
                referenceNumber: doc.document_number || '',
                status: doc.verification_status || 'UPLOADED',
                dateLabel: doc.issue_date ? formatDisplayDate(doc.issue_date) : (doc.expiry_date ? `Exp: ${formatDisplayDate(doc.expiry_date)}` : ''),
                verifiedBy: doc.verified_by_name || '',
                notes: doc.notes || '',
                url,
                fileName: getFileName(url),
                isImage: isImageUrl(url),
                isPdf: isPdfUrl(url),
            });
        });

        trainings.forEach((tr) => {
            const url = getFileUrl(tr.certificate);
            if (!url) return;
            list.push({
                key: `tr-${tr.id}`,
                annexLabel: toAnnexLetter(idx++),
                category: 'CERTIFICATE',
                title: `Training Certificate — ${tr.training_type}`,
                referenceNumber: tr.institute_or_trainer || '',
                status: tr.status || 'COMPLETED',
                dateLabel: tr.training_date ? formatDisplayDate(tr.training_date) : '',
                verifiedBy: '',
                notes: tr.notes || '',
                url,
                fileName: getFileName(url),
                isImage: isImageUrl(url),
                isPdf: isPdfUrl(url),
            });
        });

        return list;
    }, [documents, trainings]);

    const imageAttachments = useMemo(() => attachments.filter((a) => a.isImage), [attachments]);
    const nonImageAttachments = useMemo(() => attachments.filter((a) => !a.isImage), [attachments]);

    const completedTrainings = trainings.filter((t) => t.status === 'COMPLETED').length;
    const generatedDate = new Date().toLocaleDateString('en-GB', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
    });

    const companyInitials = (branding.company_name || 'SC')
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((w) => w[0]?.toUpperCase() || '')
        .join('');

    const handlePrint = () => {
        window.print();
    };

    const handleDownloadMergedPdf = async () => {
        setDownloadingPdf(true);
        try {
            const res = await apiClient.get(`/api/hrm/employees/${employee.id}/profile-pdf/`, {
                params: {
                    client_safe: clientSafeMode ? '1' : '0',
                    include_photo: includePhoto ? '1' : '0',
                    include_deployments: includeDeployments ? '1' : '0',
                    include_documents: includeDocuments ? '1' : '0',
                    include_references: includeReferences ? '1' : '0',
                    include_next_of_kin: includeNextOfKin ? '1' : '0',
                    download: '1',
                },
                responseType: 'blob',
                timeout: 120000,
            });
            const blob = new Blob([res.data], { type: 'application/pdf' });
            const url = window.URL.createObjectURL(blob);
            const cleanSlug = `${officialCode}_${fullName}`.replace(/[^A-Za-z0-9_-]+/g, '_').replace(/^_+|_+$/g, '') || 'employee';
            const a = document.createElement('a');
            a.href = url;
            a.download = `Profile_${cleanSlug}.pdf`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(() => window.URL.revokeObjectURL(url), 10000);
        } catch (err: any) {
            let msg = 'Failed to generate complete merged PDF.';
            if (err?.response?.data instanceof Blob) {
                try {
                    const txt = await err.response.data.text();
                    const parsed = JSON.parse(txt);
                    if (parsed?.error) msg = parsed.error;
                } catch {
                    // keep default
                }
            } else if (err?.response?.data?.error || err?.message) {
                msg = err?.response?.data?.error || err.message;
            }
            alert(msg);
        } finally {
            setDownloadingPdf(false);
        }
    };

    if (!isOpen) return null;

    const currentDep = activeDeployments[0] || null;
    const recentHistory = deploymentHistory.slice(0, 6);
    const hasVerifiedPolice = documents.some(
        (d) => d.document_type === 'POLICE_VERIFICATION' && d.verification_status === 'VERIFIED'
    );
    const hasVerifiedCro = documents.some(
        (d) => d.document_type === 'CRO' && d.verification_status === 'VERIFIED'
    );

    const profileRows: Array<{ label: string; value: string; span?: number }> = [
        { label: 'Full Name', value: fullName },
        { label: "Father's Name", value: merged.father_name || '—' },
        { label: isSecurity ? 'Guard / OSS Code' : 'Employee Code', value: officialCode },
        { label: 'Designation / Rank', value: designationName },
        { label: 'CNIC Number', value: merged.cnic_number || '—' },
        {
            label: 'CNIC Validity',
            value:
                merged.cnic_issue_date || merged.cnic_expiry_date
                    ? `${merged.cnic_issue_date ? formatDisplayDate(merged.cnic_issue_date) : '—'} to ${merged.cnic_expiry_date ? formatDisplayDate(merged.cnic_expiry_date) : '—'}`
                    : '—',
        },
        {
            label: 'Date of Birth',
            value: merged.date_of_birth
                ? `${formatDisplayDate(merged.date_of_birth)}${ageLabel ? ` (${ageLabel})` : ''}`
                : '—',
        },
        { label: 'Gender / Marital Status', value: `${merged.gender || 'MALE'} • ${merged.marital_status || 'SINGLE'}` },
        { label: 'Contact Number', value: merged.phone || merged.telephone_number || '—' },
        { label: 'Date of Joining', value: joinDate ? formatDisplayDate(joinDate) : '—' },
        { label: 'Station / City', value: cityLabel },
        { label: 'Category', value: isSecurity ? `${bgLabel} (${clsLabel})` : clsLabel },
        ...(merged.confirmation_date
            ? [{ label: 'Confirmation Date', value: formatDisplayDate(merged.confirmation_date) }]
            : []),
        ...(merged.education ? [{ label: 'Education', value: String(merged.education) }] : []),
        ...(merged.place_of_birth ? [{ label: 'Place of Birth', value: String(merged.place_of_birth) }] : []),
        ...(!clientSafeMode
            ? [
                  { label: 'Internal System ID', value: merged.employee_code || '—' },
                  { label: 'Department', value: departmentName },
                  { label: 'Email Address', value: merged.email || '—' },
                  { label: 'Secondary Phone', value: merged.telephone_number || '—' },
                  ...(merged.caste ? [{ label: 'Caste', value: String(merged.caste) }] : []),
                  ...(merged.ntn_number ? [{ label: 'NTN #', value: String(merged.ntn_number) }] : []),
                  ...(merged.eobi_number ? [{ label: 'EOBI #', value: String(merged.eobi_number) }] : []),
                  ...(merged.sessi_number ? [{ label: 'SESSI #', value: String(merged.sessi_number) }] : []),
                  ...(merged.insurance_policy_number ? [{ label: 'Insurance Policy #', value: String(merged.insurance_policy_number) }] : []),
              ]
            : []),
        ...(merged.current_address
            ? [{ label: 'Current Residential Address', value: String(merged.current_address), span: 2 }]
            : []),
        ...(merged.permanent_address && merged.permanent_address !== merged.current_address
            ? [{ label: 'Permanent Address', value: String(merged.permanent_address), span: 2 }]
            : []),
    ];

    const renderLetterhead = (subtitle?: string, compact = false) => (
        <div
            style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '16px',
                paddingBottom: compact ? '8px' : '12px',
                marginBottom: compact ? '12px' : '16px',
                borderBottom: compact ? '1.5px solid #0f2a4a' : '2.5px solid #0f2a4a',
            }}
        >
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                {branding.logo_url ? (
                    <img
                        src={branding.logo_url}
                        alt={branding.company_name}
                        style={{
                            maxHeight: compact ? '38px' : '56px',
                            maxWidth: compact ? '90px' : '120px',
                            objectFit: 'contain',
                        }}
                    />
                ) : (
                    <div
                        style={{
                            width: compact ? '38px' : '52px',
                            height: compact ? '38px' : '52px',
                            borderRadius: '8px',
                            background: 'linear-gradient(135deg, #0f2a4a 0%, #1d4e89 100%)',
                            color: '#ffffff',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            fontWeight: 800,
                            fontSize: compact ? '14px' : '18px',
                            letterSpacing: '0.5px',
                            flexShrink: 0,
                        }}
                    >
                        {companyInitials || 'SS'}
                    </div>
                )}
                <div>
                    <div style={{ fontSize: compact ? '14px' : '18px', fontWeight: 800, color: '#0f2a4a', letterSpacing: '0.2px', lineHeight: 1.15 }}>
                        {branding.company_name}
                    </div>
                    {!compact && (branding.address || branding.phone || branding.email || branding.website) && (
                        <div style={{ fontSize: '9.5px', color: '#475569', marginTop: '3px', lineHeight: 1.35, maxWidth: '340px' }}>
                            {branding.address && <div>{branding.address}</div>}
                            <div>
                                {[
                                    branding.phone ? `Tel: ${branding.phone}` : '',
                                    branding.email || '',
                                    branding.website || '',
                                ]
                                    .filter(Boolean)
                                    .join('  •  ')}
                            </div>
                        </div>
                    )}
                </div>
            </div>

            <div style={{ textAlign: 'right' }}>
                <div
                    style={{
                        display: 'inline-block',
                        padding: compact ? '3px 9px' : '4px 12px',
                        borderRadius: '4px',
                        background: '#0f2a4a',
                        color: '#ffffff',
                        fontSize: compact ? '9.5px' : '10.5px',
                        fontWeight: 700,
                        letterSpacing: '0.9px',
                        textTransform: 'uppercase',
                    }}
                >
                    {subtitle || (isSecurity ? 'Security Personnel Profile' : 'Employee Profile')}
                </div>
                <div style={{ fontSize: '9.5px', color: '#475569', marginTop: '4px' }}>
                    Code: <strong style={{ color: '#0f172a' }}>{officialCode}</strong> &nbsp;|&nbsp; Date: <strong style={{ color: '#0f172a' }}>{generatedDate}</strong>
                </div>
            </div>
        </div>
    );

    const sectionTitleStyle: React.CSSProperties = {
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '5px 10px',
        background: '#f1f5f9',
        borderLeft: '3.5px solid #0f2a4a',
        borderTop: '1px solid #e2e8f0',
        borderRight: '1px solid #e2e8f0',
        borderBottom: '1px solid #cbd5e1',
        color: '#0f2a4a',
        fontSize: '10.5px',
        fontWeight: 800,
        letterSpacing: '0.6px',
        textTransform: 'uppercase',
        marginBottom: '8px',
    };

    const content = (
        <div className="emp-profile-print-portal">
            <style>{`
                .emp-profile-print-overlay {
                    position: fixed;
                    inset: 0;
                    z-index: 10050;
                    background: rgba(15, 23, 42, 0.78);
                    backdrop-filter: blur(4px);
                    display: flex;
                    flex-direction: column;
                }
                .emp-profile-toolbar {
                    background: #0f172a;
                    color: #f8fafc;
                    padding: 10px 18px;
                    display: flex;
                    align-items: center;
                    justify-content: space-between;
                    gap: 12px;
                    flex-wrap: wrap;
                    border-bottom: 1px solid #1e293b;
                    flex-shrink: 0;
                }
                .emp-profile-scroll {
                    flex: 1;
                    overflow-y: auto;
                    padding: 20px 16px 40px 16px;
                    background: #334155;
                }
                .emp-profile-sheet {
                    width: 210mm;
                    min-height: 297mm;
                    margin: 0 auto 18px auto;
                    background: #ffffff;
                    color: #0f172a;
                    padding: 12mm 13mm;
                    box-sizing: border-box;
                    box-shadow: 0 18px 42px rgba(15, 23, 42, 0.45);
                    border-radius: 2px;
                    font-family: 'Segoe UI', 'Inter', Arial, Helvetica, sans-serif;
                    font-size: 11px;
                    line-height: 1.4;
                    display: flex;
                    flex-direction: column;
                }
                .emp-profile-annex-sheet {
                    page-break-before: always;
                    break-before: page;
                }
                .emp-profile-avoid-break {
                    break-inside: avoid;
                    page-break-inside: avoid;
                }
                .emp-profile-table {
                    width: 100%;
                    border-collapse: collapse;
                    font-size: 10px;
                }
                .emp-profile-table th {
                    background: #f8fafc;
                    color: #334155;
                    font-weight: 700;
                    text-align: left;
                    padding: 6px 8px;
                    border: 1px solid #cbd5e1;
                    font-size: 9.5px;
                    text-transform: uppercase;
                    letter-spacing: 0.3px;
                }
                .emp-profile-table td {
                    padding: 5.5px 8px;
                    border: 1px solid #e2e8f0;
                    color: #0f172a;
                    vertical-align: top;
                }
                @media print {
                    @page {
                        size: A4 portrait;
                        margin: 0;
                    }
                    html, body {
                        margin: 0 !important;
                        padding: 0 !important;
                        background: #ffffff !important;
                        overflow: visible !important;
                        height: auto !important;
                        -webkit-print-color-adjust: exact !important;
                        print-color-adjust: exact !important;
                    }
                    body.emp-profile-printing > *:not(.emp-profile-print-portal) {
                        display: none !important;
                    }
                    .emp-profile-print-overlay {
                        position: static !important;
                        inset: auto !important;
                        background: #ffffff !important;
                        backdrop-filter: none !important;
                        display: block !important;
                    }
                    .emp-profile-toolbar,
                    .emp-no-print {
                        display: none !important;
                    }
                    .emp-profile-scroll {
                        overflow: visible !important;
                        padding: 0 !important;
                        background: #ffffff !important;
                    }
                    .emp-profile-sheet {
                        width: 210mm !important;
                        min-height: 296mm !important;
                        margin: 0 !important;
                        padding: 11mm 12mm !important;
                        box-shadow: none !important;
                        border-radius: 0 !important;
                    }
                    .emp-profile-annex-sheet {
                        page-break-before: always !important;
                        break-before: page !important;
                    }
                }
            `}</style>

            <div className="emp-profile-print-overlay">
                {/* Screen-only Toolbar */}
                <div className="emp-profile-toolbar">
                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                        <div
                            style={{
                                width: '34px',
                                height: '34px',
                                borderRadius: '8px',
                                background: '#2563eb',
                                display: 'flex',
                                alignItems: 'center',
                                justifyContent: 'center',
                                fontSize: '18px',
                            }}
                        >
                            <i className="bx bxs-file-pdf"></i>
                        </div>
                        <div>
                            <div style={{ fontSize: '14px', fontWeight: 700, lineHeight: 1.2 }}>
                                Employee Profile PDF — {fullName} ({officialCode})
                            </div>
                            <div style={{ fontSize: '11px', color: '#94a3b8' }}>
                                A4 client-ready profile sheet • {attachments.length} uploaded document{attachments.length === 1 ? '' : 's'} ({imageAttachments.length} image annex{imageAttachments.length === 1 ? '' : 'es'})
                            </div>
                        </div>
                    </div>

                    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap', fontSize: '11.5px' }}>
                        {[
                            { label: 'Client-Safe', checked: clientSafeMode, set: setClientSafeMode, title: 'Hide internal HR IDs, statutory policy numbers, and private fields' },
                            { label: 'Photo', checked: includePhoto, set: setIncludePhoto },
                            ...(isSecurity ? [{ label: 'Deployments', checked: includeDeployments, set: setIncludeDeployments }] : []),
                            { label: `Documents (${attachments.length})`, checked: includeDocuments, set: setIncludeDocuments },
                            { label: `References (${references.length})`, checked: includeReferences, set: setIncludeReferences },
                            { label: `Next of Kin (${nextOfKin.length})`, checked: includeNextOfKin, set: setIncludeNextOfKin },
                        ].map((opt) => (
                            <label
                                key={opt.label}
                                title={(opt as any).title || ''}
                                style={{
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: '5px',
                                    padding: '4px 9px',
                                    borderRadius: '6px',
                                    border: `1px solid ${opt.checked ? '#3b82f6' : '#334155'}`,
                                    background: opt.checked ? 'rgba(59, 130, 246, 0.2)' : '#1e293b',
                                    color: opt.checked ? '#e0f2fe' : '#cbd5e1',
                                    cursor: 'pointer',
                                    userSelect: 'none',
                                    fontWeight: 600,
                                }}
                            >
                                <input
                                    type="checkbox"
                                    checked={opt.checked}
                                    onChange={(e) => opt.set(e.target.checked)}
                                    style={{ accentColor: '#3b82f6', cursor: 'pointer' }}
                                />
                                <span>{opt.label}</span>
                            </label>
                        ))}

                        <button
                            type="button"
                            disabled={downloadingPdf}
                            onClick={handleDownloadMergedPdf}
                            title="Download a single multi-page A4 PDF including the profile, photo, image scans, AND all pages of every uploaded PDF document"
                            style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '6px',
                                padding: '7px 14px',
                                borderRadius: '6px',
                                border: 'none',
                                background: downloadingPdf ? '#64748b' : '#2563eb',
                                color: '#ffffff',
                                fontWeight: 700,
                                fontSize: '12.5px',
                                cursor: downloadingPdf ? 'wait' : 'pointer',
                            }}
                        >
                            <i className={downloadingPdf ? 'bx bx-loader-alt bx-spin' : 'bx bxs-download'} style={{ fontSize: '16px' }}></i>
                            {downloadingPdf ? 'Generating PDF...' : 'Download Full PDF'}
                        </button>
                        <button
                            type="button"
                            onClick={handlePrint}
                            title="Browser print preview (use Download Full PDF to merge multi-page uploaded PDF documents)"
                            style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '6px',
                                padding: '7px 12px',
                                borderRadius: '6px',
                                border: 'none',
                                background: '#16a34a',
                                color: '#ffffff',
                                fontWeight: 700,
                                fontSize: '12.5px',
                                cursor: 'pointer',
                            }}
                        >
                            <i className="bx bx-printer" style={{ fontSize: '16px' }}></i>
                            Print
                        </button>
                        <button
                            type="button"
                            onClick={onClose}
                            style={{
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '7px 12px',
                                borderRadius: '6px',
                                border: '1px solid #475569',
                                background: '#1e293b',
                                color: '#f8fafc',
                                fontWeight: 600,
                                fontSize: '12px',
                                cursor: 'pointer',
                            }}
                        >
                            <i className="bx bx-x" style={{ fontSize: '16px' }}></i>
                            Close
                        </button>
                    </div>
                </div>

                {/* Printable A4 Sheet Container */}
                <div className="emp-profile-scroll">
                    {/* PAGE 1: EXECUTIVE PROFILE DOSSIER */}
                    <div className="emp-profile-sheet">
                        {renderLetterhead()}

                        {/* Hero Identity Banner */}
                        <div
                            className="emp-profile-avoid-break"
                            style={{
                                display: 'flex',
                                gap: '16px',
                                alignItems: 'stretch',
                                padding: '12px 14px',
                                marginBottom: '14px',
                                background: 'linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%)',
                                border: '1px solid #cbd5e1',
                                borderRadius: '8px',
                            }}
                        >
                            {includePhoto && (
                                <div
                                    style={{
                                        width: '32mm',
                                        height: '39mm',
                                        borderRadius: '6px',
                                        overflow: 'hidden',
                                        border: '2px solid #0f2a4a',
                                        background: '#e2e8f0',
                                        flexShrink: 0,
                                        display: 'flex',
                                        alignItems: 'center',
                                        justifyContent: 'center',
                                    }}
                                >
                                    {resolvedPhotoUrl && !photoFailed ? (
                                        <img
                                            src={resolvedPhotoUrl}
                                            alt={fullName}
                                            onError={() => {
                                                if (!photoFallback && resolvedPhotoUrl.includes('/media/hrm/employee_photos/')) {
                                                    setPhotoFallback(true);
                                                } else {
                                                    setPhotoFailed(true);
                                                }
                                            }}
                                            style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }}
                                        />
                                    ) : (
                                        <div style={{ textAlign: 'center', color: '#64748b' }}>
                                            <i className="bx bx-user" style={{ fontSize: '42px', display: 'block' }}></i>
                                            <span style={{ fontSize: '9px', fontWeight: 600 }}>NO PHOTO</span>
                                        </div>
                                    )}
                                </div>
                            )}

                            <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
                                <div>
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                                        <div>
                                            <div style={{ fontSize: '19px', fontWeight: 800, color: '#0f2a4a', lineHeight: 1.15 }}>
                                                {fullName}
                                            </div>
                                            {merged.father_name && (
                                                <div style={{ fontSize: '11px', color: '#475569', marginTop: '2px' }}>
                                                    S/O {merged.father_name}
                                                </div>
                                            )}
                                        </div>
                                        <div style={{ textAlign: 'right' }}>
                                            <div style={{ fontSize: '9px', color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 700 }}>
                                                {isSecurity ? 'Guard ID / Code' : 'Employee ID'}
                                            </div>
                                            <div style={{ fontSize: '15px', fontWeight: 800, color: '#0f2a4a', fontVariantNumeric: 'tabular-nums' }}>
                                                {officialCode}
                                            </div>
                                        </div>
                                    </div>

                                    <div style={{ fontSize: '12px', fontWeight: 700, color: '#1e3a8a', marginTop: '6px' }}>
                                        {designationName}
                                        {isSecurity && <span style={{ color: '#64748b', fontWeight: 600 }}> &nbsp;•&nbsp; {bgLabel}</span>}
                                        {cityLabel !== '—' && <span style={{ color: '#64748b', fontWeight: 600 }}> &nbsp;•&nbsp; {cityLabel}</span>}
                                    </div>
                                </div>

                                {/* Compact Trust / Compliance Badges */}
                                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
                                    <StatusPill value={merged.employment_status} />
                                    {cnicStatus && (
                                        <span
                                            style={{
                                                display: 'inline-block',
                                                padding: '2px 8px',
                                                borderRadius: '999px',
                                                fontSize: '9.5px',
                                                fontWeight: 700,
                                                background: cnicStatus.bg,
                                                color: cnicStatus.color,
                                                border: `1px solid ${cnicStatus.border}`,
                                                textTransform: 'uppercase',
                                            }}
                                        >
                                            {cnicStatus.label}
                                        </span>
                                    )}
                                    {hasVerifiedPolice && (
                                        <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '9.5px', fontWeight: 700, background: '#ecfdf5', color: '#047857', border: '1px solid #a7f3d0', textTransform: 'uppercase' }}>
                                            ✓ Police Verified
                                        </span>
                                    )}
                                    {hasVerifiedCro && (
                                        <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '9.5px', fontWeight: 700, background: '#ecfdf5', color: '#047857', border: '1px solid #a7f3d0', textTransform: 'uppercase' }}>
                                            ✓ CRO Cleared
                                        </span>
                                    )}
                                    {merged.is_guard_apsa_verified && (
                                        <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '9.5px', fontWeight: 700, background: '#eff6ff', color: '#1d4ed8', border: '1px solid #bfdbfe', textTransform: 'uppercase' }}>
                                            ✓ APSA Verified
                                        </span>
                                    )}
                                    {merged.is_guard_vaccine && (
                                        <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '9.5px', fontWeight: 700, background: '#f0fdfa', color: '#0f766e', border: '1px solid #99f6e4', textTransform: 'uppercase' }}>
                                            ✓ Vaccinated
                                        </span>
                                    )}
                                    {completedTrainings > 0 && (
                                        <span style={{ padding: '2px 8px', borderRadius: '999px', fontSize: '9.5px', fontWeight: 700, background: '#eef2ff', color: '#3730a3', border: '1px solid #c7d2fe', textTransform: 'uppercase' }}>
                                            ✓ {completedTrainings} Training{completedTrainings === 1 ? '' : 's'}
                                        </span>
                                    )}
                                </div>

                                {isSecurity && includeDeployments && currentDep && (
                                    <div style={{ marginTop: '8px', paddingTop: '6px', borderTop: '1px dashed #cbd5e1', fontSize: '10px', color: '#334155' }}>
                                        <strong>Current Assignment:</strong>{' '}
                                        {currentDep.site_name || '—'}
                                        {(currentDep.client_name || currentDep.crm_entity_name) ? ` (${currentDep.client_name || currentDep.crm_entity_name})` : ''}
                                        {currentDep.post_name ? ` — ${currentDep.post_name}` : ''}
                                        {currentDep.start_date ? ` • Since ${formatDisplayDate(currentDep.start_date)}` : ''}
                                    </div>
                                )}
                            </div>
                        </div>

                        {/* Section 1: Essential Personal & Identity Details */}
                        <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                            <div style={sectionTitleStyle}>
                                <span>1. Personal &amp; Identification Summary</span>
                                <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>
                                    {clientSafeMode ? 'Client Share Profile' : 'Internal HR Dossier'}
                                </span>
                            </div>
                            <div
                                style={{
                                    display: 'grid',
                                    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
                                    border: '1px solid #cbd5e1',
                                    borderRadius: '4px',
                                    overflow: 'hidden',
                                }}
                            >
                                {profileRows.map((row, rIdx) => (
                                    <div
                                        key={`${row.label}-${rIdx}`}
                                        style={{
                                            gridColumn: row.span === 2 ? 'span 2' : 'span 1',
                                            display: 'flex',
                                            borderBottom: '1px solid #e2e8f0',
                                            borderRight: row.span === 2 ? 'none' : '1px solid #e2e8f0',
                                            fontSize: '10px',
                                        }}
                                    >
                                        <div
                                            style={{
                                                width: row.span === 2 ? '21%' : '42%',
                                                padding: '5px 8px',
                                                background: '#f8fafc',
                                                color: '#475569',
                                                fontWeight: 600,
                                                flexShrink: 0,
                                            }}
                                        >
                                            {row.label}
                                        </div>
                                        <div style={{ flex: 1, padding: '5px 8px', color: '#0f172a', fontWeight: 600, wordBreak: 'break-word' }}>
                                            {row.value}
                                        </div>
                                    </div>
                                ))}
                            </div>
                        </div>

                        {/* Section 2: Deployment Summary (Security only) */}
                        {isSecurity && includeDeployments && (activeDeployments.length > 0 || recentHistory.length > 0) && (
                            <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                                <div style={sectionTitleStyle}>
                                    <span>2. Deployment &amp; Duty Assignment Record</span>
                                    <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>
                                        {activeDeployments.length} Active • {deploymentHistory.length} Total
                                    </span>
                                </div>
                                <table className="emp-profile-table">
                                    <thead>
                                        <tr>
                                            <th style={{ width: '28%' }}>Client</th>
                                            <th style={{ width: '26%' }}>Site / Location</th>
                                            <th style={{ width: '20%' }}>Post / Position</th>
                                            <th style={{ width: '16%' }}>Period</th>
                                            <th style={{ width: '10%', textAlign: 'center' }}>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {(recentHistory.length > 0 ? recentHistory : activeDeployments).map((dep: any, idx: number) => (
                                            <tr key={dep.id || idx}>
                                                <td style={{ fontWeight: 600 }}>{dep.client_name || dep.crm_entity_name || '—'}</td>
                                                <td>{dep.site_name || '—'}</td>
                                                <td>{dep.post_name || dep.designation_name || '—'}</td>
                                                <td style={{ fontSize: '9.5px' }}>
                                                    {formatDisplayDate(dep.start_date)} → {dep.end_date ? formatDisplayDate(dep.end_date) : 'Present'}
                                                </td>
                                                <td style={{ textAlign: 'center' }}>
                                                    <StatusPill value={dep.status || 'ACTIVE'} />
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        {/* Section 3: Verification Documents Checklist */}
                        <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                            <div style={sectionTitleStyle}>
                                <span>{isSecurity && includeDeployments ? '3' : '2'}. Verification &amp; Credentials Checklist</span>
                                <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>
                                    {documents.length} Record{documents.length === 1 ? '' : 's'}
                                </span>
                            </div>
                            {documents.length === 0 ? (
                                <div style={{ padding: '10px 12px', border: '1px dashed #cbd5e1', borderRadius: '4px', fontSize: '10px', color: '#64748b' }}>
                                    No verification documents uploaded yet.
                                </div>
                            ) : (
                                <table className="emp-profile-table">
                                    <thead>
                                        <tr>
                                            <th style={{ width: '32%' }}>Document Type</th>
                                            <th style={{ width: '18%' }}>Ref / Number</th>
                                            <th style={{ width: '15%' }}>Status</th>
                                            <th style={{ width: '17%' }}>Verified By</th>
                                            <th style={{ width: '18%' }}>Attachment</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {documents.map((doc) => {
                                            const att = attachments.find((a) => a.key === `doc-${doc.id}`);
                                            return (
                                                <tr key={doc.id}>
                                                    <td style={{ fontWeight: 600 }}>
                                                        {doc.document_type_display || String(doc.document_type || '').replace(/_/g, ' ')}
                                                    </td>
                                                    <td>{doc.document_number || '—'}</td>
                                                    <td>
                                                        <StatusPill value={doc.verification_status} />
                                                    </td>
                                                    <td>{doc.verified_by_name || '—'}</td>
                                                    <td>
                                                        {att ? (
                                                            <span style={{ fontWeight: 700, color: '#0f4c81', fontSize: '9.5px' }}>
                                                                {att.annexLabel} ({att.isImage ? 'Image' : att.isPdf ? 'PDF' : 'File'})
                                                            </span>
                                                        ) : (
                                                            <span style={{ color: '#94a3b8', fontSize: '9.5px' }}>Not attached</span>
                                                        )}
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            )}
                        </div>

                        {/* Section 4: Training & Certifications */}
                        {trainings.length > 0 && (
                            <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                                <div style={sectionTitleStyle}>
                                    <span>{isSecurity && includeDeployments ? '4' : '3'}. Training &amp; Certifications</span>
                                    <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>
                                        {trainings.length} Record{trainings.length === 1 ? '' : 's'}
                                    </span>
                                </div>
                                <table className="emp-profile-table">
                                    <thead>
                                        <tr>
                                            <th style={{ width: '36%' }}>Course / Training</th>
                                            <th style={{ width: '16%' }}>Date</th>
                                            <th style={{ width: '24%' }}>Institute / Trainer</th>
                                            <th style={{ width: '12%', textAlign: 'center' }}>Status</th>
                                            <th style={{ width: '12%' }}>Certificate</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {trainings.map((tr) => {
                                            const att = attachments.find((a) => a.key === `tr-${tr.id}`);
                                            return (
                                                <tr key={tr.id}>
                                                    <td style={{ fontWeight: 600 }}>{tr.training_type}</td>
                                                    <td>{formatDisplayDate(tr.training_date)}</td>
                                                    <td>{tr.institute_or_trainer || '—'}</td>
                                                    <td style={{ textAlign: 'center' }}>
                                                        <StatusPill value={tr.status} />
                                                    </td>
                                                    <td>
                                                        {att ? (
                                                            <span style={{ fontWeight: 700, color: '#0f4c81', fontSize: '9.5px' }}>
                                                                {att.annexLabel}
                                                            </span>
                                                        ) : (
                                                            <span style={{ color: '#94a3b8', fontSize: '9.5px' }}>—</span>
                                                        )}
                                                    </td>
                                                </tr>
                                            );
                                        })}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        {/* Optional Section: References */}
                        {includeReferences && references.length > 0 && (
                            <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                                <div style={sectionTitleStyle}>
                                    <span>Personal References &amp; Vetting</span>
                                    <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>{references.length}</span>
                                </div>
                                <table className="emp-profile-table">
                                    <thead>
                                        <tr>
                                            <th style={{ width: '24%' }}>Name</th>
                                            <th style={{ width: '16%' }}>Relation</th>
                                            <th style={{ width: '16%' }}>Contact</th>
                                            <th style={{ width: '32%' }}>Address / Remarks</th>
                                            <th style={{ width: '12%', textAlign: 'center' }}>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {references.map((r) => (
                                            <tr key={r.id}>
                                                <td style={{ fontWeight: 600 }}>{r.name}</td>
                                                <td>{r.relationship || '—'}</td>
                                                <td>{r.contact_number || '—'}</td>
                                                <td>{[r.address, r.remarks].filter(Boolean).join(' • ') || '—'}</td>
                                                <td style={{ textAlign: 'center' }}>
                                                    <StatusPill value={r.is_verified ? 'VERIFIED' : 'PENDING'} />
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        {/* Optional Section: Next of Kin */}
                        {includeNextOfKin && nextOfKin.length > 0 && (
                            <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                                <div style={sectionTitleStyle}>
                                    <span>Next of Kin / Emergency Contact</span>
                                    <span style={{ fontWeight: 600, fontSize: '9px', color: '#64748b' }}>{nextOfKin.length}</span>
                                </div>
                                <table className="emp-profile-table">
                                    <thead>
                                        <tr>
                                            <th style={{ width: '28%' }}>Name</th>
                                            <th style={{ width: '18%' }}>Relationship</th>
                                            <th style={{ width: '20%' }}>Contact</th>
                                            <th style={{ width: '22%' }}>CNIC</th>
                                            <th style={{ width: '12%', textAlign: 'center' }}>Priority</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {nextOfKin.map((k) => (
                                            <tr key={k.id}>
                                                <td style={{ fontWeight: 600 }}>{k.name}</td>
                                                <td>{k.relationship || '—'}</td>
                                                <td>{k.contact_number || '—'}</td>
                                                <td>{k.cnic_number || '—'}</td>
                                                <td style={{ textAlign: 'center' }}>
                                                    {k.is_primary ? (
                                                        <StatusPill value="VERIFIED" overrideLabel="Primary" />
                                                    ) : (
                                                        <span style={{ fontSize: '9.5px', color: '#64748b' }}>Secondary</span>
                                                    )}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        {/* Non-image (PDF/DOC) Attachments Preview & Index */}
                        {includeDocuments && nonImageAttachments.length > 0 && (
                            <div className="emp-profile-avoid-break" style={{ marginBottom: '13px' }}>
                                <div style={sectionTitleStyle}>
                                    <span>Attached PDF / Document Files ({nonImageAttachments.length})</span>
                                    <span style={{ fontWeight: 600, fontSize: '9px', color: '#0f4c81' }}>
                                        Merged into Full PDF Download
                                    </span>
                                </div>
                                <div style={{ border: '1px solid #cbd5e1', borderRadius: '4px', padding: '8px 10px', background: '#f8fafc', fontSize: '9.5px' }}>
                                    {nonImageAttachments.map((att) => (
                                        <div
                                            key={att.key}
                                            style={{
                                                display: 'flex',
                                                justifyContent: 'space-between',
                                                alignItems: 'center',
                                                gap: '8px',
                                                padding: '4px 0',
                                                borderBottom: '1px dashed #e2e8f0',
                                            }}
                                        >
                                            <div>
                                                <strong style={{ color: '#0f2a4a' }}>{att.annexLabel}:</strong>{' '}
                                                <strong>{att.title}</strong>
                                                {att.referenceNumber ? ` (Ref: ${att.referenceNumber})` : ''}
                                                <span style={{ color: '#64748b' }}> — {att.fileName}</span>
                                            </div>
                                            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                                <StatusPill value={att.status} />
                                                <a
                                                    href={att.url}
                                                    target="_blank"
                                                    rel="noopener noreferrer"
                                                    className="emp-no-print"
                                                    style={{ color: '#0f4c81', fontWeight: 700, textDecoration: 'none', whiteSpace: 'nowrap' }}
                                                >
                                                    Open File ↗
                                                </a>
                                            </div>
                                        </div>
                                    ))}
                                    <div style={{ marginTop: '5px', fontSize: '9px', color: '#0f4c81', fontWeight: 600 }}>
                                        Click <strong>Download Full PDF</strong> above to get a single multi-page PDF with ALL pages of every uploaded PDF document and image scan merged inside.
                                    </div>
                                </div>
                            </div>
                        )}

                        {/* Spacer to push Sign-off cleanly to bottom of A4 Page 1 */}
                        <div style={{ flex: 1 }} />

                        {/* Official Sign-Off Footer */}
                        <div className="emp-profile-avoid-break" style={{ marginTop: '14px', paddingTop: '10px' }}>
                            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '20px', marginBottom: '12px' }}>
                                {['Prepared By (HR Dept)', 'Verified By (Operations)', 'Authorized Signatory'].map((label) => (
                                    <div key={label} style={{ textAlign: 'center' }}>
                                        <div style={{ height: '30px', borderBottom: '1.2px solid #0f2a4a', marginBottom: '4px' }} />
                                        <div style={{ fontSize: '9.5px', fontWeight: 700, color: '#334155', textTransform: 'uppercase', letterSpacing: '0.3px' }}>
                                            {label}
                                        </div>
                                    </div>
                                ))}
                            </div>
                            <div
                                style={{
                                    borderTop: '1px solid #cbd5e1',
                                    paddingTop: '6px',
                                    display: 'flex',
                                    justifyContent: 'space-between',
                                    alignItems: 'center',
                                    fontSize: '8.5px',
                                    color: '#64748b',
                                }}
                            >
                                <span>
                                    CONFIDENTIAL — Official Personnel Profile issued by {branding.company_name}. Valid solely for authorized client verification.
                                </span>
                                <span style={{ fontWeight: 700, color: '#334155' }}>
                                    Page 1 {includeDocuments && imageAttachments.length > 0 ? `of ${1 + imageAttachments.length}` : ''}
                                </span>
                            </div>
                        </div>
                    </div>

                    {/* INLINE PDF ANNEX PREVIEW PAGES (Screen preview; full pages merged in Download Full PDF) */}
                    {includeDocuments &&
                        nonImageAttachments
                            .filter((att) => att.isPdf)
                            .map((att) => (
                                <div key={`pdf-prev-${att.key}`} className="emp-profile-sheet emp-profile-annex-sheet emp-no-print">
                                    {renderLetterhead(`${att.annexLabel} • ${att.title} (PDF Preview)`, true)}
                                    <div
                                        style={{
                                            display: 'flex',
                                            justifyContent: 'space-between',
                                            alignItems: 'center',
                                            flexWrap: 'wrap',
                                            gap: '8px',
                                            padding: '7px 10px',
                                            marginBottom: '10px',
                                            background: '#eff6ff',
                                            border: '1px solid #bfdbfe',
                                            borderRadius: '4px',
                                            fontSize: '10px',
                                        }}
                                    >
                                        <div>
                                            <strong style={{ color: '#0f2a4a' }}>{att.title}</strong>
                                            <span style={{ color: '#475569' }}> — {att.fileName}</span>
                                        </div>
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                                            <StatusPill value={att.status} />
                                            <a
                                                href={att.url}
                                                target="_blank"
                                                rel="noopener noreferrer"
                                                style={{ color: '#1d4ed8', fontWeight: 700, textDecoration: 'none' }}
                                            >
                                                Open PDF ↗
                                            </a>
                                        </div>
                                    </div>
                                    <InlinePdfFrame url={att.url} title={`${att.annexLabel} - ${att.title}`} />
                                    <div style={{ marginTop: '6px', fontSize: '9px', color: '#475569', textAlign: 'center' }}>
                                        Preview of uploaded PDF. Use <strong>Download Full PDF</strong> in the top toolbar to export a single PDF with <strong>all pages</strong> merged together.
                                    </div>
                                </div>
                            ))}

                    {/* ANNEX PAGES: Full-Page Uploaded Image Documents & Training Certificates */}
                    {includeDocuments &&
                        imageAttachments.map((att, idx) => (
                            <div key={att.key} className="emp-profile-sheet emp-profile-annex-sheet">
                                {renderLetterhead(`${att.annexLabel} • ${att.title}`, true)}

                                <div
                                    style={{
                                        display: 'flex',
                                        justifyContent: 'space-between',
                                        alignItems: 'center',
                                        flexWrap: 'wrap',
                                        gap: '8px',
                                        padding: '7px 10px',
                                        marginBottom: '12px',
                                        background: '#f8fafc',
                                        border: '1px solid #cbd5e1',
                                        borderRadius: '4px',
                                        fontSize: '10px',
                                    }}
                                >
                                    <div>
                                        <strong style={{ color: '#0f2a4a' }}>{att.title}</strong>
                                        <span style={{ color: '#475569' }}>
                                            {' '}— {fullName} ({officialCode})
                                            {att.referenceNumber ? ` • Ref: ${att.referenceNumber}` : ''}
                                            {att.dateLabel ? ` • ${att.dateLabel}` : ''}
                                            {att.verifiedBy ? ` • Verified by: ${att.verifiedBy}` : ''}
                                        </span>
                                    </div>
                                    <StatusPill value={att.status} />
                                </div>

                                <div
                                    style={{
                                        flex: 1,
                                        display: 'flex',
                                        alignItems: 'center',
                                        justifyContent: 'center',
                                        border: '1px solid #cbd5e1',
                                        borderRadius: '6px',
                                        padding: '10px',
                                        background: '#ffffff',
                                        minHeight: '200mm',
                                    }}
                                >
                                    <AnnexImage url={att.url} alt={`${att.annexLabel} - ${att.title}`} />
                                </div>

                                {att.notes && (
                                    <div style={{ marginTop: '8px', fontSize: '9.5px', color: '#475569' }}>
                                        <strong>Remarks:</strong> {att.notes}
                                    </div>
                                )}

                                <div
                                    style={{
                                        marginTop: '10px',
                                        borderTop: '1px solid #cbd5e1',
                                        paddingTop: '6px',
                                        display: 'flex',
                                        justifyContent: 'space-between',
                                        fontSize: '8.5px',
                                        color: '#64748b',
                                    }}
                                >
                                    <span>{branding.company_name} — {fullName} ({officialCode})</span>
                                    <span style={{ fontWeight: 700, color: '#334155' }}>
                                        Page {idx + 2} of {1 + imageAttachments.length}
                                    </span>
                                </div>
                            </div>
                        ))}
                </div>
            </div>
        </div>
    );

    return createPortal(content, document.body);
};
