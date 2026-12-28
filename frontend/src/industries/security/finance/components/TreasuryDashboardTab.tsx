import React, { useState, useEffect } from 'react';
import type {
  TreasuryDashboardData,
  AccountStatementLedger,
  BankAccountType,
  ChartOfAccount
} from '../api';
import {
  fetchTreasuryDashboard,
  fetchAccountStatementLedger,
  setAccountOpeningBalance,
  createContraTransfer,
  createBankAccount,
  updateBankAccount,
  fetchChartOfAccounts
} from '../api';

interface Props {
  onNavigateToVouchers?: () => void;
  onNavigateToCheques?: () => void;
}

export const TreasuryDashboardTab: React.FC<Props> = ({ onNavigateToVouchers, onNavigateToCheques }) => {
  const [data, setData] = useState<TreasuryDashboardData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Statement Drawer State
  const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
  const [statementData, setStatementData] = useState<AccountStatementLedger | null>(null);
  const [stmtLoading, setStmtLoading] = useState<boolean>(false);
  const [stmtStartDate, setStmtStartDate] = useState<string>('');
  const [stmtEndDate, setStmtEndDate] = useState<string>('');

  // Contra Modal State
  const [showContraModal, setShowContraModal] = useState<boolean>(false);
  const [contraFromAccount, setContraFromAccount] = useState<string>('');
  const [contraToAccount, setContraToAccount] = useState<string>('');
  const [contraAmount, setContraAmount] = useState<string>('');
  const [contraDate, setContraDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [contraRef, setContraRef] = useState<string>('');
  const [contraDesc, setContraDesc] = useState<string>('');
  const [contraSubmitting, setContraSubmitting] = useState<boolean>(false);
  const [contraError, setContraError] = useState<string | null>(null);

  // Opening Balance Modal State
  const [showOpeningModal, setShowOpeningModal] = useState<boolean>(false);
  const [openingAccountId, setOpeningAccountId] = useState<string>('');
  const [openingAmount, setOpeningAmount] = useState<string>('');
  const [openingDate, setOpeningDate] = useState<string>(new Date().toISOString().split('T')[0]);
  const [openingRef, setOpeningRef] = useState<string>('');
  const [openingSubmitting, setOpeningSubmitting] = useState<boolean>(false);
  const [openingError, setOpeningError] = useState<string | null>(null);

  // Add / Edit Treasury Account Modal State
  const [showAccountModal, setShowAccountModal] = useState<boolean>(false);
  const [editingAccountId, setEditingAccountId] = useState<string | null>(null);
  const [accType, setAccType] = useState<BankAccountType>('BANK');
  const [accTitle, setAccTitle] = useState<string>('');
  const [accBankName, setAccBankName] = useState<string>('');
  const [accBranchName, setAccBranchName] = useState<string>('');
  const [accNumber, setAccNumber] = useState<string>('');
  const [accIban, setAccIban] = useState<string>('');
  const [accGlAccountId, setAccGlAccountId] = useState<string>('');
  const [accOpeningBalance, setAccOpeningBalance] = useState<string>('');
  const [accIsActive, setAccIsActive] = useState<boolean>(true);
  const [assetGlAccounts, setAssetGlAccounts] = useState<ChartOfAccount[]>([]);
  const [accSubmitting, setAccSubmitting] = useState<boolean>(false);
  const [accError, setAccError] = useState<string | null>(null);

  const loadAssetGlAccounts = async () => {
    try {
      const list = await fetchChartOfAccounts({ account_type: 'ASSET', is_active: true });
      const postable = (Array.isArray(list) ? list : []).filter(
        (a) => a && a.is_active && !a.is_header && a.allow_posting
      );
      setAssetGlAccounts(postable);
      return postable;
    } catch {
      return [];
    }
  };

  const handleOpenAddAccount = async () => {
    setEditingAccountId(null);
    setAccType('BANK');
    setAccTitle('');
    setAccBankName('');
    setAccBranchName('');
    setAccNumber('');
    setAccIban('');
    setAccOpeningBalance('');
    setAccIsActive(true);
    setAccError(null);
    setShowAccountModal(true);
    const gls = assetGlAccounts.length > 0 ? assetGlAccounts : await loadAssetGlAccounts();
    const defaultBankGl =
      gls.find((g) => g.account_name.toLowerCase().includes('bank')) ||
      gls.find((g) => g.account_name.toLowerCase().includes('cash')) ||
      gls[0];
    setAccGlAccountId(defaultBankGl ? defaultBankGl.id : '');
  };

  const handleOpenEditAccount = async (acc: TreasuryDashboardData['accounts'][number]) => {
    setEditingAccountId(acc.id);
    setAccType((acc.account_type as BankAccountType) || 'BANK');
    setAccTitle(acc.account_title || '');
    setAccBankName(acc.bank_name || '');
    setAccBranchName(acc.branch_name || '');
    setAccNumber(acc.account_number || '');
    setAccIban(acc.iban || '');
    setAccOpeningBalance('');
    setAccIsActive(acc.is_active !== false);
    setAccGlAccountId(acc.chart_of_account || '');
    setAccError(null);
    setShowAccountModal(true);
    if (assetGlAccounts.length === 0) {
      await loadAssetGlAccounts();
    }
  };

  const handleSaveAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accTitle.trim()) {
      setAccError('Account title is required.');
      return;
    }
    if (!accGlAccountId) {
      setAccError('Please select a linked Asset GL Account.');
      return;
    }
    try {
      setAccSubmitting(true);
      setAccError(null);
      const payload: Record<string, any> = {
        account_type: accType,
        account_title: accTitle.trim(),
        bank_name: accBankName.trim(),
        branch_name: accBranchName.trim(),
        account_number: accNumber.trim(),
        iban: accIban.trim(),
        chart_of_account: accGlAccountId,
        is_active: accIsActive,
      };
      if (editingAccountId) {
        await updateBankAccount(editingAccountId, payload);
      } else {
        const created = await createBankAccount(payload);
        const obVal = parseFloat(accOpeningBalance || '0');
        if (created?.id && Number.isFinite(obVal) && obVal !== 0) {
          try {
            await setAccountOpeningBalance(created.id, {
              amount: obVal,
              opening_date: new Date().toISOString().split('T')[0],
              reference: 'Initial Opening Balance',
            });
          } catch (obErr: any) {
            setAccError(
              `Account created, but opening balance could not be set: ${obErr?.response?.data?.detail || obErr?.message || 'Error'}`
            );
            loadDashboard();
            return;
          }
        }
      }
      setShowAccountModal(false);
      await loadDashboard();
    } catch (err: any) {
      const d = err?.response?.data;
      const msg =
        (typeof d === 'string' && d) ||
        d?.detail ||
        d?.account_number?.[0] ||
        d?.chart_of_account?.[0] ||
        d?.account_title?.[0] ||
        d?.iban?.[0] ||
        (d && typeof d === 'object' ? Object.values(d).flat().join(' ') : '') ||
        err?.message ||
        'Failed to save treasury account.';
      setAccError(String(msg));
    } finally {
      setAccSubmitting(false);
    }
  };

  const loadDashboard = async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await fetchTreasuryDashboard();
      setData(res);
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || 'Failed to load treasury dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const handleOpenStatement = async (accountId: string) => {
    setSelectedAccountId(accountId);
    try {
      setStmtLoading(true);
      const res = await fetchAccountStatementLedger(accountId, {
        start_date: stmtStartDate || undefined,
        end_date: stmtEndDate || undefined,
      });
      setStatementData(res);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to load statement.');
    } finally {
      setStmtLoading(false);
    }
  };

  const handleApplyStmtFilter = async () => {
    if (!selectedAccountId) return;
    try {
      setStmtLoading(true);
      const res = await fetchAccountStatementLedger(selectedAccountId, {
        start_date: stmtStartDate || undefined,
        end_date: stmtEndDate || undefined,
      });
      setStatementData(res);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to load filtered statement.');
    } finally {
      setStmtLoading(false);
    }
  };

  const handleExecuteContra = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!contraFromAccount || !contraToAccount || !contraAmount) {
      setContraError('Source account, destination account, and amount are required.');
      return;
    }
    if (contraFromAccount === contraToAccount) {
      setContraError('Source and destination accounts must be different.');
      return;
    }
    try {
      setContraSubmitting(true);
      setContraError(null);
      await createContraTransfer({
        from_account: contraFromAccount,
        to_account: contraToAccount,
        amount: contraAmount,
        date: contraDate,
        reference: contraRef,
        description: contraDesc,
        auto_post: true,
      });
      setShowContraModal(false);
      setContraAmount('');
      setContraRef('');
      setContraDesc('');
      loadDashboard();
    } catch (err: any) {
      setContraError(err?.response?.data?.detail || err?.message || 'Failed to execute contra transfer.');
    } finally {
      setContraSubmitting(false);
    }
  };

  const handleSetOpeningBalance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!openingAccountId || !openingAmount) {
      setOpeningError('Account and opening amount are required.');
      return;
    }
    try {
      setOpeningSubmitting(true);
      setOpeningError(null);
      await setAccountOpeningBalance(openingAccountId, {
        amount: openingAmount,
        opening_date: openingDate,
        reference: openingRef,
      });
      setShowOpeningModal(false);
      setOpeningAmount('');
      setOpeningRef('');
      loadDashboard();
    } catch (err: any) {
      setOpeningError(err?.response?.data?.detail || err?.message || 'Failed to initialize opening balance.');
    } finally {
      setOpeningSubmitting(false);
    }
  };

  if (loading && !data) {
    return (
      <div style={{ padding: '32px', textAlign: 'center', color: '#94a3b8' }}>
        <div style={{ fontSize: '24px', marginBottom: '8px' }}>🏦</div>
        Loading Treasury & Cash Management...
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
      {/* Header & Quick Action Bar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '18px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>
            Treasury &amp; Liquidity Command Center
          </h2>
          <p style={{ margin: '4px 0 0 0', fontSize: '13px', color: 'var(--color-text-muted, #64748b)' }}>
            Real-time cash positions, operational bank balances, atomic contra transfers, and statement ledgers.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={handleOpenAddAccount}
            style={{
              padding: '8px 16px',
              borderRadius: '8px',
              background: '#0284c7',
              color: '#ffffff',
              border: '1px solid #0284c7',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <i className="bx bx-plus"></i> Add Bank / Account
          </button>
          <button
            onClick={() => setShowContraModal(true)}
            style={{
              padding: '8px 16px',
              borderRadius: '8px',
              background: '#0f172a',
              color: '#ffffff',
              border: '1px solid #0f172a',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
            }}
          >
            <i className="bx bx-transfer"></i> New Contra Transfer
          </button>
          <button
            onClick={() => setShowOpeningModal(true)}
            style={{
              padding: '8px 14px',
              borderRadius: '8px',
              background: 'var(--color-surface, #ffffff)',
              color: 'var(--color-text, #0f172a)',
              border: '1px solid var(--color-border, #cbd5e1)',
              fontWeight: 600,
              fontSize: '13px',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
          >
            <i className="bx bx-sliders"></i> Init Opening Balance
          </button>
          {onNavigateToVouchers && (
            <button
              onClick={onNavigateToVouchers}
              style={{
                padding: '8px 14px',
                borderRadius: '8px',
                background: 'var(--color-surface, #ffffff)',
                color: 'var(--color-text, #0f172a)',
                border: '1px solid var(--color-border, #cbd5e1)',
                fontWeight: 600,
                fontSize: '13px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <i className="bx bx-file"></i> Vouchers Register
            </button>
          )}
          {onNavigateToCheques && (
            <button
              onClick={onNavigateToCheques}
              style={{
                padding: '8px 14px',
                borderRadius: '8px',
                background: 'var(--color-surface, #ffffff)',
                color: 'var(--color-text, #0f172a)',
                border: '1px solid var(--color-border, #cbd5e1)',
                fontWeight: 600,
                fontSize: '13px',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <i className="bx bx-receipt"></i> Cheques Registry
            </button>
          )}
        </div>
      </div>

      {error && (
        <div style={{ padding: '12px 16px', borderRadius: '8px', background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '13px', fontWeight: 500 }}>
          {error}
        </div>
      )}

      {/* KPI Cards Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
        {/* Total Liquidity */}
        <div style={{ background: 'var(--color-surface, #ffffff)', padding: '16px', borderRadius: '10px', border: '1px solid var(--color-border, #e2e8f0)' }}>
          <div style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)', fontWeight: 600 }}>Total Treasury Liquidity</div>
          <div style={{ fontSize: '21px', fontWeight: 700, color: (data?.total_liquidity || 0) < 0 ? '#dc2626' : '#0f172a', marginTop: '6px' }}>
            PKR {data?.total_liquidity?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) || '0.00'}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', marginTop: '4px' }}>Cash + Bank + Petty Cash + Wallets</div>
        </div>

        {/* Bank Total */}
        <div style={{ background: 'var(--color-surface, #ffffff)', padding: '16px', borderRadius: '10px', border: '1px solid var(--color-border, #e2e8f0)' }}>
          <div style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)', fontWeight: 600 }}>Commercial Banks</div>
          <div style={{ fontSize: '21px', fontWeight: 700, color: '#0f172a', marginTop: '6px' }}>
            PKR {data?.bank_total?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) || '0.00'}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', marginTop: '4px' }}>Active corporate checking accounts</div>
        </div>

        {/* Cash & Petty Cash Total */}
        <div style={{ background: 'var(--color-surface, #ffffff)', padding: '16px', borderRadius: '10px', border: '1px solid var(--color-border, #e2e8f0)' }}>
          <div style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)', fontWeight: 600 }}>Cash &amp; Petty Floats</div>
          <div style={{ fontSize: '21px', fontWeight: 700, color: ((data?.cash_total || 0) + (data?.petty_cash_total || 0)) < 0 ? '#dc2626' : '#0f172a', marginTop: '6px' }}>
            PKR {((data?.cash_total || 0) + (data?.petty_cash_total || 0)).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', marginTop: '4px' }}>Head Office Cash &amp; Branch Petty Floats</div>
        </div>

        {/* Uncleared Cheques */}
        <div style={{ background: 'var(--color-surface, #ffffff)', padding: '16px', borderRadius: '10px', border: '1px solid var(--color-border, #e2e8f0)' }}>
          <div style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)', fontWeight: 600 }}>Uncleared Cheques Float</div>
          <div style={{ fontSize: '21px', fontWeight: 700, color: '#0f172a', marginTop: '6px' }}>
            PKR {data?.uncleared_cheques_amount?.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) || '0.00'}
          </div>
          <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', marginTop: '4px' }}>
            {data?.uncleared_cheques_count || 0} cheques pending deposit/clearance
          </div>
        </div>
      </div>

      {/* Treasury Accounts Overview Grid */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <h3 style={{ margin: 0, fontSize: '15px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>
            Treasury Accounts &amp; Running Balances
          </h3>
          <span style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)' }}>
            {data?.accounts?.length || 0} Active Treasury Accounts
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(320px, 1fr))', gap: '16px' }}>
          {data?.accounts?.map((acc) => {
            const isNegative = acc.current_balance < 0;
            return (
              <div
                key={acc.id}
                style={{
                  background: 'var(--color-surface, #ffffff)',
                  borderRadius: '10px',
                  border: '1px solid var(--color-border, #e2e8f0)',
                  padding: '18px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                  gap: '14px',
                }}
              >
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                    <div>
                      <div style={{ fontSize: '14px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>{acc.account_title}</div>
                      <div style={{ fontSize: '12px', color: 'var(--color-text-muted, #64748b)', marginTop: '2px' }}>
                        {acc.bank_name ? `${acc.bank_name} • ` : ''}{acc.account_number || acc.account_type_display}
                      </div>
                    </div>
                    <span
                      style={{
                        fontSize: '11px',
                        padding: '2px 8px',
                        borderRadius: '6px',
                        fontWeight: 600,
                        background: 'var(--color-surface-secondary, #f1f5f9)',
                        color: '#475569',
                        border: '1px solid var(--color-border, #e2e8f0)'
                      }}
                    >
                      {acc.account_type_display}
                    </span>
                  </div>

                  <div style={{ marginTop: '16px' }}>
                    <div style={{ fontSize: '11px', color: 'var(--color-text-muted, #64748b)', textTransform: 'uppercase', letterSpacing: '0.5px', fontWeight: 600 }}>
                      Operational Balance
                    </div>
                    <div
                      style={{
                        fontSize: '20px',
                        fontWeight: 700,
                        color: isNegative ? '#dc2626' : '#0f172a',
                        marginTop: '2px'
                      }}
                    >
                      {acc.currency} {acc.current_balance.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderTop: '1px solid var(--color-border, #e2e8f0)', paddingTop: '12px', gap: '8px' }}>
                  <div style={{ fontSize: '11px', fontWeight: 600, color: acc.is_opening_balance_locked ? '#059669' : '#b45309' }}>
                    {acc.is_opening_balance_locked ? 'OB Initialized' : 'OB Unlocked'}
                  </div>
                  <div style={{ display: 'flex', gap: '6px' }}>
                    <button
                      type="button"
                      onClick={() => handleOpenEditAccount(acc)}
                      style={{
                        padding: '6px 12px',
                        borderRadius: '6px',
                        background: 'var(--color-surface, #ffffff)',
                        color: '#0284c7',
                        border: '1px solid #bae6fd',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer'
                      }}
                    >
                      Edit
                    </button>
                    <button
                      onClick={() => handleOpenStatement(acc.id)}
                      style={{
                        padding: '6px 12px',
                        borderRadius: '6px',
                        background: 'var(--color-surface-secondary, #f8fafc)',
                        color: 'var(--color-text, #0f172a)',
                        border: '1px solid var(--color-border, #cbd5e1)',
                        fontSize: '12px',
                        fontWeight: 600,
                        cursor: 'pointer'
                      }}
                    >
                      View Statement
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Recent Treasury Transactions Table */}
      <div style={{ background: 'var(--color-surface, #ffffff)', borderRadius: '10px', border: '1px solid var(--color-border, #e2e8f0)', padding: '20px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '15px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>
              Recent Operational Movements
            </h3>
            <p style={{ margin: '2px 0 0 0', fontSize: '12px', color: 'var(--color-text-muted, #64748b)' }}>
              Latest money-in, money-out, and contra transfers with running operational balance.
            </p>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--color-border, #e2e8f0)', color: 'var(--color-text-muted, #475569)', fontSize: '12px', background: 'var(--color-surface-secondary, #f8fafc)' }}>
                <th style={{ padding: '10px 12px' }}>Date</th>
                <th style={{ padding: '10px 12px' }}>Account</th>
                <th style={{ padding: '10px 12px' }}>Type</th>
                <th style={{ padding: '10px 12px' }}>Reference</th>
                <th style={{ padding: '10px 12px' }}>Description</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Money In</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Money Out</th>
                <th style={{ padding: '10px 12px', textAlign: 'right' }}>Running Balance</th>
              </tr>
            </thead>
            <tbody>
              {data?.recent_transactions && data.recent_transactions.length > 0 ? (
                data.recent_transactions.map((tx) => (
                  <tr key={tx.id} style={{ borderBottom: '1px solid var(--color-border, #e2e8f0)' }}>
                    <td style={{ padding: '10px 12px', color: 'var(--color-text-muted, #475569)', whiteSpace: 'nowrap' }}>{tx.date}</td>
                    <td style={{ padding: '10px 12px', color: 'var(--color-text)', fontWeight: 500 }}>{tx.account_title}</td>
                    <td style={{ padding: '10px 12px' }}>
                      <span
                        style={{
                          fontSize: '11px',
                          padding: '2px 8px',
                          borderRadius: '6px',
                          fontWeight: 600,
                          background: tx.transaction_type.includes('IN') ? '#ecfdf5' : '#fef2f2',
                          color: tx.transaction_type.includes('IN') ? '#059669' : '#dc2626'
                        }}
                      >
                        {tx.transaction_type_display}
                      </span>
                    </td>
                    <td style={{ padding: '10px 12px', color: 'var(--color-text-muted, #64748b)' }}>
                      {tx.voucher_number || tx.reference || '—'}
                    </td>
                    <td style={{ padding: '10px 12px', color: 'var(--color-text-muted, #64748b)', maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {tx.description || '—'}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', color: '#059669', fontWeight: 600 }}>
                      {tx.money_in > 0 ? tx.money_in.toLocaleString(undefined, { minimumFractionDigits: 2 }) : '—'}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', color: '#dc2626', fontWeight: 600 }}>
                      {tx.money_out > 0 ? tx.money_out.toLocaleString(undefined, { minimumFractionDigits: 2 }) : '—'}
                    </td>
                    <td style={{ padding: '10px 12px', textAlign: 'right', color: 'var(--color-text, #0f172a)', fontWeight: 700 }}>
                      PKR {tx.running_balance.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={8} style={{ padding: '24px', textAlign: 'center', color: '#64748b' }}>
                    No treasury transactions recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Account Statement Drawer / Modal */}
      {selectedAccountId && statementData && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.75)',
            zIndex: 1000,
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            padding: '24px',
            backdropFilter: 'blur(4px)'
          }}
        >
          <div
            style={{
              background: 'var(--color-background)',
              borderRadius: '10px',
              border: '1px solid var(--color-border)',
              width: '100%',
              maxWidth: '900px',
              maxHeight: '90vh',
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 20px 25px -5px rgba(0,0,0,0.5)',
              overflow: 'hidden'
            }}
          >
            {/* Statement Header */}
            <div style={{ padding: '20px', borderBottom: '1px solid var(--color-border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '18px', fontWeight: 700, color: 'var(--color-text)' }}>
                  Account Statement Ledger
                </h3>
                <div style={{ fontSize: '13px', color: '#94a3b8', marginTop: '3px' }}>
                  {statementData.bank_account.account_title} ({statementData.bank_account.bank_name || statementData.bank_account.account_type_display})
                </div>
              </div>
              <button
                onClick={() => setSelectedAccountId(null)}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#94a3b8',
                  fontSize: '20px',
                  cursor: 'pointer'
                }}
              >
                ✕
              </button>
            </div>

            {/* Filter Bar & Summary */}
            <div style={{ padding: '16px 20px', background: 'var(--color-surface)', borderBottom: '1px solid var(--color-border)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <input
                  type="date"
                  value={stmtStartDate}
                  onChange={(e) => setStmtStartDate(e.target.value)}
                  style={{ padding: '6px 10px', borderRadius: '5px', background: 'var(--color-background)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '12px' }}
                />
                <span style={{ color: '#64748b' }}>to</span>
                <input
                  type="date"
                  value={stmtEndDate}
                  onChange={(e) => setStmtEndDate(e.target.value)}
                  style={{ padding: '6px 10px', borderRadius: '5px', background: 'var(--color-background)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '12px' }}
                />
                <button
                  onClick={handleApplyStmtFilter}
                  style={{ padding: '6px 12px', borderRadius: '5px', background: '#3b82f6', color: '#fff', border: 'none', fontSize: '12px', fontWeight: 600, cursor: 'pointer' }}
                >
                  Filter
                </button>
              </div>

              <div style={{ display: 'flex', gap: '16px', fontSize: '13px' }}>
                <div>
                  <span style={{ color: '#94a3b8' }}>Total In: </span>
                  <span style={{ color: '#4ade80', fontWeight: 600 }}>+{statementData.period_money_in.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
                </div>
                <div>
                  <span style={{ color: '#94a3b8' }}>Total Out: </span>
                  <span style={{ color: '#f87171', fontWeight: 600 }}>-{statementData.period_money_out.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
                </div>
                <div>
                  <span style={{ color: '#94a3b8' }}>Closing Bal: </span>
                  <span style={{ color: '#38bdf8', fontWeight: 700 }}>PKR {statementData.closing_balance.toLocaleString(undefined, { minimumFractionDigits: 2 })}</span>
                </div>
              </div>
            </div>

            {/* Statement Table Body */}
            <div style={{ padding: '20px', overflowY: 'auto', flex: 1 }}>
              {stmtLoading ? (
                <div style={{ textAlign: 'center', padding: '32px', color: '#94a3b8' }}>Loading ledger movements...</div>
              ) : (
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid var(--color-border)', color: '#94a3b8', fontSize: '12px' }}>
                      <th style={{ padding: '8px' }}>Date</th>
                      <th style={{ padding: '8px' }}>Type</th>
                      <th style={{ padding: '8px' }}>Reference</th>
                      <th style={{ padding: '8px' }}>Description</th>
                      <th style={{ padding: '8px', textAlign: 'right' }}>Money In</th>
                      <th style={{ padding: '8px', textAlign: 'right' }}>Money Out</th>
                      <th style={{ padding: '8px', textAlign: 'right' }}>Running Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {statementData.transactions.map((tx) => (
                      <tr key={tx.id} style={{ borderBottom: '1px solid var(--color-border)' }}>
                        <td style={{ padding: '8px', color: 'var(--color-text-muted)' }}>{tx.date}</td>
                        <td style={{ padding: '8px' }}>
                          <span style={{ fontSize: '11px', padding: '2px 6px', borderRadius: '4px', background: tx.transaction_type.includes('IN') ? 'rgba(34,197,94,0.15)' : 'rgba(239,68,68,0.15)', color: tx.transaction_type.includes('IN') ? '#4ade80' : '#f87171' }}>
                            {tx.transaction_type_display}
                          </span>
                        </td>
                        <td style={{ padding: '8px', color: '#94a3b8' }}>{tx.voucher_number || tx.reference}</td>
                        <td style={{ padding: '8px', color: '#e2e8f0' }}>{tx.description}</td>
                        <td style={{ padding: '8px', textAlign: 'right', color: '#4ade80' }}>
                          {tx.money_in > 0 ? tx.money_in.toLocaleString(undefined, { minimumFractionDigits: 2 }) : '—'}
                        </td>
                        <td style={{ padding: '8px', textAlign: 'right', color: '#f87171' }}>
                          {tx.money_out > 0 ? tx.money_out.toLocaleString(undefined, { minimumFractionDigits: 2 }) : '—'}
                        </td>
                        <td style={{ padding: '8px', textAlign: 'right', color: '#38bdf8', fontWeight: 700 }}>
                          PKR {tx.running_balance.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Contra Transfer Modal */}
      {showContraModal && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 1000, display: 'flex', justifyContent: 'center', alignItems: 'center', padding: '24px' }}>
          <div style={{ background: 'var(--color-background)', borderRadius: '10px', border: '1px solid var(--color-border)', width: '100%', maxWidth: '520px', padding: '24px' }}>
            <h3 style={{ margin: '0 0 16px 0', fontSize: '18px', fontWeight: 700, color: 'var(--color-text)' }}>
              Create Contra Transfer
            </h3>
            {contraError && (
              <div style={{ padding: '10px 14px', borderRadius: '6px', background: 'rgba(239,68,68,0.15)', color: '#fca5a5', fontSize: '12px', marginBottom: '14px' }}>
                {contraError}
              </div>
            )}
            <form onSubmit={handleExecuteContra} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Source Account (Money Out) *</label>
                <select
                  value={contraFromAccount}
                  onChange={(e) => setContraFromAccount(e.target.value)}
                  required
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                >
                  <option value="">Select source account...</option>
                  {data?.accounts.map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.account_title} ({acc.account_type_display} - Bal: PKR {acc.current_balance.toLocaleString()})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Destination Account (Money In) *</label>
                <select
                  value={contraToAccount}
                  onChange={(e) => setContraToAccount(e.target.value)}
                  required
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                >
                  <option value="">Select destination account...</option>
                  {data?.accounts.map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      {acc.account_title} ({acc.account_type_display} - Bal: PKR {acc.current_balance.toLocaleString()})
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Transfer Amount *</label>
                  <input
                    type="number"
                    step="0.01"
                    value={contraAmount}
                    onChange={(e) => setContraAmount(e.target.value)}
                    required
                    placeholder="0.00"
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Transfer Date *</label>
                  <input
                    type="date"
                    value={contraDate}
                    onChange={(e) => setContraDate(e.target.value)}
                    required
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                  />
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Reference # (Cheque / Slip / Wire)</label>
                <input
                  type="text"
                  value={contraRef}
                  onChange={(e) => setContraRef(e.target.value)}
                  placeholder="e.g. CHQ-881290 or ATM-WITHDRAW"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Description</label>
                <textarea
                  value={contraDesc}
                  onChange={(e) => setContraDesc(e.target.value)}
                  placeholder="Reason for transfer (e.g. Petty cash float replenishment)..."
                  rows={2}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '12px' }}>
                <button
                  type="button"
                  onClick={() => setShowContraModal(false)}
                  style={{ padding: '8px 14px', borderRadius: '6px', background: 'transparent', border: '1px solid var(--color-border)', color: '#94a3b8', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={contraSubmitting}
                  style={{ padding: '8px 16px', borderRadius: '6px', background: '#3b82f6', border: 'none', color: '#fff', fontWeight: 600, cursor: 'pointer' }}
                >
                  {contraSubmitting ? 'Transferring...' : 'Execute Contra Transfer'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Opening Balance Modal */}
      {showOpeningModal && (
        <div style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)', zIndex: 1000, display: 'flex', justifyContent: 'center', alignItems: 'center', padding: '24px' }}>
          <div style={{ background: 'var(--color-background)', borderRadius: '10px', border: '1px solid var(--color-border)', width: '100%', maxWidth: '480px', padding: '24px' }}>
            <h3 style={{ margin: '0 0 8px 0', fontSize: '18px', fontWeight: 700, color: 'var(--color-text)' }}>
              Initialize Opening Balance
            </h3>
            <p style={{ margin: '0 0 16px 0', fontSize: '12px', color: '#94a3b8' }}>
              Set the opening operational balance for a treasury account. Once operational transactions exist, this balance will be locked.
            </p>
            {openingError && (
              <div style={{ padding: '10px 14px', borderRadius: '6px', background: 'rgba(239,68,68,0.15)', color: '#fca5a5', fontSize: '12px', marginBottom: '14px' }}>
                {openingError}
              </div>
            )}
            <form onSubmit={handleSetOpeningBalance} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Target Account *</label>
                <select
                  value={openingAccountId}
                  onChange={(e) => setOpeningAccountId(e.target.value)}
                  required
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                >
                  <option value="">Select account...</option>
                  {data?.accounts
                    .filter((a) => !a.is_opening_balance_locked)
                    .map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.account_title} ({acc.account_type_display})
                      </option>
                    ))}
                </select>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Opening Amount (PKR) *</label>
                  <input
                    type="number"
                    step="0.01"
                    value={openingAmount}
                    onChange={(e) => setOpeningAmount(e.target.value)}
                    required
                    placeholder="0.00"
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>As Of Date *</label>
                  <input
                    type="date"
                    value={openingDate}
                    onChange={(e) => setOpeningDate(e.target.value)}
                    required
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                  />
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', color: '#94a3b8', marginBottom: '4px' }}>Reference / Audit Note</label>
                <input
                  type="text"
                  value={openingRef}
                  onChange={(e) => setOpeningRef(e.target.value)}
                  placeholder="e.g. Audit Confirmed 2026 Opening Balance"
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: 'var(--color-surface)', border: '1px solid rgba(255,255,255,0.1)', color: 'var(--color-text)', fontSize: '13px' }}
                />
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '12px' }}>
                <button
                  type="button"
                  onClick={() => setShowOpeningModal(false)}
                  style={{ padding: '8px 14px', borderRadius: '6px', background: 'transparent', border: '1px solid var(--color-border)', color: '#94a3b8', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={openingSubmitting}
                  style={{ padding: '8px 16px', borderRadius: '6px', background: '#3b82f6', border: 'none', color: '#fff', fontWeight: 600, cursor: 'pointer' }}
                >
                  {openingSubmitting ? 'Locking...' : 'Lock Opening Balance'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Add / Edit Bank & Treasury Account Modal */}
      {showAccountModal && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.72)',
            zIndex: 1050,
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            padding: '20px',
            backdropFilter: 'blur(3px)',
          }}
        >
          <div
            style={{
              background: 'var(--color-surface, #ffffff)',
              color: 'var(--color-text, #0f172a)',
              borderRadius: '12px',
              border: '1px solid var(--color-border, #e2e8f0)',
              width: '100%',
              maxWidth: '560px',
              maxHeight: '92vh',
              overflowY: 'auto',
              padding: '24px',
              boxShadow: '0 20px 45px rgba(15, 23, 42, 0.35)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '17px', fontWeight: 700, color: 'var(--color-text, #0f172a)' }}>
                  {editingAccountId ? 'Edit Bank / Treasury Account' : 'Add Bank / Treasury Account'}
                </h3>
                <p style={{ margin: '2px 0 0 0', fontSize: '12px', color: 'var(--color-text-muted, #64748b)' }}>
                  Configured banks automatically appear in Invoice Templates and Invoice Preview.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAccountModal(false)}
                style={{ background: 'none', border: 'none', fontSize: '18px', color: 'var(--color-text-muted, #64748b)', cursor: 'pointer' }}
              >
                ✕
              </button>
            </div>

            {accError && (
              <div style={{ padding: '10px 12px', borderRadius: '6px', background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', fontSize: '12.5px', marginBottom: '14px' }}>
                {accError}
              </div>
            )}

            <form onSubmit={handleSaveAccount} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Account Type *
                  </label>
                  <select
                    value={accType}
                    onChange={(e) => setAccType(e.target.value as BankAccountType)}
                    required
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  >
                    <option value="BANK">Bank Account</option>
                    <option value="CASH">Cash / Vault</option>
                    <option value="PETTY_CASH">Petty Cash Float</option>
                    <option value="WALLET">Digital Wallet</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Account Title *
                  </label>
                  <input
                    type="text"
                    required
                    value={accTitle}
                    onChange={(e) => setAccTitle(e.target.value)}
                    placeholder="e.g. Meezan Corporate Account"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Bank Name
                  </label>
                  <input
                    type="text"
                    value={accBankName}
                    onChange={(e) => setAccBankName(e.target.value)}
                    placeholder="e.g. Meezan Bank Ltd"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Branch Name
                  </label>
                  <input
                    type="text"
                    value={accBranchName}
                    onChange={(e) => setAccBranchName(e.target.value)}
                    placeholder="e.g. Clifton Branch, Karachi"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Account Number
                  </label>
                  <input
                    type="text"
                    value={accNumber}
                    onChange={(e) => setAccNumber(e.target.value)}
                    placeholder="e.g. 01020304050607"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    IBAN Number
                  </label>
                  <input
                    type="text"
                    value={accIban}
                    onChange={(e) => setAccIban(e.target.value)}
                    placeholder="e.g. PK36MEZN0001020304050607"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                  Linked Asset GL Account *
                </label>
                <select
                  value={accGlAccountId}
                  onChange={(e) => setAccGlAccountId(e.target.value)}
                  required
                  style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                >
                  <option value="">Select Asset GL Account...</option>
                  {assetGlAccounts.map((gl) => (
                    <option key={gl.id} value={gl.id}>
                      {gl.account_code} — {gl.account_name}
                    </option>
                  ))}
                </select>
              </div>

              {!editingAccountId && (
                <div>
                  <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-muted, #475569)', marginBottom: '4px' }}>
                    Initial Opening Balance (Optional, PKR)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={accOpeningBalance}
                    onChange={(e) => setAccOpeningBalance(e.target.value)}
                    placeholder="0.00"
                    style={{ width: '100%', padding: '8px 10px', borderRadius: '6px', background: 'var(--color-background, #ffffff)', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #0f172a)', fontSize: '13px' }}
                  />
                </div>
              )}

              <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: 'var(--color-text, #0f172a)', cursor: 'pointer', marginTop: '4px' }}>
                <input
                  type="checkbox"
                  checked={accIsActive}
                  onChange={(e) => setAccIsActive(e.target.checked)}
                />
                Active Account
              </label>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '12px', paddingTop: '12px', borderTop: '1px solid var(--color-border, #e2e8f0)' }}>
                <button
                  type="button"
                  onClick={() => setShowAccountModal(false)}
                  style={{ padding: '8px 14px', borderRadius: '6px', background: 'transparent', border: '1px solid var(--color-border, #cbd5e1)', color: 'var(--color-text, #475569)', cursor: 'pointer', fontWeight: 600, fontSize: '13px' }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={accSubmitting}
                  style={{ padding: '8px 18px', borderRadius: '6px', background: '#0284c7', border: 'none', color: '#ffffff', fontWeight: 600, cursor: accSubmitting ? 'not-allowed' : 'pointer', fontSize: '13px' }}
                >
                  {accSubmitting ? 'Saving...' : editingAccountId ? 'Save Changes' : 'Create Account'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
