import { useEffect, useRef, useState } from 'react';

// Dialog xác nhận thay cho window.confirm — dùng: if (!(await confirmDialog('Xoá item?'))) return;
// Cùng pattern với Toaster: phát CustomEvent, <ConfirmHost/> (mount 1 lần trong App) lắng nghe và render.
//
//   confirmDialog(message)                                  -> Promise<boolean>
//   confirmDialog({ title, message, confirmLabel, danger }) -> Promise<boolean>

const EVENT = 'app:confirm';

export function confirmDialog(options) {
  const opts = typeof options === 'string' ? { message: options } : options;
  return new Promise((resolve) => {
    window.dispatchEvent(new CustomEvent(EVENT, { detail: { ...opts, resolve } }));
  });
}

export default function ConfirmHost() {
  const [req, setReq] = useState(null); // {title?, message, confirmLabel?, cancelLabel?, danger?, resolve}
  const confirmBtn = useRef(null);

  useEffect(() => {
    const onConfirm = (e) => {
      // Nếu đang mở dialog khác thì từ chối request cũ để không kẹt promise
      setReq((cur) => {
        cur?.resolve(false);
        return e.detail;
      });
    };
    window.addEventListener(EVENT, onConfirm);
    return () => window.removeEventListener(EVENT, onConfirm);
  }, []);

  useEffect(() => {
    if (!req) return;
    confirmBtn.current?.focus();
    const onKey = (e) => {
      if (e.key === 'Escape') close(false);
      if (e.key === 'Enter') close(true);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [req]);

  if (!req) return null;

  const danger = req.danger ?? true; // đa số là hành động xóa

  function close(answer) {
    req.resolve(answer);
    setReq(null);
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      style={{ zIndex: 9998 }}
      onClick={(e) => e.target === e.currentTarget && close(false)}
    >
      <section
        aria-labelledby="confirm-dialog-title"
        aria-modal="true"
        className="prototype-modal"
        role="alertdialog"
        style={{ maxWidth: 420 }}
      >
        <div className="modal-header" style={{ display: 'flex', gap: 12, alignItems: 'flex-start' }}>
          <span
            aria-hidden="true"
            style={{
              flex: 'none',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: 36,
              height: 36,
              borderRadius: '50%',
              background: danger ? '#fef2f2' : '#eff6ff',
              color: danger ? 'var(--destructive, #e40014)' : '#2563eb',
              boxShadow: `inset 0 0 0 1px ${danger ? 'rgba(228,0,20,0.2)' : 'rgba(37,99,235,0.2)'}`,
            }}
          >
            {danger ? (
              <svg fill="none" height="17" viewBox="0 0 24 24" width="17">
                <path
                  d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6h14ZM10 11v6M14 11v6"
                  stroke="currentColor"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth="2"
                />
              </svg>
            ) : (
              <svg fill="none" height="17" viewBox="0 0 24 24" width="17">
                <path d="M12 8h.01M12 11v5" stroke="currentColor" strokeLinecap="round" strokeWidth="2.5" />
                <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="2" />
              </svg>
            )}
          </span>
          <div style={{ minWidth: 0 }}>
            <h2 id="confirm-dialog-title" style={{ margin: 0, fontSize: 16 }}>
              {req.title ?? (danger ? 'Xác nhận xóa' : 'Xác nhận')}
            </h2>
            <p style={{ margin: '6px 0 0', fontSize: 13.5, lineHeight: 1.5, color: 'var(--muted-foreground, #737373)' }}>
              {req.message}
            </p>
          </div>
        </div>

        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={() => close(false)}>
            {req.cancelLabel ?? 'Hủy'}
          </button>
          <button
            ref={confirmBtn}
            className="primary-button"
            type="button"
            style={danger ? { background: 'var(--destructive, #e40014)', borderColor: 'var(--destructive, #e40014)' } : undefined}
            onClick={() => close(true)}
          >
            {req.confirmLabel ?? (danger ? 'Xóa' : 'Đồng ý')}
          </button>
        </div>
      </section>
    </div>
  );
}
