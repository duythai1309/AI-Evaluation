import { useEffect, useRef, useState } from 'react';
import './toaster.css';

// Toast notification góc trên bên phải — dùng: toast.success('Đã lưu'), toast.error('...'), toast.info('...')
// Không cần context: phát CustomEvent, <Toaster/> (mount 1 lần trong App) lắng nghe và render.

const EVENT = 'app:toast';
let seq = 0;

function push(type, message) {
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { id: ++seq, type, message } }));
}

export const toast = {
  success: (message) => push('success', message),
  error: (message) => push('error', message),
  info: (message) => push('info', message),
};

const TITLES = { success: 'Thành công', error: 'Lỗi', info: 'Thông báo' };
const AUTO_DISMISS_MS = { success: 3500, info: 4000, error: 6000 };
const LEAVE_MS = 220; // khớp thời lượng animation toast-out

function Icon({ type }) {
  if (type === 'success') {
    return (
      <svg fill="none" height="15" viewBox="0 0 24 24" width="15">
        <path d="M20 6 9 17l-5-5" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="3" />
      </svg>
    );
  }
  if (type === 'error') {
    return (
      <svg fill="none" height="15" viewBox="0 0 24 24" width="15">
        <path d="M18 6 6 18M6 6l12 12" stroke="currentColor" strokeLinecap="round" strokeWidth="3" />
      </svg>
    );
  }
  return (
    <svg fill="none" height="15" viewBox="0 0 24 24" width="15">
      <path d="M12 8h.01M12 11v5" stroke="currentColor" strokeLinecap="round" strokeWidth="3" />
    </svg>
  );
}

export default function Toaster() {
  const [toasts, setToasts] = useState([]);
  const timers = useRef(new Map());

  // Đánh dấu đang rời đi (chạy animation out) rồi mới gỡ khỏi danh sách
  const dismiss = (id) => {
    setToasts((list) => list.map((t) => (t.id === id ? { ...t, leaving: true } : t)));
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), LEAVE_MS);
  };

  useEffect(() => {
    const store = timers.current;
    const onToast = (e) => {
      const t = e.detail;
      setToasts((list) => [...list.slice(-4), t]); // tối đa 5 toast cùng lúc
      store.set(t.id, setTimeout(() => dismiss(t.id), AUTO_DISMISS_MS[t.type] ?? 4000));
    };
    window.addEventListener(EVENT, onToast);
    return () => {
      window.removeEventListener(EVENT, onToast);
      store.forEach(clearTimeout);
    };
  }, []);

  if (toasts.length === 0) return null;

  return (
    <div aria-live="polite" className="toaster" role="status">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`toast toast-${t.type}${t.leaving ? ' toast-leaving' : ''}`}
          style={{ '--toast-life': `${AUTO_DISMISS_MS[t.type] ?? 4000}ms` }}
        >
          <span aria-hidden="true" className="toast-icon">
            <Icon type={t.type} />
          </span>
          <div className="toast-body">
            <strong className="toast-title">{TITLES[t.type]}</strong>
            <span className="toast-message">{t.message}</span>
          </div>
          <button aria-label="Đóng thông báo" className="toast-close" type="button" onClick={() => dismiss(t.id)}>
            <svg fill="none" height="12" viewBox="0 0 24 24" width="12">
              <path d="M18 6 6 18M6 6l12 12" stroke="currentColor" strokeLinecap="round" strokeWidth="2.5" />
            </svg>
          </button>
          <span aria-hidden="true" className="toast-progress" />
        </div>
      ))}
    </div>
  );
}
