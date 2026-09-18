import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';

// Modal tạo/sửa item golden dataset (MongoDB).
// item = null → tạo mới; item = {...} → edit (prefill, không đổi id).
export default function GoldenItemModal({ open, onClose, onDone, datasetCode, item }) {
  const isEdit = Boolean(item);
  const [id, setId] = useState('');
  const [input, setInput] = useState('');
  const [expectedOutput, setExpectedOutput] = useState('');
  const [reviewedBy, setReviewedBy] = useState('');
  const [reviewedAt, setReviewedAt] = useState('');
  const [reviewNote, setReviewNote] = useState('');
  const [category, setCategory] = useState('');
  const [difficulty, setDifficulty] = useState('medium');
  const [tags, setTags] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // Reset/prefill form mỗi lần mở + đóng bằng phím Escape
  useEffect(() => {
    if (!open) return;
    setId(item?.id || '');
    setInput(item?.input || '');
    setExpectedOutput(item?.expected_output || '');
    setReviewedBy(item?.reviewed_by || '');
    setReviewedAt(item?.reviewed_at || '');
    setReviewNote(item?.review_note || '');
    setCategory(item?.metadata?.category || '');
    setDifficulty(item?.metadata?.difficulty || 'medium');
    setTags((item?.metadata?.tags || []).join(', '));
    setError(null);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, item]);

  if (!open) return null;

  async function save() {
    if (!input.trim() || !expectedOutput.trim()) {
      setError('Input và Expected output không được để trống.');
      return;
    }
    setSaving(true);
    setError(null);
    const metadata = {
      ...(item?.metadata || {}),
      category: category.trim() || undefined,
      difficulty,
      tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
    };
    const payload = {
      input: input.trim(),
      expected_output: expectedOutput.trim(),
      reviewed_by: reviewedBy.trim() || null,
      reviewed_at: reviewedAt || null,
      review_note: reviewNote.trim() || null,
      metadata,
    };
    try {
      if (isEdit) {
        await api.updateGoldenItem(datasetCode, item.id, payload);
        toast.success(`Đã cập nhật item ${item.id}`);
      } else {
        await api.createGoldenItem(datasetCode, { ...payload, id: id.trim() || null });
        toast.success('Đã thêm item vào golden dataset');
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
        aria-labelledby="golden-item-title"
        aria-modal="true"
        className="prototype-modal runs-modal"
        role="dialog"
        style={{ maxWidth: 640 }}
      >
        <div className="modal-header">
          <h2 id="golden-item-title">
            {isEdit ? `Sửa item — ${item.id}` : 'Thêm item golden'}
          </h2>
          <p>Ground-truth đã được người review — lưu trên MongoDB.</p>
        </div>

        <div className="modal-body">
          {!isEdit && (
            <label className="modal-field">
              ID <span className="muted">(tuỳ chọn — bỏ trống sẽ tự sinh gold-xxxxxxxx)</span>
              <input placeholder="vd: gold-004" value={id} onChange={(e) => setId(e.target.value)} />
            </label>
          )}
          <label className="modal-field">
            Input
            <textarea
              rows={3}
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
          </label>
          <label className="modal-field">
            Expected output
            <textarea
              rows={4}
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
              value={expectedOutput}
              onChange={(e) => setExpectedOutput(e.target.value)}
            />
          </label>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <label className="modal-field">
              Reviewed by
              <input
                placeholder="email người review"
                value={reviewedBy}
                onChange={(e) => setReviewedBy(e.target.value)}
              />
            </label>
            <label className="modal-field">
              Reviewed at
              <input type="date" value={reviewedAt} onChange={(e) => setReviewedAt(e.target.value)} />
            </label>
          </div>
          <label className="modal-field">
            Review note
            <textarea
              rows={2}
              style={{ resize: 'vertical', fontFamily: 'inherit' }}
              value={reviewNote}
              onChange={(e) => setReviewNote(e.target.value)}
            />
          </label>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <label className="modal-field">
              Category
              <input
                placeholder="vd: customer-support"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              />
            </label>
            <label className="modal-field">
              Difficulty
              <select value={difficulty} onChange={(e) => setDifficulty(e.target.value)}>
                <option value="easy">easy</option>
                <option value="medium">medium</option>
                <option value="hard">hard</option>
              </select>
            </label>
          </div>
          <label className="modal-field">
            Tags <span className="muted">(phân cách bằng dấu phẩy)</span>
            <input
              placeholder="vd: golden, cancel-order"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
            />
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
            {saving ? 'Đang lưu…' : isEdit ? 'Lưu thay đổi' : 'Thêm item'}
          </button>
        </div>
      </section>
    </div>
  );
}
