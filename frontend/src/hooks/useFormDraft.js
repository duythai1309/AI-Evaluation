import { useEffect, useRef, useState } from 'react';
import { useProject } from '../context/ProjectContext.jsx';

const PREFIX = 'form-draft:';

function storage() {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null; // Safari private mode ném khi đọc localStorage
  }
}

// Giữ nội dung đang nhập dở của một modal/drawer: bấm ra ngoài, bấm ✕ hay nhấn
// Escape đều đóng luôn như cũ, nhưng mở lại thì form còn nguyên chữ đã gõ.
//
// Chỉ ghi khi form đã khác giá trị ban đầu (`dirty`), và xoá khi lưu thành công
// hoặc khi người dùng bấm Hủy — localStorage không đọng lại form trống.
// KHÔNG bao giờ đưa API key/token/password vào `value`: draft nằm trong
// localStorage, chính là chỗ dự án cố tình không cất access token vì XSS đọc được.
export function useFormDraft({ name, open = true, dirty, value, onRestore }) {
  const { slug } = useProject();
  const key = `${PREFIX}${slug ?? 'no-project'}:${name}`;
  const restoreRef = useRef(onRestore);
  restoreRef.current = onRestore;
  const ready = useRef(false);
  const [restored, setRestored] = useState(false);

  // Khôi phục một lần mỗi lần mở. Effect này phải được khai báo SAU effect reset
  // form của component thì bản nháp mới thắng giá trị mặc định.
  useEffect(() => {
    if (!open) {
      ready.current = false;
      return;
    }
    setRestored(false);
    const store = storage();
    const raw = store?.getItem(key);
    if (raw) {
      try {
        restoreRef.current?.(JSON.parse(raw));
        setRestored(true);
      } catch {
        store.removeItem(key); // draft hỏng định dạng thì bỏ, không chặn mở form
      }
    }
    ready.current = true;
  }, [open, key]);

  const serialized = JSON.stringify(value ?? null);
  useEffect(() => {
    if (!open || !ready.current) return;
    const store = storage();
    if (!store) return;
    try {
      if (dirty) store.setItem(key, serialized);
      else store.removeItem(key);
    } catch {
      /* hết quota hoặc bị chặn — mất draft chứ không được làm hỏng form */
    }
  }, [open, key, dirty, serialized]);

  function clear() {
    storage()?.removeItem(key);
    setRestored(false);
  }

  return { clear, restored };
}
