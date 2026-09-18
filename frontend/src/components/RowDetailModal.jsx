import { useEffect, useState } from 'react';
import { CopyIcon, ChevronLeftIcon, ChevronRightIcon, PenIcon } from './Icons.jsx';
import { toast } from './Toaster.jsx';

// Giá trị object/array (vd turns[]) in ra JSON có xuống dòng cho dễ đọc
function fullText(value) {
  if (value == null) return '';
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

// Chuỗi trông như JSON thì cũng in đẹp lại — cột must_contain/tags lưu JSON dạng text
function prettyIfJson(text) {
  const s = String(text).trim();
  if (!s || !'{['.includes(s[0])) return text;
  try {
    return JSON.stringify(JSON.parse(s), null, 2);
  } catch {
    return text;
  }
}

// Modal xem đủ nội dung MỘT dòng của bảng.
//
// Bảng đã ép vừa một màn hình nên ô nào dài đều bị cắt ba chấm. Đây là đường
// đọc đủ nội dung: bấm vào dòng, xem toàn bộ giá trị từng cột, và chuyển sang
// dòng trước/sau mà không phải đóng modal.
export default function RowDetailModal({
  title,
  subtitle,
  columns,
  values,
  position, // {index, total} — hiện "3 / 30"
  editable, // true: cho phép bấm "Sửa" để chỉnh nội dung row
  startEditing, // true: mở modal là vào thẳng chế độ sửa (bấm icon bút ở bảng)
  onClose,
  onPrev,
  onNext,
  onSave, // async (data) => void — Lưu nội dung đã sửa
}) {
  const [editing, setEditing] = useState(!!startEditing);
  const [draft, setDraft] = useState({});
  const [saving, setSaving] = useState(false);

  // Chuyển dòng (prev/next) — nạp lại draft theo dòng mới, thoát chế độ sửa để
  // không lỡ tay ghi đè dòng khác bằng nội dung đang dở của dòng cũ. Draft luôn
  // là TEXT (kể cả cột lưu object/array) — giống form Add row, sửa xong lưu lại
  // dạng chuỗi.
  useEffect(() => {
    const initial = {};
    for (const c of columns) initial[c] = prettyIfJson(fullText(values?.[c]));
    setDraft(initial);
    setEditing(!!startEditing);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [values]);

  useEffect(() => {
    const onKey = (e) => {
      if (editing) return; // đang sửa: không đóng/lật dòng bằng phím tắt
      if (e.key === 'Escape') onClose();
      // Mũi tên trái/phải để lật dòng — duyệt nhanh cả bảng không cần chuột
      else if (e.key === 'ArrowLeft' && onPrev) onPrev();
      else if (e.key === 'ArrowRight' && onNext) onNext();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [editing, onClose, onPrev, onNext]);

  const copyAll = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(values, null, 2));
      toast.success('Đã copy JSON của dòng này');
    } catch {
      toast.error('Trình duyệt không cho copy — chọn thủ công giúp mình nhé');
    }
  };

  const cancelEdit = () => {
    setDraft({ ...values });
    setEditing(false);
  };

  const save = async () => {
    setSaving(true);
    try {
      await onSave(draft);
      setEditing(false);
    } catch (err) {
      toast.error(err.message || 'Lưu row thất bại');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <section
        aria-labelledby="row-detail-title"
        aria-modal="true"
        className="prototype-modal runs-modal"
        role="dialog"
        style={{ width: 'min(860px, 100% - 2rem)' }}
      >
        <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between', gap: 12 }}>
          <div style={{ minWidth: 0 }}>
            <h2 id="row-detail-title" style={{ margin: 0 }}>{title}</h2>
            {subtitle && (
              <p className="muted" style={{ margin: '2px 0 0', fontSize: 12.5 }}>{subtitle}</p>
            )}
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>
            ✕
          </button>
        </div>

        <div className="modal-body row-detail-body">
          {columns.length === 0 && (
            <p className="muted" style={{ margin: 0 }}>Dòng này không có cột nào.</p>
          )}
          {columns.map((c) => {
            if (editing) {
              return (
                <div className="row-detail-field" key={c}>
                  <div className="row-detail-label mono">{c}</div>
                  <textarea
                    className="ds-input"
                    rows={draft[c]?.includes('\n') ? 5 : 2}
                    value={draft[c] ?? ''}
                    onChange={(e) => setDraft((prev) => ({ ...prev, [c]: e.target.value }))}
                  />
                </div>
              );
            }
            const text = prettyIfJson(fullText(values?.[c]));
            return (
              <div className="row-detail-field" key={c}>
                <div className="row-detail-label mono">{c}</div>
                <div className="row-detail-value">
                  {text === '' ? <span className="muted">(trống)</span> : text}
                </div>
              </div>
            );
          })}
        </div>

        <div className="modal-footer" style={{ justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button className="secondary-button" type="button" onClick={copyAll}>
              <CopyIcon />
              Copy JSON
            </button>
            {editable && !editing && (
              <button className="secondary-button" type="button" onClick={() => setEditing(true)}>
                <PenIcon size={13} />
                Sửa
              </button>
            )}
            {editable && editing && (
              <>
                <button className="secondary-button" disabled={saving} type="button" onClick={cancelEdit}>
                  Huỷ
                </button>
                <button className="primary-button" disabled={saving} type="button" onClick={save}>
                  {saving ? 'Đang lưu…' : 'Lưu'}
                </button>
              </>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {position && (
              <span className="muted mono" style={{ fontSize: 12.5 }}>
                {position.index + 1} / {position.total}
              </span>
            )}
            <button
              aria-label="Dòng trước"
              className="icon-button"
              disabled={!onPrev || editing}
              type="button"
              onClick={onPrev}
            >
              <ChevronLeftIcon />
            </button>
            <button
              aria-label="Dòng sau"
              className="icon-button"
              disabled={!onNext || editing}
              type="button"
              onClick={onNext}
            >
              <ChevronRightIcon />
            </button>
            <button className="secondary-button" type="button" onClick={onClose}>
              Đóng
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}
