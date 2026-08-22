import { useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../utils/api.js';
import { toast } from '../components/Toaster.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber } from '../utils/format.js';
import { parseTabularFile as parseFile } from '../utils/parseTabularFile.js';
import RowDetailModal from '../components/RowDetailModal.jsx';

const MAX_ROWS = 50000;
const PER_PAGE_OPTIONS = [25, 50, 100, 200];

// Cột toàn số → badge '#', còn lại 'T'
const colType = (rows, col) =>
  rows.length && rows.every((r) => r[col] === undefined || r[col] === '' || !Number.isNaN(Number(r[col])))
    ? '#'
    : 'T';

const fmtBytes = (b) => (b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`);

const SAMPLE_CSV = `input,expected,intent
"Câu hỏi của người dùng — ví dụ: Nghỉ thai sản được bao lâu?","Câu trả lời chuẩn (ground truth) — ví dụ: 6 tháng theo Bộ luật Lao động 2019.","labor"
"Thuế TNCN tính như thế nào?","Theo biểu thuế luỹ tiến từng phần tại Điều 22 Luật Thuế TNCN.","tax"
`;

const STEPS = ['Upload', 'Preview & validate', 'Confirm'];

export default function UploadDataset() {
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;

  const [step, setStep] = useState(1);
  const [file, setFile] = useState(null); // {name, size, parsed:{columns,rows,rejects,lines}}
  const [dragOver, setDragOver] = useState(false);
  const [name, setName] = useState('');
  const [tags, setTags] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const inputRef = useRef(null);
  // rowAt là chỉ số TUYỆT ĐỐI trong toàn bộ dòng, không phải trong trang —
  // nhờ vậy nút trước/sau trong modal đi xuyên qua ranh giới trang.
  const [rowAt, setRowAt] = useState(null);
  const [page, setPage] = useState(0);
  const [perPage, setPerPage] = useState(25);

  const parsed = file?.parsed;
  const previewCols = parsed?.columns ?? [];
  // Toàn bộ dòng đã parse — KHÔNG cắt còn 5 dòng nữa. Nhưng cũng không đổ hết
  // vào DOM: file được phép tới MAX_ROWS (50k), render một lượt là treo trình
  // duyệt. Cắt theo trang, mặc định 25 dòng.
  const allRows = useMemo(() => parsed?.rows ?? [], [parsed]);
  const pageCount = Math.max(1, Math.ceil(allRows.length / perPage));
  const safePage = Math.min(page, pageCount - 1);
  const pageRows = useMemo(
    () => allRows.slice(safePage * perPage, (safePage + 1) * perPage),
    [allRows, safePage, perPage]
  );
  const shownFrom = allRows.length === 0 ? 0 : safePage * perPage + 1;
  const shownTo = Math.min((safePage + 1) * perPage, allRows.length);
  const numCols = useMemo(
    () => previewCols.filter((c) => colType(parsed?.rows ?? [], c) === '#').length,
    [previewCols, parsed]
  );

  async function pickFile(f) {
    setError(null);
    try {
      const text = await f.text();
      const result = parseFile(f.name, text);
      setFile({ name: f.name, size: f.size, parsed: result });
      setRowAt(null);
      setPage(0);
      setName(f.name.replace(/\.[^.]+$/, ''));
      setStep(2);
    } catch (e) {
      setError(e.message);
    }
  }

  function downloadSample() {
    const url = URL.createObjectURL(new Blob([SAMPLE_CSV], { type: 'text/csv' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: 'sample_dataset.csv' });
    a.click();
    URL.revokeObjectURL(url);
  }

  async function confirmImport() {
    setBusy(true);
    setError(null);
    try {
      const ds = await api.importDataset({
        name: name.trim(),
        tags: tags.split(',').map((t) => t.trim()).filter(Boolean),
        columns: parsed.columns,
        rows: parsed.rows,
        source_file: file.name,
      });
      toast.success(`Đã tạo Draft dataset "${ds.name}" — ${parsed.rows.length} rows`);
      navigate(`${BASE}/runs/datasets/${ds.code}`);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  const overLimit = (parsed?.rows.length ?? 0) > MAX_ROWS;

  return (
    <div className="page-shell ds-page-shell upload-dataset">
      <div className="upload-head">
        <p className="upload-breadcrumb">
          <Link to={`${BASE}/runs/datasets`}>Datasets</Link> <span>›</span> Add · Upload
        </p>
        <div className="upload-stepper mono">
          {STEPS.map((label, i) => (
            <span className={`upload-step ${step === i + 1 ? 'is-active' : ''}`} key={label}>
              {i + 1} {label.toUpperCase()}
            </span>
          ))}
        </div>
      </div>

      {step === 1 && (
        <>
          <div>
            <h1 className="upload-title">Upload dataset</h1>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Kéo thả hoặc chọn file để bắt đầu. File vào ở dạng generic — map role sau ở bước Eval setup.
            </p>
          </div>
          {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}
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
              const f = e.dataTransfer.files?.[0];
              if (f) pickFile(f);
            }}
          >
            <span style={{ fontSize: 28 }}>⬆</span>
            <p className="upload-drop-title">Kéo thả file dataset vào đây</p>
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              hoặc <button className="link-inline" type="button" onClick={() => inputRef.current?.click()}>chọn từ máy</button>{' '}
              · CSV, JSONL, JSON · tối đa 50k dòng
            </p>
            <input
              accept=".csv,.jsonl,.json"
              hidden
              ref={inputRef}
              type="file"
              onChange={(e) => e.target.files?.[0] && pickFile(e.target.files[0])}
            />
            <button className="primary-button" type="button" onClick={() => inputRef.current?.click()}>
              Chọn file
            </button>
          </div>
          <p className="muted" style={{ textAlign: 'center', margin: 0 }}>hoặc</p>
          <div className="workspace-panel upload-sample-panel">
            <div>
              <strong>Bắt đầu bằng Sample Dataset</strong>
              <p className="muted" style={{ margin: '2px 0 0', fontSize: 13 }}>
                Tải file mẫu schema chuẩn và vài dòng ví dụ, điền dữ liệu rồi kéo lên lại.
              </p>
            </div>
            <button className="secondary-button" type="button" onClick={downloadSample}>
              Tải Sample Dataset
            </button>
          </div>
          <div className="workspace-panel upload-footer-note">
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              Flow Upload Dataset gồm 3 bước: Upload → Preview & validate → Confirm.
            </p>
            <Link className="link-inline" to={`${BASE}/runs/datasets`}>Hủy</Link>
          </div>
        </>
      )}

      {step >= 2 && parsed && (
        <>
          <div>
            <h1 className="upload-title">{step === 2 ? 'Preview & validate' : 'Confirm import'}</h1>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              {step === 2
                ? 'Đã parse xong. Kiểm tra sample và danh sách dòng bị reject trước khi import.'
                : 'Đặt tên dataset và chọn tag (tuỳ chọn). Dataset ở dạng raw — map role sau ở Eval setup.'}
            </p>
          </div>

          <div className="workspace-panel upload-file-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="upload-file-ico mono">{file.name.split('.').pop()}</span>
              <div>
                <strong>{file.name}</strong>
                <p className="muted mono" style={{ margin: '2px 0 0', fontSize: 12 }}>
                  {fmtBytes(file.size)} · {parsed.lines} lines · phát hiện {previewCols.length} cột
                </p>
              </div>
            </div>
            <button
              className="secondary-button"
              type="button"
              onClick={() => {
                setFile(null);
                setStep(1);
              }}
            >
              Đổi file
            </button>
          </div>

          <div className="upload-stats">
            <div className="rubric-tile">
              <p className="rubric-tile-label">Rows hợp lệ</p>
              <p className="upload-stat-value mono">{fmtNumber(parsed.rows.length)}</p>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                {((parsed.rows.length / Math.max(parsed.lines, 1)) * 100).toFixed(2)}% · sẵn sàng import
              </p>
            </div>
            <div className="rubric-tile">
              <p className="rubric-tile-label">Rows reject</p>
              <p className="upload-stat-value mono">{parsed.rejects.length}</p>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                {parsed.rejects.length
                  ? `dòng ${parsed.rejects.slice(0, 3).map((r) => r.line).join(', ')}${parsed.rejects.length > 3 ? '…' : ''}`
                  : 'không có lỗi'}
              </p>
            </div>
            <div className="rubric-tile">
              <p className="rubric-tile-label">Cột phát hiện</p>
              <p className="upload-stat-value mono">{previewCols.length}</p>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                {previewCols.length - numCols} text{numCols ? ` · ${numCols} số` : ''}
              </p>
            </div>
            <div className="rubric-tile">
              <p className="rubric-tile-label">Kích cỡ dataset</p>
              <p className="upload-stat-value mono" style={overLimit ? { color: '#b91c1c' } : undefined}>
                {fmtNumber(parsed.rows.length)}
              </p>
              <p className="muted" style={{ margin: 0, fontSize: 12 }}>giới hạn 50k (MSG02)</p>
            </div>
          </div>

          <section className="workspace-panel">
            <div className="panel-toolbar ds-panel-toolbar">
              <div>
                <h2>Toàn bộ {fmtNumber(allRows.length)} dòng</h2>
              </div>
              <span className="muted" style={{ fontSize: 12 }}>bấm vào một dòng để xem đủ nội dung</span>
            </div>
            {/* Bảng vừa đúng một màn hình, không kéo ngang: cột # cố định 44px,
                các cột dữ liệu chia đều phần còn lại. Nội dung dài cắt ba chấm,
                bấm vào dòng để mở modal xem đủ từng cột. */}
            <div className="table-shell ds-table-frame fit-table-wrap">
              <table className="ds-data-table fit-table">
                <colgroup>
                  <col style={{ width: 44 }} />
                  {previewCols.map((c) => (
                    <col key={c} style={{ width: `${(100 / previewCols.length).toFixed(4)}%` }} />
                  ))}
                </colgroup>
                <thead>
                  <tr>
                    <th className="mono">#</th>
                    {previewCols.map((c) => (
                      // title để trỏ chuột đọc được tên cột đầy đủ khi bị cắt
                      <th className="cell-clip" key={c} title={c}>
                        {c} <span className="chip mono">{colType(parsed.rows, c)}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {pageRows.map((r, i) => {
                    const abs = safePage * perPage + i; // chỉ số trong toàn bộ dòng
                    return (
                      <tr
                        className="row-clickable"
                        // eslint-disable-next-line react/no-array-index-key
                        key={abs}
                        tabIndex={0}
                        onClick={() => setRowAt(abs)}
                        onKeyDown={(e) =>
                          (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setRowAt(abs))
                        }
                      >
                        <td className="muted mono">{abs + 1}</td>
                        {previewCols.map((c) => (
                          <td className="cell-clip" key={c} title={String(r[c] ?? '')}>
                            {String(r[c] ?? '')}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="ds-detail-pager">
              <span className="muted">
                Hiển thị <strong>{fmtNumber(shownFrom)}–{fmtNumber(shownTo)}</strong> / {fmtNumber(allRows.length)} dòng
              </span>
              <div className="spacer" style={{ flex: 1 }} />
              <label className="muted">
                Dòng / trang{' '}
                <select
                  className="ds-select"
                  value={perPage}
                  onChange={(e) => {
                    setPerPage(Number(e.target.value));
                    setPage(0);
                  }}
                >
                  {PER_PAGE_OPTIONS.map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <button
                aria-label="Trang trước"
                className="icon-button"
                disabled={safePage === 0}
                type="button"
                onClick={() => setPage((p) => Math.max(p - 1, 0))}
              >
                ‹
              </button>
              <span className="muted mono" style={{ fontSize: 12.5 }}>
                {safePage + 1} / {pageCount}
              </span>
              <button
                aria-label="Trang sau"
                className="icon-button"
                disabled={safePage >= pageCount - 1}
                type="button"
                onClick={() => setPage((p) => Math.min(p + 1, pageCount - 1))}
              >
                ›
              </button>
            </div>
          </section>

          {step === 3 && (
            <div className="upload-confirm-grid">
              <label className="field-stack">
                <span className="field-label">Tên dataset</span>
                <input className="ds-input" value={name} onChange={(e) => setName(e.target.value)} />
                <span className="field-hint">Slug được sinh tự động — có thể sửa sau ở Rename.</span>
              </label>
              <label className="field-stack">
                <span className="field-label">Tags</span>
                <input
                  className="ds-input"
                  placeholder="vd. du-lich, multiturn (cách bằng dấu phẩy)"
                  value={tags}
                  onChange={(e) => setTags(e.target.value)}
                />
                <span className="field-hint">Cách nhau bằng dấu phẩy. Dùng để filter ở dataset list.</span>
              </label>
            </div>
          )}
          {step === 3 && (
            <div className="workspace-panel upload-footer-note">
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                Confirm sẽ tạo <strong>Draft</strong>. Published v1 chỉ xuất hiện sau khi Owner hoặc Admin chủ động Publish.
              </p>
            </div>
          )}

          {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}

          <div className="workspace-panel upload-footer-note">
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              {step === 2
                ? 'Kiểm tra preview và toàn bộ lỗi validation trước khi tiếp tục.'
                : 'Dataset sẽ được tạo thành Draft; bước Publish đầu tiên sẽ tạo snapshot v1.'}
            </p>
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              <Link className="link-inline" to={`${BASE}/runs/datasets`}>Hủy</Link>
              {step === 2 ? (
                <button className="primary-button" disabled={overLimit || parsed.rows.length === 0} type="button" onClick={() => setStep(3)}>
                  Tiếp tục Confirm ›
                </button>
              ) : (
                <button className="primary-button" disabled={busy || !name.trim() || overLimit} type="button" onClick={confirmImport}>
                  {busy ? 'Đang tạo…' : `Tạo Draft · ${fmtNumber(parsed.rows.length)} rows ›`}
                </button>
              )}
            </div>
          </div>
        </>
      )}

      {rowAt != null && allRows[rowAt] && (
        <RowDetailModal
          columns={previewCols}
          position={{ index: rowAt, total: allRows.length }}
          subtitle={file?.name}
          title={`Dòng ${rowAt + 1}`}
          values={allRows[rowAt]}
          onClose={() => setRowAt(null)}
          // Lật sang dòng ngoài trang hiện tại thì kéo bảng theo, để đóng modal
          // xong không bị lạc mất dòng vừa xem.
          onNext={
            rowAt < allRows.length - 1
              ? () => { setRowAt(rowAt + 1); setPage(Math.floor((rowAt + 1) / perPage)); }
              : undefined
          }
          onPrev={
            rowAt > 0
              ? () => { setRowAt(rowAt - 1); setPage(Math.floor((rowAt - 1) / perPage)); }
              : undefined
          }
        />
      )}
    </div>
  );
}
