import React, { useState, useEffect, useRef, useMemo } from 'react';
import { apiClient } from '../../api/client';
import { useWorkspaceStore } from '../../stores/workspaceStore';
import { useAuthStore } from '../../auth/authStore';
import { useAppStore } from '../../stores/appStore';
import { isModuleAuthorized } from '../../auth/moduleAuth';
import { SECURITY_NAVIGATION } from '../../industries/security/navigation';
import { MODULE_REGISTRY } from '../../config/modules';

export interface NotificationItem {
    id: string;
    title: string;
    message: string;
    module: string;
    module_display?: string;
    severity: 'INFO' | 'SUCCESS' | 'WARNING' | 'CRITICAL';
    severity_display?: string;
    action_url?: string;
    metadata?: Record<string, any>;
    source_id?: string;
    is_read: boolean;
    created_at: string;
}

interface Props {
    isOpen: boolean;
    onClose: () => void;
    onUnreadCountChange?: (count: number) => void;
}

type ModuleFilter = 'ALL' | 'OPERATIONS' | 'HR' | 'FINANCE' | 'INVENTORY' | 'CRM' | 'SYSTEM';

const MODULE_CONFIG: Record<string, { label: string; icon: string; bg: string; color: string; border: string }> = {
    OPERATIONS: {
        label: 'Operations',
        icon: 'bx-shield',
        bg: 'rgba(37, 99, 235, 0.1)',
        color: '#2563eb',
        border: 'rgba(37, 99, 235, 0.25)'
    },
    HR: {
        label: 'HR & Staff',
        icon: 'bx-group',
        bg: 'rgba(124, 58, 237, 0.1)',
        color: '#7c3aed',
        border: 'rgba(124, 58, 237, 0.25)'
    },
    FINANCE: {
        label: 'Finance',
        icon: 'bx-calculator',
        bg: 'rgba(5, 150, 105, 0.1)',
        color: '#059669',
        border: 'rgba(5, 150, 105, 0.25)'
    },
    INVENTORY: {
        label: 'Stores',
        icon: 'bx-box',
        bg: 'rgba(217, 119, 6, 0.1)',
        color: '#d97706',
        border: 'rgba(217, 119, 6, 0.25)'
    },
    CRM: {
        label: 'CRM',
        icon: 'bx-user-circle',
        bg: 'rgba(79, 70, 229, 0.1)',
        color: '#4f46e5',
        border: 'rgba(79, 70, 229, 0.25)'
    },
    SYSTEM: {
        label: 'System',
        icon: 'bx-cog',
        bg: 'rgba(71, 85, 105, 0.1)',
        color: '#475569',
        border: 'rgba(71, 85, 105, 0.25)'
    }
};

const SEVERITY_CONFIG: Record<string, { color: string; badge: string }> = {
    CRITICAL: { color: '#ef4444', badge: 'Critical' },
    WARNING: { color: '#f59e0b', badge: 'Warning' },
    SUCCESS: { color: '#10b981', badge: 'Success' },
    INFO: { color: '#3b82f6', badge: 'Info' }
};

export const NotificationDropdown: React.FC<Props> = ({ isOpen, onClose, onUnreadCountChange }) => {
    const [notifications, setNotifications] = useState<NotificationItem[]>([]);
    const [loading, setLoading] = useState<boolean>(false);
    const [statusFilter, setStatusFilter] = useState<'all' | 'unread'>('all');
    const [selectedModule, setSelectedModule] = useState<ModuleFilter>('ALL');
    const dropdownRef = useRef<HTMLDivElement>(null);

    const fetchNotifications = async (triggerSync = false) => {
        try {
            setLoading(true);
            const url = triggerSync 
                ? '/api/notifications/notifications/?sync=true' 
                : '/api/notifications/notifications/';
            const res = await apiClient.get(url);
            const items: NotificationItem[] = Array.isArray(res.data) 
                ? res.data 
                : (res.data?.results || []);
            setNotifications(items);
            const unread = items.filter(n => !n.is_read).length;
            if (onUnreadCountChange) {
                onUnreadCountChange(unread);
            }
        } catch (err) {
            console.error('Failed to fetch notifications:', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        if (isOpen) {
            fetchNotifications();
        }
    }, [isOpen]);

    useEffect(() => {
        const handleClickOutside = (e: MouseEvent) => {
            if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
                onClose();
            }
        };

        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape' && isOpen) {
                onClose();
            }
        };

        if (isOpen) {
            document.addEventListener('mousedown', handleClickOutside);
            document.addEventListener('keydown', handleKeyDown);
        }
        return () => {
            document.removeEventListener('mousedown', handleClickOutside);
            document.removeEventListener('keydown', handleKeyDown);
        };
    }, [isOpen, onClose]);

    const handleMarkAsRead = async (id: string, e?: React.MouseEvent) => {
        if (e) e.stopPropagation();
        try {
            await apiClient.post(`/api/notifications/notifications/${id}/mark-read/`);
            setNotifications(prev => {
                const next = prev.map(n => n.id === id ? { ...n, is_read: true } : n);
                if (onUnreadCountChange) onUnreadCountChange(next.filter(n => !n.is_read).length);
                return next;
            });
        } catch (err) {
            console.error('Failed to mark notification as read:', err);
        }
    };

    const handleMarkAllRead = async () => {
        try {
            const payload = selectedModule !== 'ALL' ? { module: selectedModule } : {};
            await apiClient.post('/api/notifications/notifications/mark-all-read/', payload);
            setNotifications(prev => {
                const next = prev.map(n => (selectedModule === 'ALL' || n.module === selectedModule) ? { ...n, is_read: true } : n);
                if (onUnreadCountChange) onUnreadCountChange(next.filter(n => !n.is_read).length);
                return next;
            });
        } catch (err) {
            console.error('Failed to mark all as read:', err);
        }
    };

    const handleNotificationClick = async (item: NotificationItem) => {
        if (!item.is_read) {
            await handleMarkAsRead(item.id);
        }

        if (item.action_url) {
            const allModules = [...SECURITY_NAVIGATION, ...MODULE_REGISTRY];
            const [pathPart, queryPart = ''] = item.action_url.split('#')[0].split('?');
            const cleanPath = (pathPart || '/').trim() || '/';
            const params = new URLSearchParams(queryPart);
            const { user } = useAuthStore.getState();
            const { enabledModules } = useAppStore.getState();

            let matchingMod = allModules.find(m => m.route === cleanPath) ||
                allModules.find(m => cleanPath.startsWith(m.route) && m.route !== '/');

            // Authorization-aware fallback (e.g., Operations user clicking HR OSL link -> Employee Info)
            if (matchingMod && !isModuleAuthorized(matchingMod, user, enabledModules)) {
                if (cleanPath === '/team' && (params.get('filter') === 'OSL' || !params.get('tab') || params.get('tab') === 'EMPLOYEES')) {
                    const empInfoMod = allModules.find(m => m.code === 'employee_info');
                    if (empInfoMod && isModuleAuthorized(empInfoMod, user, enabledModules)) {
                        matchingMod = empInfoMod;
                    }
                }
            }

            if (matchingMod) {
                const ws = useWorkspaceStore.getState();
                ws.openTab(matchingMod);
                const tab = params.get('tab') || undefined;
                const subTab = params.get('sub') || params.get('subTab') || undefined;
                const filter = params.get('filter') || undefined;
                const search = params.get('search') || undefined;
                const entityId = params.get('id') || undefined;
                if (tab || subTab || filter || search || entityId) {
                    ws.setPendingTarget({
                        moduleCode: matchingMod.code,
                        tab,
                        subTab,
                        filter,
                        search,
                        entityId,
                    });
                }
            } else {
                window.location.hash = item.action_url;
            }
            onClose();
        }
    };

    // Calculate available modules dynamically based on user notifications
    const availableModules = useMemo(() => {
        const set = new Set<string>();
        notifications.forEach(n => {
            if (n.module) set.add(n.module.toUpperCase());
        });
        return Array.from(set);
    }, [notifications]);

    if (!isOpen) return null;

    const unreadCount = notifications.filter(n => !n.is_read).length;

    // Filter pipeline
    const filteredNotifications = notifications.filter(item => {
        if (statusFilter === 'unread' && item.is_read) return false;
        if (selectedModule !== 'ALL' && item.module.toUpperCase() !== selectedModule) return false;
        return true;
    });

    const formatTime = (isoString: string) => {
        try {
            const date = new Date(isoString);
            const now = new Date();
            const diffMs = now.getTime() - date.getTime();
            const diffMin = Math.floor(diffMs / (1000 * 60));
            const diffHours = Math.floor(diffMin / 60);
            const diffDays = Math.floor(diffHours / 24);

            if (diffMin < 2) return 'Just now';
            if (diffMin < 60) return `${diffMin}m ago`;
            if (diffHours < 24) return `${diffHours}h ago`;
            if (diffDays === 1) return 'Yesterday';
            return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
        } catch {
            return '';
        }
    };

    return (
        <div 
            ref={dropdownRef}
            style={{
                position: 'absolute',
                top: 'calc(100% + 10px)',
                right: '-10px',
                width: '440px',
                maxWidth: '94vw',
                maxHeight: '580px',
                background: 'var(--color-surface, #ffffff)',
                border: '1px solid var(--color-border, #e2e8f0)',
                borderRadius: '16px',
                boxShadow: '0 20px 48px -8px rgba(0, 0, 0, 0.25)',
                display: 'flex',
                flexDirection: 'column',
                overflow: 'hidden',
                zIndex: 350,
                animation: 'dropdownFadeIn 0.15s ease-out'
            }}
        >
            {/* Header */}
            <div style={{
                padding: '14px 18px',
                borderBottom: '1px solid var(--color-border, #e2e8f0)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                background: 'var(--color-surface, #ffffff)'
            }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <i className='bx bx-bell' style={{ fontSize: '18px', color: 'var(--color-primary, #3b82f6)' }}></i>
                    <span style={{ fontWeight: 700, fontSize: '15px', color: 'var(--color-text, #0f172a)' }}>
                        Notifications
                    </span>
                    {unreadCount > 0 && (
                        <span style={{
                            fontSize: '11px',
                            fontWeight: 700,
                            padding: '2px 8px',
                            borderRadius: '12px',
                            background: 'rgba(59, 130, 246, 0.12)',
                            color: 'var(--color-primary, #3b82f6)'
                        }}>
                            {unreadCount} new
                        </span>
                    )}
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <button
                        onClick={() => fetchNotifications(true)}
                        style={{
                            background: 'none',
                            border: 'none',
                            color: 'var(--color-text-muted, #64748b)',
                            fontSize: '14px',
                            cursor: 'pointer',
                            padding: '4px',
                            borderRadius: '6px',
                            display: 'flex',
                            alignItems: 'center'
                        }}
                        title="Sync latest live alerts"
                    >
                        <i className={`bx bx-refresh ${loading ? 'bx-spin' : ''}`}></i>
                    </button>
                    {unreadCount > 0 && (
                        <button
                            onClick={handleMarkAllRead}
                            style={{
                                background: 'none',
                                border: 'none',
                                color: 'var(--color-primary, #3b82f6)',
                                fontSize: '12px',
                                fontWeight: 600,
                                cursor: 'pointer',
                                display: 'flex',
                                alignItems: 'center',
                                gap: '4px',
                                padding: '4px 6px',
                                borderRadius: '6px'
                            }}
                            title="Mark filtered as read"
                        >
                            <i className='bx bx-check-double' style={{ fontSize: '15px' }}></i> Mark read
                        </button>
                    )}
                </div>
            </div>

            {/* Module Filter Pills */}
            <div style={{
                display: 'flex',
                gap: '6px',
                padding: '10px 14px 6px',
                background: 'var(--color-surface, #ffffff)',
                overflowX: 'auto',
                scrollbarWidth: 'none'
            }}>
                <button
                    onClick={() => setSelectedModule('ALL')}
                    style={{
                        padding: '4px 10px',
                        borderRadius: '14px',
                        fontSize: '11.5px',
                        fontWeight: 600,
                        border: '1px solid',
                        borderColor: selectedModule === 'ALL' ? 'var(--color-primary, #3b82f6)' : 'var(--color-border, #e2e8f0)',
                        background: selectedModule === 'ALL' ? 'var(--color-primary, #3b82f6)' : 'var(--color-surface, #ffffff)',
                        color: selectedModule === 'ALL' ? '#ffffff' : 'var(--color-text-muted, #64748b)',
                        cursor: 'pointer',
                        whiteSpace: 'nowrap',
                        transition: 'all 0.15s ease'
                    }}
                >
                    All ({notifications.length})
                </button>

                {availableModules.map(modKey => {
                    const cfg = MODULE_CONFIG[modKey] || { label: modKey, icon: 'bx-folder', color: '#64748b' };
                    const isSelected = selectedModule === modKey;
                    const modCount = notifications.filter(n => n.module.toUpperCase() === modKey).length;
                    return (
                        <button
                            key={modKey}
                            onClick={() => setSelectedModule(modKey as ModuleFilter)}
                            style={{
                                padding: '4px 10px',
                                borderRadius: '14px',
                                fontSize: '11.5px',
                                fontWeight: 600,
                                border: '1px solid',
                                borderColor: isSelected ? cfg.color : 'var(--color-border, #e2e8f0)',
                                background: isSelected ? cfg.color : 'var(--color-surface, #ffffff)',
                                color: isSelected ? '#ffffff' : cfg.color,
                                cursor: 'pointer',
                                whiteSpace: 'nowrap',
                                display: 'inline-flex',
                                alignItems: 'center',
                                gap: '4px',
                                transition: 'all 0.15s ease'
                            }}
                        >
                            <i className={`bx ${cfg.icon}`}></i>
                            <span>{cfg.label} ({modCount})</span>
                        </button>
                    );
                })}
            </div>

            {/* Read / Unread Sub-tabs */}
            <div style={{
                display: 'flex',
                padding: '6px 14px 8px',
                gap: '8px',
                borderBottom: '1px solid var(--color-border, #e2e8f0)',
                background: 'var(--color-surface, #ffffff)'
            }}>
                <button
                    onClick={() => setStatusFilter('all')}
                    style={{
                        padding: '3px 10px',
                        borderRadius: '8px',
                        fontSize: '11px',
                        fontWeight: 600,
                        border: 'none',
                        cursor: 'pointer',
                        background: statusFilter === 'all' ? 'var(--color-surface-secondary, #f1f5f9)' : 'transparent',
                        color: statusFilter === 'all' ? 'var(--color-text, #0f172a)' : 'var(--color-text-muted, #64748b)',
                    }}
                >
                    All Statuses
                </button>
                <button
                    onClick={() => setStatusFilter('unread')}
                    style={{
                        padding: '3px 10px',
                        borderRadius: '8px',
                        fontSize: '11px',
                        fontWeight: 600,
                        border: 'none',
                        cursor: 'pointer',
                        background: statusFilter === 'unread' ? 'rgba(59, 130, 246, 0.12)' : 'transparent',
                        color: statusFilter === 'unread' ? 'var(--color-primary, #3b82f6)' : 'var(--color-text-muted, #64748b)',
                    }}
                >
                    Unread Only ({unreadCount})
                </button>
            </div>

            {/* Notification List */}
            <div style={{
                overflowY: 'auto',
                flex: 1,
                maxHeight: '380px',
                display: 'flex',
                flexDirection: 'column'
            }}>
                {loading && notifications.length === 0 ? (
                    <div style={{ padding: '36px 20px', textAlign: 'center', color: 'var(--color-text-muted, #64748b)', fontSize: '13px' }}>
                        <i className='bx bx-loader-alt bx-spin' style={{ fontSize: '24px', marginBottom: '8px', display: 'block', color: 'var(--color-primary, #3b82f6)' }}></i>
                        Synchronizing operational notifications...
                    </div>
                ) : filteredNotifications.length === 0 ? (
                    <div style={{ padding: '40px 20px', textAlign: 'center', color: 'var(--color-text-muted, #64748b)' }}>
                        <div style={{
                            width: '48px',
                            height: '48px',
                            borderRadius: '14px',
                            background: 'rgba(59, 130, 246, 0.08)',
                            color: 'var(--color-primary, #3b82f6)',
                            display: 'inline-flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            fontSize: '24px',
                            marginBottom: '10px'
                        }}>
                            <i className='bx bx-check-shield'></i>
                        </div>
                        <div style={{ fontWeight: 600, fontSize: '14px', color: 'var(--color-text, #0f172a)', marginBottom: '4px' }}>
                            {statusFilter === 'unread' ? 'No unread notifications' : 'No notifications in this category'}
                        </div>
                        <p style={{ margin: 0, fontSize: '12px', maxWidth: '260px', marginLeft: 'auto', marginRight: 'auto', lineHeight: '1.4' }}>
                            {statusFilter === 'unread' 
                                ? 'You have reviewed all operational updates for this module.' 
                                : 'All systems and duties are up-to-date.'}
                        </p>
                    </div>
                ) : (
                    filteredNotifications.map(item => {
                        const modCfg = MODULE_CONFIG[item.module.toUpperCase()] || {
                            label: item.module,
                            icon: 'bx-bell',
                            bg: 'rgba(100, 116, 139, 0.1)',
                            color: '#64748b',
                            border: 'rgba(100, 116, 139, 0.25)'
                        };
                        const sevCfg = SEVERITY_CONFIG[item.severity] || SEVERITY_CONFIG.INFO;

                        return (
                            <div
                                key={item.id}
                                onClick={() => handleNotificationClick(item)}
                                style={{
                                    padding: '12px 16px',
                                    borderBottom: '1px solid var(--color-border, #e2e8f0)',
                                    display: 'flex',
                                    gap: '12px',
                                    alignItems: 'flex-start',
                                    cursor: 'pointer',
                                    background: item.is_read ? 'transparent' : 'rgba(59, 130, 246, 0.035)',
                                    borderLeft: `3px solid ${item.is_read ? 'transparent' : sevCfg.color}`,
                                    transition: 'background-color 0.15s ease'
                                }}
                                onMouseEnter={(e) => {
                                    e.currentTarget.style.backgroundColor = 'var(--color-surface-secondary, #f8fafc)';
                                }}
                                onMouseLeave={(e) => {
                                    e.currentTarget.style.backgroundColor = item.is_read ? 'transparent' : 'rgba(59, 130, 246, 0.035)';
                                }}
                            >
                                {/* Module / Severity Icon Badge */}
                                <div style={{
                                    width: '36px',
                                    height: '36px',
                                    borderRadius: '10px',
                                    background: modCfg.bg,
                                    color: modCfg.color,
                                    border: `1px solid ${modCfg.border}`,
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    fontSize: '18px',
                                    flexShrink: 0,
                                    marginTop: '2px'
                                }}>
                                    <i className={`bx ${modCfg.icon}`}></i>
                                </div>

                                {/* Body */}
                                <div style={{ flex: 1, minWidth: 0 }}>
                                    {/* Top row: Module Tag + Severity + Time */}
                                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '6px', marginBottom: '3px' }}>
                                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                            <span style={{
                                                fontSize: '10px',
                                                fontWeight: 700,
                                                padding: '1px 6px',
                                                borderRadius: '4px',
                                                background: modCfg.bg,
                                                color: modCfg.color,
                                                textTransform: 'uppercase',
                                                letterSpacing: '0.4px'
                                            }}>
                                                {modCfg.label}
                                            </span>
                                            {item.severity === 'CRITICAL' && (
                                                <span style={{
                                                    fontSize: '10px',
                                                    fontWeight: 700,
                                                    padding: '1px 5px',
                                                    borderRadius: '4px',
                                                    background: 'rgba(239, 68, 68, 0.12)',
                                                    color: '#ef4444'
                                                }}>
                                                    CRITICAL
                                                </span>
                                            )}
                                            {item.severity === 'WARNING' && (
                                                <span style={{
                                                    fontSize: '10px',
                                                    fontWeight: 700,
                                                    padding: '1px 5px',
                                                    borderRadius: '4px',
                                                    background: 'rgba(245, 158, 11, 0.12)',
                                                    color: '#d97706'
                                                }}>
                                                    ALERT
                                                </span>
                                            )}
                                        </div>
                                        <span style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', flexShrink: 0 }}>
                                            {formatTime(item.created_at)}
                                        </span>
                                    </div>

                                    {/* Title */}
                                    <div style={{
                                        fontSize: '13px',
                                        fontWeight: item.is_read ? 600 : 700,
                                        color: 'var(--color-text, #0f172a)',
                                        marginBottom: '3px',
                                        overflow: 'hidden',
                                        textOverflow: 'ellipsis',
                                        whiteSpace: 'nowrap'
                                    }}>
                                        {item.title}
                                    </div>

                                    {/* Message */}
                                    <p style={{
                                        margin: 0,
                                        fontSize: '12px',
                                        color: 'var(--color-text-muted, #64748b)',
                                        lineHeight: 1.45,
                                        display: '-webkit-box',
                                        WebkitLineClamp: 2,
                                        WebkitBoxOrient: 'vertical',
                                        overflow: 'hidden'
                                    }}>
                                        {item.message}
                                    </p>

                                    {/* Action link indicator if available */}
                                    {item.action_url && (
                                        <div style={{
                                            marginTop: '6px',
                                            display: 'inline-flex',
                                            alignItems: 'center',
                                            gap: '4px',
                                            fontSize: '11px',
                                            fontWeight: 600,
                                            color: 'var(--color-primary, #3b82f6)'
                                        }}>
                                            <span>
                                                Open {modCfg.label}
                                                {item.action_url.includes('filter=OSL') ? ' → OSL Queue' : ''}
                                            </span>
                                            <i className='bx bx-right-arrow-alt'></i>
                                        </div>
                                    )}
                                </div>

                                {/* Unread indicator or Mark-read button */}
                                <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '4px' }}>
                                    {!item.is_read && (
                                        <div 
                                            title="Mark as read"
                                            onClick={(e) => handleMarkAsRead(item.id, e)}
                                            style={{
                                                width: '10px',
                                                height: '10px',
                                                borderRadius: '50%',
                                                background: sevCfg.color,
                                                marginTop: '4px',
                                                cursor: 'pointer'
                                            }} 
                                        />
                                    )}
                                </div>
                            </div>
                        );
                    })
                )}
            </div>

            {/* Footer */}
            <div style={{
                padding: '10px 16px',
                background: 'var(--color-surface-secondary, #f8fafc)',
                borderTop: '1px solid var(--color-border, #e2e8f0)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                fontSize: '11px',
                color: 'var(--color-text-muted, #64748b)'
            }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
                    <i className='bx bx-shield-quarter' style={{ color: 'var(--color-primary, #3b82f6)', fontSize: '13px' }}></i>
                    Role-Gated Operational Center
                </span>
                <button
                    onClick={onClose}
                    style={{
                        background: 'none',
                        border: 'none',
                        color: 'var(--color-text-muted, #64748b)',
                        fontSize: '11px',
                        fontWeight: 600,
                        cursor: 'pointer',
                        padding: '2px 8px',
                        borderRadius: '4px'
                    }}
                >
                    Close
                </button>
            </div>
        </div>
    );
};
