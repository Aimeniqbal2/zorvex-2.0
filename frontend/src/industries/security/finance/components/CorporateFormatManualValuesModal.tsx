import React, { useState, useEffect } from 'react';
import type { CorporateFormatData } from '../api';

interface CorporateFormatManualValuesModalProps {
  isOpen: boolean;
  initialData: CorporateFormatData;
  saving: boolean;
  onClose: () => void;
  onSave: (data: CorporateFormatData) => void;
}

const OTHERS_FIELDS: Array<{ key: keyof CorporateFormatData; label: string }> = [
  { key: 'workers_conveyance', label: "Workers' Conveyance" },
  { key: 'workers_gratuity', label: "Workers' Gratuity" },
  { key: 'workers_uniforms', label: "Workers' Uniforms" },
  { key: 'medical_screening', label: 'Medical Screening' },
  { key: 'hygienic_checkup', label: 'Hygienic Check-up' },
  { key: 'education_cess', label: 'Education Cess' },
  { key: 'workers_canteen', label: "Workers' Canteen" },
  { key: 'drivers_charges', label: 'Drivers (Conveyance,Meal,Toll Taxes)' },
  { key: 'workers_handbook_charges', label: 'Others:(Workers Hand Book)charges' },
];

export const CorporateFormatManualValuesModal: React.FC<CorporateFormatManualValuesModalProps> = ({
  isOpen,
  initialData,
  saving,
  onClose,
  onSave,
}) => {
  const [form, setForm] = useState<CorporateFormatData>({});

  useEffect(() => {
    if (isOpen) {
      setForm({ ...(initialData || {}) });
    }
  }, [isOpen, initialData]);

  if (!isOpen) return null;

  const setField = (k: keyof CorporateFormatData, v: string) => {
    setForm((prev) => ({ ...prev, [k]: v }));
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '7px 10px',
    borderRadius: '6px',
    border: '1px solid #cbd5e1',
    background: '#ffffff',
    color: '#0f172a',
    fontSize: '12.5px',
  };

  const labelStyle: React.CSSProperties = {
    display: 'block',
    fontSize: '11px',
    fontWeight: 600,
    color: '#475569',
    marginBottom: '3px',
  };

  return (
    <div
      style={{
        position: 'fixed',
        inset: 0,
        background: 'rgba(15, 23, 42, 0.72)',
        backdropFilter: 'blur(3px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 10030,
        padding: '16px',
      }}
    >
      <div
        style={{
          background: '#ffffff',
          color: '#0f172a',
          borderRadius: '12px',
          width: '100%',
          maxWidth: '680px',
          maxHeight: '90vh',
          display: 'flex',
          flexDirection: 'column',
          boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.45)',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            padding: '14px 20px',
            borderBottom: '1px solid #e2e8f0',
            background: '#f8fafc',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
          }}
        >
          <div>
            <h3 style={{ margin: 0, fontSize: '15px', fontWeight: 700, color: '#0f172a' }}>
              Edit Manual Values — 2-Page Corporate Reimbursable Invoice
            </h3>
            <p style={{ margin: '2px 0 0 0', fontSize: '11.5px', color: '#64748b' }}>
              Values entered here save specifically for this invoice and update Preview, Print PDF &amp; Email.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'none', border: 'none', fontSize: '18px', color: '#64748b', cursor: 'pointer' }}
          >
            ✕
          </button>
        </div>

        <div style={{ flex: 1, overflowY: 'auto', padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          {/* Upper Deductions (Highlighted) */}
          <div style={{ padding: '12px', borderRadius: '8px', background: '#fef2f2', border: '1px solid #fecaca' }}>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#991b1b', marginBottom: '8px' }}>
              Upper Section Deductions (Subtracted from Grand Total)
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              <div>
                <label style={labelStyle}>Canteen Deduction (Guards)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.canteen_deduction || ''}
                  onChange={(e) => setField('canteen_deduction', e.target.value)}
                  placeholder="e.g. 26625"
                />
              </div>
              <div>
                <label style={labelStyle}>Conveyance Deduction</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.conveyance_deduction || ''}
                  onChange={(e) => setField('conveyance_deduction', e.target.value)}
                  placeholder="0"
                />
              </div>
            </div>
          </div>

          {/* All 9 Others Items */}
          <div style={{ padding: '12px', borderRadius: '8px', background: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a', marginBottom: '8px' }}>
              Others Section (All 9 Manual Entries)
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              {OTHERS_FIELDS.map((f) => (
                <div key={f.key}>
                  <label style={labelStyle}>{f.label}</label>
                  <input
                    type="number"
                    step="0.01"
                    style={inputStyle}
                    value={form[f.key] || ''}
                    onChange={(e) => setField(f.key, e.target.value)}
                    placeholder="0"
                  />
                </div>
              ))}
            </div>
          </div>

          {/* Optional Upper Section Manual Overrides */}
          <div style={{ padding: '12px', borderRadius: '8px', background: '#ffffff', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: '12px', fontWeight: 700, color: '#334155', marginBottom: '4px' }}>
              Optional Upper Overrides (Leave blank to use automatic invoice values)
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', marginTop: '8px' }}>
              <div>
                <label style={labelStyle}>Account Code</label>
                <input
                  type="text"
                  style={inputStyle}
                  value={form.account_code || ''}
                  onChange={(e) => setField('account_code', e.target.value)}
                  placeholder="Workers' Wages"
                />
              </div>
              <div>
                <label style={labelStyle}>Service Charges Override (Page 1)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.service_charges_override || ''}
                  onChange={(e) => setField('service_charges_override', e.target.value)}
                  placeholder="Auto from invoice"
                />
              </div>
              <div>
                <label style={labelStyle}>Gross Wages Override (Page 2)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.gross_wages_override || ''}
                  onChange={(e) => setField('gross_wages_override', e.target.value)}
                  placeholder="Auto from invoice"
                />
              </div>
              <div>
                <label style={labelStyle}>Overtime</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.overtime || ''}
                  onChange={(e) => setField('overtime', e.target.value)}
                  placeholder="0"
                />
              </div>
              <div>
                <label style={labelStyle}>Arrears - Wages</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.arrears_wages || ''}
                  onChange={(e) => setField('arrears_wages', e.target.value)}
                  placeholder="0"
                />
              </div>
              <div>
                <label style={labelStyle}>Arrears - Overtime</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.arrears_ot || ''}
                  onChange={(e) => setField('arrears_ot', e.target.value)}
                  placeholder="0"
                />
              </div>
              <div>
                <label style={labelStyle}>Allowances</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.allowances || ''}
                  onChange={(e) => setField('allowances', e.target.value)}
                  placeholder="0"
                />
              </div>
              <div>
                <label style={labelStyle}>EOBI (Amount Override)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.eobi || ''}
                  onChange={(e) => setField('eobi', e.target.value)}
                  placeholder="Auto from template rate"
                />
              </div>
              <div>
                <label style={labelStyle}>PESSI (Amount Override)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.pessi || ''}
                  onChange={(e) => setField('pessi', e.target.value)}
                  placeholder="Auto from template rate"
                />
              </div>
              <div>
                <label style={labelStyle}>GLI (Amount Override)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.gli || ''}
                  onChange={(e) => setField('gli', e.target.value)}
                  placeholder="Auto from template rate"
                />
              </div>
              <div>
                <label style={labelStyle}>Reimbursable Sales Tax % (Page 2)</label>
                <input
                  type="number"
                  step="0.01"
                  style={inputStyle}
                  value={form.reimb_sales_tax_rate || ''}
                  onChange={(e) => setField('reimb_sales_tax_rate', e.target.value)}
                  placeholder="0"
                />
              </div>
            </div>
          </div>
        </div>

        <div
          style={{
            padding: '12px 20px',
            borderTop: '1px solid #e2e8f0',
            background: '#f8fafc',
            display: 'flex',
            justifyContent: 'flex-end',
            gap: '8px',
          }}
        >
          <button
            type="button"
            onClick={onClose}
            style={{
              padding: '7px 14px',
              borderRadius: '6px',
              border: '1px solid #cbd5e1',
              background: '#ffffff',
              color: '#334155',
              fontSize: '12.5px',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={saving}
            onClick={() => onSave(form)}
            style={{
              padding: '7px 16px',
              borderRadius: '6px',
              border: 'none',
              background: '#0f766e',
              color: '#ffffff',
              fontSize: '12.5px',
              fontWeight: 700,
              cursor: saving ? 'not-allowed' : 'pointer',
            }}
          >
            {saving ? 'Saving...' : 'Save Manual Values'}
          </button>
        </div>
      </div>
    </div>
  );
};
