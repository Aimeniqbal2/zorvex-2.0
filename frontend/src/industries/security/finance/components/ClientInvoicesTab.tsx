import React, { useState, useEffect, useRef } from 'react';
import type {
  ClientInvoice,
  ClientInvoiceStatus,
  InvoicePreviewContext,
  InvoiceTemplateMode,
  InvoiceTemplatesBundle,
  CorporateFormatData,
  CRMBillingPreviewResponse
} from '../api';
import {
  fetchClientInvoices,
  issueClientInvoice,
  deleteClientInvoice,
  revertClientInvoiceToDraft,
  sendClientInvoiceEmail,
  fetchClientInvoicePreviewContext,
  fetchInvoiceTemplates,
  fetchCRMBillingPreview,
  autoSyncCRMInvoices,
  approveAllDraftInvoices,
  bulkDeleteDraftInvoices,
  setInvoiceTemplateMode
} from '../api';
import { CRMInvoicingModal } from './CRMInvoicingModal';
import { InvoiceDocumentSheet } from './InvoiceDocumentSheet';
import { InvoiceTemplateEditorModal } from './InvoiceTemplateEditorModal';
import { CorporateFormatManualValuesModal } from './CorporateFormatManualValuesModal';
import { ClientStatutoryRatesModal } from './ClientStatutoryRatesModal';

export const ClientInvoicesTab: React.FC = () => {
  const [invoices, setInvoices] = useState<ClientInvoice[]>([]);
  const [crmPreview, setCrmPreview] = useState<CRMBillingPreviewResponse | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<string>('ALL');
  const [loading, setLoading] = useState<boolean>(true);
  const [syncingCRM, setSyncingCRM] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const initialAutoSyncedRef = useRef<boolean>(false);

  // CRM Invoicing & Template Editor Modals
  const [isCRMModalOpen, setIsCRMModalOpen] = useState<boolean>(false);
  const [isTemplateEditorOpen, setIsTemplateEditorOpen] = useState<boolean>(false);
  const [isStatutoryRatesOpen, setIsStatutoryRatesOpen] = useState<boolean>(false);

  // Action Loading & Multi-select Quick Actions
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [selectedInvoiceIds, setSelectedInvoiceIds] = useState<Set<string>>(new Set());

  // Preview / Print Modal
  const [previewInvoiceId, setPreviewInvoiceId] = useState<string | null>(null);
  const [previewContext, setPreviewContext] = useState<InvoicePreviewContext | null>(null);
  const [previewLoading, setPreviewLoading] = useState<boolean>(false);
  const [switchingFormat, setSwitchingFormat] = useState<boolean>(false);
  const [previewBankId, setPreviewBankId] = useState<string>('');
  const [previewLeftSigId, setPreviewLeftSigId] = useState<string>('');
  const [previewRightSigId, setPreviewRightSigId] = useState<string>('');
  const [previewPoNumber, setPreviewPoNumber] = useState<string>('');
  const [previewCorpData, setPreviewCorpData] = useState<CorporateFormatData>({});
  const [isCorpManualModalOpen, setIsCorpManualModalOpen] = useState<boolean>(false);
  const [savingCorpManual, setSavingCorpManual] = useState<boolean>(false);
  const printAreaRef = useRef<HTMLDivElement | null>(null);

  // Email Modal
  const [emailInvoiceId, setEmailInvoiceId] = useState<string | null>(null);
  const [emailTo, setEmailTo] = useState<string>('');
  const [emailSubject, setEmailSubject] = useState<string>('');
  const [emailError, setEmailError] = useState<string | null>(null);
  const [emailTemplateBundle, setEmailTemplateBundle] = useState<InvoiceTemplatesBundle | null>(null);
  const [emailBankId, setEmailBankId] = useState<string>('');
  const [emailLeftSigId, setEmailLeftSigId] = useState<string>('');
  const [emailRightSigId, setEmailRightSigId] = useState<string>('');
  const [emailSuccess, setEmailSuccess] = useState<string | null>(null);

  const loadInvoices = async (runInitialAutoSync = false, onlyPreview = false) => {
    if (!onlyPreview) setLoading(true);
    setError(null);
    try {
      const previewMonthArg = selectedMonth !== 'ALL' ? selectedMonth : 'AUTO';
      if (onlyPreview) {
        const prevData = await fetchCRMBillingPreview(previewMonthArg).catch(() => null);
        if (prevData) setCrmPreview(prevData);
        return;
      }

      const [invData, prevData] = await Promise.all([
        fetchClientInvoices({ page_size: 1000 }),
        fetchCRMBillingPreview(previewMonthArg).catch(() => null)
      ]);
      setInvoices(invData);
      if (prevData) setCrmPreview(prevData);
      setLoading(false);

      const crmMismatchDraftExists = Boolean(
        prevData?.permanent_services?.some((p) => {
          if (!p.existing_invoice_id || p.existing_invoice_status !== 'DRAFT') return false;
          const inv = invData.find((i) => String(i.id) === String(p.existing_invoice_id));
          if (!inv || (inv.notes || '').includes('[MODE:ATTENDANCE_RATE]')) return false;
          const isCashDraft = (inv.notes || '').includes('[FMT:CASH]');
          const expected = isCashDraft
            ? Number(p.cash_crm_total_invoice_amount ?? p.contract_monthly_rate ?? 0)
            : Number(p.crm_total_invoice_amount ?? p.contract_monthly_rate ?? 0);
          return expected > 0 && Math.abs(Number(inv.grand_total || 0) - expected) > 0.5;
        })
      );

      // Non-blocking first-open sync: render existing invoices immediately and sync unbilled or mismatched CRM drafts
      if (
        runInitialAutoSync &&
        !initialAutoSyncedRef.current &&
        prevData &&
        (
          (prevData.summary?.unbilled_locations_count || 0) > 0 ||
          (prevData.summary?.unbilled_temp_count || 0) > 0 ||
          crmMismatchDraftExists
        )
      ) {
        initialAutoSyncedRef.current = true;
        setSyncingCRM(true);
        try {
          const syncRes = await autoSyncCRMInvoices({
            months: [prevData.previous_month, prevData.current_month].filter(Boolean),
            calculation_mode: 'CONTRACT_RATE',
            initial_status: 'DRAFT'
          });
          if (syncRes.created_count > 0 || (syncRes.updated_count || 0) > 0) {
            const [refInv, refPrev] = await Promise.all([
              fetchClientInvoices({
                billing_month: selectedMonth !== 'ALL' ? selectedMonth : undefined,
                page_size: 1000
              }),
              fetchCRMBillingPreview(previewMonthArg).catch(() => prevData)
            ]);
            setInvoices(refInv);
            if (refPrev) setCrmPreview(refPrev);
          }
        } catch {
          // Non-fatal: keep preview visible so user can trigger manual sync
        } finally {
          setSyncingCRM(false);
        }
      }
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.response?.data?.detail || err.message || 'Failed to load client invoices.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInvoices(false, false);
  }, [selectedMonth]);

  const handleSyncCRMMonth = async (mode: 'CONTRACT_RATE' | 'ATTENDANCE_RATE' = 'CONTRACT_RATE') => {
    setSyncingCRM(true);
    try {
      const targetMonths = selectedMonth !== 'ALL'
        ? [selectedMonth]
        : [crmPreview?.previous_month, crmPreview?.current_month].filter((m): m is string => Boolean(m));
      const res = await autoSyncCRMInvoices({
        months: targetMonths.length > 0 ? targetMonths : undefined,
        calculation_mode: mode,
        initial_status: 'DRAFT'
      });
      await loadInvoices(false);
      alert(
        res.created_count > 0 || (res.updated_count || 0) > 0
          ? `Synced CRM & Operations for ${res.months_synced.join(', ')}: ${res.created_count} created, ${res.updated_count || 0} draft(s) updated to exact CRM rates.`
          : `All active client locations and approved temporary services for ${res.months_synced.join(', ')} match CRM rates.`
      );
    } catch (err: any) {
      alert(err?.response?.data?.error || err?.response?.data?.detail || err.message || 'Failed to sync CRM invoices.');
    } finally {
      setSyncingCRM(false);
    }
  };

  const handleIssueInvoice = async (invoiceId: string) => {
    setActionLoading(true);
    try {
      await issueClientInvoice(invoiceId);
      await loadInvoices(false);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to approve & issue invoice.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleDeleteDraftInvoice = async (inv: ClientInvoice) => {
    if (!window.confirm(`Delete draft invoice ${inv.invoice_number} for ${inv.client_name}? This cannot be undone.`)) {
      return;
    }
    setActionLoading(true);
    try {
      await deleteClientInvoice(inv.id);
      if (previewInvoiceId === inv.id) {
        setPreviewInvoiceId(null);
        setPreviewContext(null);
      }
      await loadInvoices(false);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to delete draft invoice.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleRevertToDraft = async (inv: ClientInvoice) => {
    if (!window.confirm(`Reverse approval for invoice ${inv.invoice_number} (${inv.client_name})? This will remove it from Recovery / Receivables and move it back to Draft.`)) {
      return;
    }
    setActionLoading(true);
    try {
      await revertClientInvoiceToDraft(inv.id);
      await loadInvoices(false);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to revert invoice to draft.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleApproveAllDrafts = async () => {
    const draftIds = filteredInvoices.filter((i) => i.status === 'DRAFT').map((i) => i.id);
    if (draftIds.length === 0) return;
    setActionLoading(true);
    try {
      const res = await approveAllDraftInvoices({ invoice_ids: draftIds });
      setSelectedInvoiceIds(new Set());
      await loadInvoices(false);
      alert(`Approved & Issued ${res.issued_count} invoice(s) into Accounts Receivable.`);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to approve draft invoices.');
    } finally {
      setActionLoading(false);
    }
  };

  const toggleSelectInvoice = (id: string) => {
    setSelectedInvoiceIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectAllFiltered = () => {
    const visibleIds = filteredInvoices.map((i) => i.id);
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedInvoiceIds.has(id));
    setSelectedInvoiceIds((prev) => {
      const next = new Set(prev);
      if (allSelected) {
        visibleIds.forEach((id) => next.delete(id));
      } else {
        visibleIds.forEach((id) => next.add(id));
      }
      return next;
    });
  };

  const handleQuickApproveSelected = async () => {
    const selectedDraftIds = filteredInvoices
      .filter((i) => selectedInvoiceIds.has(i.id) && i.status === 'DRAFT')
      .map((i) => i.id);
    if (selectedDraftIds.length === 0) {
      alert('Please select at least one DRAFT invoice to approve & issue.');
      return;
    }
    setActionLoading(true);
    try {
      const res = await approveAllDraftInvoices({ invoice_ids: selectedDraftIds });
      setSelectedInvoiceIds(new Set());
      await loadInvoices(false);
      alert(`Approved & Issued ${res.issued_count} selected invoice(s) into Accounts Receivable.`);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to approve selected invoices.');
    } finally {
      setActionLoading(false);
    }
  };

  const handleQuickDeleteSelected = async () => {
    const selectedDraftIds = filteredInvoices
      .filter((i) => selectedInvoiceIds.has(i.id) && i.status === 'DRAFT')
      .map((i) => i.id);
    if (selectedDraftIds.length === 0) {
      alert('Only DRAFT invoices can be deleted. Please select at least one DRAFT invoice.');
      return;
    }
    if (!window.confirm(`Delete ${selectedDraftIds.length} selected draft invoice(s)? This cannot be undone.`)) {
      return;
    }
    setActionLoading(true);
    try {
      const res = await bulkDeleteDraftInvoices(selectedDraftIds);
      setSelectedInvoiceIds(new Set());
      if (previewInvoiceId && selectedDraftIds.includes(previewInvoiceId)) {
        setPreviewInvoiceId(null);
        setPreviewContext(null);
      }
      await loadInvoices(false);
      alert(`Deleted ${res.deleted_count} draft invoice(s).${res.skipped_count > 0 ? ` (${res.skipped_count} skipped)` : ''}`);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to delete selected invoices.');
    } finally {
      setActionLoading(false);
    }
  };

  const getActiveTplFromCtx = (ctx: InvoicePreviewContext) => {
    if (ctx.template_mode === 'TWO_PAGE_SUMMARY') return ctx.templates?.two_page_summary || ctx.templates?.cheque;
    if (ctx.template_mode === 'COMPACT_SERVICES_PO') return ctx.templates?.compact_services_po || ctx.templates?.cheque;
    if (ctx.template_mode === 'COST_BREAKDOWN_MIN_WAGE') return ctx.templates?.cost_breakdown_min_wage || ctx.templates?.cheque;
    if (ctx.template_mode === 'TWO_PAGE_SST_REIMBURSEMENT') return ctx.templates?.two_page_sst_reimbursement || ctx.templates?.cheque;
    if (ctx.template_mode === 'TWO_PAGE_CORPORATE_REIMBURSABLE') return ctx.templates?.two_page_corporate_reimbursable || ctx.templates?.cheque;
    return ctx.template_mode === 'CHEQUE' ? ctx.templates?.cheque : ctx.templates?.cash;
  };

  const syncPreviewSelectionsFromCtx = (ctx: InvoicePreviewContext) => {
    const activeTpl = getActiveTplFromCtx(ctx);
    setPreviewBankId(activeTpl?.selected_bank_account_id || '');
    setPreviewLeftSigId(activeTpl?.left_signature_id || '');
    setPreviewRightSigId(activeTpl?.right_signature_id || '');
    setPreviewPoNumber(ctx.invoice?.po_number || activeTpl?.po_number_default || '');
    setPreviewCorpData(ctx.invoice?.format_data ? { ...ctx.invoice.format_data } : {});
  };

  const handleOpenPreview = async (invoiceId: string) => {
    setPreviewInvoiceId(invoiceId);
    setPreviewLoading(true);
    try {
      const ctx = await fetchClientInvoicePreviewContext(invoiceId);
      setPreviewContext(ctx);
      syncPreviewSelectionsFromCtx(ctx);
    } catch (err: any) {
      alert(err?.response?.data?.error || err.message || 'Failed to load invoice preview.');
      setPreviewInvoiceId(null);
    } finally {
      setPreviewLoading(false);
    }
  };

  const handleOpenEmailModal = async (inv: ClientInvoice) => {
    setEmailInvoiceId(inv.id);
    setEmailTo('');
    setEmailSubject(`Security Services Invoice ${inv.invoice_number} - ${inv.billing_month}`);
    setEmailError(null);
    setEmailSuccess(null);
    try {
      const tplBundle = await fetchInvoiceTemplates();
      setEmailTemplateBundle(tplBundle);
      const invNotes = inv.notes || '';
      const isTwoPage = invNotes.includes('[FMT:TWO_PAGE_SUMMARY]');
      const isCompactPo = invNotes.includes('[FMT:COMPACT_SERVICES_PO]');
      const isMinWage = invNotes.includes('[FMT:COST_BREAKDOWN_MIN_WAGE]');
      const isSstReimb = invNotes.includes('[FMT:TWO_PAGE_SST_REIMBURSEMENT]');
      const isCorpReimb = invNotes.includes('[FMT:TWO_PAGE_CORPORATE_REIMBURSABLE]');
      const isCash = !isTwoPage && !isCompactPo && !isMinWage && !isSstReimb && !isCorpReimb && (inv.invoice_mode === 'CASH' || invNotes.includes('[FMT:CASH]'));
      const activeTpl = isTwoPage
        ? (tplBundle.two_page_summary || tplBundle.cheque)
        : isCompactPo
        ? (tplBundle.compact_services_po || tplBundle.cheque)
        : isMinWage
        ? (tplBundle.cost_breakdown_min_wage || tplBundle.cheque)
        : isSstReimb
        ? (tplBundle.two_page_sst_reimbursement || tplBundle.cheque)
        : isCorpReimb
        ? (tplBundle.two_page_corporate_reimbursable || tplBundle.cheque)
        : isCash
        ? tplBundle.cash
        : tplBundle.cheque;
      setEmailBankId(activeTpl?.selected_bank_account_id || '');
      setEmailLeftSigId(activeTpl?.left_signature_id || '');
      setEmailRightSigId(activeTpl?.right_signature_id || '');
    } catch {
      setEmailBankId('');
      setEmailLeftSigId('');
      setEmailRightSigId('');
    }
  };

  const handleSendEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!emailInvoiceId) return;
    setActionLoading(true);
    setEmailError(null);
    setEmailSuccess(null);
    try {
      const res = await sendClientInvoiceEmail(emailInvoiceId, {
        to_email: emailTo || undefined,
        subject: emailSubject || undefined,
        bank_account_id: emailBankId || undefined,
        ...(emailTemplateBundle
          ? {
              left_signature_id: emailLeftSigId,
              right_signature_id: emailRightSigId,
            }
          : {}),
      });
      if (res.success) {
        setEmailSuccess('Invoice email dispatched successfully.');
        await loadInvoices();
        setTimeout(() => {
          setEmailInvoiceId(null);
        }, 1500);
      } else {
        setEmailError(res.error || 'Failed to dispatch email.');
      }
    } catch (err: any) {
      const rawErr = err?.response?.data?.error || err?.response?.data?.detail || err.message || 'Email dispatch failed.';
      const cleanErr = Array.isArray(rawErr) ? rawErr.join(' ') : String(rawErr);
      setEmailError(cleanErr);
    } finally {
      setActionLoading(false);
    }
  };

  const filteredInvoices = invoices.filter((inv) => {
    const matchesSearch =
      (inv.invoice_number && inv.invoice_number.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (inv.client_name && inv.client_name.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (inv.contract_code && inv.contract_code.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (inv.notes && inv.notes.toLowerCase().includes(searchQuery.toLowerCase()));
    const matchesStatus = statusFilter === 'ALL' || inv.status === statusFilter;
    const matchesMonth = selectedMonth === 'ALL' || inv.billing_month === selectedMonth;
    return matchesSearch && matchesStatus && matchesMonth;
  });

  const draftInvoicesCount = filteredInvoices.filter((i) => i.status === 'DRAFT').length;
  const availableMonths = Array.from(
    new Set([
      ...(crmPreview?.available_months || []),
      ...invoices.map((i) => i.billing_month).filter(Boolean)
    ])
  ).sort((a, b) => b.localeCompare(a));

  const getStatusBadge = (status: ClientInvoiceStatus) => {
    switch (status) {
      case 'DRAFT':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(148, 163, 184, 0.15)', color: '#94a3b8' }}>DRAFT</span>;
      case 'ISSUED':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(234, 179, 8, 0.15)', color: '#eab308' }}>ISSUED</span>;
      case 'SENT':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(59, 130, 246, 0.15)', color: '#3b82f6' }}>SENT</span>;
      case 'PARTIALLY_PAID':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(168, 85, 247, 0.15)', color: '#a855f7' }}>PARTIALLY PAID</span>;
      case 'PAID':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(34, 197, 94, 0.15)', color: '#22c55e' }}>PAID</span>;
      case 'CANCELLED':
        return <span style={{ padding: '4px 10px', borderRadius: '12px', fontSize: '11px', fontWeight: 600, background: 'rgba(239, 68, 68, 0.15)', color: '#ef4444' }}>CANCELLED</span>;
      default:
        return <span>{status}</span>;
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {/* Top Header */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div>
          <h2 style={{ fontSize: '20px', fontWeight: 700, margin: 0, color: 'var(--color-text)' }}>
            Security Client Invoices
          </h2>
          <p style={{ margin: '4px 0 0 0', fontSize: '13px', color: 'var(--color-text-muted)' }}>
            Official billing invoices generated from approved Billing Sheets with rate snapshot immutability.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          {draftInvoicesCount > 0 && (
            <button
              onClick={handleApproveAllDrafts}
              disabled={actionLoading}
              style={{
                padding: '8px 16px',
                borderRadius: '6px',
                border: 'none',
                background: '#16a34a',
                color: '#ffffff',
                cursor: 'pointer',
                fontSize: '13px',
                fontWeight: 600,
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <i className="bx bx-check-double" style={{ fontSize: '16px' }}></i>
              <span>Approve & Issue All Drafts ({draftInvoicesCount})</span>
            </button>
          )}
          <button
            onClick={() => setIsStatutoryRatesOpen(true)}
            style={{
              padding: '8px 14px',
              borderRadius: '6px',
              border: '1px solid #99f6e4',
              background: '#f0fdfa',
              color: '#0f766e',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px'
            }}
            title="Set one-time company-wide EOBI, SESSI/PESSI, and GLI (GFL) rates for all client invoices"
          >
            <i className="bx bx-slider-alt" style={{ fontSize: '16px' }}></i>
            <span>EOBI / SESSI / GLI Rates</span>
          </button>
          <button
            onClick={() => setIsTemplateEditorOpen(true)}
            style={{
              padding: '8px 14px',
              borderRadius: '6px',
              border: '1px solid var(--color-border, #cbd5e1)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            <i className="bx bx-edit-alt" style={{ fontSize: '16px', color: '#0284c7' }}></i>
            <span>Edit Templates</span>
          </button>
          <button
            onClick={() => setIsCRMModalOpen(true)}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              border: 'none',
              background: 'var(--color-primary, #0284c7)',
              color: '#ffffff',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 600,
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              boxShadow: '0 2px 6px rgba(2, 132, 199, 0.35)'
            }}
          >
            <i className="bx bx-plus-circle" style={{ fontSize: '16px' }}></i>
            <span>Generate from CRM & Attendance</span>
          </button>
          <button
            onClick={() => loadInvoices(false)}
            style={{
              padding: '8px 16px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 500
            }}
          >
            Refresh
          </button>
        </div>
      </div>

      {/* Live CRM & Attendance Rate Comparison Banner */}
      {crmPreview && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
            gap: '12px',
            padding: '14px 16px',
            borderRadius: '10px',
            background: 'var(--color-surface)',
            border: '1px solid var(--color-border)'
          }}
        >
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
              Active CRM Locations ({crmPreview.billing_month})
            </div>
            <div style={{ fontSize: '18px', fontWeight: 800, color: 'var(--color-text)', marginTop: '4px' }}>
              {crmPreview.summary.total_locations} Sites • {crmPreview.summary.total_temp_services} Temp Events
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
              Option 1: CRM Contract Value
            </div>
            <div style={{ fontSize: '18px', fontWeight: 800, color: '#0284c7', marginTop: '4px' }}>
              PKR {Number(crmPreview.summary.total_crm_contract_value || 0).toLocaleString()}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
              Option 2: Attendance-Delivered Value
            </div>
            <div style={{ fontSize: '18px', fontWeight: 800, color: '#7c3aed', marginTop: '4px' }}>
              PKR {Number(crmPreview.summary.total_attendance_value || 0).toLocaleString()}
            </div>
          </div>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: 'var(--color-text-muted)' }}>
              Temporary Services Value
            </div>
            <div style={{ fontSize: '18px', fontWeight: 800, color: '#16a34a', marginTop: '4px' }}>
              PKR {Number(crmPreview.summary.total_temp_value || 0).toLocaleString()}
            </div>
          </div>
        </div>
      )}

      {/* Filters Bar */}
      <div
        style={{
          display: 'flex',
          gap: '12px',
          padding: '14px',
          borderRadius: '8px',
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
          flexWrap: 'wrap',
          alignItems: 'center'
        }}
      >
        <div style={{ flex: '1 1 240px' }}>
          <input
            type="text"
            placeholder="Search by invoice #, client, location, contract..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            style={{
              width: '100%',
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-background)',
              color: 'var(--color-text)',
              fontSize: '13px'
            }}
          />
        </div>

        <div>
          <select
            value={selectedMonth}
            onChange={(e) => setSelectedMonth(e.target.value)}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-background)',
              color: 'var(--color-text)',
              fontSize: '13px'
            }}
          >
            <option value="ALL">All Months</option>
            {availableMonths.map((m) => (
              <option key={m} value={m}>
                {m}{m === crmPreview?.previous_month ? ' (Last Month)' : m === crmPreview?.current_month ? ' (Current Month)' : ''}
              </option>
            ))}
          </select>
        </div>

        <div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{
              padding: '8px 12px',
              borderRadius: '6px',
              border: '1px solid var(--color-border)',
              background: 'var(--color-background)',
              color: 'var(--color-text)',
              fontSize: '13px'
            }}
          >
            <option value="ALL">All Statuses</option>
            <option value="DRAFT">Draft</option>
            <option value="ISSUED">Issued</option>
            <option value="SENT">Sent</option>
            <option value="PARTIALLY_PAID">Partially Paid</option>
            <option value="PAID">Paid</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
        </div>

        <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted)', whiteSpace: 'nowrap' }}>
          Showing {filteredInvoices.length} of {invoices.length} invoice(s)
        </div>
      </div>

      {/* Quick Actions Bar (Bulk Select Approve & Delete) */}
      {selectedInvoiceIds.size > 0 && (() => {
        const selectedVisible = filteredInvoices.filter((i) => selectedInvoiceIds.has(i.id));
        const selectedDraftCount = selectedVisible.filter((i) => i.status === 'DRAFT').length;
        return (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '10px',
              padding: '10px 14px',
              borderRadius: '8px',
              background: '#eff6ff',
              border: '1px solid #bfdbfe',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', fontWeight: 700, color: '#1e3a8a' }}>
              <span>Quick Actions:</span>
              <span style={{ padding: '2px 8px', borderRadius: '999px', background: '#dbeafe', color: '#1d4ed8', fontSize: '12px' }}>
                {selectedVisible.length} selected ({selectedDraftCount} Draft)
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <button
                type="button"
                disabled={actionLoading || selectedDraftCount === 0}
                onClick={handleQuickApproveSelected}
                style={{
                  padding: '6px 12px',
                  borderRadius: '6px',
                  border: 'none',
                  background: selectedDraftCount > 0 ? '#16a34a' : '#94a3b8',
                  color: '#ffffff',
                  cursor: actionLoading || selectedDraftCount === 0 ? 'not-allowed' : 'pointer',
                  fontSize: '12.5px',
                  fontWeight: 700,
                }}
              >
                Approve &amp; Issue ({selectedDraftCount})
              </button>
              <button
                type="button"
                disabled={actionLoading || selectedDraftCount === 0}
                onClick={handleQuickDeleteSelected}
                style={{
                  padding: '6px 12px',
                  borderRadius: '6px',
                  border: '1px solid #fecaca',
                  background: selectedDraftCount > 0 ? '#dc2626' : '#f1f5f9',
                  color: selectedDraftCount > 0 ? '#ffffff' : '#94a3b8',
                  cursor: actionLoading || selectedDraftCount === 0 ? 'not-allowed' : 'pointer',
                  fontSize: '12.5px',
                  fontWeight: 700,
                }}
              >
                Delete Selected ({selectedDraftCount})
              </button>
              <button
                type="button"
                onClick={() => setSelectedInvoiceIds(new Set())}
                style={{
                  padding: '6px 10px',
                  borderRadius: '6px',
                  border: '1px solid #cbd5e1',
                  background: '#ffffff',
                  color: '#334155',
                  cursor: 'pointer',
                  fontSize: '12px',
                  fontWeight: 600,
                }}
              >
                Clear
              </button>
            </div>
          </div>
        );
      })()}

      {/* Invoices List Table */}
      <div
        style={{
          background: 'var(--color-surface)',
          borderRadius: '8px',
          border: '1px solid var(--color-border)',
          overflow: 'hidden'
        }}
      >
        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            Loading client invoices...
          </div>
        ) : error ? (
          <div style={{ padding: '24px', textAlign: 'center', color: '#ef4444' }}>{error}</div>
        ) : filteredInvoices.length === 0 ? (
          <div style={{ padding: '40px', textAlign: 'center', color: 'var(--color-text-muted)' }}>
            No client invoices generated yet. Invoices are generated from approved <strong>Billing Sheets</strong>.
          </div>
        ) : (
          <table style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '13px' }}>
            <thead>
              <tr style={{ background: 'var(--color-surface-secondary))', borderBottom: '1px solid var(--color-border)' }}>
                <th style={{ padding: '12px 10px 12px 14px', width: '36px', textAlign: 'center' }}>
                  <input
                    type="checkbox"
                    checked={filteredInvoices.length > 0 && filteredInvoices.every((i) => selectedInvoiceIds.has(i.id))}
                    onChange={toggleSelectAllFiltered}
                    title="Select / Deselect all visible invoices"
                    style={{ cursor: 'pointer' }}
                  />
                </th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Invoice #</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Client</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Contract</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Billing Period</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Invoice Date</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Due Date</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Grand Total</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)' }}>Status</th>
                <th style={{ padding: '12px 16px', fontWeight: 600, color: 'var(--color-text-muted)', textAlign: 'right' }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredInvoices.map((inv) => (
                <tr key={inv.id} style={{ borderBottom: '1px solid var(--color-border)', background: selectedInvoiceIds.has(inv.id) ? 'rgba(59, 130, 246, 0.05)' : undefined }}>
                  <td style={{ padding: '14px 10px 14px 14px', textAlign: 'center' }}>
                    <input
                      type="checkbox"
                      checked={selectedInvoiceIds.has(inv.id)}
                      onChange={() => toggleSelectInvoice(inv.id)}
                      style={{ cursor: 'pointer' }}
                    />
                  </td>
                  <td style={{ padding: '14px 16px' }}>
                    <div style={{ fontWeight: 600, color: 'var(--color-primary, #0284c7)' }}>{inv.invoice_number}</div>
                    {inv.lines && inv.lines[0]?.site_name && (
                      <div style={{ fontSize: '11px', color: 'var(--color-text-muted)' }}>
                        Location: {inv.lines[0].site_name}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: '14px 16px', fontWeight: 500, color: 'var(--color-text)' }}>
                    {inv.client_name || 'Client'}
                  </td>
                  <td style={{ padding: '14px 16px', color: 'var(--color-text-muted)' }}>
                    <div>{inv.contract_code || 'CRM Contract'}</div>
                    {inv.notes && inv.notes.includes('[MODE:ATTENDANCE_RATE]') ? (
                      <span style={{ fontSize: '10.5px', fontWeight: 700, color: '#7c3aed' }}>Option 2: Attendance Rate</span>
                    ) : inv.notes && inv.notes.includes('[TSR:') ? (
                      <span style={{ fontSize: '10.5px', fontWeight: 700, color: '#16a34a' }}>Temporary Event</span>
                    ) : (
                      <span style={{ fontSize: '10.5px', fontWeight: 700, color: '#0284c7' }}>Option 1: CRM Contract Rate</span>
                    )}
                  </td>
                  <td style={{ padding: '14px 16px', color: 'var(--color-text-muted)' }}>
                    {inv.billing_month} ({inv.period_start} → {inv.period_end})
                  </td>
                  <td style={{ padding: '14px 16px', color: 'var(--color-text)' }}>
                    {inv.invoice_date}
                  </td>
                  <td style={{ padding: '14px 16px', color: 'var(--color-text-muted)' }}>
                    {inv.due_date || '—'}
                  </td>
                  <td style={{ padding: '14px 16px', fontWeight: 700, color: 'var(--color-text)' }}>
                    <div>PKR {Number(inv.grand_total).toLocaleString(undefined, { minimumFractionDigits: 2 })}</div>
                    {(() => {
                      const notesTxt = inv.notes || '';
                      const fmtMatch = notesTxt.match(/\[FMT:([A-Z0-9_]+)\]/i);
                      const resolvedFmt = fmtMatch
                        ? fmtMatch[1].toUpperCase()
                        : (Number(inv.tax_amount || 0) > 0 ? 'CHEQUE' : 'CASH');
                      const isLocked = inv.status !== 'DRAFT';
                      const labelMap: Record<string, string> = {
                        CASH: 'Cash Invoice',
                        CHEQUE: 'Cheque / Sales Tax',
                        TWO_PAGE_SUMMARY: '2-Pg Summary + ST',
                        COMPACT_SERVICES_PO: 'Services + P.O #',
                        COST_BREAKDOWN_MIN_WAGE: 'Min Wage / EOBI / SESSI',
                        TWO_PAGE_SST_REIMBURSEMENT: '2-Pg SST Reimb.',
                        TWO_PAGE_CORPORATE_REIMBURSABLE: '2-Pg Corporate Reimb.',
                      };
                      const fmtLabel = labelMap[resolvedFmt] || resolvedFmt;
                      const isBasicToggle = !isLocked && (resolvedFmt === 'CASH' || resolvedFmt === 'CHEQUE');
                      const badgeBg = isLocked
                        ? 'rgba(22, 163, 74, 0.12)'
                        : resolvedFmt === 'CASH'
                        ? 'rgba(15, 23, 42, 0.08)'
                        : 'rgba(2, 132, 199, 0.14)';
                      const badgeColor = isLocked
                        ? '#15803d'
                        : resolvedFmt === 'CASH'
                        ? '#334155'
                        : '#0284c7';

                      if (!isBasicToggle) {
                        return (
                          <span
                            title={
                              isLocked
                                ? 'Approved invoice — format and total are locked for Recovery'
                                : 'Open Preview / Print to switch format'
                            }
                            style={{
                              display: 'inline-block',
                              marginTop: '4px',
                              padding: '2px 7px',
                              borderRadius: '10px',
                              fontSize: '10.5px',
                              fontWeight: 700,
                              background: badgeBg,
                              color: badgeColor,
                            }}
                          >
                            {fmtLabel}{isLocked ? ' • Final' : ''}
                          </span>
                        );
                      }

                      return (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await setInvoiceTemplateMode(inv.id, resolvedFmt === 'CHEQUE' ? 'CASH' : 'CHEQUE');
                              loadInvoices(false);
                            } catch (err: any) {
                              alert(err?.response?.data?.error || err.message || 'Failed to update invoice format.');
                            }
                          }}
                          title="Click to switch between Cash (INVOICE) and Cheque (SALES TAX INVOICE) format"
                          style={{
                            marginTop: '4px',
                            padding: '2px 7px',
                            borderRadius: '10px',
                            border: 'none',
                            fontSize: '10.5px',
                            fontWeight: 700,
                            cursor: 'pointer',
                            background: badgeBg,
                            color: badgeColor,
                          }}
                        >
                          {fmtLabel}
                        </button>
                      );
                    })()}
                  </td>
                  <td style={{ padding: '14px 16px' }}>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '4px', alignItems: 'flex-start' }}>
                      {getStatusBadge(inv.status)}
                      {((inv.notes || '').includes('[TEMPORARY_SERVICE]') || (inv.notes || '').includes('[TSR:')) && (
                        <span
                          style={{
                            padding: '2px 7px',
                            borderRadius: '10px',
                            fontSize: '10px',
                            fontWeight: 700,
                            background:
                              inv.status === 'PAID'
                                ? 'rgba(22, 163, 74, 0.14)'
                                : ['ISSUED', 'SENT', 'PARTIALLY_PAID', 'OVERDUE'].includes(inv.status)
                                ? 'rgba(5, 150, 105, 0.12)'
                                : 'rgba(99, 102, 241, 0.12)',
                            color:
                              inv.status === 'PAID'
                                ? '#15803d'
                                : ['ISSUED', 'SENT', 'PARTIALLY_PAID', 'OVERDUE'].includes(inv.status)
                                ? '#047857'
                                : '#4338ca',
                          }}
                        >
                          {inv.status === 'PAID'
                            ? 'Completed & Paid'
                            : ['ISSUED', 'SENT', 'PARTIALLY_PAID', 'OVERDUE'].includes(inv.status)
                            ? 'Completed & Finance Approved'
                            : 'Temp Service (Auto)'}
                        </span>
                      )}
                    </div>
                  </td>
                  <td style={{ padding: '14px 16px', textAlign: 'right' }}>
                    <div style={{ display: 'flex', gap: '6px', justifyContent: 'flex-end' }}>
                      <button
                        onClick={() => handleOpenPreview(inv.id)}
                        style={{
                          padding: '4px 10px',
                          borderRadius: '4px',
                          border: '1px solid var(--color-border)',
                          background: 'var(--color-surface)',
                          color: 'var(--color-text)',
                          cursor: 'pointer',
                          fontSize: '12px'
                        }}
                      >
                        Preview / Print
                      </button>

                      {inv.status === 'DRAFT' && (
                        <>
                          <button
                            disabled={actionLoading}
                            onClick={() => handleIssueInvoice(inv.id)}
                            style={{
                              padding: '4px 10px',
                              borderRadius: '4px',
                              border: 'none',
                              background: '#16a34a',
                              color: '#ffffff',
                              cursor: 'pointer',
                              fontSize: '12px',
                              fontWeight: 600
                            }}
                          >
                            Approve & Issue
                          </button>
                          <button
                            disabled={actionLoading}
                            onClick={() => handleDeleteDraftInvoice(inv)}
                            style={{
                              padding: '4px 10px',
                              borderRadius: '4px',
                              border: '1px solid #fecaca',
                              background: '#fef2f2',
                              color: '#dc2626',
                              cursor: 'pointer',
                              fontSize: '12px',
                              fontWeight: 600
                            }}
                            title="Delete this draft invoice"
                          >
                            Delete
                          </button>
                        </>
                      )}

                      {(inv.status === 'ISSUED' || inv.status === 'SENT') && (
                        <>
                          <button
                            onClick={() => handleOpenEmailModal(inv)}
                            style={{
                              padding: '4px 10px',
                              borderRadius: '4px',
                              border: 'none',
                              background: 'var(--color-primary, #0284c7)',
                              color: '#ffffff',
                              cursor: 'pointer',
                              fontSize: '12px',
                              fontWeight: 600
                            }}
                          >
                            Send Email
                          </button>
                          {Number(inv.paid_amount || 0) <= 0 && (
                            <button
                              disabled={actionLoading}
                              onClick={() => handleRevertToDraft(inv)}
                              style={{
                                padding: '4px 10px',
                                borderRadius: '4px',
                                border: '1px solid #fcd34d',
                                background: '#fffbeb',
                                color: '#b45309',
                                cursor: 'pointer',
                                fontSize: '12px',
                                fontWeight: 600
                              }}
                              title="Reverse approval, remove from Recovery, and send back to Draft"
                            >
                              Revert to Draft
                            </button>
                          )}
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Modal: Email Invoice */}
      {emailInvoiceId && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.7)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 10000,
            padding: '20px'
          }}
        >
          <div
            style={{
              background: 'var(--color-surface)',
              borderRadius: '10px',
              border: '1px solid var(--color-border)',
              width: '100%',
              maxWidth: '500px',
              overflow: 'hidden'
            }}
          >
            <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--color-border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700, color: 'var(--color-text)' }}>
                Send Invoice via Email
              </h3>
              <button
                onClick={() => setEmailInvoiceId(null)}
                style={{ background: 'none', border: 'none', fontSize: '16px', cursor: 'pointer', color: 'var(--color-text-muted)' }}
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleSendEmail} style={{ padding: '20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
              {emailError && (
                <div style={{ padding: '8px 12px', background: 'rgba(239, 68, 68, 0.1)', color: '#ef4444', borderRadius: '6px', fontSize: '12px' }}>
                  {emailError}
                </div>
              )}
              {emailSuccess && (
                <div style={{ padding: '8px 12px', background: 'rgba(34, 197, 94, 0.1)', color: '#22c55e', borderRadius: '6px', fontSize: '12px' }}>
                  {emailSuccess}
                </div>
              )}

              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>
                  Recipient Email (Optional, defaults to client primary email)
                </label>
                <input
                  type="email"
                  placeholder="e.g. accounts@clientcorp.com"
                  value={emailTo}
                  onChange={(e) => setEmailTo(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>
                  Subject
                </label>
                <input
                  type="text"
                  required
                  value={emailSubject}
                  onChange={(e) => setEmailSubject(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-background)', color: 'var(--color-text)' }}
                />
              </div>

              {emailTemplateBundle && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '10px 12px', borderRadius: '6px', background: 'var(--color-background)', border: '1px solid var(--color-border)' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>
                      Bank Account on Invoice
                    </label>
                    <select
                      value={emailBankId}
                      onChange={(e) => setEmailBankId(e.target.value)}
                      style={{ width: '100%', padding: '7px 10px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '12.5px' }}
                    >
                      <option value="">Template Default</option>
                      {(emailTemplateBundle.bank_accounts || []).map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.account_title}{b.bank_name ? ` — ${b.bank_name}` : ''}{b.account_number ? ` (${b.account_number})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                    <div>
                      <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>
                        Left Signature (Accounts)
                      </label>
                      <select
                        value={emailLeftSigId}
                        onChange={(e) => setEmailLeftSigId(e.target.value)}
                        style={{ width: '100%', padding: '7px 8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '12px' }}
                      >
                        <option value="">None (Blank Line)</option>
                        {(emailTemplateBundle.digital_signatures || []).map((sig) => (
                          <option key={sig.id} value={sig.id}>
                            {sig.name}{sig.designation ? ` (${sig.designation})` : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label style={{ display: 'block', fontSize: '11.5px', fontWeight: 600, marginBottom: '4px', color: 'var(--color-text-muted)' }}>
                        Right Signature (G.M)
                      </label>
                      <select
                        value={emailRightSigId}
                        onChange={(e) => setEmailRightSigId(e.target.value)}
                        style={{ width: '100%', padding: '7px 8px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)', fontSize: '12px' }}
                      >
                        <option value="">None (Blank Line)</option>
                        {(emailTemplateBundle.digital_signatures || []).map((sig) => (
                          <option key={sig.id} value={sig.id}>
                            {sig.name}{sig.designation ? ` (${sig.designation})` : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>
                </div>
              )}

              <div style={{ fontSize: '12px', color: 'var(--color-text-muted)', lineHeight: '1.5' }}>
                The invoice will be dispatched via Universal Communications with complete branding, line items breakdown, and bank remittance information. Outbound senders and custom SMTP credentials can be configured anytime under <strong>Settings → Sender Identities & SMTP</strong>.
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '6px' }}>
                <button
                  type="button"
                  onClick={() => setEmailInvoiceId(null)}
                  style={{ padding: '8px 14px', borderRadius: '6px', border: '1px solid var(--color-border)', background: 'var(--color-surface)', color: 'var(--color-text)' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={actionLoading}
                  style={{ padding: '8px 18px', borderRadius: '6px', border: 'none', background: 'var(--color-primary, #0284c7)', color: '#ffffff', fontWeight: 600 }}
                >
                  {actionLoading ? 'Sending...' : 'Dispatch Email'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Print / PDF Preview Modal */}
      {previewInvoiceId && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.8)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 10000,
            padding: '24px'
          }}
        >
          <div
            style={{
              background: '#ffffff',
              color: '#0f172a',
              borderRadius: '12px',
              width: '100%',
              maxWidth: '850px',
              maxHeight: '92vh',
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.5)',
              overflow: 'hidden'
            }}
          >
            {/* Preview Toolbar */}
            <div
              style={{
                padding: '12px 20px',
                background: '#f8fafc',
                borderBottom: '1px solid #e2e8f0',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '10px',
                flexWrap: 'wrap'
              }}
            >
              <div style={{ fontWeight: 700, fontSize: '15px', color: '#1e293b' }}>
                Invoice Preview — {previewContext?.invoice?.invoice_number || previewContext?.invoice_number || ''}
                {previewContext?.is_temporary_service && (
                  <span style={{ marginLeft: '8px', fontSize: '12px', color: '#1d4ed8', fontWeight: 600 }}>
                    (Temporary Services)
                  </span>
                )}
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                {previewInvoiceId && previewContext && (
                  <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                    <span style={{ fontSize: '12px', fontWeight: 600, color: '#475569' }}>Format:</span>
                    <select
                      disabled={switchingFormat || Boolean(previewContext.is_format_locked)}
                      value={previewContext.template_mode || 'CHEQUE'}
                      title={
                        previewContext.is_format_locked
                          ? 'Approved invoice format is final and locked for Recovery. Revert to Draft to change.'
                          : 'Select invoice format'
                      }
                      onChange={async (e) => {
                        const nextMode = e.target.value as InvoiceTemplateMode;
                        setSwitchingFormat(true);
                        try {
                          const updated = await setInvoiceTemplateMode(previewInvoiceId, nextMode);
                          setPreviewContext(updated);
                          syncPreviewSelectionsFromCtx(updated);
                          loadInvoices(false);
                        } catch (err: any) {
                          alert(err?.response?.data?.error || err.message || 'Failed to switch invoice format.');
                        } finally {
                          setSwitchingFormat(false);
                        }
                      }}
                      style={{
                        padding: '6px 10px',
                        borderRadius: '6px',
                        border: '1px solid #cbd5e1',
                        background: previewContext.is_format_locked ? '#e2e8f0' : '#ffffff',
                        color: '#0f172a',
                        fontWeight: 600,
                        fontSize: '12px',
                        cursor: previewContext.is_format_locked ? 'not-allowed' : 'pointer',
                      }}
                    >
                      {(previewContext.templates?.available_formats || [
                        { code: 'CASH' as InvoiceTemplateMode, label: 'Cash (INVOICE)' },
                        { code: 'CHEQUE' as InvoiceTemplateMode, label: 'Cheque (SALES TAX)' },
                        { code: 'TWO_PAGE_SUMMARY' as InvoiceTemplateMode, label: '2-Page Summary + Sales Tax' },
                        { code: 'COMPACT_SERVICES_PO' as InvoiceTemplateMode, label: 'Services + P.O # (Compact)' },
                        { code: 'COST_BREAKDOWN_MIN_WAGE' as InvoiceTemplateMode, label: 'Cost Breakdown (Min Wage / EOBI / SESSI)' },
                        { code: 'TWO_PAGE_SST_REIMBURSEMENT' as InvoiceTemplateMode, label: '2-Page SST Reimbursement Invoice' },
                        { code: 'TWO_PAGE_CORPORATE_REIMBURSABLE' as InvoiceTemplateMode, label: '2-Page Corporate Service + Reimbursable' },
                      ]).map((f) => (
                        <option key={f.code} value={f.code}>
                          {f.label}
                        </option>
                      ))}
                    </select>
                    {previewContext.is_format_locked && (
                      <span
                        style={{
                          padding: '3px 8px',
                          borderRadius: '999px',
                          background: '#dcfce7',
                          color: '#15803d',
                          fontSize: '11px',
                          fontWeight: 700,
                        }}
                      >
                        Final Format
                      </span>
                    )}
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => setIsTemplateEditorOpen(true)}
                  style={{
                    padding: '6px 12px',
                    borderRadius: '6px',
                    border: '1px solid #cbd5e1',
                    background: '#ffffff',
                    color: '#0284c7',
                    fontWeight: 600,
                    cursor: 'pointer',
                    fontSize: '12px'
                  }}
                >
                  Edit Template
                </button>

                <button
                  type="button"
                  onClick={() => {
                    const el = printAreaRef.current;
                    if (!el) {
                      window.print();
                      return;
                    }
                    const iframe = document.createElement('iframe');
                    iframe.style.position = 'fixed';
                    iframe.style.right = '0';
                    iframe.style.bottom = '0';
                    iframe.style.width = '0';
                    iframe.style.height = '0';
                    iframe.style.border = '0';
                    document.body.appendChild(iframe);
                    const doc = iframe.contentWindow?.document;
                    if (doc) {
                      doc.open();
                      doc.write(
                        `<!DOCTYPE html><html><head><title>Invoice ${previewContext?.invoice?.invoice_number || previewContext?.invoice_number || ''}</title><style>@page{size:A4;margin:10mm;}body{margin:0;background:#fff;color:#0f172a;-webkit-print-color-adjust:exact;print-color-adjust:exact;}thead{display:table-header-group !important;}tr{page-break-inside:avoid !important;break-inside:avoid !important;}</style></head><body>${el.innerHTML}</body></html>`
                      );
                      doc.close();
                      setTimeout(() => {
                        iframe.contentWindow?.focus();
                        iframe.contentWindow?.print();
                        setTimeout(() => document.body.removeChild(iframe), 1000);
                      }, 150);
                    }
                  }}
                  style={{
                    padding: '6px 14px',
                    borderRadius: '6px',
                    border: 'none',
                    background: 'var(--color-background)',
                    color: 'var(--color-text)',
                    fontWeight: 600,
                    cursor: 'pointer',
                    fontSize: '12px'
                  }}
                >
                  Print / Save PDF
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPreviewInvoiceId(null);
                    setPreviewContext(null);
                  }}
                  style={{ background: 'none', border: 'none', fontSize: '18px', cursor: 'pointer', color: '#64748b' }}
                >
                  ✕
                </button>
              </div>
            </div>

            {/* Compact Per-Invoice Bank & Signature Selector Bar (excluded from print) */}
            {previewContext && !previewLoading && (
              <div
                style={{
                  padding: '8px 20px',
                  background: '#f1f5f9',
                  borderBottom: '1px solid #cbd5e1',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '12px',
                  flexWrap: 'wrap',
                  fontSize: '12px',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{ fontWeight: 600, color: '#334155' }}>Bank:</span>
                  <select
                    value={previewBankId}
                    onChange={(e) => setPreviewBankId(e.target.value)}
                    style={{ padding: '4px 8px', borderRadius: '5px', border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: '12px', maxWidth: '240px' }}
                  >
                    <option value="">Template Default</option>
                    {(previewContext.bank_accounts || previewContext.templates?.bank_accounts || []).map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.account_title}{b.bank_name ? ` — ${b.bank_name}` : ''}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{ fontWeight: 600, color: '#334155' }}>
                    {getActiveTplFromCtx(previewContext)?.left_signature_label || 'Left Sig'}:
                  </span>
                  <select
                    value={previewLeftSigId}
                    onChange={(e) => setPreviewLeftSigId(e.target.value)}
                    style={{ padding: '4px 8px', borderRadius: '5px', border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: '12px', maxWidth: '185px' }}
                  >
                    <option value="">None (Blank Line)</option>
                    {(previewContext.digital_signatures || previewContext.templates?.digital_signatures || []).map((sig) => (
                      <option key={sig.id} value={sig.id}>
                        {sig.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span style={{ fontWeight: 600, color: '#334155' }}>
                    {getActiveTplFromCtx(previewContext)?.right_signature_label || 'Right Sig'}:
                  </span>
                  <select
                    value={previewRightSigId}
                    onChange={(e) => setPreviewRightSigId(e.target.value)}
                    style={{ padding: '4px 8px', borderRadius: '5px', border: '1px solid #cbd5e1', background: '#ffffff', color: '#0f172a', fontSize: '12px', maxWidth: '185px' }}
                  >
                    <option value="">None (Blank Line)</option>
                    {(previewContext.digital_signatures || previewContext.templates?.digital_signatures || []).map((sig) => (
                      <option key={sig.id} value={sig.id}>
                        {sig.name}
                      </option>
                    ))}
                  </select>
                </div>

                {previewInvoiceId && previewContext.template_mode === 'COMPACT_SERVICES_PO' && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <span style={{ fontWeight: 600, color: '#334155' }}>P.O #:</span>
                    <input
                      type="text"
                      disabled={Boolean(previewContext.is_format_locked)}
                      value={previewPoNumber}
                      onChange={(e) => setPreviewPoNumber(e.target.value)}
                      onBlur={async () => {
                        if (previewContext.is_format_locked) return;
                        try {
                          const updated = await setInvoiceTemplateMode(previewInvoiceId, 'COMPACT_SERVICES_PO', previewPoNumber);
                          setPreviewContext(updated);
                        } catch {
                          // Keep local preview value if save fails silently
                        }
                      }}
                      placeholder="e.g. 7000140831"
                      style={{ padding: '4px 8px', borderRadius: '5px', border: '1px solid #cbd5e1', background: previewContext.is_format_locked ? '#e2e8f0' : '#ffffff', color: '#0f172a', fontSize: '12px', width: '130px' }}
                    />
                  </div>
                )}

                {previewInvoiceId && previewContext.template_mode === 'TWO_PAGE_CORPORATE_REIMBURSABLE' && !previewContext.is_format_locked && (
                  <button
                    type="button"
                    onClick={() => setIsCorpManualModalOpen(true)}
                    style={{
                      padding: '4px 12px',
                      borderRadius: '5px',
                      border: 'none',
                      background: '#0f766e',
                      color: '#ffffff',
                      fontWeight: 600,
                      fontSize: '12px',
                      cursor: 'pointer',
                    }}
                  >
                    Edit Manual Values
                  </button>
                )}

                {previewContext.format_computed_totals && !previewContext.is_format_locked && (
                  <div style={{ marginLeft: 'auto', fontSize: '11.5px', fontWeight: 700, color: '#0f766e' }}>
                    Final Total on Approve: PKR {Number(previewContext.format_computed_totals.grand_total || 0).toLocaleString()}
                  </div>
                )}
              </div>
            )}

            {/* Printable Invoice Body */}
            <div style={{ flex: 1, overflowY: 'auto', padding: '24px', background: '#cbd5e1' }}>
              {previewLoading || !previewContext ? (
                <div style={{ textAlign: 'center', padding: '60px', color: 'var(--color-border)', background: '#ffffff', borderRadius: '8px' }}>
                  Loading invoice preview...
                </div>
              ) : (
                <div
                  ref={printAreaRef}
                  style={
                    previewContext.template_mode === 'TWO_PAGE_SUMMARY' ||
                    previewContext.template_mode === 'TWO_PAGE_SST_REIMBURSEMENT' ||
                    previewContext.template_mode === 'TWO_PAGE_CORPORATE_REIMBURSABLE'
                      ? { background: 'transparent' }
                      : { boxShadow: '0 8px 24px rgba(15,23,42,0.18)', background: '#ffffff' }
                  }
                >
                  <InvoiceDocumentSheet
                    context={previewContext}
                    bankAccountOverride={
                      previewBankId
                        ? (previewContext.bank_accounts || previewContext.templates?.bank_accounts || []).find(
                            (b) => String(b.id) === String(previewBankId)
                          ) || null
                        : null
                    }
                    leftSignatureIdOverride={previewLeftSigId}
                    rightSignatureIdOverride={previewRightSigId}
                    poNumberOverride={previewPoNumber}
                    formatDataOverride={previewCorpData}
                  />
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* CRM Invoicing Modal */}
      <CRMInvoicingModal
        isOpen={isCRMModalOpen}
        onClose={() => setIsCRMModalOpen(false)}
        onSuccess={() => loadInvoices(false)}
      />

      {/* Multi-Tenant Cash & Cheque Invoice Template Editor Modal */}
      <InvoiceTemplateEditorModal
        isOpen={isTemplateEditorOpen}
        onClose={() => setIsTemplateEditorOpen(false)}
        onSaved={async () => {
          if (previewInvoiceId) {
            try {
              const updatedCtx = await fetchClientInvoicePreviewContext(previewInvoiceId);
              setPreviewContext(updatedCtx);
              syncPreviewSelectionsFromCtx(updatedCtx);
            } catch {
              // Ignore if preview closed concurrently
            }
          }
        }}
      />

      {/* Global Client Statutory Rates Modal (EOBI / SESSI / GLI) */}
      <ClientStatutoryRatesModal
        isOpen={isStatutoryRatesOpen}
        onClose={() => setIsStatutoryRatesOpen(false)}
        onSaved={async () => {
          if (previewInvoiceId) {
            try {
              const updatedCtx = await fetchClientInvoicePreviewContext(previewInvoiceId);
              setPreviewContext(updatedCtx);
              syncPreviewSelectionsFromCtx(updatedCtx);
            } catch {
              // Ignore if preview closed concurrently
            }
          }
          await loadInvoices(false);
        }}
      />

      {/* Per-Invoice Manual Values Modal for Format #5 (Corporate Reimbursable) */}
      <CorporateFormatManualValuesModal
        isOpen={isCorpManualModalOpen}
        initialData={previewCorpData}
        saving={savingCorpManual}
        onClose={() => setIsCorpManualModalOpen(false)}
        onSave={async (nextData) => {
          if (!previewInvoiceId) return;
          setSavingCorpManual(true);
          try {
            const updated = await setInvoiceTemplateMode(
              previewInvoiceId,
              'TWO_PAGE_CORPORATE_REIMBURSABLE',
              undefined,
              nextData
            );
            setPreviewContext(updated);
            setPreviewCorpData(updated.invoice?.format_data ? { ...updated.invoice.format_data } : { ...nextData });
            setIsCorpManualModalOpen(false);
            loadInvoices(false);
          } catch (err: any) {
            alert(err?.response?.data?.error || err.message || 'Failed to save manual values.');
          } finally {
            setSavingCorpManual(false);
          }
        }}
      />
    </div>
  );
};
