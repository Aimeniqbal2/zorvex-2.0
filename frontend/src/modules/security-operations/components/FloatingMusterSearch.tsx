import React, { useEffect, useRef, useState } from 'react';

interface FloatingMusterSearchProps {
  value: string;
  onChange: (nextValue: string) => void;
  placeholder?: string;
  getScrollPos: () => number;
  restoreScrollPos: (top: number) => void;
}

/**
 * Floating sticky toggleable search bar anchored at the right-center of the viewport.
 * Remembers the user's scroll position when a search starts and restores it when the search is cleared.
 */
export const FloatingMusterSearch: React.FC<FloatingMusterSearchProps> = ({
  value,
  onChange,
  placeholder = 'Filter Guard or Site...',
  getScrollPos,
  restoreScrollPos,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const savedScrollRef = useRef<number | null>(null);
  const wasSearchingRef = useRef<boolean>(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      const t = setTimeout(() => inputRef.current?.focus(), 30);
      return () => clearTimeout(t);
    }
  }, [isOpen]);

  // Restore saved scroll position once the unfiltered list has re-rendered
  useEffect(() => {
    const hasQuery = value.trim().length > 0;
    if (hasQuery) {
      wasSearchingRef.current = true;
    } else if (wasSearchingRef.current) {
      wasSearchingRef.current = false;
      const targetTop = savedScrollRef.current;
      savedScrollRef.current = null;
      if (targetTop !== null && targetTop > 0) {
        restoreScrollPos(targetTop);
      }
    }
  }, [value, restoreScrollPos]);

  const handleInputChange = (nextVal: string) => {
    if (!wasSearchingRef.current && nextVal.trim().length > 0 && savedScrollRef.current === null) {
      savedScrollRef.current = getScrollPos();
    }
    onChange(nextVal);
  };

  const handleClearSearch = () => {
    onChange('');
    inputRef.current?.focus();
  };

  return (
    <div
      style={{
        position: 'fixed',
        right: '20px',
        top: '50%',
        transform: 'translateY(-50%)',
        zIndex: 1200,
        display: 'flex',
        alignItems: 'center',
      }}
    >
      {!isOpen ? (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          title={value.trim() ? `Search active: "${value}" (Click to open)` : 'Open floating search bar'}
          style={{
            position: 'relative',
            width: '46px',
            height: '46px',
            borderRadius: '9999px',
            border: '1.5px solid #059669',
            background: '#059669',
            color: '#ffffff',
            boxShadow: '0 6px 20px rgba(5, 150, 105, 0.35)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            cursor: 'pointer',
            fontSize: '1.25rem',
            transition: 'transform 0.15s ease, box-shadow 0.15s ease',
          }}
        >
          <i className="bx bx-search" />
          {value.trim().length > 0 && (
            <span
              style={{
                position: 'absolute',
                top: '-3px',
                right: '-3px',
                width: '12px',
                height: '12px',
                borderRadius: '9999px',
                background: '#f59e0b',
                border: '2px solid #ffffff',
              }}
            />
          )}
        </button>
      ) : (
        <div
          style={{
            width: '320px',
            maxWidth: 'calc(100vw - 40px)',
            background: 'var(--color-surface, #ffffff)',
            border: '1.5px solid #059669',
            borderRadius: '12px',
            boxShadow: '0 12px 30px rgba(15, 23, 42, 0.18)',
            padding: '10px 12px',
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
            <span style={{ fontSize: '0.75rem', fontWeight: 700, color: '#059669', display: 'flex', alignItems: 'center', gap: '5px' }}>
              <i className="bx bx-search-alt" />
              Quick Search
            </span>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              title="Minimize search bar"
              style={{
                background: 'var(--color-bg, #f1f5f9)',
                border: '1px solid var(--color-border, #cbd5e1)',
                borderRadius: '6px',
                color: 'var(--color-text-muted, #64748b)',
                width: '24px',
                height: '24px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                cursor: 'pointer',
                fontSize: '0.95rem',
              }}
            >
              <i className="bx bx-chevron-right" />
            </button>
          </div>

          <div style={{ position: 'relative' }}>
            <i
              className="bx bx-search"
              style={{
                position: 'absolute',
                left: '10px',
                top: '50%',
                transform: 'translateY(-50%)',
                color: '#94a3b8',
                fontSize: '1rem',
              }}
            />
            <input
              ref={inputRef}
              type="text"
              placeholder={placeholder}
              value={value}
              onChange={(e) => handleInputChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') {
                  if (value) {
                    handleClearSearch();
                  } else {
                    setIsOpen(false);
                  }
                }
              }}
              style={{
                width: '100%',
                padding: '8px 30px 8px 32px',
                borderRadius: '8px',
                background: 'var(--color-surface, #ffffff)',
                border: '1px solid var(--color-border, #cbd5e1)',
                color: 'var(--color-text, #0f172a)',
                fontSize: '0.86rem',
                boxSizing: 'border-box',
                outline: 'none',
              }}
            />
            {value && (
              <button
                type="button"
                onClick={handleClearSearch}
                title="Clear search and return to previous scroll position"
                style={{
                  position: 'absolute',
                  right: '8px',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  background: 'none',
                  border: 'none',
                  color: '#64748b',
                  cursor: 'pointer',
                  fontWeight: 700,
                  fontSize: '0.9rem',
                  padding: '2px 4px',
                }}
              >
                ✕
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
