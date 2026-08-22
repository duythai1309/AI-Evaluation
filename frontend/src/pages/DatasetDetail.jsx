import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import {
  PlusIcon,
  SearchIcon,
  EllipsisIcon,
  ChevronDownIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  ColumnsIcon,
  CopyIcon,
  DownloadIcon,
  PenIcon,
  PlayIcon,
  TrashIcon,
} from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { toast } from '../components/Toaster.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtNumber, fmtDateTime } from '../utils/format.js';
import RowDetailModal from '../components/RowDetailModal.jsx';


// Giá trị cell của cột động: object/array (vd turns[]) → JSON rút gọn
function cellText(value) {
  if (value == null) return '';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

// Escape 1 giá trị cho CSV
function csvCell(value) {
  const s = cellText(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const PER_PAGE_OPTIONS = [10, 20, 50, 100];

// Đóng modal bằng phím Escape
function useEscClose(onClose) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);
}

// Modal "Add row" — nhập giá trị cho từng cột động rồi POST /rows
function AddRowModal({ code, columns, onClose, onSaved }) {
  const [values, setValues] = useState({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  useEscClose(onClose);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const data = {};
      for (const c of columns) {
        const v = values[c];
        if (v != null && v.trim() !== '') data[c] = v;
      }
      const res = await api.createDatasetRow(code, { data });
      toast.success('Đã thêm row vào dataset');
      onSaved(res);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 560 }}>
        <form onSubmit={submit}>
          <div className="modal-header">
            <h2>Add row</h2>
            <p>Thêm 1 row vào cuối dataset — nhập giá trị theo từng cột.</p>
          </div>
          <div className="modal-body" style={{ display: 'grid', gap: 12, maxHeight: '55vh', overflowY: 'auto' }}>
            {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}
            {columns.length === 0 && (
              <p className="muted" style={{ margin: 0 }}>
                Dataset chưa có cột nào — dùng Edit columns để khai báo cột trước.
              </p>
            )}
            {columns.map((c) => (
              <label key={c} style={{ display: 'grid', gap: 4, fontSize: 12.5 }}>
                <span className="mono">{c}</span>
                <textarea
                  className="ds-input"
                  rows={2}
                  value={values[c] ?? ''}
                  onChange={(e) => setValues((prev) => ({ ...prev, [c]: e.target.value }))}
                />
              </label>
            ))}
          </div>
          <div className="modal-footer">
            <button className="secondary-button" type="button" onClick={onClose}>
              Huỷ
            </button>
            <button className="primary-button" disabled={saving || columns.length === 0} type="submit">
              {saving ? 'Đang lưu…' : 'Add row'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

// Modal "Edit columns" — đổi tên / xoá / thêm cột, PUT toàn bộ schema
function EditColumnsModal({ code, columns, onClose, onSaved }) {
  // entries: {key: tên hiện tại trong form, oldKey: tên gốc (null = cột mới)}
  const [entries, setEntries] = useState(columns.map((c) => ({ key: c, oldKey: c })));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  useEscClose(onClose);

  async function submit(e) {
    e.preventDefault();
    const keys = entries.map((en) => en.key.trim());
    if (keys.some((k) => !k)) {
      setError('Tên cột không được rỗng.');
      return;
    }
    if (new Set(keys).size !== keys.length) {
      setError('Tên cột bị trùng nhau.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.updateDatasetColumns(code, {
        columns: entries.map((en) => ({ key: en.key.trim(), old_key: en.oldKey })),
      });
      toast.success('Đã cập nhật columns của dataset');
      onSaved();
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  const removedCount = columns.length - entries.filter((en) => en.oldKey).length;

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 480 }}>
        <form onSubmit={submit}>
          <div className="modal-header">
            <h2>Edit columns</h2>
            <p>Đổi tên, xoá hoặc thêm cột — data trong rows được migrate theo.</p>
          </div>
          <div className="modal-body" style={{ display: 'grid', gap: 8, maxHeight: '55vh', overflowY: 'auto' }}>
            {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}
            {entries.map((en, i) => (
              // eslint-disable-next-line react/no-array-index-key
              <div key={i} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <input
                  aria-label={`Tên cột ${i + 1}`}
                  className="ds-input mono"
                  placeholder="tên cột"
                  style={{ flex: 1 }}
                  value={en.key}
                  onChange={(e) =>
                    setEntries((prev) => prev.map((p2, j) => (j === i ? { ...p2, key: e.target.value } : p2)))
                  }
                />
                {en.oldKey && en.oldKey !== en.key.trim() && <span className="tag">đổi tên</span>}
                {!en.oldKey && <span className="tag">mới</span>}
                <button
                  aria-label={`Xoá cột ${en.key || i + 1}`}
                  className="btn icon ghost"
                  type="button"
                  onClick={() => setEntries((prev) => prev.filter((_, j) => j !== i))}
                >
                  <TrashIcon />
                </button>
              </div>
            ))}
            <button
              className="secondary-button"
              style={{ justifySelf: 'start' }}
              type="button"
              onClick={() => setEntries((prev) => [...prev, { key: '', oldKey: null }])}
            >
              <PlusIcon size={14} />
              Thêm cột
            </button>
            {removedCount > 0 && (
              <p className="muted" style={{ fontSize: 12, margin: 0 }}>
                {removedCount} cột sẽ bị xoá khỏi schema và data của rows.
              </p>
            )}
          </div>
          <div className="modal-footer">
            <button className="secondary-button" type="button" onClick={onClose}>
              Huỷ
            </button>
            <button className="primary-button" disabled={saving} type="submit">
              {saving ? 'Đang lưu…' : 'Lưu columns'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

export default function DatasetDetail() {
  const { code } = useParams();
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const [searchParams] = useSearchParams();

  const [tab, setTab] = useState(searchParams.get('tab') === 'versions' ? 'versions' : 'data');
  const [page, setPage] = useState(0); // trang hiện tại (0-based)
  const [perPage, setPerPage] = useState(10);
  const [search, setSearch] = useState('');
  const [stateFilter, setStateFilter] = useState('all'); // lọc theo state của row
  const [hiddenCols, setHiddenCols] = useState([]); // các cột đang ẩn
  const [colsOpen, setColsOpen] = useState(false); // popover Columns
  const [menuFor, setMenuFor] = useState(null); // row_id đang mở menu ⋯
  const [downloading, setDownloading] = useState(false);
  const [addOpen, setAddOpen] = useState(false); // modal Add row
  const [editColsOpen, setEditColsOpen] = useState(false); // modal Edit columns
  const [rowAt, setRowAt] = useState(null); // chỉ số row đang mở modal chi tiết
  const [editRow, setEditRow] = useState(false); // true: mở modal là vào thẳng chế độ sửa

  // Rows phân trang từ server (MongoDB); versions cho tab Versions
  const q = useApi(
    () => api.datasetRows(code, { limit: perPage, offset: page * perPage }),
    [code, page, perPage]
  );
  const vq = useApi(() => api.datasetVersions(code), [code]);

  useEffect(() => {
    const apply = (event) => {
      const result = event.detail;
      if (result?.operation === 'delete_dataset' && result.dataset_code === code) {
        navigate(`${BASE}/runs/datasets`);
      } else if (result?.dataset_code === code) {
        q.reload();
        vq.reload();
      }
    };
    window.addEventListener('assistant:dataset-result', apply);
    return () => window.removeEventListener('assistant:dataset-result', apply);
  }, [BASE, code, navigate, q.reload, vq.reload]);

  const ds = q.data?.dataset;
  const total = q.data?.total ?? 0;
  const items = q.data?.items || [];

  // Cột động: ưu tiên schema của dataset, fallback union keys của rows
  const allCols = useMemo(() => {
    if (ds?.columns?.length) return ds.columns;
    return [...new Set(items.flatMap((r) => Object.keys(r.data || {})))];
  }, [ds, items]);
  const visibleCols = allCols.filter((c) => !hiddenCols.includes(c));

  // Các state có trong trang hiện tại (cho dropdown lọc)
  const states = useMemo(
    () => [...new Set(items.map((r) => r.state).filter(Boolean))],
    [items]
  );

  // Lọc client-side trong trang hiện tại (search + state)
  const filtered = useMemo(() => {
    let out = items;
    if (stateFilter !== 'all') out = out.filter((r) => r.state === stateFilter);
    if (search) {
      const s = search.toLowerCase();
      out = out.filter((r) =>
        allCols.some((c) => cellText(r.data?.[c]).toLowerCase().includes(s))
      );
    }
    return out;
  }, [items, search, stateFilter, allCols]);

  // Đóng popover/menu khi click ra ngoài
  useEffect(() => {
    if (!colsOpen && !menuFor) return;
    const close = () => {
      setColsOpen(false);
      setMenuFor(null);
    };
    document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, [colsOpen, menuFor]);

  const pageCount = Math.max(Math.ceil(total / perPage), 1);
  const shownFrom = total === 0 ? 0 : page * perPage + 1;
  const shownTo = Math.min(page * perPage + items.length, total);

  // Tải toàn bộ rows theo trang 200 (giới hạn API) rồi ghép CSV
  async function downloadCsv() {
    setDownloading(true);
    try {
      const all = [];
      let offset = 0;
      for (;;) {
        const res = await api.datasetRows(code, { limit: 200, offset });
        all.push(...res.items);
        offset += res.items.length;
        if (res.items.length === 0 || offset >= res.total) break;
      }
      const csv = [
        allCols.join(','),
        ...all.map((r) => allCols.map((c) => csvCell(r.data?.[c])).join(',')),
      ].join('\n');
      // BOM để Excel đọc đúng UTF-8 tiếng Việt
      const blob = new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${code}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  }

  function copyRowJson(row) {
    setMenuFor(null);
    navigator.clipboard?.writeText(JSON.stringify(row.data ?? {}, null, 2));
  }

  async function saveRow(row, data) {
    const res = await api.updateDatasetRow(code, row.row_id, { data });
    toast.success('Đã lưu row');
    q.reload();
    return res;
  }

  if (q.error) {
    return (
      <div className="page-shell">
        <p role="alert" style={{ color: '#b91c1c', fontSize: 13 }}>{q.error.message}</p>
        <Link className="secondary-button" to={`${BASE}/runs/datasets`}>
          ← Về Offline Datasets
        </Link>
      </div>
    );
  }

  return (
    <div className="page-shell ds-page-shell dataset-module ds-detail">
      {/* ---- Header: tên + badge + meta, actions bên phải ---- */}
      <header className="ds-detail-header">
        <div>
          <p className="eyebrow">
            <Link to={`${BASE}/runs/datasets`}>Runs / Offline Datasets</Link>
          </p>
          <div className="ds-detail-title">
            <h1>{ds?.name ?? code}</h1>
            <span className="badge-raw">{ds?.latest_change === 'baseline · locked' ? 'LOCKED' : 'RAW'}</span>
          </div>
          <div className="ds-detail-meta">
            <span className="chip mono">{code}</span>
            <span className="dot" />
            <span>
              {allCols.length} cột · {fmtNumber(total)} dòng
            </span>
            {ds?.latest_change && (
              <>
                <span className="dot" />
                <span>{ds.latest_change}</span>
              </>
            )}
            <span className="dot" />
            <span className="chip mono ds-version-chip">
              {ds?.version ?? 'v1'}
              <ChevronDownIcon size={12} />
            </span>
            <span className="dot" />
            <span>{ds?.version ?? 'v1'} · live</span>
          </div>
        </div>
        <div className="ds-detail-actions">
          <button
            className="secondary-button"
            disabled={downloading || q.loading}
            type="button"
            onClick={downloadCsv}
          >
            <DownloadIcon />
            {downloading ? 'Đang tải…' : 'Download CSV'}
          </button>
          <button
            className="primary-button"
            type="button"
            onClick={() => navigate(`${BASE}/runs?new=1&dataset=${encodeURIComponent(code)}`)}
          >
            <PlayIcon />
            Run Eval
          </button>
        </div>
      </header>

      {/* ---- Tabs Data / Versions ---- */}
      <div className="tabs" role="tablist" aria-label="Dataset tabs">
        <button
          aria-selected={tab === 'data'}
          className={`tab${tab === 'data' ? ' active' : ''}`}
          role="tab"
          type="button"
          onClick={() => setTab('data')}
        >
          Data <span className="count">{fmtNumber(total)}</span>
        </button>
        <button
          aria-selected={tab === 'versions'}
          className={`tab${tab === 'versions' ? ' active' : ''}`}
          role="tab"
          type="button"
          onClick={() => setTab('versions')}
        >
          Versions <span className="count">{vq.data?.length ?? 0}</span>
        </button>
      </div>

      {tab === 'data' && (
        <section aria-label="Dataset rows">
          {/* ---- Toolbar: add/edit, search, lọc, ẩn hiện cột ---- */}
          <div className="toolbar ds-detail-toolbar" role="toolbar" aria-label="Thao tác với rows">
            <button
              className="secondary-button"
              disabled={q.loading}
              type="button"
              onClick={() => setAddOpen(true)}
            >
              <PlusIcon size={14} />
              Add row
            </button>
            <button
              className="secondary-button"
              disabled={q.loading}
              type="button"
              onClick={() => setEditColsOpen(true)}
            >
              <PenIcon size={13} />
              Edit columns
            </button>
            <label className="search">
              <SearchIcon size={14} />
              <span className="sr-only">Tìm trong rows</span>
              <input
                autoComplete="off"
                placeholder="Search rows…"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </label>
            <select
              aria-label="Lọc theo state"
              className="ds-select"
              value={stateFilter}
              onChange={(e) => setStateFilter(e.target.value)}
            >
              <option value="all">Tất cả</option>
              {states.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
            <div className="spacer" />
            <span className="muted" style={{ fontSize: 12 }}>
              {visibleCols.length}/{allCols.length} cột hiển thị
            </span>
            <div className="row-menu-wrap">
              <button
                aria-expanded={colsOpen}
                aria-haspopup="menu"
                className="secondary-button"
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setColsOpen((v) => !v);
                }}
              >
                <ColumnsIcon />
                Columns
              </button>
              {colsOpen && (
                <div className="cols-popover" onClick={(e) => e.stopPropagation()}>
                  {allCols.map((c) => (
                    <label key={c}>
                      <input
                        checked={!hiddenCols.includes(c)}
                        type="checkbox"
                        onChange={(e) =>
                          setHiddenCols((prev) =>
                            e.target.checked ? prev.filter((x) => x !== c) : [...prev, c]
                          )
                        }
                      />
                      <span className="mono">{c}</span>
                    </label>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* ---- Bảng rows ---- */}
          <div className="tbl-wrap">
            {/* Trước đây ghim 220px mỗi cột (7 cột = 1540px) rồi cho cuộn ngang —
                màn 1440 vẫn phải kéo 526px mới thấy hết. Nay chia đều phần rộng
                đang có, cắt ba chấm, trỏ chuột vào ô đọc đủ nội dung. */}
            <div className="tbl-scroll ds-detail-scroll fit-table-wrap">
              <div className="ds-scroll-hint muted">Bấm vào một dòng để xem đủ nội dung</div>
              <table className="tbl fit-table">
                <colgroup>
                  <col style={{ width: 44 }} />
                  {visibleCols.map((c) => (
                    <col key={c} style={{ width: `${(100 / visibleCols.length).toFixed(4)}%` }} />
                  ))}
                  <col style={{ width: 88 }} />
                </colgroup>
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    {visibleCols.map((c) => (
                      <th key={c} scope="col" title={c}>
                        <span className="ds-col-head">
                          {c} <span className="col-t" title="Text column">T</span>
                        </span>
                      </th>
                    ))}
                    <th aria-label="Row actions" className="col-actions" scope="col" />
                  </tr>
                </thead>
                <tbody>
                  {q.loading && (
                    <tr>
                      <td className="muted" colSpan={visibleCols.length + 2}>
                        Đang tải rows…
                      </td>
                    </tr>
                  )}
                  {!q.loading && filtered.length === 0 && (
                    <tr>
                      <td className="muted" colSpan={visibleCols.length + 2}>
                        {items.length === 0
                          ? 'Dataset chưa có row nào trong MongoDB.'
                          : 'Không có row nào khớp bộ lọc.'}
                      </td>
                    </tr>
                  )}
                  {!q.loading &&
                    filtered.map((r, ri) => (
                      <tr
                        className="row-clickable"
                        key={r.row_id}
                        tabIndex={0}
                        onClick={() => {
                          setRowAt(ri);
                          setEditRow(false);
                        }}
                        onKeyDown={(e) =>
                          (e.key === 'Enter' || e.key === ' ') &&
                          (e.preventDefault(), setRowAt(ri), setEditRow(false))
                        }
                      >
                        <td className="muted mono">{r.order}</td>
                        {visibleCols.map((c) => (
                          <td key={c} title={cellText(r.data?.[c])}>
                            <div className="ds-cell">{cellText(r.data?.[c])}</div>
                          </td>
                        ))}
                        <td className="col-actions" onClick={(e) => e.stopPropagation()}>
                          <button
                            aria-label={`Sửa row ${r.order}`}
                            className="btn icon ghost"
                            type="button"
                            onClick={() => {
                              setRowAt(ri);
                              setEditRow(true);
                            }}
                          >
                            <PenIcon size={13} />
                          </button>
                          <div className="row-menu-wrap">
                            <button
                              aria-expanded={menuFor === r.row_id}
                              aria-haspopup="menu"
                              aria-label={`Hành động cho row ${r.order}`}
                              className="btn icon ghost"
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setMenuFor(menuFor === r.row_id ? null : r.row_id);
                              }}
                            >
                              <EllipsisIcon />
                            </button>
                            {menuFor === r.row_id && (
                              <div
                                className="row-menu"
                                role="menu"
                                style={{ position: 'absolute', top: '100%', right: 0 }}
                                onClick={(e) => e.stopPropagation()}
                              >
                                <button role="menuitem" type="button" onClick={() => copyRowJson(r)}>
                                  <CopyIcon />
                                  Copy JSON
                                </button>
                              </div>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* ---- Footer phân trang ---- */}
          <div className="ds-detail-pager">
            <span className="muted">
              Hiển thị <strong>{shownFrom}–{shownTo}</strong> / {fmtNumber(total)} dòng
            </span>
            <div className="spacer" />
            <label className="muted">
              Rows / trang{' '}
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
              className="btn icon ghost"
              disabled={page === 0}
              type="button"
              onClick={() => setPage((p) => Math.max(p - 1, 0))}
            >
              <ChevronLeftIcon />
            </button>
            <span className="muted mono">
              {page + 1} / {pageCount}
            </span>
            <button
              aria-label="Trang sau"
              className="btn icon ghost"
              disabled={page + 1 >= pageCount}
              type="button"
              onClick={() => setPage((p) => Math.min(p + 1, pageCount - 1))}
            >
              <ChevronRightIcon />
            </button>
          </div>
        </section>
      )}

      {tab === 'versions' && (
        <section aria-label="Dataset versions">
          {vq.error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13 }}>{vq.error.message}</p>}
          {vq.loading && <p className="muted">Đang tải…</p>}
          {vq.data && (
            <div className="tbl-wrap">
              <table className="tbl">
                <thead>
                  <tr>
                    <th scope="col">Version</th>
                    <th scope="col">Latest change</th>
                    <th className="right" scope="col">Rows</th>
                    <th scope="col">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {vq.data.map((v) => (
                    <tr key={v.version}>
                      <td>
                        <span className="chip mono">{v.version}</span>{' '}
                        {v.current && <span className="tag">current</span>}
                      </td>
                      <td className="muted">{v.latest_change || ''}</td>
                      <td className="num">{fmtNumber(v.rows)}</td>
                      <td className="muted mono">{fmtDateTime(v.updated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {addOpen && (
        <AddRowModal
          code={code}
          columns={allCols}
          onClose={() => setAddOpen(false)}
          onSaved={(res) => {
            setAddOpen(false);
            // Nhảy tới trang cuối để thấy row vừa thêm
            const lastPage = Math.max(Math.ceil(res.total / perPage) - 1, 0);
            if (lastPage !== page) setPage(lastPage);
            else q.reload();
            vq.reload();
          }}
        />
      )}
      {editColsOpen && (
        <EditColumnsModal
          code={code}
          columns={allCols}
          onClose={() => setEditColsOpen(false)}
          onSaved={() => {
            setEditColsOpen(false);
            setHiddenCols([]); // schema đổi — reset ẩn/hiện cột
            q.reload();
          }}
        />
      )}

      {rowAt != null && filtered[rowAt] && (
        <RowDetailModal
          columns={visibleCols}
          editable
          position={{ index: rowAt, total: filtered.length }}
          startEditing={editRow}
          subtitle={`Row #${filtered[rowAt].order}`}
          title="Chi tiết row"
          values={filtered[rowAt].data ?? {}}
          onClose={() => {
            setRowAt(null);
            setEditRow(false);
          }}
          onNext={rowAt < filtered.length - 1 ? () => setRowAt(rowAt + 1) : undefined}
          onPrev={rowAt > 0 ? () => setRowAt(rowAt - 1) : undefined}
          onSave={(data) => saveRow(filtered[rowAt], data)}
        />
      )}
    </div>
  );
}
