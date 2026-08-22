import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useFormDraft } from '../hooks/useFormDraft.js';
import DraftRestoredNote from './DraftRestoredNote.jsx';

// Bảng màu pastel cơ bản (theo design mock) — bg nhạt, chữ đậm cùng tông
export const TAG_PALETTE = [
  '#fca5a5', // đỏ hồng
  '#fed7aa', // cam đào
  '#fde68a', // vàng
  '#bef264', // lime
  '#86efac', // xanh lá
  '#99f6e4', // mint
  '#bfdbfe', // xanh dương
  '#c7d2fe', // periwinkle
  '#ddd6fe', // tím lavender
  '#fbcfe8', // hồng
];

const KIND_OPTIONS = [
  { value: 'dataset', label: 'Nguồn dữ liệu' },
  { value: 'run', label: 'Run' },
  { value: 'evaluator', label: 'Bộ đánh giá' },
];

// HEX -> HSL để suy màu chữ đậm + nền nhạt cùng tông từ 1 màu gốc
function hexToHsl(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return { h: 24, s: 80, l: 75 };
  const n = parseInt(m[1], 16);
  const r = ((n >> 16) & 255) / 255;
  const g = ((n >> 8) & 255) / 255;
  const b = (n & 255) / 255;
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return { h: 0, s: 0, l: l * 100 };
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h;
  if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) * 60;
  else if (max === g) h = ((b - r) / d + 2) * 60;
  else h = ((r - g) / d + 4) * 60;
  return { h, s: s * 100, l: l * 100 };
}

// Style chip nhãn: nền pastel + chữ đậm cùng tông — dùng chung cho preview và bảng nhãn.
// Trả cả CSS vars (--tag-bg/--tag-color) để class .tag-chip tô border cùng tông.
export function tagChipStyle(color) {
  const { h, s } = hexToHsl(color);
  const bg = `hsl(${h} ${Math.min(s, 85)}% 86%)`;
  const fg = `hsl(${h} ${Math.min(s + 15, 90)}% 30%)`;
  return { background: bg, color: fg, '--tag-bg': bg, '--tag-color': fg };
}

// Modal "Nhãn mới" / "Sửa nhãn" — tag=null nghĩa là thêm mới.
export default function AddTagModal({ open, tag = null, onClose, onDone }) {
  const editing = Boolean(tag);
  const [name, setName] = useState('');
  const [kind, setKind] = useState('dataset');
  const [color, setColor] = useState(TAG_PALETTE[1]);
  const [description, setDescription] = useState('');
  const [colorTab, setColorTab] = useState('palette'); // palette | custom
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // Reset form mỗi lần mở + đóng bằng phím Escape (useFormDraft giữ lại nội dung)
  useEffect(() => {
    if (!open) return;
    setName(tag?.name ?? '');
    setKind(tag?.kind ?? 'dataset');
    setColor(tag?.color ?? TAG_PALETTE[1]);
    setDescription(tag?.description ?? '');
    setColorTab(tag?.color && !TAG_PALETTE.includes(tag.color) ? 'custom' : 'palette');
    setError(null);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, tag]);

  const dirty =
    name !== (tag?.name ?? '') ||
    kind !== (tag?.kind ?? 'dataset') ||
    color !== (tag?.color ?? TAG_PALETTE[1]) ||
    description !== (tag?.description ?? '');
  // Đóng modal không mất chữ đã gõ: mở lại là thấy nguyên nội dung nhập dở.
  const draft = useFormDraft({
    name: `tag:${tag?.id ?? 'new'}`,
    open,
    dirty,
    value: { name, kind, color, description, colorTab },
    onRestore: (d) => {
      setName(d.name ?? '');
      setKind(d.kind ?? 'dataset');
      setColor(d.color ?? TAG_PALETTE[1]);
      setDescription(d.description ?? '');
      setColorTab(d.colorTab ?? 'palette');
    },
  });

  function discardDraft() {
    draft.clear();
    setName(tag?.name ?? '');
    setKind(tag?.kind ?? 'dataset');
    setColor(tag?.color ?? TAG_PALETTE[1]);
    setDescription(tag?.description ?? '');
    setColorTab(tag?.color && !TAG_PALETTE.includes(tag.color) ? 'custom' : 'palette');
  }

  function cancel() {
    draft.clear();
    onClose();
  }

  if (!open) return null;

  async function save() {
    if (!name.trim()) {
      setError('Tên nhãn không được để trống.');
      return;
    }
    setSaving(true);
    setError(null);
    const payload = { name: name.trim(), color, kind, description: description.trim() || null };
    try {
      if (editing) {
        await api.updateTag(tag.id, payload);
        toast.success(`Đã cập nhật nhãn "${name.trim()}"`);
      } else {
        await api.createTag(payload);
        toast.success(`Đã thêm nhãn "${name.trim()}"`);
      }
      draft.clear();
      onDone?.();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  const fieldLabel = { display: 'block', fontSize: 13, fontWeight: 600, marginBottom: 6 };
  const preview = tagChipStyle(color);

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => e.target === e.currentTarget && !saving && onClose()}
    >
      <section
        aria-labelledby="add-tag-title"
        aria-modal="true"
        className="prototype-modal"
        role="dialog"
        style={{ maxWidth: 520 }}
      >
        <div className="modal-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <h2 id="add-tag-title" style={{ margin: 0 }}>{editing ? 'Sửa nhãn' : 'Nhãn mới'}</h2>
          <button
            aria-label="Đóng"
            type="button"
            onClick={onClose}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              width: 32,
              height: 32,
              border: '1px solid var(--border, #e5e5e5)',
              borderRadius: '50%',
              background: 'var(--card, #fff)',
              cursor: 'pointer',
              color: 'var(--foreground, #0a0a0a)',
            }}
          >
            <svg fill="none" height="14" viewBox="0 0 24 24" width="14">
              <path d="M18 6 6 18M6 6l12 12" stroke="currentColor" strokeLinecap="round" strokeWidth="2.5" />
            </svg>
          </button>
        </div>

        <div className="modal-body">
          <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
          <label className="modal-field">
            <span style={fieldLabel}>Danh mục</span>
            <select value={kind} onChange={(e) => setKind(e.target.value)}>
              {KIND_OPTIONS.map((k) => (
                <option key={k.value} value={k.value}>
                  {k.label}
                </option>
              ))}
            </select>
          </label>

          <label className="modal-field">
            <span style={fieldLabel}>
              Tên nhãn <span aria-hidden="true" style={{ color: 'var(--destructive, #e40014)' }}>*</span>
            </span>
            <input
              autoFocus
              placeholder="vd. production"
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && save()}
            />
          </label>

          <div className="modal-field">
            <span style={fieldLabel}>Màu sắc</span>
            <div
              role="tablist"
              style={{
                display: 'inline-flex',
                gap: 2,
                padding: 3,
                marginBottom: 10,
                borderRadius: 10,
                background: 'var(--muted, #f5f5f5)',
              }}
            >
              {[
                { id: 'palette', label: 'Bảng màu' },
                { id: 'custom', label: 'Tùy chỉnh' },
              ].map((t) => (
                <button
                  key={t.id}
                  aria-selected={colorTab === t.id}
                  role="tab"
                  type="button"
                  onClick={() => setColorTab(t.id)}
                  style={{
                    padding: '6px 14px',
                    fontSize: 13,
                    fontWeight: 600,
                    border: 'none',
                    borderRadius: 8,
                    cursor: 'pointer',
                    background: colorTab === t.id ? 'var(--card, #fff)' : 'transparent',
                    color: colorTab === t.id ? 'var(--foreground, #0a0a0a)' : 'var(--muted-foreground, #737373)',
                    boxShadow: colorTab === t.id ? '0 1px 2px rgba(10,10,10,0.08)' : 'none',
                  }}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {colorTab === 'palette' ? (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                {TAG_PALETTE.map((c) => (
                  <button
                    key={c}
                    aria-label={`Chọn màu ${c}`}
                    aria-pressed={color === c}
                    type="button"
                    onClick={() => setColor(c)}
                    style={{
                      width: 28,
                      height: 28,
                      borderRadius: '50%',
                      background: c,
                      cursor: 'pointer',
                      border: color === c ? '2px solid var(--foreground, #0a0a0a)' : '2px solid rgba(10,10,10,0.08)',
                      boxShadow: color === c ? '0 0 0 2px var(--card, #fff) inset' : 'none',
                    }}
                  />
                ))}
              </div>
            ) : (
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <input
                  aria-label="Màu tuỳ chỉnh"
                  type="color"
                  value={color}
                  style={{ width: 44, height: 34, padding: 2, border: '1px solid var(--border, #e5e5e5)', borderRadius: 8, background: 'var(--card, #fff)', cursor: 'pointer' }}
                  onChange={(e) => setColor(e.target.value)}
                />
                <code style={{ fontSize: 13, color: 'var(--muted-foreground, #737373)' }}>{color}</code>
              </div>
            )}
          </div>

          <label className="modal-field">
            <span style={fieldLabel}>Mô tả</span>
            <textarea
              maxLength={256}
              placeholder="Tùy chọn. Hiển thị khi di chuột lên nhãn."
              rows={3}
              value={description}
              style={{ resize: 'vertical' }}
              onChange={(e) => setDescription(e.target.value)}
            />
            <span style={{ fontSize: 12, color: 'var(--muted-foreground, #737373)' }}>
              {description.length}/256
            </span>
          </label>

          <div className="modal-field">
            <span style={fieldLabel}>Xem trước</span>
            <div
              style={{
                ...preview,
                padding: '7px 14px',
                borderRadius: 999,
                fontSize: 13,
                fontWeight: 600,
                lineHeight: 1.4,
              }}
              title={description.trim() || undefined}
            >
              {name.trim() || 'xem trước'}
            </div>
          </div>

          {error && (
            <p role="alert" style={{ color: 'var(--destructive, #e40014)', fontSize: 13, margin: 0 }}>
              {error}
            </p>
          )}
        </div>

        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={cancel} disabled={saving}>
            Hủy
          </button>
          <button className="primary-button" type="button" onClick={save} disabled={saving}>
            {saving ? 'Đang lưu…' : editing ? 'Lưu' : 'Tạo'}
          </button>
        </div>
      </section>
    </div>
  );
}
