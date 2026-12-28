import React, { useState, useEffect } from 'react';
import type {
  InvoiceTemplateConfig,
  InvoiceTemplateMode,
  InvoiceTemplatesBundle,
  InvoicePreviewContext,
  DigitalSignatureItem,
} from '../api';
import { fetchInvoiceTemplates, saveInvoiceTemplates } from '../api';
import { InvoiceDocumentSheet } from './InvoiceDocumentSheet';

interface InvoiceTemplateEditorModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSaved?: (bundle: InvoiceTemplatesBundle) => void;
}

export const InvoiceTemplateEditorModal: React.FC<InvoiceTemplateEditorModalProps> = ({
  isOpen,
  onClose,
  onSaved,
}) => {
  const [activeType, setActiveType] = useState<InvoiceTemplateMode>('CHEQUE');
  const [bundle, setBundle] = useState<InvoiceTemplatesBundle | null>(null);
  const [cashForm, setCashForm] = useState<InvoiceTemplateConfig | null>(null);
  const [chequeForm, setChequeForm] = useState<InvoiceTemplateConfig | null>(null);
  const [twoPageForm, setTwoPageForm] = useState<InvoiceTemplateConfig | null>(null);
  const [compactPoForm, setCompactPoForm] = useState<InvoiceTemplateConfig | null>(null);
  const [minWageForm, setMinWageForm] = useState<InvoiceTemplateConfig | null>(null);
  const [sstReimbForm, setSstReimbForm] = useState<InvoiceTemplateConfig | null>(null);
  const [corpReimbForm, setCorpReimbForm] = useState<InvoiceTemplateConfig | null>(null);
  const [digitalSignatures, setDigitalSignatures] = useState<DigitalSignatureItem[]>([]);
  const [newSigName, setNewSigName] = useState<string>('');
  const [newSigDesignation, setNewSigDesignation] = useState<string>('');
  const [newSigImageData, setNewSigImageData] = useState<string>('');
  const [sigError, setSigError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    let mounted = true;
    const load = async () => {
      setLoading(true);
      setErrorMsg(null);
      setSuccessMsg(null);
      try {
        const res = await fetchInvoiceTemplates();
        if (!mounted) return;
        setBundle(res);
        setCashForm({ ...res.cash });
        setChequeForm({ ...res.cheque });
        setTwoPageForm(
          res.two_page_summary
            ? { ...res.two_page_summary }
            : {
                ...res.cheque,
                title: 'SALES TAX INVOICE',
                show_contract_id: true,
                contract_label: 'Contract ID No',
                show_customer_ntn: false,
                sales_tax_label: 'Add:Sales Tax on Service',
                footer_note: 'Note: With Holding Tax will be deducted on services charges',
                summary_title: 'SUMMARY',
                summary_left_signature_label: 'ACCOUNTS OFFICER',
                summary_right_signature_label: 'OPS OFFICER',
                page2_col_description_label: 'Description of Services',
                page2_service_line_prefix: 'Security Guarding Service',
                page2_salary_allowance_label: 'Salary+Allowance',
                page2_nb_label: 'N.B:',
                page2_nb_text: 'Details are attached.',
              }
        );
        setCompactPoForm(
          res.compact_services_po
            ? { ...res.compact_services_po }
            : {
                ...res.cheque,
                title: 'SALES TAX INVOICE',
                show_contract_id: false,
                show_customer_ntn: false,
                show_customer_address: true,
                show_po_number: true,
                po_label: 'P.O #',
                po_number_default: '',
                col_description_label: 'Services',
                col_amount_label: 'Total-PKR',
                sales_tax_label: 'Add:Sales Tax on Service',
                footer_note: '',
                bank_swift_code: '',
              }
        );
        setMinWageForm(
          res.cost_breakdown_min_wage
            ? { ...res.cost_breakdown_min_wage }
            : {
                ...res.cheque,
                title: 'SALES TAX INVOICE',
                show_contract_id: false,
                show_customer_ntn: true,
                col_description_label: 'Detail of Security Staff Provided',
                sales_tax_label: 'Sales Tax',
                footer_note: 'Note: Withholding Tax will be deducted on services charges',
                secondary_footer_note: 'Note: Please make the payment by 5th of each month.',
                breakdown_min_wage_label: 'Salary-Minimum Wage',
                breakdown_min_wage_rate: '',
                breakdown_eobi_label: 'Eobi',
                breakdown_eobi_rate: '',
                breakdown_sessi_label: 'Sessi',
                breakdown_sessi_rate: '',
              }
        );
        setSstReimbForm(
          res.two_page_sst_reimbursement
            ? { ...res.two_page_sst_reimbursement }
            : {
                ...res.cheque,
                title: 'SALES TAX INVOICE',
                show_contract_id: true,
                contract_label: 'Contract ID No',
                show_customer_ntn: true,
                customer_ntn_label: 'Customer NTN #',
                summary_title: 'SUMMARY',
                summary_left_signature_label: 'ACCOUNTS OFFICER',
                summary_right_signature_label: 'OPS OFFICER',
                footer_note: 'Note: Please make the payment by 5th of each month.',
                sst_service_desc: 'Security Agency Services (9818.1000)',
                sst_reimbursement_desc: 'Reimbursement of salary & allowances at actual\n(Details attached)',
                sst_col_excl_label: 'Value Exclusive of sindh sales Tax (PKRs)',
                sst_col_rate_label: 'Rate of Sales Tax (PKRs)',
                sst_col_tax_label: 'Amount of Sales Tax Payable (PKRs)',
                sst_col_incl_label: 'Value Inclusive of Sindh Sales Tax',
              }
        );
        setCorpReimbForm(
          res.two_page_corporate_reimbursable
            ? { ...res.two_page_corporate_reimbursable }
            : {
                ...res.cheque,
                title: 'Sales Tax Invoice',
                corp_page1_title: 'Sales Tax Invoice',
                corp_page2_title: 'Reimbursable Invoice',
                corp_account_code_default: "Workers' Wages",
                corp_for_company_label: res.company_defaults.company_name,
                corp_eobi_rate: '',
                corp_pessi_rate: '',
                corp_gli_rate: '',
                service_charges_label: 'Service Charges',
                sales_tax_label: 'Sales Tax',
              }
        );
        setDigitalSignatures(Array.isArray(res.digital_signatures) ? res.digital_signatures : []);
      } catch (err: any) {
        if (mounted) {
          setErrorMsg(err?.response?.data?.error || err.message || 'Failed to load company invoice templates.');
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };
    load();
    return () => {
      mounted = false;
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const currentForm =
    activeType === 'TWO_PAGE_SUMMARY'
      ? twoPageForm
      : activeType === 'COMPACT_SERVICES_PO'
      ? compactPoForm
      : activeType === 'COST_BREAKDOWN_MIN_WAGE'
      ? minWageForm
      : activeType === 'TWO_PAGE_SST_REIMBURSEMENT'
      ? sstReimbForm
      : activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE'
      ? corpReimbForm
      : activeType === 'CHEQUE'
      ? chequeForm
      : cashForm;
  const updateField = <K extends keyof InvoiceTemplateConfig>(key: K, value: InvoiceTemplateConfig[K]) => {
    if (activeType === 'TWO_PAGE_SUMMARY') {
      setTwoPageForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else if (activeType === 'COMPACT_SERVICES_PO') {
      setCompactPoForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else if (activeType === 'COST_BREAKDOWN_MIN_WAGE') {
      setMinWageForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else if (activeType === 'TWO_PAGE_SST_REIMBURSEMENT') {
      setSstReimbForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else if (activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE') {
      setCorpReimbForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else if (activeType === 'CHEQUE') {
      setChequeForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    } else {
      setCashForm((prev) => (prev ? { ...prev, [key]: value } : prev));
    }
  };

  const handleLogoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 1024 * 1024) {
      alert('Please select a logo image smaller than 1 MB.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        updateField('custom_logo_url', reader.result);
        updateField('show_logo', true);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleResetToDefaults = () => {
    if (!bundle?.company_defaults) return;
    const d = bundle.company_defaults;
    if (activeType === 'CASH' && cashForm) {
      setCashForm({
        ...cashForm,
        title: 'INVOICE',
        show_header: false,
        show_logo: false,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: false,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'Date',
        invoice_no_label: 'Invoice #',
        show_contract_id: false,
        customer_label: 'Customer Name',
        show_customer_ntn: false,
        month_label: 'Invoice Month',
        period_label: 'Invoice Period',
        col_sno_label: 'S/No',
        col_description_label: 'Detail of Security Staff Provided',
        col_qty_label: 'Qty',
        col_rate_label: 'Rate Per Head',
        col_amount_label: 'Amount',
        col_amount_sublabel: 'PKR Rupees',
        show_service_charges_row: false,
        currency_label: 'PKR',
        footer_note: 'Note: Please make the payment by 5th of each month.',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        show_bank_details: false,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
      });
    } else if (activeType === 'CHEQUE' && chequeForm) {
      setChequeForm({
        ...chequeForm,
        title: 'SALES TAX INVOICE',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'S. Tax Invoice Date',
        invoice_no_label: 'S. Tax Invoice #',
        show_contract_id: false,
        contract_label: 'Contract ID No',
        customer_label: 'Customer Name',
        show_customer_ntn: true,
        customer_ntn_label: 'Customer NTN #',
        month_label: 'Invoice Month',
        period_label: 'Invoice Period',
        col_sno_label: 'S/No',
        col_description_label: 'Detail of Security Staff Provided',
        col_qty_label: 'Qty',
        col_rate_label: 'Rate Per Head',
        col_amount_label: 'Amount',
        col_amount_sublabel: 'PKR Rupees',
        show_service_charges_row: true,
        service_charges_label: 'Service Charges',
        sales_tax_label: 'Add: Sales Tax on Service',
        currency_label: 'PKR',
        footer_note: 'Note: Please make the payment by 5th of each month.',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        show_bank_details: true,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
      });
    } else if (activeType === 'TWO_PAGE_SUMMARY' && twoPageForm) {
      setTwoPageForm({
        ...twoPageForm,
        title: 'SALES TAX INVOICE',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'S. Tax Invoice Date',
        invoice_no_label: 'S. Tax Invoice #',
        show_contract_id: true,
        contract_label: 'Contract ID No',
        customer_label: 'Customer Name',
        show_customer_ntn: false,
        customer_ntn_label: 'Customer NTN #',
        month_label: 'Invoice Month',
        period_label: 'Invoice Period',
        col_sno_label: 'S/No',
        col_description_label: 'Detail of Security Staff Provided',
        col_qty_label: 'Qty',
        col_rate_label: 'Rate',
        col_amount_label: 'Amount',
        col_amount_sublabel: 'PKR Rupees',
        show_service_charges_row: true,
        service_charges_label: 'Service Charges',
        sales_tax_label: 'Add:Sales Tax on Service',
        currency_label: 'PKR',
        footer_note: 'Note: With Holding Tax will be deducted on services charges',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        summary_title: 'SUMMARY',
        summary_left_signature_label: 'ACCOUNTS OFFICER',
        summary_right_signature_label: 'OPS OFFICER',
        page2_col_description_label: 'Description of Services',
        page2_service_line_prefix: 'Security Guarding Service',
        page2_salary_allowance_label: 'Salary+Allowance',
        page2_nb_label: 'N.B:',
        page2_nb_text: 'Details are attached.',
        show_bank_details: true,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
      });
    } else if (activeType === 'COMPACT_SERVICES_PO' && compactPoForm) {
      setCompactPoForm({
        ...compactPoForm,
        title: 'SALES TAX INVOICE',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'S. Tax Invoice Date',
        invoice_no_label: 'S. Tax Invoice #',
        show_contract_id: false,
        customer_label: 'Customer Name',
        show_customer_ntn: false,
        show_customer_address: true,
        show_po_number: true,
        po_label: 'P.O #',
        po_number_default: '',
        month_label: 'Invoice Month',
        col_sno_label: 'S/No',
        col_description_label: 'Services',
        col_amount_label: 'Total-PKR',
        sales_tax_label: 'Add:Sales Tax on Service',
        currency_label: 'PKR',
        footer_note: '',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        show_bank_details: true,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
        bank_swift_code: '',
      });
    } else if (activeType === 'COST_BREAKDOWN_MIN_WAGE' && minWageForm) {
      setMinWageForm({
        ...minWageForm,
        title: 'SALES TAX INVOICE',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'S. Tax Invoice Date',
        invoice_no_label: 'S. Tax Invoice #',
        show_contract_id: false,
        customer_label: 'Customer Name',
        show_customer_ntn: true,
        customer_ntn_label: 'Customer NTN #',
        month_label: 'Invoice Month',
        period_label: 'Invoice Period',
        col_sno_label: 'S/No',
        col_description_label: 'Detail of Security Staff Provided',
        col_qty_label: 'Qty',
        col_rate_label: 'Rate',
        col_amount_label: 'Amount',
        col_amount_sublabel: 'PKR Rupees',
        service_charges_label: 'Service Charges',
        sales_tax_label: 'Sales Tax',
        currency_label: 'PKR',
        footer_note: 'Note: Withholding Tax will be deducted on services charges',
        secondary_footer_note: 'Note: Please make the payment by 5th of each month.',
        breakdown_min_wage_label: 'Salary-Minimum Wage',
        breakdown_min_wage_rate: '',
        breakdown_eobi_label: 'Eobi',
        breakdown_eobi_rate: '',
        breakdown_sessi_label: 'Sessi',
        breakdown_sessi_rate: '',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        show_bank_details: true,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
      });
    } else if (activeType === 'TWO_PAGE_SST_REIMBURSEMENT' && sstReimbForm) {
      setSstReimbForm({
        ...sstReimbForm,
        title: 'SALES TAX INVOICE',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        date_label: 'S. Tax Invoice Date',
        invoice_no_label: 'S. Tax Invoice #',
        show_contract_id: true,
        contract_label: 'Contract ID No',
        customer_label: 'Customer Name',
        show_customer_ntn: true,
        customer_ntn_label: 'Customer NTN #',
        month_label: 'Invoice Month',
        period_label: 'Invoice Period',
        col_sno_label: 'S/No',
        col_description_label: 'Detail of Security Staff Provided',
        col_qty_label: 'Qty',
        col_rate_label: 'Rate',
        col_amount_label: 'Amount',
        col_amount_sublabel: 'PKR Rupees',
        summary_title: 'SUMMARY',
        summary_left_signature_label: 'ACCOUNTS OFFICER',
        summary_right_signature_label: 'OPS OFFICER',
        left_signature_label: 'ACCOUNTS OFFICER',
        right_signature_label: 'G.M',
        footer_note: 'Note: Please make the payment by 5th of each month.',
        show_bank_details: true,
        bank_section_title: 'Bank Detail',
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
        sst_service_desc: 'Security Agency Services (9818.1000)',
        sst_reimbursement_desc: 'Reimbursement of salary & allowances at actual\n(Details attached)',
        sst_col_excl_label: 'Value Exclusive of sindh sales Tax (PKRs)',
        sst_col_rate_label: 'Rate of Sales Tax (PKRs)',
        sst_col_tax_label: 'Amount of Sales Tax Payable (PKRs)',
        sst_col_incl_label: 'Value Inclusive of Sindh Sales Tax',
      });
    } else if (activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE' && corpReimbForm) {
      setCorpReimbForm({
        ...corpReimbForm,
        title: 'Sales Tax Invoice',
        corp_page1_title: 'Sales Tax Invoice',
        corp_page2_title: 'Reimbursable Invoice',
        show_header: true,
        show_logo: true,
        company_name: d.company_name,
        address: d.address,
        phone: d.phone,
        website: d.website,
        email: d.email,
        custom_logo_url: '',
        show_tax_numbers: true,
        ntn: d.ntn,
        strn: d.strn,
        corp_account_code_default: "Workers' Wages",
        corp_for_company_label: d.company_name,
        corp_eobi_rate: '',
        corp_pessi_rate: '',
        corp_gli_rate: '',
        service_charges_label: 'Service Charges',
        sales_tax_label: 'Sales Tax',
        show_bank_details: true,
        selected_bank_account_id: '',
        bank_account_title: d.bank_account_title,
        bank_account_number: d.bank_account_number,
        bank_name: d.bank_name,
        bank_iban: d.bank_iban,
      });
    }
  };

  const handleSignatureFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSigError(null);
    const file = e.target.files?.[0];
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/jpg', 'image/webp'].includes(file.type)) {
      setSigError('Please upload a PNG, JPG, or WebP signature image.');
      e.target.value = '';
      return;
    }
    if (file.size > 1024 * 1024) {
      setSigError('Signature image must be smaller than 1 MB.');
      e.target.value = '';
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setNewSigImageData(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleAddSignatureToLibrary = () => {
    setSigError(null);
    const cleanName = newSigName.trim();
    if (!cleanName) {
      setSigError('Please enter a signatory name/label (e.g. Ali Raza - Accounts).');
      return;
    }
    if (!newSigImageData) {
      setSigError('Please choose a signature image file first.');
      return;
    }
    const newItem: DigitalSignatureItem = {
      id: `sig-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      name: cleanName,
      designation: newSigDesignation.trim(),
      image_data: newSigImageData,
    };
    setDigitalSignatures((prev) => [...prev, newItem]);
    setNewSigName('');
    setNewSigDesignation('');
    setNewSigImageData('');
  };

  const handleDeleteSignature = (sigId: string) => {
    setDigitalSignatures((prev) => prev.filter((s) => s.id !== sigId));
    setCashForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setChequeForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setTwoPageForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setCompactPoForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setMinWageForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setSstReimbForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
    setCorpReimbForm((prev) =>
      prev
        ? {
            ...prev,
            left_signature_id: prev.left_signature_id === sigId ? '' : prev.left_signature_id,
            right_signature_id: prev.right_signature_id === sigId ? '' : prev.right_signature_id,
          }
        : prev
    );
  };

  const handleSelectTemplateBank = (bankId: string) => {
    updateField('selected_bank_account_id', bankId);
    if (!bankId) return;
    const bank = (bundle?.bank_accounts || []).find((b) => String(b.id) === String(bankId));
    if (bank) {
      const bankPatch = {
        selected_bank_account_id: bankId,
        bank_account_title: bank.account_title || '',
        bank_account_number: bank.account_number || '',
        bank_name: bank.bank_name || '',
        bank_iban: bank.iban || '',
      };
      if (activeType === 'TWO_PAGE_SUMMARY') {
        setTwoPageForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else if (activeType === 'COMPACT_SERVICES_PO') {
        setCompactPoForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else if (activeType === 'COST_BREAKDOWN_MIN_WAGE') {
        setMinWageForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else if (activeType === 'TWO_PAGE_SST_REIMBURSEMENT') {
        setSstReimbForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else if (activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE') {
        setCorpReimbForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else if (activeType === 'CHEQUE') {
        setChequeForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      } else {
        setCashForm((prev) => (prev ? { ...prev, ...bankPatch } : prev));
      }
    }
  };

  const handleSave = async () => {
    if (!cashForm || !chequeForm) return;
    setSaving(true);
    setErrorMsg(null);
    setSuccessMsg(null);
    try {
      const updated = await saveInvoiceTemplates({
        cash: cashForm,
        cheque: chequeForm,
        two_page_summary: twoPageForm || undefined,
        compact_services_po: compactPoForm || undefined,
        cost_breakdown_min_wage: minWageForm || undefined,
        two_page_sst_reimbursement: sstReimbForm || undefined,
        two_page_corporate_reimbursable: corpReimbForm || undefined,
        digital_signatures: digitalSignatures,
      });
      setBundle(updated);
      setCashForm({ ...updated.cash });
      setChequeForm({ ...updated.cheque });
      if (updated.two_page_summary) setTwoPageForm({ ...updated.two_page_summary });
      if (updated.compact_services_po) setCompactPoForm({ ...updated.compact_services_po });
      if (updated.cost_breakdown_min_wage) setMinWageForm({ ...updated.cost_breakdown_min_wage });
      if (updated.two_page_sst_reimbursement) setSstReimbForm({ ...updated.two_page_sst_reimbursement });
      if (updated.two_page_corporate_reimbursable) setCorpReimbForm({ ...updated.two_page_corporate_reimbursable });
      setDigitalSignatures(Array.isArray(updated.digital_signatures) ? updated.digital_signatures : []);
      setSuccessMsg('Saved templates, bank defaults, and digital signatures for this company.');
      if (onSaved) onSaved(updated);
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.error || err.message || 'Failed to save templates.');
    } finally {
      setSaving(false);
    }
  };

  // Sample multi-tenant live preview context driven by active company's data
  const sampleContext: InvoicePreviewContext | null =
    currentForm && bundle
      ? activeType === 'TWO_PAGE_SUMMARY'
        ? {
            template_mode: 'TWO_PAGE_SUMMARY',
            calculation_mode: 'CONTRACT_RATE',
            amount_in_words: 'One Million One Hundred Twenty Two Thousand and Twenty Seven Only.',
            service_charges: {
              has_breakdown: true,
              per_guard: 3000,
              quantity: 21,
              amount: 63000,
              guards_subtotal: 1116987,
              sales_tax_basis: 'SERVICE_CHARGES',
              sales_tax_rate: 8,
              sales_tax_amount: 5040,
            },
            company: {
              id: bundle.company_defaults.company_id,
              name: currentForm.company_name || bundle.company_defaults.company_name,
              logo_url: bundle.company_defaults.logo_url,
              address: currentForm.address,
              phone: currentForm.phone,
              email: currentForm.email,
              website: currentForm.website,
              ntn: currentForm.ntn,
              strn: currentForm.strn,
            },
            client: {
              id: 'sample-client',
              name: 'Sample Corporate Client',
              ntn: '3657889-4',
              billing_address: 'Corporate Head Office',
            },
            contract: {
              id: 'sample-contract',
              contract_number: 'SC/005-013/024',
              title: 'Security Services Contract',
              client_name: 'Sample Corporate Client',
            },
            invoice: {
              id: 'sample-inv-tp',
              invoice_number: 'INV/024-011/00126',
              contract_code: 'SC/005-013/024',
              invoice_date: '2026-11-24',
              due_date: '2026-12-24',
              billing_month: '2026-11',
              period_start: '2026-11-01',
              period_end: '2026-11-30',
              payment_terms: 'NET_30',
              subtotal: 1116987,
              tax_rate: 8,
              tax_amount: 5040,
              grand_total: 1122027,
              paid_amount: 0,
              status: 'DRAFT',
              notes: '',
              terms_and_conditions: '',
            },
            lines: [
              { id: 'tp-1', line_type: 'REGULAR_SERVICE', description: 'Supervisor', site_name: 'West Wharf', quantity: 2, unit_rate: 62900, line_subtotal: 125800, tax_rate: 0, tax_amount: 0, total_amount: 125800 },
              { id: 'tp-2', line_type: 'REGULAR_SERVICE', description: 'Security Guards', site_name: 'West Wharf', quantity: 3, unit_rate: 53200, line_subtotal: 159600, tax_rate: 0, tax_amount: 0, total_amount: 159600 },
              { id: 'tp-3', line_type: 'REGULAR_SERVICE', description: 'Reliever for (04 days off every month)', site_name: 'West Wharf', quantity: 1, unit_rate: 53200, line_subtotal: 53200, tax_rate: 0, tax_amount: 0, total_amount: 53200 },
              { id: 'tp-4', line_type: 'REGULAR_SERVICE', description: 'Supervisor', site_name: 'Port Qasim', quantity: 2, unit_rate: 62900, line_subtotal: 125800, tax_rate: 0, tax_amount: 0, total_amount: 125800 },
              { id: 'tp-5', line_type: 'REGULAR_SERVICE', description: 'Security Guards', site_name: 'Port Qasim', quantity: 8, unit_rate: 53200, line_subtotal: 425600, tax_rate: 0, tax_amount: 0, total_amount: 425600 },
              { id: 'tp-6', line_type: 'REGULAR_SERVICE', description: 'Reliever for (04 days off every month)', site_name: 'Port Qasim', quantity: 2, unit_rate: 53200, line_subtotal: 106400, tax_rate: 0, tax_amount: 0, total_amount: 106400 },
              { id: 'tp-7', line_type: 'REGULAR_SERVICE', description: 'Security Guards', site_name: 'Sukkur', quantity: 2, unit_rate: 53200, line_subtotal: 106400, tax_rate: 0, tax_amount: 0, total_amount: 106400 },
              { id: 'tp-8', line_type: 'REGULAR_SERVICE', description: 'Reliever for (04 days off every month)', site_name: 'Sukkur', quantity: 1, unit_rate: 53200, line_subtotal: 14187, tax_rate: 0, tax_amount: 0, total_amount: 14187 },
            ],
            bank_details: {
              bank_name: currentForm.bank_name,
              account_title: currentForm.bank_account_title,
              account_number: currentForm.bank_account_number,
              iban: currentForm.bank_iban,
            },
            bank_accounts: bundle.bank_accounts || [],
            digital_signatures: digitalSignatures,
            templates: bundle,
          }
        : activeType === 'COMPACT_SERVICES_PO'
        ? {
            template_mode: 'COMPACT_SERVICES_PO',
            calculation_mode: 'CONTRACT_RATE',
            amount_in_words: 'One Hundred Sixty Five Thousand Seven Hundred and Eighty Only.',
            service_charges: {
              has_breakdown: false,
              per_guard: 0,
              quantity: 1,
              amount: 0,
              guards_subtotal: 153500,
              sales_tax_basis: 'TOTAL_SALE',
              sales_tax_rate: 8,
              sales_tax_amount: 12280,
            },
            company: {
              id: bundle.company_defaults.company_id,
              name: currentForm.company_name || bundle.company_defaults.company_name,
              logo_url: bundle.company_defaults.logo_url,
              address: currentForm.address,
              phone: currentForm.phone,
              email: currentForm.email,
              website: currentForm.website,
              ntn: currentForm.ntn,
              strn: currentForm.strn,
            },
            client: {
              id: 'sample-client-po',
              name: 'Sample Corporate Client',
              ntn: '',
              billing_address: 'Suite 601-603, Progressive Plaza, Beaumont Road\nKarachi, Sindh, Pakistan 75530',
            },
            invoice: {
              id: 'sample-inv-po',
              invoice_number: 'INV/000/0012715',
              po_number: currentForm.po_number_default || '7000140831',
              invoice_date: '2026-12-11',
              due_date: '2027-01-11',
              billing_month: '2026-10',
              period_start: '2026-10-19',
              period_end: '2026-10-21',
              payment_terms: 'NET_30',
              subtotal: 153500,
              tax_rate: 8,
              tax_amount: 12280,
              grand_total: 165780,
              paid_amount: 0,
              status: 'DRAFT',
              notes: '',
              terms_and_conditions: '',
            },
            lines: [
              {
                id: 'cp-1',
                line_type: 'TEMPORARY_SERVICE',
                description: 'Secure Car & CPO Services in Karachi — 19-10-2026 to 21-10-2026',
                site_name: 'Karachi',
                quantity: 1,
                unit_rate: 153500,
                line_subtotal: 153500,
                tax_rate: 8,
                tax_amount: 12280,
                total_amount: 165780,
              },
            ],
            bank_details: {
              bank_name: currentForm.bank_name,
              account_title: currentForm.bank_account_title,
              account_number: currentForm.bank_account_number,
              iban: currentForm.bank_iban,
            },
            bank_accounts: bundle.bank_accounts || [],
            digital_signatures: digitalSignatures,
            templates: bundle,
          }
        : activeType === 'COST_BREAKDOWN_MIN_WAGE'
        ? {
            template_mode: 'COST_BREAKDOWN_MIN_WAGE',
            calculation_mode: 'CONTRACT_RATE',
            amount_in_words: 'One Hundred Two Thousand Six Hundred and Ninety Four Only.',
            service_charges: {
              has_breakdown: true,
              per_guard: 6416,
              quantity: 2,
              amount: 12832,
              guards_subtotal: 88800,
              sales_tax_basis: 'SERVICE_CHARGES',
              sales_tax_rate: 8,
              sales_tax_amount: 1062,
            },
            company: {
              id: bundle.company_defaults.company_id,
              name: currentForm.company_name || bundle.company_defaults.company_name,
              logo_url: bundle.company_defaults.logo_url,
              address: currentForm.address,
              phone: currentForm.phone,
              email: currentForm.email,
              website: currentForm.website,
              ntn: currentForm.ntn,
              strn: currentForm.strn,
            },
            client: {
              id: 'sample-client-mw',
              name: 'M/s Sample Corporate Client Ltd',
              ntn: '4405274-0',
              billing_address: 'Main Commercial Office',
            },
            invoice: {
              id: 'sample-inv-mw',
              invoice_number: 'INV/151-012/0012619',
              invoice_date: '2026-11-24',
              due_date: '2026-12-24',
              billing_month: '2026-12',
              period_start: '2026-12-01',
              period_end: '2026-12-31',
              payment_terms: 'NET_30',
              subtotal: 101632,
              tax_rate: 8,
              tax_amount: 1062,
              grand_total: 102694,
              paid_amount: 0,
              status: 'DRAFT',
              notes: '',
              terms_and_conditions: '',
            },
            lines: [
              {
                id: 'mw-1',
                line_type: 'REGULAR_SERVICE',
                description: 'Security Guards',
                site_name: 'Main Site',
                quantity: 2,
                unit_rate: 50816,
                line_subtotal: 101632,
                tax_rate: 8,
                tax_amount: 1062,
                total_amount: 102694,
              },
            ],
            bank_details: {
              bank_name: currentForm.bank_name,
              account_title: currentForm.bank_account_title,
              account_number: currentForm.bank_account_number,
              iban: currentForm.bank_iban,
            },
            bank_accounts: bundle.bank_accounts || [],
            digital_signatures: digitalSignatures,
            templates: {
              ...bundle,
              cost_breakdown_min_wage: {
                ...currentForm,
                breakdown_min_wage_rate: currentForm.breakdown_min_wage_rate || '40000',
                breakdown_eobi_rate: currentForm.breakdown_eobi_rate || '2000',
                breakdown_sessi_rate: currentForm.breakdown_sessi_rate || '2400',
              },
            },
          }
        : activeType === 'TWO_PAGE_SST_REIMBURSEMENT'
        ? {
            template_mode: 'TWO_PAGE_SST_REIMBURSEMENT',
            calculation_mode: 'CONTRACT_RATE',
            amount_in_words: 'Seven Hundred Twenty Six Thousand and Four Hundred Only.',
            service_charges: {
              has_breakdown: true,
              per_guard: 5600,
              quantity: 16,
              amount: 89600,
              guards_subtotal: 726400,
              sales_tax_basis: 'SERVICE_CHARGES',
              sales_tax_rate: 8,
              sales_tax_amount: 7168,
            },
            company: {
              id: bundle.company_defaults.company_id,
              name: currentForm.company_name || bundle.company_defaults.company_name,
              logo_url: bundle.company_defaults.logo_url,
              address: currentForm.address,
              phone: currentForm.phone,
              email: currentForm.email,
              website: currentForm.website,
              ntn: currentForm.ntn,
              strn: currentForm.strn,
            },
            client: {
              id: 'sample-client-sst',
              name: 'Sample Industrial Client (Unit 01)',
              ntn: '0711483-4',
              billing_address: 'Industrial Area',
            },
            contract: {
              id: 'sample-contract-sst',
              contract_number: 'SC/05-13/038',
              title: 'Security Services Contract',
              client_name: 'Sample Industrial Client (Unit 01)',
            },
            invoice: {
              id: 'sample-inv-sst',
              invoice_number: 'INV/038-012/0012615',
              contract_code: 'SC/05-13/038',
              invoice_date: '2026-12-02',
              due_date: '2027-01-02',
              billing_month: '2026-12',
              period_start: '2026-12-01',
              period_end: '2026-12-31',
              payment_terms: 'NET_30',
              subtotal: 726400,
              tax_rate: 8,
              tax_amount: 7168,
              grand_total: 823168,
              paid_amount: 0,
              status: 'DRAFT',
              notes: '',
              terms_and_conditions: '',
            },
            lines: [
              { id: 'sst-1', line_type: 'REGULAR_SERVICE', description: 'Security Guards', site_name: 'Unit 01', quantity: 12, unit_rate: 45400, line_subtotal: 544800, tax_rate: 0, tax_amount: 0, total_amount: 544800 },
              { id: 'sst-2', line_type: 'REGULAR_SERVICE', description: 'CPO', site_name: 'Unit 01', quantity: 4, unit_rate: 45400, line_subtotal: 181600, tax_rate: 0, tax_amount: 0, total_amount: 181600 },
            ],
            bank_details: {
              bank_name: currentForm.bank_name,
              account_title: currentForm.bank_account_title,
              account_number: currentForm.bank_account_number,
              iban: currentForm.bank_iban,
            },
            bank_accounts: bundle.bank_accounts || [],
            digital_signatures: digitalSignatures,
            templates: bundle,
          }
        : activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE'
        ? {
            template_mode: 'TWO_PAGE_CORPORATE_REIMBURSABLE',
            calculation_mode: 'CONTRACT_RATE',
            amount_in_words: 'One Hundred Forty Eight Thousand Three Hundred and Twenty Six Only.',
            service_charges: {
              has_breakdown: true,
              per_guard: 7000,
              quantity: 19,
              amount: 127867,
              guards_subtotal: 802500,
              sales_tax_basis: 'SERVICE_CHARGES',
              sales_tax_rate: 16,
              sales_tax_amount: 20459,
            },
            company: {
              id: bundle.company_defaults.company_id,
              name: currentForm.company_name || bundle.company_defaults.company_name,
              logo_url: bundle.company_defaults.logo_url,
              address: currentForm.address,
              phone: currentForm.phone,
              email: currentForm.email,
              website: currentForm.website,
              ntn: currentForm.ntn,
              strn: currentForm.strn,
            },
            client: {
              id: 'sample-client-corp',
              name: 'Sample Manufacturing Client (Pvt.) Ltd',
              ntn: '1234567-8',
              strn: '3277876123456',
              billing_address: '0.75 KM Off Main Industrial Road,\nLahore, Pakistan',
            },
            invoice: {
              id: 'sample-inv-corp',
              invoice_number: 'INV/274-012/0012652',
              invoice_date: '2026-11-26',
              due_date: '2026-12-26',
              billing_month: '2026-11',
              period_start: '2026-11-01',
              period_end: '2026-11-30',
              payment_terms: 'NET_30',
              subtotal: 802500,
              tax_rate: 16,
              tax_amount: 20459,
              grand_total: 148326,
              paid_amount: 0,
              status: 'DRAFT',
              notes: '',
              terms_and_conditions: '',
              format_data: {
                overtime: '48788',
                eobi: '36000',
                pessi: '45600',
                gli: '9500',
                canteen_deduction: '26625',
                education_cess: '91730',
              },
            },
            lines: [
              { id: 'corp-1', line_type: 'REGULAR_SERVICE', description: 'Security Guards', site_name: 'Plant', quantity: 19, unit_rate: 42237, line_subtotal: 802500, tax_rate: 16, tax_amount: 20459, total_amount: 822959 },
            ],
            bank_details: {
              bank_name: currentForm.bank_name,
              account_title: currentForm.bank_account_title,
              account_number: currentForm.bank_account_number,
              iban: currentForm.bank_iban,
            },
            bank_accounts: bundle.bank_accounts || [],
            digital_signatures: digitalSignatures,
            templates: bundle,
          }
        : {
          template_mode: activeType,
          calculation_mode: 'CONTRACT_RATE',
          amount_in_words:
            activeType === 'CHEQUE'
              ? 'Eighty Eight Thousand One Hundred and Forty Seven Only.'
              : 'Two Hundred and Fifty Two Thousand Only.',
          service_charges: {
            has_breakdown: activeType === 'CHEQUE',
            per_guard: 3000,
            quantity: 3,
            amount: 9000,
            guards_subtotal: 87427,
            sales_tax_basis: 'SERVICE_CHARGES',
            sales_tax_rate: 8,
            sales_tax_amount: 720,
          },
          company: {
            id: bundle.company_defaults.company_id,
            name: currentForm.company_name || bundle.company_defaults.company_name,
            logo_url: bundle.company_defaults.logo_url,
            address: currentForm.address,
            phone: currentForm.phone,
            email: currentForm.email,
            website: currentForm.website,
            ntn: currentForm.ntn,
            strn: currentForm.strn,
          },
          client: {
            id: 'sample-client',
            name: 'Sample Client (Main Site)',
            ntn: '1847659-7',
            billing_address: 'Main Commercial Site',
          },
          contract: {
            id: 'sample-contract',
            contract_number: 'SC-CONTRACT-001',
            title: 'Security Services Contract',
            client_name: 'Sample Client (Main Site)',
          },
          invoice: {
            id: 'sample-inv',
            invoice_number: 'INV-202611-001',
            contract_code: 'SC-CONTRACT-001',
            invoice_date: '2026-10-01',
            due_date: '2026-10-31',
            billing_month: '2026-10',
            period_start: '2026-10-01',
            period_end: '2026-10-31',
            payment_terms: 'NET_30',
            subtotal: activeType === 'CHEQUE' ? 87427 : 252000,
            tax_rate: activeType === 'CHEQUE' ? 8 : 0,
            tax_amount: activeType === 'CHEQUE' ? 720 : 0,
            grand_total: activeType === 'CHEQUE' ? 88147 : 252000,
            paid_amount: 0,
            status: 'DRAFT',
            notes: '',
            terms_and_conditions: '',
          },
          lines: [
            {
              id: 'line-1',
              line_type: 'REGULAR_SERVICE',
              description: activeType === 'CHEQUE' ? 'Security Guards' : 'Security Guard (Main Site)',
              site_name: 'Main Site',
              quantity: activeType === 'CHEQUE' ? 3 : 6,
              unit_rate: activeType === 'CHEQUE' ? 29142 : 42000,
              line_subtotal: activeType === 'CHEQUE' ? 87427 : 252000,
              tax_rate: activeType === 'CHEQUE' ? 8 : 0,
              tax_amount: activeType === 'CHEQUE' ? 720 : 0,
              total_amount: activeType === 'CHEQUE' ? 88147 : 252000,
            },
          ],
          bank_details: {
            bank_name: currentForm.bank_name,
            account_title: currentForm.bank_account_title,
            account_number: currentForm.bank_account_number,
            iban: currentForm.bank_iban,
          },
          bank_accounts: bundle.bank_accounts || [],
          digital_signatures: digitalSignatures,
          templates: bundle,
        }
      : null;

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '7px 10px',
    borderRadius: '6px',
    border: '1px solid var(--color-border, #cbd5e1)',
    background: 'var(--color-surface, #ffffff)',
    color: 'var(--color-text, #0f172a)',
    fontSize: '12.5px',
  };

  const labelStyle: React.CSSProperties = {
    display: 'block',
    fontSize: '11px',
    fontWeight: 600,
    color: 'var(--color-text-muted, #64748b)',
    marginBottom: '4px',
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(15, 23, 42, 0.78)',
        backdropFilter: 'blur(4px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 10020,
        padding: '16px',
      }}
    >
      <div
        style={{
          background: 'var(--color-surface, #ffffff)',
          color: 'var(--color-text, #0f172a)',
          borderRadius: '14px',
          width: '100%',
          maxWidth: '1320px',
          height: '92vh',
          display: 'flex',
          flexDirection: 'column',
          border: '1px solid var(--color-border, #e2e8f0)',
          overflow: 'hidden',
          boxShadow: '0 25px 50px -12px rgba(0,0,0,0.4)',
        }}
      >
        {/* Top Modal Header */}
        <div
          style={{
            padding: '14px 20px',
            borderBottom: '1px solid var(--color-border, #e2e8f0)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '12px',
            flexWrap: 'wrap',
            background: 'var(--color-surface-secondary, #f8fafc)',
          }}
        >
          <div>
            <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700 }}>
              Edit Company Invoice Templates (Cash & Cheque / Sales Tax)
            </h3>
            <p style={{ margin: '2px 0 0 0', fontSize: '12px', color: 'var(--color-text-muted, #64748b)' }}>
              Active tenant: <strong>{bundle?.company_defaults.company_name || '...'}</strong> — templates save separately per company.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => setActiveType('CASH')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'CASH' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'CASH' ? '#0f172a' : 'var(--color-surface, #ffffff)',
                color: activeType === 'CASH' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Cash Template (INVOICE)
            </button>
            <button
              type="button"
              onClick={() => setActiveType('CHEQUE')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'CHEQUE' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'CHEQUE' ? '#0284c7' : 'var(--color-surface, #ffffff)',
                color: activeType === 'CHEQUE' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Cheque Template (SALES TAX INVOICE)
            </button>
            <button
              type="button"
              onClick={() => setActiveType('TWO_PAGE_SUMMARY')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'TWO_PAGE_SUMMARY' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'TWO_PAGE_SUMMARY' ? '#7c3aed' : 'var(--color-surface, #ffffff)',
                color: activeType === 'TWO_PAGE_SUMMARY' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              2-Page Summary Format
            </button>
            <button
              type="button"
              onClick={() => setActiveType('COMPACT_SERVICES_PO')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'COMPACT_SERVICES_PO' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'COMPACT_SERVICES_PO' ? '#0f766e' : 'var(--color-surface, #ffffff)',
                color: activeType === 'COMPACT_SERVICES_PO' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Services + P.O # Format
            </button>
            <button
              type="button"
              onClick={() => setActiveType('COST_BREAKDOWN_MIN_WAGE')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'COST_BREAKDOWN_MIN_WAGE' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'COST_BREAKDOWN_MIN_WAGE' ? '#b45309' : 'var(--color-surface, #ffffff)',
                color: activeType === 'COST_BREAKDOWN_MIN_WAGE' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Min Wage / EOBI Format
            </button>
            <button
              type="button"
              onClick={() => setActiveType('TWO_PAGE_SST_REIMBURSEMENT')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'TWO_PAGE_SST_REIMBURSEMENT' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'TWO_PAGE_SST_REIMBURSEMENT' ? '#1d4ed8' : 'var(--color-surface, #ffffff)',
                color: activeType === 'TWO_PAGE_SST_REIMBURSEMENT' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              SST Reimbursement (2-Pg)
            </button>
            <button
              type="button"
              onClick={() => setActiveType('TWO_PAGE_CORPORATE_REIMBURSABLE')}
              style={{
                padding: '7px 14px',
                borderRadius: '6px',
                border: activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE' ? 'none' : '1px solid var(--color-border, #cbd5e1)',
                background: activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE' ? '#047857' : 'var(--color-surface, #ffffff)',
                color: activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE' ? '#ffffff' : 'var(--color-text, #0f172a)',
                fontWeight: 600,
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Corporate Reimbursable (2-Pg)
            </button>
            <button
              type="button"
              onClick={handleResetToDefaults}
              style={{
                padding: '7px 12px',
                borderRadius: '6px',
                border: '1px solid var(--color-border, #cbd5e1)',
                background: 'var(--color-surface, #ffffff)',
                color: 'var(--color-text, var(--color-border))',
                fontSize: '12px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Reset Defaults
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving || loading}
              style={{
                padding: '7px 16px',
                borderRadius: '6px',
                border: 'none',
                background: '#16a34a',
                color: '#ffffff',
                fontSize: '12.5px',
                fontWeight: 700,
                cursor: saving ? 'not-allowed' : 'pointer',
              }}
            >
              {saving ? 'Saving...' : 'Save Company Templates'}
            </button>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: '7px 12px',
                borderRadius: '6px',
                border: '1px solid var(--color-border, #cbd5e1)',
                background: 'var(--color-surface, #ffffff)',
                fontSize: '12.5px',
                cursor: 'pointer',
              }}
            >
              Close
            </button>
          </div>
        </div>

        {(errorMsg || successMsg) && (
          <div
            style={{
              padding: '8px 20px',
              background: errorMsg ? 'rgba(239,68,68,0.12)' : 'rgba(34,197,94,0.12)',
              color: errorMsg ? '#dc2626' : '#16a34a',
              fontSize: '12.5px',
              fontWeight: 600,
            }}
          >
            {errorMsg || successMsg}
          </div>
        )}

        {/* Body Split: Form Left | Live Preview Right */}
        {loading || !currentForm ? (
          <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--color-text-muted)' }}>
            Loading company invoice template settings...
          </div>
        ) : (
          <div style={{ flex: 1, display: 'grid', gridTemplateColumns: '460px 1fr', minHeight: 0 }}>
            {/* Left Scrollable Controls */}
            <div
              style={{
                padding: '16px 20px',
                borderRight: '1px solid var(--color-border, #e2e8f0)',
                overflowY: 'auto',
                display: 'flex',
                flexDirection: 'column',
                gap: '16px',
              }}
            >
              {/* Section 1: Header & Company Branding */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '12px', border: '1px solid var(--color-border, #e2e8f0)', borderRadius: '8px' }}>
                <div style={{ fontSize: '12px', fontWeight: 700, textTransform: 'uppercase', color: '#0284c7' }}>
                  1. Company Header & Logo
                </div>
                <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', fontSize: '12px' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={currentForm.show_header}
                      onChange={(e) => updateField('show_header', e.target.checked)}
                    />
                    Show Company Header
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={currentForm.show_logo}
                      onChange={(e) => updateField('show_logo', e.target.checked)}
                    />
                    Show Company Logo
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={currentForm.show_tax_numbers}
                      onChange={(e) => updateField('show_tax_numbers', e.target.checked)}
                    />
                    Show NTN / S. Tax No
                  </label>
                </div>

                <div>
                  <label style={labelStyle}>Invoice Document Title</label>
                  <input
                    style={inputStyle}
                    value={currentForm.title}
                    onChange={(e) => updateField('title', e.target.value)}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Company Display Name</label>
                  <input
                    style={inputStyle}
                    value={currentForm.company_name}
                    onChange={(e) => updateField('company_name', e.target.value)}
                  />
                </div>
                <div>
                  <label style={labelStyle}>Office Address</label>
                  <textarea
                    rows={2}
                    style={{ ...inputStyle, resize: 'vertical' }}
                    value={currentForm.address}
                    onChange={(e) => updateField('address', e.target.value)}
                  />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                  <div>
                    <label style={labelStyle}>Phone(s)</label>
                    <input style={inputStyle} value={currentForm.phone} onChange={(e) => updateField('phone', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Website</label>
                    <input style={inputStyle} value={currentForm.website} onChange={(e) => updateField('website', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Email</label>
                    <input style={inputStyle} value={currentForm.email} onChange={(e) => updateField('email', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Upload Custom Logo (optional)</label>
                    <input type="file" accept="image/*" onChange={handleLogoUpload} style={{ fontSize: '11px', width: '100%' }} />
                  </div>
                </div>
                {currentForm.custom_logo_url && (
                  <button
                    type="button"
                    onClick={() => updateField('custom_logo_url', '')}
                    style={{ alignSelf: 'flex-start', padding: '4px 10px', fontSize: '11px', borderRadius: '4px', border: '1px solid #ef4444', color: '#ef4444', background: 'transparent', cursor: 'pointer' }}
                  >
                    Remove Custom Logo (Use Company Default)
                  </button>
                )}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                  <div>
                    <label style={labelStyle}>NTN No</label>
                    <input style={inputStyle} value={currentForm.ntn} onChange={(e) => updateField('ntn', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>S. Tax No</label>
                    <input style={inputStyle} value={currentForm.strn} onChange={(e) => updateField('strn', e.target.value)} />
                  </div>
                </div>
              </div>

              {/* Section 2: Metadata & Table Columns */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '12px', border: '1px solid var(--color-border, #e2e8f0)', borderRadius: '8px' }}>
                <div style={{ fontSize: '12px', fontWeight: 700, textTransform: 'uppercase', color: '#0284c7' }}>
                  2. Labels, Columns & Tax Breakdown
                </div>
                <div style={{ display: 'flex', gap: '14px', flexWrap: 'wrap', fontSize: '12px' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input type="checkbox" checked={currentForm.show_contract_id} onChange={(e) => updateField('show_contract_id', e.target.checked)} />
                    Show Contract ID No
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input type="checkbox" checked={currentForm.show_customer_ntn} onChange={(e) => updateField('show_customer_ntn', e.target.checked)} />
                    Show Customer NTN #
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                    <input type="checkbox" checked={currentForm.show_service_charges_row} onChange={(e) => updateField('show_service_charges_row', e.target.checked)} />
                    Show Service Charges Row
                  </label>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                  <div>
                    <label style={labelStyle}>Date Label</label>
                    <input style={inputStyle} value={currentForm.date_label} onChange={(e) => updateField('date_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Invoice # Label</label>
                    <input style={inputStyle} value={currentForm.invoice_no_label} onChange={(e) => updateField('invoice_no_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Description Column</label>
                    <input style={inputStyle} value={currentForm.col_description_label} onChange={(e) => updateField('col_description_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Rate Column</label>
                    <input style={inputStyle} value={currentForm.col_rate_label} onChange={(e) => updateField('col_rate_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Service Charges Label</label>
                    <input style={inputStyle} value={currentForm.service_charges_label} onChange={(e) => updateField('service_charges_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Sales Tax Label</label>
                    <input style={inputStyle} value={currentForm.sales_tax_label} onChange={(e) => updateField('sales_tax_label', e.target.value)} />
                  </div>
                </div>
                {activeType === 'TWO_PAGE_SUMMARY' && (
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px', paddingTop: '8px', borderTop: '1px dashed var(--color-border, #cbd5e1)' }}>
                    <div>
                      <label style={labelStyle}>Page 1 Summary Title</label>
                      <input style={inputStyle} value={currentForm.summary_title || 'SUMMARY'} onChange={(e) => updateField('summary_title', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Page 2 Description Header</label>
                      <input style={inputStyle} value={currentForm.page2_col_description_label || 'Description of Services'} onChange={(e) => updateField('page2_col_description_label', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Page 2 Service Line Prefix</label>
                      <input style={inputStyle} value={currentForm.page2_service_line_prefix || 'Security Guarding Service'} onChange={(e) => updateField('page2_service_line_prefix', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Salary+Allowance Label</label>
                      <input style={inputStyle} value={currentForm.page2_salary_allowance_label || 'Salary+Allowance'} onChange={(e) => updateField('page2_salary_allowance_label', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Page 1 Left Sign Title</label>
                      <input style={inputStyle} value={currentForm.summary_left_signature_label || 'ACCOUNTS OFFICER'} onChange={(e) => updateField('summary_left_signature_label', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Page 1 Right Sign Title</label>
                      <input style={inputStyle} value={currentForm.summary_right_signature_label || 'OPS OFFICER'} onChange={(e) => updateField('summary_right_signature_label', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>N.B. Heading</label>
                      <input style={inputStyle} value={currentForm.page2_nb_label || 'N.B:'} onChange={(e) => updateField('page2_nb_label', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>N.B. Text</label>
                      <input style={inputStyle} value={currentForm.page2_nb_text || 'Details are attached.'} onChange={(e) => updateField('page2_nb_text', e.target.value)} />
                    </div>
                  </div>
                )}
                {activeType === 'COMPACT_SERVICES_PO' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', paddingTop: '8px', borderTop: '1px dashed var(--color-border, #cbd5e1)' }}>
                    <div style={{ display: 'flex', gap: '14px', flexWrap: 'wrap', fontSize: '12px' }}>
                      <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                        <input type="checkbox" checked={currentForm.show_customer_address !== false} onChange={(e) => updateField('show_customer_address', e.target.checked)} />
                        Show Customer Address
                      </label>
                      <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer' }}>
                        <input type="checkbox" checked={currentForm.show_po_number !== false} onChange={(e) => updateField('show_po_number', e.target.checked)} />
                        Show P.O # Row
                      </label>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>P.O Label</label>
                        <input style={inputStyle} value={currentForm.po_label || 'P.O #'} onChange={(e) => updateField('po_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Default P.O # (Optional)</label>
                        <input style={inputStyle} value={currentForm.po_number_default || ''} onChange={(e) => updateField('po_number_default', e.target.value)} placeholder="e.g. 7000140831" />
                      </div>
                      <div>
                        <label style={labelStyle}>Amount Column Header</label>
                        <input style={inputStyle} value={currentForm.col_amount_label || 'Total-PKR'} onChange={(e) => updateField('col_amount_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Bank Swift Code</label>
                        <input style={inputStyle} value={currentForm.bank_swift_code || ''} onChange={(e) => updateField('bank_swift_code', e.target.value)} placeholder="e.g. HABBPKKA" />
                      </div>
                    </div>
                  </div>
                )}
                {activeType === 'COST_BREAKDOWN_MIN_WAGE' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', paddingTop: '8px', borderTop: '1px dashed var(--color-border, #cbd5e1)' }}>
                    <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)' }}>
                      Always displays the 5-row Min Wage / EOBI / SESSI / Service Charges / Sales Tax table. Enter per-head rates below to populate exact amounts.
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>Min Wage Label</label>
                        <input style={inputStyle} value={currentForm.breakdown_min_wage_label || 'Salary-Minimum Wage'} onChange={(e) => updateField('breakdown_min_wage_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Min Wage Rate / Head</label>
                        <input style={inputStyle} type="number" value={currentForm.breakdown_min_wage_rate || ''} onChange={(e) => updateField('breakdown_min_wage_rate', e.target.value)} placeholder="e.g. 40000" />
                      </div>
                      <div>
                        <label style={labelStyle}>EOBI Label</label>
                        <input style={inputStyle} value={currentForm.breakdown_eobi_label || 'Eobi'} onChange={(e) => updateField('breakdown_eobi_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>EOBI Rate / Head</label>
                        <input style={inputStyle} type="number" value={currentForm.breakdown_eobi_rate || ''} onChange={(e) => updateField('breakdown_eobi_rate', e.target.value)} placeholder="e.g. 2000" />
                      </div>
                      <div>
                        <label style={labelStyle}>SESSI Label</label>
                        <input style={inputStyle} value={currentForm.breakdown_sessi_label || 'Sessi'} onChange={(e) => updateField('breakdown_sessi_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>SESSI Rate / Head</label>
                        <input style={inputStyle} type="number" value={currentForm.breakdown_sessi_rate || ''} onChange={(e) => updateField('breakdown_sessi_rate', e.target.value)} placeholder="e.g. 2400" />
                      </div>
                    </div>
                    <div>
                      <label style={labelStyle}>Bottom Payment Note (Below Signatures)</label>
                      <input style={inputStyle} value={currentForm.secondary_footer_note || ''} onChange={(e) => updateField('secondary_footer_note', e.target.value)} placeholder="Note: Please make the payment by 5th of each month." />
                    </div>
                  </div>
                )}
                {activeType === 'TWO_PAGE_SST_REIMBURSEMENT' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', paddingTop: '8px', borderTop: '1px dashed var(--color-border, #cbd5e1)' }}>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>Page 1 Summary Title</label>
                        <input style={inputStyle} value={currentForm.summary_title || 'SUMMARY'} onChange={(e) => updateField('summary_title', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Page 1 Right Sign Title</label>
                        <input style={inputStyle} value={currentForm.summary_right_signature_label || 'OPS OFFICER'} onChange={(e) => updateField('summary_right_signature_label', e.target.value)} />
                      </div>
                    </div>
                    <div>
                      <label style={labelStyle}>Row 1 Service Description (with Tariff Code)</label>
                      <input style={inputStyle} value={currentForm.sst_service_desc || 'Security Agency Services (9818.1000)'} onChange={(e) => updateField('sst_service_desc', e.target.value)} />
                    </div>
                    <div>
                      <label style={labelStyle}>Row 2 Reimbursement Description</label>
                      <textarea rows={2} style={{ ...inputStyle, resize: 'vertical' }} value={currentForm.sst_reimbursement_desc || 'Reimbursement of salary & allowances at actual\n(Details attached)'} onChange={(e) => updateField('sst_reimbursement_desc', e.target.value)} />
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>Excl. Tax Col Header</label>
                        <input style={inputStyle} value={currentForm.sst_col_excl_label || ''} onChange={(e) => updateField('sst_col_excl_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Tax Rate Col Header</label>
                        <input style={inputStyle} value={currentForm.sst_col_rate_label || ''} onChange={(e) => updateField('sst_col_rate_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Tax Amount Col Header</label>
                        <input style={inputStyle} value={currentForm.sst_col_tax_label || ''} onChange={(e) => updateField('sst_col_tax_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Incl. Tax Col Header</label>
                        <input style={inputStyle} value={currentForm.sst_col_incl_label || ''} onChange={(e) => updateField('sst_col_incl_label', e.target.value)} />
                      </div>
                    </div>
                  </div>
                )}
                {activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE' && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', paddingTop: '8px', borderTop: '1px dashed var(--color-border, #cbd5e1)' }}>
                    <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)' }}>
                      Deductions (Canteen / Conveyance) and all 9 &ldquo;Others:&rdquo; amounts are entered per invoice using &ldquo;Edit Manual Values&rdquo; inside Invoice Preview.
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>Page 1 Title</label>
                        <input style={inputStyle} value={currentForm.corp_page1_title || 'Sales Tax Invoice'} onChange={(e) => updateField('corp_page1_title', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Page 2 Title</label>
                        <input style={inputStyle} value={currentForm.corp_page2_title || 'Reimbursable Invoice'} onChange={(e) => updateField('corp_page2_title', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Default Account Code</label>
                        <input style={inputStyle} value={currentForm.corp_account_code_default || "Workers' Wages"} onChange={(e) => updateField('corp_account_code_default', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>&ldquo;For,&rdquo; Company Legal Name</label>
                        <input style={inputStyle} value={currentForm.corp_for_company_label || ''} onChange={(e) => updateField('corp_for_company_label', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Default EOBI Rate / Head</label>
                        <input type="number" style={inputStyle} value={currentForm.corp_eobi_rate || ''} onChange={(e) => updateField('corp_eobi_rate', e.target.value)} placeholder="e.g. 2150" />
                      </div>
                      <div>
                        <label style={labelStyle}>Default PESSI Rate / Head</label>
                        <input type="number" style={inputStyle} value={currentForm.corp_pessi_rate || ''} onChange={(e) => updateField('corp_pessi_rate', e.target.value)} placeholder="e.g. 2580" />
                      </div>
                      <div>
                        <label style={labelStyle}>Default GLI Rate / Head</label>
                        <input type="number" style={inputStyle} value={currentForm.corp_gli_rate || ''} onChange={(e) => updateField('corp_gli_rate', e.target.value)} placeholder="e.g. 500" />
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Section 3: Signatures, Note & Bank Details */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', padding: '12px', border: '1px solid var(--color-border, #e2e8f0)', borderRadius: '8px' }}>
                <div style={{ fontSize: '12px', fontWeight: 700, textTransform: 'uppercase', color: '#0284c7' }}>
                  3. Signatures, Payment Note &amp; Bank Detail
                </div>
                <div>
                  <label style={labelStyle}>Footer Payment Note</label>
                  <input style={inputStyle} value={currentForm.footer_note} onChange={(e) => updateField('footer_note', e.target.value)} />
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                  <div>
                    <label style={labelStyle}>Left Signature Title</label>
                    <input style={inputStyle} value={currentForm.left_signature_label} onChange={(e) => updateField('left_signature_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Right Signature Title</label>
                    <input style={inputStyle} value={currentForm.right_signature_label} onChange={(e) => updateField('right_signature_label', e.target.value)} />
                  </div>
                  <div>
                    <label style={labelStyle}>Default Left Signature Image</label>
                    <select
                      style={inputStyle}
                      value={currentForm.left_signature_id || ''}
                      onChange={(e) => updateField('left_signature_id', e.target.value)}
                    >
                      <option value="">— None (Blank Line) —</option>
                      {digitalSignatures.map((sig) => (
                        <option key={sig.id} value={sig.id}>
                          {sig.name}{sig.designation ? ` (${sig.designation})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label style={labelStyle}>Default Right Signature Image</label>
                    <select
                      style={inputStyle}
                      value={currentForm.right_signature_id || ''}
                      onChange={(e) => updateField('right_signature_id', e.target.value)}
                    >
                      <option value="">— None (Blank Line) —</option>
                      {digitalSignatures.map((sig) => (
                        <option key={sig.id} value={sig.id}>
                          {sig.name}{sig.designation ? ` (${sig.designation})` : ''}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {/* Digital Signatures Library (Saved once, selectable per invoice) */}
                <div style={{ padding: '10px', borderRadius: '6px', background: 'var(--color-surface-secondary, #f8fafc)', border: '1px solid var(--color-border, #e2e8f0)', display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  <div style={{ fontSize: '11.5px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>
                    Digital Signatures Library ({digitalSignatures.length})
                  </div>
                  <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)' }}>
                    Upload signatures once (PNG/JPG/WebP, max 1 MB). Click &ldquo;Save Company Templates&rdquo; to persist.
                  </div>

                  {digitalSignatures.length > 0 && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                      {digitalSignatures.map((sig) => (
                        <div
                          key={sig.id}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            gap: '8px',
                            padding: '6px 8px',
                            background: 'var(--color-surface, #ffffff)',
                            border: '1px solid var(--color-border, #e2e8f0)',
                            borderRadius: '6px',
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
                            <img
                              src={sig.image_data}
                              alt={sig.name}
                              style={{ height: '30px', width: '64px', objectFit: 'contain', background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '4px', padding: '2px' }}
                            />
                            <div style={{ minWidth: 0 }}>
                              <div style={{ fontSize: '12px', fontWeight: 600, color: 'var(--color-text, #0f172a)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                                {sig.name}
                              </div>
                              {sig.designation && (
                                <div style={{ fontSize: '10.5px', color: 'var(--color-text-muted, #64748b)' }}>{sig.designation}</div>
                              )}
                            </div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleDeleteSignature(sig.id)}
                            style={{ padding: '3px 8px', fontSize: '11px', borderRadius: '4px', border: '1px solid #fecaca', background: '#fef2f2', color: '#dc2626', cursor: 'pointer', fontWeight: 600 }}
                          >
                            Remove
                          </button>
                        </div>
                      ))}
                    </div>
                  )}

                  {sigError && (
                    <div style={{ fontSize: '11px', color: '#dc2626', fontWeight: 600 }}>{sigError}</div>
                  )}

                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px' }}>
                    <input
                      style={inputStyle}
                      placeholder="Signature Name *"
                      value={newSigName}
                      onChange={(e) => setNewSigName(e.target.value)}
                    />
                    <input
                      style={inputStyle}
                      placeholder="Designation (optional)"
                      value={newSigDesignation}
                      onChange={(e) => setNewSigDesignation(e.target.value)}
                    />
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={handleSignatureFileSelect}
                      style={{ fontSize: '11px', flex: 1, minWidth: '160px' }}
                    />
                    <button
                      type="button"
                      onClick={handleAddSignatureToLibrary}
                      style={{ padding: '5px 10px', fontSize: '11.5px', borderRadius: '5px', border: 'none', background: '#0f172a', color: '#ffffff', fontWeight: 600, cursor: 'pointer' }}
                    >
                      + Add Signature
                    </button>
                  </div>
                  {newSigImageData && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '11px', color: '#059669' }}>
                      <img src={newSigImageData} alt="Preview" style={{ height: '28px', maxWidth: '90px', objectFit: 'contain', background: '#ffffff', border: '1px solid #cbd5e1', borderRadius: '4px', padding: '2px' }} />
                      Ready to add
                    </div>
                  )}
                </div>

                <label style={{ display: 'flex', alignItems: 'center', gap: '6px', cursor: 'pointer', fontSize: '12px' }}>
                  <input type="checkbox" checked={currentForm.show_bank_details} onChange={(e) => updateField('show_bank_details', e.target.checked)} />
                  Show Bank Detail Block on Invoice
                </label>
                {currentForm.show_bank_details && (
                  <>
                    <div>
                      <label style={labelStyle}>Select Default Company Bank Account</label>
                      <select
                        style={inputStyle}
                        value={currentForm.selected_bank_account_id || ''}
                        onChange={(e) => handleSelectTemplateBank(e.target.value)}
                      >
                        <option value="">— Custom / Manual Fields Below —</option>
                        {(bundle?.bank_accounts || []).map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.account_title}{b.bank_name ? ` — ${b.bank_name}` : ''}{b.account_number ? ` (${b.account_number})` : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                      <div>
                        <label style={labelStyle}>Bank A/C Title</label>
                        <input style={inputStyle} value={currentForm.bank_account_title} onChange={(e) => updateField('bank_account_title', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Bank A/C No</label>
                        <input style={inputStyle} value={currentForm.bank_account_number} onChange={(e) => updateField('bank_account_number', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>Bank Name</label>
                        <input style={inputStyle} value={currentForm.bank_name} onChange={(e) => updateField('bank_name', e.target.value)} />
                      </div>
                      <div>
                        <label style={labelStyle}>IBAN No</label>
                        <input style={inputStyle} value={currentForm.bank_iban} onChange={(e) => updateField('bank_iban', e.target.value)} />
                      </div>
                    </div>
                  </>
                )}
              </div>
            </div>

            {/* Right Live Preview Pane */}
            <div style={{ background: '#e2e8f0', overflowY: 'auto', padding: '24px' }}>
              <div
                style={{
                  maxWidth: '790px',
                  margin: '0 auto',
                  boxShadow:
                    activeType === 'TWO_PAGE_SUMMARY' ||
                    activeType === 'TWO_PAGE_SST_REIMBURSEMENT' ||
                    activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE'
                      ? 'none'
                      : '0 10px 25px rgba(15,23,42,0.18)',
                  background:
                    activeType === 'TWO_PAGE_SUMMARY' ||
                    activeType === 'TWO_PAGE_SST_REIMBURSEMENT' ||
                    activeType === 'TWO_PAGE_CORPORATE_REIMBURSABLE'
                      ? 'transparent'
                      : '#ffffff',
                }}
              >
                {sampleContext && (
                  <InvoiceDocumentSheet
                    context={sampleContext}
                    modeOverride={activeType}
                    templateOverride={currentForm}
                    digitalSignaturesOverride={digitalSignatures}
                    leftSignatureIdOverride={currentForm.left_signature_id || ''}
                    rightSignatureIdOverride={currentForm.right_signature_id || ''}
                    bankAccountOverride={
                      currentForm.selected_bank_account_id
                        ? (bundle?.bank_accounts || []).find((b) => String(b.id) === String(currentForm.selected_bank_account_id)) || null
                        : null
                    }
                  />
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

