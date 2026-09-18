import { useEffect, useRef, useState } from 'react';

// Dropdown chọn model cho các trang builder — menu bật LÊN TRÊN nút
// (thay cho <select> mặc định của trình duyệt). value '' = Auto.
export default function ModelSelect({ models, value, onChange, disabled }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  // Đóng khi bấm ra ngoài hoặc nhấn Esc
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

  const current = models.find((m) => m.code === value);
  const pick = (code) => {
    onChange(code);
    setOpen(false);
  };

  return (
    <div className="model-select-wrap" ref={wrapRef}>
      {open && (
        <div className="model-select-menu" role="listbox">
          <button
            className={value === '' ? 'is-picked' : ''}
            role="option"
            aria-selected={value === ''}
            type="button"
            onClick={() => pick('')}
          >
            <span>Auto</span>
            {value === '' && <span aria-hidden="true">✓</span>}
          </button>
          {models.map((m) => (
            <button
              className={value === m.code ? 'is-picked' : ''}
              key={m.code}
              role="option"
              aria-selected={value === m.code}
              title={m.model_id}
              type="button"
              onClick={() => pick(m.code)}
            >
              <span>{m.name}</span>
              {value === m.code && <span aria-hidden="true">✓</span>}
            </button>
          ))}
        </div>
      )}
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        className="secondary-button btn-sm model-select-btn"
        disabled={disabled}
        title="Model dùng để chat và build file"
        type="button"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="model-select-label">{current?.name ?? 'Auto'}</span>
        <svg
          aria-hidden="true"
          fill="none"
          height="13"
          stroke="currentColor"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="2"
          style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }}
          viewBox="0 0 24 24"
          width="13"
          xmlns="http://www.w3.org/2000/svg"
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
    </div>
  );
}
