/**
 * Dropdown chọn model cho khung chat Evalain — tự vẽ (không dùng <select> gốc của
 * trình duyệt) vì popup của <select> gốc tự co theo chữ dài nhất trong danh sách và
 * THÒ RA NGOÀI khung panel, trình duyệt không cho CSS khống chế việc đó. Popup ở đây
 * là div thường nên co đúng theo `.assistant-model-select-menu` (xem assistant.css).
 */
import { useEffect, useRef, useState } from 'react';

export default function AssistantModelSelect({ options, value, onChange, loading, changing, disabled }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => {
      if (!wrapRef.current?.contains(e.target)) setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const current = options.find((m) => m.code === value);
  const label = loading
    ? 'Đang tải models…'
    : changing
      ? 'Đang đổi model…'
      : current
        ? `${current.name} · ${current.provider}`
        : 'Chưa có model khả dụng';
  const isDisabled = disabled || loading || changing || !options.length;

  return (
    <div className="assistant-model-select" ref={wrapRef}>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        className="assistant-model-select-btn"
        disabled={isDisabled}
        title="Đổi model cho tin nhắn tiếp theo"
        type="button"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="assistant-model-select-label">{label}</span>
      </button>
      {open && (
        <div className="assistant-model-select-menu" role="listbox">
          {options.map((m) => (
            <button
              aria-selected={m.code === value}
              className={m.code === value ? 'is-picked' : ''}
              disabled={!m.enabled}
              key={m.code}
              role="option"
              type="button"
              onClick={() => {
                if (!m.enabled) return;
                onChange(m.code);
                setOpen(false);
              }}
            >
              <span>
                {m.name} · {m.provider}
                {m.enabled ? '' : ' · Đã tắt'}
              </span>
              {m.code === value && <span aria-hidden="true">✓</span>}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
