import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useApi } from '../hooks/useApi.js';

// Modal tạo/sửa suite — bộ dataset gồm nhiều bộ câu (MongoDB).
// suite = null → tạo mới; suite = {...} → edit (prefill, không đổi code).
export default function GoldenSuiteModal({ open, onClose, onDone, suite }) {
  const isEdit = Boolean(suite);
  const dsQ = useApi(api.goldenDatasets);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [tags, setTags] = useState('');
  const [selected, setSelected] = useState([]); // dataset_codes đã chọn
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // Reset/prefill form mỗi lần mở + đóng bằng phím Escape
  useEffect(() => {
    if (!open) return;
    setCode(suite?.code || '');
    setName(suite?.name || '');
    setDescription(suite?.description || '');
    setTags((suite?.tags || []).join(', '));
    setSelected(suite?.dataset_codes || []);
    setError(null);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, suite]);

  if (!open) return null;

  function toggle(dsCode) {
    setSelected((cur) =>
      cur.includes(dsCode) ? cur.filter((c) => c !== dsCode) : [...cur, dsCode]
    );
  }

  async function save() {
    if (!name.trim() || (!isEdit && !code.trim())) {
      setError('Name và code không được để trống.');
      return;
    }
    if (selected.length === 0) {
      setError('Chọn ít nhất 1 bộ câu cho suite.');
      return;
    }
    setSaving(true);
    setError(null);
    const payload = {
      name: name.trim(),
      description: description.trim() || null,
      dataset_codes: selected,
      tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
    };
    try {
      if (isEdit) {
        await api.updateGoldenSuite(suite.code, payload);
        toast.success(`Đã cập nhật suite "${suite.code}"`);
      } else {
        await api.createGoldenSuite({ ...payload, code: code.trim() });
        toast.success(`Đã tạo suite "${code.trim()}"`);
      }
      onDone?.();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => e.target === e.currentTarget && !saving && onClose()}
    >
      <section
        aria-labelledby="golden-suite-title"
        aria-modal="true"
        className="prototype-modal runs-modal"
        role="dialog"
        style={{ maxWidth: 560 }}
      >
        <div className="modal-header">
          <h2 id="golden-suite-title">
            {isEdit ? `Sửa suite — ${suite.code}` : 'New suite — bộ dataset'}
          </h2>
          <p>Gộp nhiều bộ câu thành một bộ dataset để chạy eval trên toàn bộ.</p>
        </div>

        <div className="modal-body">
          {!isEdit && (
            <label className="modal-field">
              Code
              <input placeholder="vd: cskh-v1" value={code} onChange={(e) => setCode(e.target.value)} />
            </label>
          )}
          <label className="modal-field">
            Name
            <input placeholder="vd: CSKH Release v1" value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="modal-field">
            Description <span className="muted">(tuỳ chọn)</span>
            <textarea
              rows={2}
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>
          <div className="modal-field">
            Bộ câu trong suite
            <div
              style={{
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
                border: '1px solid var(--input)',
                borderRadius: 'var(--radius-btn)',
                padding: 10,
                maxHeight: 180,
                overflowY: 'auto',
              }}
            >
              {(dsQ.data || []).map((d) => (
                <label
                  key={d.code}
                  style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}
                >
                  <input
                    checked={selected.includes(d.code)}
                    type="checkbox"
                    onChange={() => toggle(d.code)}
                  />
                  <span>
                    {d.name} <span className="muted mono">({d.code} · {d.items_count} items)</span>
                  </span>
                </label>
              ))}
              {dsQ.loading && <span className="muted">Đang tải bộ câu…</span>}
              {dsQ.error && <span className="muted">Không tải được: {dsQ.error.message}</span>}
              {dsQ.data?.length === 0 && <span className="muted">Chưa có bộ câu nào.</span>}
            </div>
          </div>
          <label className="modal-field">
            Tags <span className="muted">(phân cách bằng dấu phẩy)</span>
            <input placeholder="vd: release, regression" value={tags} onChange={(e) => setTags(e.target.value)} />
          </label>
          {error && (
            <p className="form-alert" role="alert" style={{ margin: 0 }}>
              {error}
            </p>
          )}
        </div>

        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose} disabled={saving}>
            Huỷ
          </button>
          <button className="primary-button" type="button" onClick={save} disabled={saving}>
            {saving ? 'Đang lưu…' : isEdit ? 'Lưu thay đổi' : 'Tạo suite'}
          </button>
        </div>
      </section>
    </div>
  );
}
