import { useEffect, useRef, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import { tableBody } from '../components/DataState.jsx';
import { TrashIcon, DownloadIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { fmtRelative } from '../utils/format.js';

const fmtBytes = (b) =>
  b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`;

// Modal xem trước — hiện TEXT đã trích, không phải file gốc. Với .pdf/.docx thì đây
// đúng là thứ model đọc, nên xem trước cũng là cách kiểm tài liệu trích có sạch không.
function PreviewModal({ file, onClose }) {
  const [content, setContent] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch(api.dataSourceFileUrl(file.name))
      .then((r) => (r.ok ? r.text() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setContent)
      .catch((e) => setError(e.message));
  }, [file.name]);

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 720 }}>
        <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between' }}>
          <div>
            <h2 className="source-file-name">{file.name}</h2>
            <p>
              {file.type.toUpperCase()} · {fmtBytes(file.size)} · cập nhật {fmtRelative(file.updated_at)}
            </p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>
        <div className="modal-body">
          {error && <p role="alert" style={{ color: 'var(--error)', fontSize: 13 }}>{error}</p>}
          <pre className="skill-md-view" style={{ maxHeight: '58vh' }}>
            {content ?? 'Đang tải…'}
          </pre>
        </div>
        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose}>Đóng</button>
        </div>
      </section>
    </div>
  );
}

// Trang Data / Data Source — upload dữ liệu app (.md/.json) vào backend/data_source
export default function DataSources() {
  const q = useApi(api.dataSourceFiles);
  const fmtQ = useApi(api.dataSourceFormats);
  // Danh sách đuôi lấy từ backend — chép tay ở đây thì sớm muộn cũng lệch với
  // ALLOWED_EXTS, mà lệch kiểu này biểu hiện là "chọn file xong không thấy gì".
  const exts = fmtQ.data?.extensions ?? [];
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState(null);
  // File nhận được nhưng đọc thiếu (PDF có trang là ảnh) — không phải lỗi, nhưng để
  // toast tự tắt thì mất luôn thông tin, mà đây đúng là thứ cần biết trước khi sinh data.
  const [warnings, setWarnings] = useState([]);
  const [preview, setPreview] = useState(null); // file đang xem trước
  const inputRef = useRef(null);
  const { run, pending: busy } = useAction();

  // Upload từng file RIÊNG, không dừng ở file hỏng đầu tiên. Từ khi nhận thêm pdf/docx
  // thì bị từ chối là chuyện thường (PDF scan, file rỗng) — kéo thả 10 file mà 1 file
  // hỏng làm mất luôn 9 file kia thì vô lý, và người dùng cũng cần biết hỏng cái nào.
  async function upload(files) {
    setUploading(true);
    setError(null);
    const failed = [];
    const done = [];
    const warned = [];
    for (const f of files) {
      try {
        // eslint-disable-next-line no-await-in-loop
        const res = await api.uploadDataSourceFile(f);
        done.push(f.name);
        if (res?.warning) warned.push(`${f.name}: ${res.warning}`);
      } catch (e) {
        failed.push({ name: f.name, reason: e.message });
      }
    }
    setUploading(false);
    setWarnings(warned);
    if (done.length) {
      toast.success(
        done.length > 1 ? `Đã upload ${done.length} file` : `Đã upload "${done[0]}"`
      );
      q.reload();
    }
    if (failed.length) {
      setError(failed.map((f) => `${f.name}: ${f.reason}`).join('\n'));
      toast.error(`${failed.length} file bị từ chối`);
    }
  }

  async function remove(f) {
    if (!(await confirmDialog(`Xoá file "${f.name}"?`))) return;
    run(f.name, () => api.deleteDataSourceFile(f.name), {
      success: `Đã xoá file "${f.name}"`,
      error: 'Không xoá được file',
      then: q.reload,
    });
  }

  const totalSize = (q.data ?? []).reduce((s, f) => s + f.size, 0);

  return (
    <div className="page-shell p4-page ds-page-shell data-sources-page">
      <PageHeader
        breadcrumbs={[{ label: "Data" }]}
        title="Data Source"
        subtitle="Upload tài liệu nguồn của app"
        description="— file lưu vào backend/data_source cho Data Builder và Evaluators Builder dùng. Mọi định dạng đều được quy về text; bấm vào tên file để xem đúng phần text mà model sẽ đọc."
      />

      <div
        className={`upload-dropzone ${dragOver ? 'is-over' : ''}`}
        onDragLeave={() => setDragOver(false)}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          if (e.dataTransfer.files?.length) upload([...e.dataTransfer.files]);
        }}
      >
        <span style={{ fontSize: 28 }}>⬆</span>
        <p className="upload-drop-title">Kéo thả tài liệu vào đây</p>
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>
          hoặc{' '}
          <button className="link-inline" type="button" onClick={() => inputRef.current?.click()}>
            chọn từ máy
          </button>{' '}
          · tối đa 10 MB/file · trùng tên sẽ ghi đè bản cũ
        </p>
        {fmtQ.data && (
          <p className="muted" style={{ margin: '2px 0 0', fontSize: 12.5 }}>
            {fmtQ.data.groups.map((g) => `${g.label}: ${g.exts.join(' ')}`).join(' · ')}
          </p>
        )}
        <input
          accept={exts.join(',')}
          hidden
          multiple
          ref={inputRef}
          type="file"
          onChange={(e) => {
            if (e.target.files?.length) upload([...e.target.files]);
            e.target.value = '';
          }}
        />
        <button className="primary-button" disabled={uploading} type="button" onClick={() => inputRef.current?.click()}>
          {uploading ? 'Đang upload…' : 'Chọn file'}
        </button>
      </div>
      {/* whiteSpace: pre-line — mỗi file bị từ chối một dòng kèm lý do riêng */}
      {error && (
        <p
          role="alert"
          style={{ color: 'var(--error)', fontSize: 13, margin: 0, whiteSpace: 'pre-line' }}
        >
          {error}
        </p>
      )}

      {warnings.length > 0 && (
        <div className="ds-upload-warning callout">
          <strong>Nhận file rồi, nhưng đọc thiếu</strong>
          {warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          <button className="link-inline" type="button" onClick={() => setWarnings([])}>
            Đã hiểu
          </button>
        </div>
      )}

      <section className="workspace-panel ds-workbench-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2>File đã upload</h2>
            <p>
              Lưu tại <code className="source-file-name">backend/data_source/</code> theo từng project.
            </p>
          </div>
          <div className="member-panel-actions">
            <span className="member-role muted">
              {q.data ? `${q.data.length} file · ${fmtBytes(totalSize)}` : '…'}
            </span>
          </div>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="ds-data-table">
            <thead>
              <tr>
                <th scope="col">Tên file</th>
                <th scope="col" style={{ width: 90 }}>Loại</th>
                <th scope="col" style={{ width: 110 }}>Kích thước</th>
                <th scope="col" style={{ width: 140 }}>Cập nhật</th>
                <th scope="col" style={{ width: 150 }}>Hành động</th>
              </tr>
            </thead>
            <tbody>
              {tableBody(q, 5, (files) =>
                files.map((f) => (
                  <tr key={f.name} style={{ cursor: 'pointer' }} onClick={() => setPreview(f)}>
                    <td>
                      <span className="source-file-name" style={{ fontWeight: 600 }}>
                        {f.type === 'md' ? '📄' : '🧾'} {f.name}
                      </span>
                    </td>
                    <td>
                      <span className="chip">{f.type}</span>
                    </td>
                    <td className="muted">{fmtBytes(f.size)}</td>
                    <td className="muted">{fmtRelative(f.updated_at)}</td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <div className="member-actions" style={{ gap: 10 }}>
                        <button className="link-button" type="button" onClick={() => setPreview(f)}>
                          Xem
                        </button>
                        <a
                          className="link-button"
                          download={f.name}
                          href={api.dataSourceFileUrl(f.name)}
                          title="Tải xuống"
                        >
                          <DownloadIcon />
                        </a>
                        <button
                          className="link-button danger"
                          disabled={busy === f.name}
                          type="button"
                          onClick={() => remove(f)}
                        >
                          <TrashIcon size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {preview && <PreviewModal file={preview} onClose={() => setPreview(null)} />}
    </div>
  );
}
