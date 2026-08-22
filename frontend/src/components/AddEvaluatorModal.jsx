import { useEffect, useRef, useState } from 'react';
import { PlusIcon, DownloadIcon, FileTextIcon, UploadCloudIcon } from './Icons.jsx';
import { api, API_BASE } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useFormDraft } from '../hooks/useFormDraft.js';
import DraftRestoredNote from './DraftRestoredNote.jsx';

// File yêu cầu trong zip (tab Upload)
const ZIP_FILES = [
  {
    name: '[evaluator-name].md',
    required: true,
    desc: 'Skill Definition — logic nghiệp vụ, criteria logic, penalty rules, output contract',
  },
  {
    name: '[evaluator-name].rubrics.json',
    required: true,
    desc: 'Thông số kỹ thuật — criteria, score bands, penalty rules',
  },
  {
    name: '[evaluator-name].reference.json',
    required: false,
    desc: 'Few-shot References — ground truth đã gán nhãn để calibrate judge',
  },
];

const FILE_TABS = [
  { key: 'md', label: '.md', required: true },
  { key: 'rubrics', label: '.rubrics.json', required: true },
  { key: 'reference', label: '.reference.json', required: false },
];

// Modal "Thêm evaluator" — 2 tab: Upload từ zip file | Soạn từ template
export default function AddEvaluatorModal({ onClose, onSaved }) {
  const [tab, setTab] = useState('upload');
  const [fileTab, setFileTab] = useState('md');
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [files, setFiles] = useState({ md: '', rubrics: '', reference: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef(null);
  // Mốc so sánh để biết người dùng đã sửa gì: template backend prefill sẵn nên
  // không thể coi "textarea có chữ" là đã nhập.
  const pristineFiles = useRef({ md: '', rubrics: '', reference: '' });

  // Template về SAU khi draft đã khôi phục (fetch bất đồng bộ) nên phải nhớ có
  // draft hay không, nếu không nó ghi đè mất bài người dùng đang soạn dở.
  const hasDraftFiles = useRef(false);

  // Prefill 3 textarea từ template backend
  useEffect(() => {
    api
      .evaluatorTemplates()
      .then((t) => {
        pristineFiles.current = { md: t.md, rubrics: t.rubrics, reference: t.reference };
        if (!hasDraftFiles.current) setFiles(pristineFiles.current);
      })
      .catch(() => {});
  }, []);

  // Đóng modal không mất bài đang soạn: mở lại là thấy nguyên nội dung.
  const dirty =
    Boolean(name.trim() || description.trim()) ||
    JSON.stringify(files) !== JSON.stringify(pristineFiles.current);
  const draft = useFormDraft({
    name: 'evaluator:new',
    dirty,
    value: { tab, fileTab, name, description, files },
    onRestore: (d) => {
      setTab(d.tab ?? 'upload');
      setFileTab(d.fileTab ?? 'md');
      setName(d.name ?? '');
      setDescription(d.description ?? '');
      if (d.files) {
        hasDraftFiles.current = true;
        setFiles(d.files);
      }
    },
  });

  function discardDraft() {
    draft.clear();
    hasDraftFiles.current = false;
    setName('');
    setDescription('');
    setFiles(pristineFiles.current);
  }

  function cancel() {
    draft.clear();
    onClose();
  }

  // Esc để đóng (useFormDraft giữ lại nội dung)
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  async function uploadZip(file) {
    if (!file) return;
    if (!/\.zip$/i.test(file.name)) {
      setError(`"${file.name}" không phải file .zip. Cần một file zip chứa 2 file bắt buộc ở trên.`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const ev = await api.uploadEvaluator(file);
      toast.success(`Đã upload evaluator "${ev.name ?? ev.code}"`);
      draft.clear();
      onSaved(ev);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  async function createFromTemplate(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const ev = await api.createEvaluator({
        name: name.trim(),
        description: description.trim() || null,
        skill_md: files.md,
        rubrics: files.rubrics,
        reference: files.reference.trim() || null,
      });
      toast.success(`Đã tạo evaluator "${name.trim()}"`);
      draft.clear();
      onSaved(ev);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  const canCreate = name.trim() && files.md.trim() && files.rubrics.trim() && !busy;

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      {/* .prototype-modal ghim width:min(512px, 100% - 2rem) — là WIDTH nên
          maxWidth đặt ở đây trước giờ vô hiệu, modal luôn 512px và mọi thứ bị
          bó: tiêu đề khung yêu cầu xuống 2 dòng, nút Download templates cũng
          xuống 2 dòng, textarea template gần như không đọc được. Phải ghi đè
          chính width mới nới ra được. */}
      <section
        aria-modal="true"
        className="prototype-modal"
        role="dialog"
        style={{ width: 'min(760px, 100% - 2rem)' }}
      >
        <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between' }}>
          <h2>Thêm evaluator</h2>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="modal-tabs">
          <button
            className={tab === 'upload' ? 'is-active' : ''}
            type="button"
            onClick={() => setTab('upload')}
          >
            Upload từ zip file
          </button>
          <button
            className={tab === 'template' ? 'is-active' : ''}
            type="button"
            onClick={() => setTab('template')}
          >
            Soạn từ template
          </button>
        </div>

        {tab === 'upload' && (
          <>
            <div className="modal-body" style={{ display: 'grid', gap: 16 }}>
              <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
              <div className="zip-req-box">
                <div className="zip-req-head">
                  {/* Tiêu đề cũ ghi "2 files bắt buộc" nhưng ngay dưới liệt kê 3 file
                      — người đọc không biết file thứ ba có phải nộp hay không. */}
                  <span>Nội dung file zip</span>
                  <a className="secondary-button" href={`${API_BASE}/evaluator-templates.zip`} download>
                    <DownloadIcon />
                    Tải template
                  </a>
                </div>
                {ZIP_FILES.map((f) => (
                  <div className="zip-req-line" key={f.name}>
                    <span className="zip-req-file">
                      {/* Trước dùng emoji 📄 — cả app còn lại đều dùng icon SVG,
                          và emoji hiện khác nhau trên từng hệ điều hành. */}
                      <FileTextIcon size={14} />
                      <code>{f.name}</code>
                      {f.required ? (
                        <span className="zip-req-badge is-required">Bắt buộc</span>
                      ) : (
                        <span className="zip-req-badge">Tuỳ chọn</span>
                      )}
                    </span>
                    <span className="muted">{f.desc}</span>
                  </div>
                ))}
              </div>

              {/* Trước là một nút đỏ "🗂 Choose zip file" giữa khung — nút đỏ là
                  màu của hành động chính/phá huỷ, mà đây chỉ là mở hộp chọn file.
                  Vùng kéo-thả nói rõ hơn việc cần làm và nhận được cả drag & drop. */}
              <div
                className={`zip-dropzone${dragging ? ' is-dragging' : ''}${busy ? ' is-busy' : ''}`}
                role="button"
                tabIndex={0}
                onClick={() => !busy && inputRef.current?.click()}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    if (!busy) inputRef.current?.click();
                  }
                }}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!busy) setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  if (!busy) uploadZip(e.dataTransfer.files?.[0]);
                }}
              >
                <input
                  accept=".zip"
                  hidden
                  ref={inputRef}
                  type="file"
                  onChange={(e) => uploadZip(e.target.files?.[0])}
                />
                <UploadCloudIcon size={22} />
                <p className="zip-dropzone-title">
                  {busy ? 'Đang upload…' : 'Kéo file .zip vào đây hoặc bấm để chọn'}
                </p>
                <p className="zip-dropzone-note">
                  Evaluator được thêm ở trạng thái Draft — chuyển sang Active để đưa vào evaluation run.
                </p>
              </div>

              {error && (
                <p role="alert" style={{ color: 'var(--danger-fg, #991b1b)', fontSize: 13, margin: 0 }}>
                  {error}
                </p>
              )}
            </div>
            {/* Footer ra ngoài modal-body cho khớp tab "Soạn từ template" — trước
                đây nó nằm trong body với padding:0 nên lệch lề và không có đường
                kẻ ngăn như footer chuẩn. */}
            <div className="modal-footer">
              <button className="secondary-button" type="button" onClick={cancel}>
                Hủy
              </button>
            </div>
          </>
        )}

        {tab === 'template' && (
          <form onSubmit={createFromTemplate}>
            <div className="modal-body" style={{ display: 'grid', gap: 12 }}>
              <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
              <label className="field-stack">
                <span className="field-label">
                  Tên evaluator <strong className="req-star">*</strong>
                  <span className="char-count">{name.length}/80</span>
                </span>
                <input
                  className="ds-input"
                  maxLength={80}
                  placeholder="VD: Legal grounding, Citation quality"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label className="field-stack">
                <span className="field-label">
                  {/* Tab Upload dùng nhãn "Bắt buộc"/"Tuỳ chọn"; để "OPTIONAL"
                      tiếng Anh ở đây thì cùng một modal có hai lối gọi. */}
                  Mô tả <span className="zip-req-badge">Tuỳ chọn</span>
                  <span className="char-count">{description.length}/200</span>
                </span>
                <input
                  className="ds-input"
                  maxLength={200}
                  placeholder="Evaluator này đánh giá điều gì? Dùng khi nào?"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
              <div className="modal-tabs modal-tabs-sub">
                {FILE_TABS.map((f) => (
                  <button
                    className={fileTab === f.key ? 'is-active' : ''}
                    key={f.key}
                    type="button"
                    onClick={() => setFileTab(f.key)}
                  >
                    <code>{f.label}</code>
                    {f.required ? (
                      <span className="zip-req-badge is-required">Bắt buộc</span>
                    ) : (
                      <span className="zip-req-badge">Tuỳ chọn</span>
                    )}
                  </button>
                ))}
              </div>
              <textarea
                aria-label={`Nội dung file ${fileTab}`}
                className="ds-input mono"
                rows={14}
                style={{ fontSize: 12.5, lineHeight: 1.55 }}
                value={files[fileTab]}
                onChange={(e) => setFiles((prev) => ({ ...prev, [fileTab]: e.target.value }))}
              />
              {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}
            </div>
            <div className="modal-footer">
              <button className="secondary-button" type="button" onClick={cancel}>
                Hủy
              </button>
              <button className="primary-button" disabled={!canCreate} type="submit">
                <PlusIcon size={14} />
                {busy ? 'Đang tạo…' : 'Tạo evaluator'}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
