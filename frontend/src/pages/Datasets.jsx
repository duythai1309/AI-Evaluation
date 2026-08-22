import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, EllipsisIcon, ChevronDownIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber, fmtRelative } from '../utils/format.js';

// 3.4k style cho tổng rows
const fmtCompact = (n) =>
  n >= 1000 ? `${(n / 1000).toFixed(n % 1000 === 0 ? 0 : 1)}k` : String(n);

const STATUS_OPTIONS = [
  { key: 'all', label: 'Tất cả' },
  { key: 'published', label: 'Published' },
  { key: 'draft', label: 'Draft' },
];

export default function Datasets() {
  const q = useApi(api.datasets);
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;

  const [search, setSearch] = useState('');
  const [tagFilter, setTagFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [showGenerated, setShowGenerated] = useState(false);
  const [openMenu, setOpenMenu] = useState(null); // 'tag' | 'status' | null
  const [selected, setSelected] = useState([]); // codes được tick
  const [page, setPage] = useState(0);
  const [perPage, setPerPage] = useState(25);
  const [menuFor, setMenuFor] = useState(null); // {code, top, right} menu ⋯
  const [busy, setBusy] = useState(null);
  const [actionError, setActionError] = useState(null);
  const filterRef = useRef(null);

  useEffect(() => {
    const reload = () => q.reload();
    window.addEventListener('assistant:dataset-result', reload);
    return () => window.removeEventListener('assistant:dataset-result', reload);
  }, [q.reload]);

  // Click ra ngoài / scroll đóng dropdown filter + menu ⋯
  useEffect(() => {
    if (!menuFor && !openMenu) return;
    const close = (e) => {
      if (openMenu && filterRef.current?.contains(e.target)) return;
      setMenuFor(null);
      setOpenMenu(null);
    };
    document.addEventListener('click', close);
    document.addEventListener('scroll', close, true);
    return () => {
      document.removeEventListener('click', close);
      document.removeEventListener('scroll', close, true);
    };
  }, [menuFor, openMenu]);

  const allTags = useMemo(
    () => [...new Set((q.data ?? []).flatMap((d) => d.tags || []))].sort(),
    [q.data]
  );

  const filtered = useMemo(() => {
    if (!q.data) return null;
    let out = q.data;
    if (!showGenerated) out = out.filter((d) => !d.generated);
    if (statusFilter !== 'all') out = out.filter((d) => (d.status || 'published') === statusFilter);
    if (tagFilter !== 'all') out = out.filter((d) => (d.tags || []).includes(tagFilter));
    if (search) {
      const s = search.toLowerCase();
      out = out.filter(
        (d) =>
          d.name.toLowerCase().includes(s) ||
          d.code.toLowerCase().includes(s) ||
          (d.tags || []).some((t) => t.toLowerCase().includes(s)) ||
          (d.columns || []).some((c) => c.toLowerCase().includes(s))
      );
    }
    return out;
  }, [q.data, search, tagFilter, statusFilter, showGenerated]);

  const totalRows = filtered?.reduce((sum, d) => sum + (d.rows || 0), 0) ?? 0;
  const totalVersions = filtered?.filter((d) => (d.status || 'published') === 'published').length ?? 0;
  const pageItems = useMemo(
    () => filtered?.slice(page * perPage, (page + 1) * perPage) ?? null,
    [filtered, page, perPage]
  );
  const pageCodes = (pageItems ?? []).map((d) => d.code);
  const allChecked = pageCodes.length > 0 && pageCodes.every((c) => selected.includes(c));

  const open = (d) => navigate(`${BASE}/runs/datasets/${d.code}`);

  async function duplicateDataset(d) {
    setMenuFor(null);
    setBusy(d.code);
    setActionError(null);
    try {
      await api.duplicateDataset(d.code);
      toast.success(`Đã nhân bản dataset "${d.name}"`);
      q.reload();
    } catch (err) {
      setActionError(err.message);
      toast.error(`Không nhân bản được dataset: ${err.message}`);
    } finally {
      setBusy(null);
    }
  }

  async function deleteDataset(d) {
    setMenuFor(null);
    if (!(await confirmDialog(`Xoá dataset "${d.name}" và toàn bộ rows của nó?`))) return;
    setBusy(d.code);
    setActionError(null);
    try {
      await api.deleteDataset(d.code);
      toast.success(`Đã xoá dataset "${d.name}"`);
      q.reload();
    } catch (err) {
      setActionError(err.message);
      toast.error(`Không xoá được dataset: ${err.message}`);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="page-shell ds-page-shell">
      <PageHeader
        eyebrow="Runs / Datasets"
        title="Offline Datasets"
        description={`${q.data?.length ?? '…'} dataset · một Draft sống và các published version bất biến.`}
        actions={
          <Link className="primary-button" to={`${BASE}/runs/datasets/upload`}>
            <PlusIcon />
            Upload Dataset
          </Link>
        }
      />
      <div className="dataset-module">
        <section aria-label="Dataset catalog">
          <div className="toolbar" ref={filterRef} role="toolbar" aria-label="Bộ lọc dataset" style={{ marginBottom: 12 }}>
            <label className="search">
              <SearchIcon size={14} />
              <span className="sr-only">Tìm dataset</span>
              <input
                autoComplete="off"
                placeholder="Tìm theo tên, tag, cột…"
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
              />
            </label>
            <div className="tag-filter-wrap">
              <button
                aria-haspopup="menu"
                className="secondary-button"
                type="button"
                onClick={() => setOpenMenu(openMenu === 'tag' ? null : 'tag')}
              >
                Tag: {tagFilter === 'all' ? 'tất cả' : tagFilter} <ChevronDownIcon />
              </button>
              {openMenu === 'tag' && (
                <div className="tag-filter-pop" role="menu">
                  {['all', ...allTags].map((t) => (
                    <button
                      className="metric-add-option"
                      key={t}
                      type="button"
                      onClick={() => {
                        setTagFilter(t);
                        setOpenMenu(null);
                        setPage(0);
                      }}
                    >
                      {t === 'all' ? 'tất cả' : t}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="tag-filter-wrap">
              <button
                aria-haspopup="menu"
                className="secondary-button"
                type="button"
                onClick={() => setOpenMenu(openMenu === 'status' ? null : 'status')}
              >
                Trạng thái: {STATUS_OPTIONS.find((o) => o.key === statusFilter)?.label} <ChevronDownIcon />
              </button>
              {openMenu === 'status' && (
                <div className="tag-filter-pop" role="menu">
                  {STATUS_OPTIONS.map((o) => (
                    <button
                      className="metric-add-option"
                      key={o.key}
                      type="button"
                      onClick={() => {
                        setStatusFilter(o.key);
                        setOpenMenu(null);
                        setPage(0);
                      }}
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13 }}>
              <input
                checked={showGenerated}
                type="checkbox"
                onChange={(e) => setShowGenerated(e.target.checked)}
              />
              Hiện generated
            </label>
            <div className="spacer" />
            <div aria-live="polite" className="list-summary">
              <span>
                <strong>{filtered?.length ?? '…'}</strong> datasets
              </span>
              <span>
                <strong>{totalVersions}</strong> versions
              </span>
              <span>
                <strong>{fmtCompact(totalRows)}</strong> rows
              </span>
            </div>
          </div>
          {actionError && (
            <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: '0 0 8px' }}>
              {actionError}
            </p>
          )}
          <p className="muted mono" style={{ textAlign: 'right', fontSize: 11.5, margin: '0 0 6px' }}>
            Cuộn ngang để xem đủ cột →
          </p>
          <div className="tbl-wrap">
            <div className="tbl-scroll fit-table-wrap">
              {/* Bảng layout auto nên cột "Latest change" giành chỗ theo nội dung
                  và đẩy bảng rộng hơn khung ở màn ≤1280. Ghim bề rộng các cột ngắn,
                  còn Name và Latest change chia đều phần dư. */}
              <table className="tbl fit-table">
                <colgroup>
                  <col style={{ width: 34 }} />
                  <col />
                  <col style={{ width: 130 }} />
                  <col />
                  <col style={{ width: 70 }} />
                  <col style={{ width: 110 }} />
                  <col style={{ width: 90 }} />
                  <col style={{ width: 110 }} />
                  <col style={{ width: 64 }} />
                </colgroup>
                <thead>
                  <tr>
                    <th scope="col" style={{ width: 34 }}>
                      <input
                        aria-label="Chọn tất cả dataset trên trang"
                        checked={allChecked}
                        type="checkbox"
                        onChange={(e) =>
                          setSelected(
                            e.target.checked
                              ? [...new Set([...selected, ...pageCodes])]
                              : selected.filter((c) => !pageCodes.includes(c))
                          )
                        }
                      />
                    </th>
                    <th scope="col">Name</th>
                    <th scope="col">Columns</th>
                    <th scope="col">Latest change</th>
                    <th className="right" scope="col">Rows</th>
                    <th scope="col">Tags</th>
                    <th scope="col">Version</th>
                    <th scope="col">Updated</th>
                    <th aria-label="Row actions" className="col-actions" scope="col" />
                  </tr>
                </thead>
                <tbody>
                  {tableBody({ ...q, data: pageItems }, 9, (datasets) =>
                    datasets.map((d) => {
                      const cols = Array.isArray(d.columns) ? d.columns : [];
                      const extra = Math.max(cols.length - 3, 0) + (d.extra_cols || 0);
                      const tags = Array.isArray(d.tags) ? d.tags : [];
                      const tagsExtra = Math.max(tags.length - 3, 0);
                      const isDraft = (d.status || 'published') === 'draft';
                      return (
                        <tr
                          key={d.id}
                          style={{ cursor: 'pointer' }}
                          tabIndex={0}
                          onClick={() => open(d)}
                          onKeyDown={(e) => e.key === 'Enter' && open(d)}
                        >
                          <td onClick={(e) => e.stopPropagation()}>
                            <input
                              aria-label={`Chọn ${d.name}`}
                              checked={selected.includes(d.code)}
                              type="checkbox"
                              onChange={(e) =>
                                setSelected((prev) =>
                                  e.target.checked ? [...prev, d.code] : prev.filter((c) => c !== d.code)
                                )
                              }
                            />
                          </td>
                          <td title={`${d.name} · ${d.code}`}>
                            <div className="dset-name">
                              <span className="n">{d.name}</span>
                              <span className="id">
                                {d.code} <span className="tag">data test</span>
                              </span>
                            </div>
                          </td>
                          <td title={cols.join(', ')}>
                            <div className="col-pills">
                              {cols.slice(0, 3).map((c) => (
                                <span className="chip mono" key={c}>
                                  {c}
                                </span>
                              ))}
                              {extra > 0 && <span className="more">+{extra} cols</span>}
                            </div>
                          </td>
                          {/* title đặt trên td, không phải span con: ô này chứa cả
                              chip version lẫn chữ mô tả nên chỗ bị cắt là chính td. */}
                          <td title={d.latest_change || undefined}>
                            <span className="chip mono">{isDraft ? 'Draft' : d.version}</span>{' '}
                            <span className="muted">{d.latest_change || ''}</span>
                          </td>
                          <td className="num">{fmtNumber(d.rows)}</td>
                          {/* Cắt bớt như cột Columns, KHÔNG đổ hết tag ra. Bộ do Data
                              Builder sinh có 5 chủ đề nội dung × (1 + 3 ô bẫy) = 20 tag:
                              đổ hết thì riêng một hàng cao ~700px, nuốt trọn bảng. `title`
                              trên td để rê chuột vẫn đọc được đủ danh sách. */}
                          <td title={tags.length ? tags.join(', ') : undefined}>
                            <div className="col-pills tags-cell">
                              {tags.length
                                ? tags.slice(0, 3).map((t) => (
                                    <span className="tag" key={t} title={t}>
                                      {t}
                                    </span>
                                  ))
                                : '—'}
                              {tagsExtra > 0 && <span className="more">+{tagsExtra} tags</span>}
                            </div>
                          </td>
                          <td className="mono">{isDraft ? 'Draft' : d.version}</td>
                          <td className="muted mono">{fmtRelative(d.updated)}</td>
                          <td className="col-actions">
                            <div className="row-menu-wrap">
                              <button
                                aria-expanded={menuFor?.code === d.code}
                                aria-haspopup="menu"
                                aria-label={`Thêm hành động cho ${d.name}`}
                                className="btn icon ghost"
                                disabled={busy === d.code}
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  const r = e.currentTarget.getBoundingClientRect();
                                  setMenuFor(
                                    menuFor?.code === d.code
                                      ? null
                                      : { code: d.code, top: r.bottom + 4, right: window.innerWidth - r.right }
                                  );
                                }}
                              >
                                <EllipsisIcon />
                              </button>
                              {menuFor?.code === d.code && (
                                // Menu nằm TRONG <tr>, mà <tr> có onClick mở dataset —
                                // click item nào cũng nổi bọt lên đó và điều hướng đè
                                // lên hành động vừa chọn ("Run Eval" và "View versions"
                                // đều bị nuốt). Chặn ở container thay vì từng item.
                                // Đóng menu luôn vì listener đóng nằm trên document,
                                // stopPropagation sẽ không cho nó chạy tới.
                                <div
                                  className="row-menu"
                                  role="menu"
                                  style={{ position: 'fixed', top: menuFor.top, right: menuFor.right }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setMenuFor(null);
                                  }}
                                >
                                  <button role="menuitem" type="button" onClick={() => open(d)}>
                                    Open
                                  </button>
                                  <button
                                    role="menuitem"
                                    type="button"
                                    onClick={() => navigate(`${BASE}/runs/datasets/${d.code}?tab=versions`)}
                                  >
                                    View versions
                                  </button>
                                  <button
                                    role="menuitem"
                                    type="button"
                                    onClick={() => navigate(`${BASE}/runs?new=1&dataset=${encodeURIComponent(d.code)}`)}
                                  >
                                    Run Eval · {isDraft ? 'Draft' : d.version}
                                  </button>
                                  <button role="menuitem" type="button" onClick={() => duplicateDataset(d)}>
                                    Duplicate
                                  </button>
                                  <button
                                    className="danger"
                                    role="menuitem"
                                    type="button"
                                    onClick={() => deleteDataset(d)}
                                  >
                                    Delete
                                  </button>
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
          <div className="dataset-pager">
            <span className="muted" style={{ fontSize: 13 }}>
              Hiển thị <strong>{filtered?.length ? page * perPage + 1 : 0}—{Math.min((page + 1) * perPage, filtered?.length ?? 0)}</strong> / {filtered?.length ?? 0}
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className="muted" style={{ fontSize: 13 }}>Rows / trang</span>
              <select
                aria-label="Rows / trang"
                className="ds-select"
                style={{ width: 'auto' }}
                value={perPage}
                onChange={(e) => {
                  setPerPage(Number(e.target.value));
                  setPage(0);
                }}
              >
                {[10, 25, 50, 100].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
              <button
                aria-label="Trang trước"
                className="icon-button"
                disabled={page === 0}
                type="button"
                onClick={() => setPage((p) => p - 1)}
              >
                ‹
              </button>
              <button
                aria-label="Trang sau"
                className="icon-button"
                disabled={(page + 1) * perPage >= (filtered?.length ?? 0)}
                type="button"
                onClick={() => setPage((p) => p + 1)}
              >
                ›
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
