import React, { useState, useEffect } from 'react';
import {
  fetchClientStatutoryRates,
  saveClientStatutoryRates,
} from '../api';
import type { ClientStatutoryRates } from '../api';

interface ClientStatutoryRatesModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSaved?: (rates: ClientStatutoryRates) => void;
}

export const ClientStatutoryRatesModal: React.FC<ClientStatutoryRatesModalProps> = ({
  isOpen,
  onClose,
  onSaved,
}) => {
  const [eobiRate, setEobiRate] = useState<string>('0');
  const [sessiRate, setSessiRate] = useState<string>('0');
  const [gliRate, setGliRate] = useState<string>('0');
  const [meta, setMeta] = useState<{ updated_at?: string; updated_by?: string }>({});
  const [loading, setLoading] = useState<boolean>(false);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    let mounted = true;
    setLoading(true);
    setError(null);
    setSuccess(null);
    fetchClientStatutoryRates()
      .then((res) => {
        if (!mounted) return;
        setEobiRate(String(res.eobi_rate ?? 0));
        setSessiRate(String(res.sessi_rate ?? 0));
        setGliRate(String(res.gli_rate ?? 0));
        setMeta({ updated_at: res.updated_at, updated_by: res.updated_by });
      })
      .catch((err: any) => {
        if (!mounted) return;
        setError(err?.response?.data?.error || err?.message || 'Failed to load client statutory rates.');
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);

    const parsedEobi = Math.max(0, Number(eobiRate || 0));
    const parsedSessi = Math.max(0, Number(sessiRate || 0));
    const parsedGli = Math.max(0, Number(gliRate || 0));
    if (!Number.isFinite(parsedEobi) || !Number.isFinite(parsedSessi) || !Number.isFinite(parsedGli)) {
      setError('Please enter valid numeric amounts.');
      setSaving(false);
      return;
    }

    try {
      const saved = await saveClientStatutoryRates({
        eobi_rate: parsedEobi,
        sessi_rate: parsedSessi,
        gli_rate: parsedGli,
      });
      setEobiRate(String(saved.eobi_rate ?? 0));
      setSessiRate(String(saved.sessi_rate ?? 0));
      setGliRate(String(saved.gli_rate ?? 0));
      setMeta({ updated_at: saved.updated_at, updated_by: saved.updated_by });
      setSuccess('Global client EOBI, SESSI, and GLI rates saved successfully.');
      if (onSaved) onSaved(saved);
    } catch (err: any) {
      setError(err?.response?.data?.error || err?.message || 'Failed to save rates.');
    } finally {
      setSaving(false);
    }
  };

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '9px 12px',
    borderRadius: '6px',
    border: '1px solid var(--color-border, #cbd5e1)',
    background: 'var(--color-background, #f8fafc)',
    color: 'var(--color-text, #0f172a)',
    fontSize: '14px',
    fontWeight: 600,
    boxSizing: 'border-box',
  };

  const labelStyle: React.CSSProperties = {
    display: 'block',
    fontSize: '12.5px',
    fontWeight: 600,
    color: 'var(--color-text, #0f172a)',
    marginBottom: '5px',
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
          background: 'var(--color-surface, #ffffff)',
          color: 'var(--color-text, #0f172a)',
          borderRadius: '12px',
          border: '1px solid var(--color-border, #e2e8f0)',
          width: '100%',
          maxWidth: '500px',
          boxShadow: '0 25px 50px -12px rgba(0, 0, 0, 0.45)',
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            padding: '14px 20px',
            borderBottom: '1px solid var(--color-border, #e2e8f0)',
            background: 'var(--color-surface-secondary, #f8fafc)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
          }}
        >
          <div>
            <h3 style={{ margin: 0, fontSize: '15.5px', fontWeight: 700 }}>
              Client Invoice Rates — EOBI / SESSI / GLI
            </h3>
            <p style={{ margin: '2px 0 0 0', fontSize: '11.5px', color: 'var(--color-text-muted, #64748b)' }}>
              One-time company-wide per-head rates applied uniformly across all clients.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{
              background: 'none',
              border: 'none',
              fontSize: '18px',
              color: 'var(--color-text-muted, #64748b)',
              cursor: 'pointer',
            }}
          >
            ✕
          </button>
        </div>

        <form onSubmit={handleSubmit} style={{ padding: '18px 20px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div
            style={{
              padding: '10px 12px',
              borderRadius: '8px',
              background: '#eff6ff',
              border: '1px solid #bfdbfe',
              color: '#1e3a8a',
              fontSize: '12px',
              lineHeight: 1.5,
            }}
          >
            For any invoice format that includes <strong>EOBI</strong>, <strong>SESSI / PESSI</strong>, or <strong>GLI (GFL)</strong>, each rate is multiplied by guard quantity and added to the invoice total. Already-approved invoices remain locked with the rates applied at approval.
          </div>

          {error && (
            <div style={{ padding: '8px 12px', borderRadius: '6px', background: 'rgba(239, 68, 68, 0.1)', color: '#dc2626', fontSize: '12.5px', fontWeight: 600 }}>
              {error}
            </div>
          )}
          {success && (
            <div style={{ padding: '8px 12px', borderRadius: '6px', background: 'rgba(22, 163, 74, 0.12)', color: '#15803d', fontSize: '12.5px', fontWeight: 600 }}>
              {success}
            </div>
          )}

          {loading ? (
            <div style={{ padding: '24px 0', textAlign: 'center', color: 'var(--color-text-muted, #64748b)', fontSize: '13px' }}>
              Loading saved rates...
            </div>
          ) : (
            <>
              <div>
                <label style={labelStyle}>EOBI for Clients (PKR per head / month)</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={eobiRate}
                  onChange={(e) => setEobiRate(e.target.value)}
                  placeholder="e.g. 2000"
                  style={inputStyle}
                />
              </div>

              <div>
                <label style={labelStyle}>SESSI / PESSI for Clients (PKR per head / month)</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={sessiRate}
                  onChange={(e) => setSessiRate(e.target.value)}
                  placeholder="e.g. 2400"
                  style={inputStyle}
                />
              </div>

              <div>
                <label style={labelStyle}>GLI / GFL for Clients — Group Life Insurance (PKR per head / month)</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={gliRate}
                  onChange={(e) => setGliRate(e.target.value)}
                  placeholder="e.g. 500"
                  style={inputStyle}
                />
              </div>

              {meta.updated_at && (
                <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)' }}>
                  Last updated: {new Date(meta.updated_at).toLocaleString()}
                  {meta.updated_by ? ` by ${meta.updated_by}` : ''}
                </div>
              )}
            </>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px', marginTop: '4px' }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: '8px 14px',
                borderRadius: '6px',
                border: '1px solid var(--color-border, #cbd5e1)',
                background: 'var(--color-surface, #ffffff)',
                color: 'var(--color-text, #0f172a)',
                fontSize: '12.5px',
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              Close
            </button>
            <button
              type="submit"
              disabled={saving || loading}
              style={{
                padding: '8px 18px',
                borderRadius: '6px',
                border: 'none',
                background: '#0f766e',
                color: '#ffffff',
                fontSize: '12.5px',
                fontWeight: 700,
                cursor: saving || loading ? 'not-allowed' : 'pointer',
              }}
            >
              {saving ? 'Saving...' : 'Save Rates'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
