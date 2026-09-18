import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, ChevronDownIcon } from '../components/Icons.jsx';
import AddEvaluatorModal from '../components/AddEvaluatorModal.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtDate, fmtRelative } from '../utils/format.js';

// Màu chip nhãn — chọn ổn định theo tên tag
const TAG_PALETTE = [
  ['var(--success-bg)', 'var(--success-fg)'],
  ['var(--info)', 'var(--info-content)'],
  ['var(--warning-bg)', 'var(--warning-fg)'],
  ['var(--danger-bg)', 'var(--danger-fg)'],
  ['var(--info-bg)', 'var(--info-fg)'],
  ['var(--base-200)', 'var(--muted-foreground)'],
];
const tagColor = (tag) => {
  let h = 0;
  for (const c of String(tag)) h = (h * 31 + c.charCodeAt(0)) % TAG_PALETTE.length;
  return TAG_PALETTE[h];
};

export function TagChip({ tag }) {
  const [bg, fg] = tagColor(tag);
  return (
    <span className="label-chip" style={{ backgroundColor: bg, color: fg }}>
      {tag}
    </span>
  );
}

export default function Evaluators() {
  const q = useApi(api.evaluators);
  const navigate = useNavigate();
  const { slug } = useProject();
  const [search, setSearch] = useState('');
  const [tagFilter, setTagFilter] = useState([]); // các tag đang lọc
  const [tagOpen, setTagOpen] = useState(false); // popover Nhãn
  const [addOpen, setAddOpen] = useState(false); // modal Thêm evaluator
  const { run, pending: busy } = useAction();
  const tagBtnRef = useRef(null);

  useEffect(() => {
    const reload = () => q.reload();
    window.addEventListener('assistant:evaluator-result', reload);
    return () => window.removeEventListener('assistant:evaluator-result', reload);
  }, [q.reload]);

  // Click ra ngoài thì đóng popover Nhãn
  useEffect(() => {
    if (!tagOpen) return;
    const close = (e) => {
      if (!tagBtnRef.current?.parentElement?.contains(e.target)) setTagOpen(false);
    };
    document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, [tagOpen]);

  const allTags = useMemo(
    () => [...new Set((q.data ?? []).flatMap((ev) => ev.tags || []))].sort(),
    [q.data]
  );

  const filtered = useMemo(() => {
    if (!q.data) return null;
    let out = q.data;
    if (search) {
      const s = search.toLowerCase();
      out = out.filter(
        (ev) =>
          ev.name.toLowerCase().includes(s) ||
          ev.code.toLowerCase().includes(s) ||
          (ev.tags || []).some((t) => t.toLowerCase().includes(s))
      );
    }
    if (tagFilter.length) {
      out = out.filter((ev) => tagFilter.every((t) => (ev.tags || []).includes(t)));
    }
    return out;
  }, [q.data, search, tagFilter]);

  const hasFilter = search !== '' || tagFilter.length > 0;

  function toggleStatus(ev, e) {
    e.stopPropagation();
    const next = ev.status === 'active' ? 'draft' : 'active';
    run(ev.code, () => api.updateEvaluator(ev.code, { status: next }), {
      success: `Đã chuyển "${ev.name}" sang ${next === 'active' ? 'Active' : 'Draft'}`,
      error: 'Không đổi được trạng thái evaluator',
      then: q.reload,
    });
  }

  const open = (ev) => navigate(`/projects/${slug}/setup/metrics/${ev.code}`);

  return (
    <div className="page-shell ds-page-shell setup-page">
      <PageHeader
        description="Danh sách evaluator markdown được quản lý tập trung. Chỉ evaluator Active mới xuất hiện trong run setup."
        breadcrumbs={[{ label: 'Setup' }]}
        title="Evaluators"
        subtitle="Quản lý evaluator đánh giá, upload từ zip file nội bộ và theo dõi trạng thái."
        actions={
          <button className="primary-button" type="button" onClick={() => setAddOpen(true)}>
            <PlusIcon />
            Add evaluator
          </button>
        }
      />
      <section className="workspace-panel ds-workbench-panel" aria-labelledby="evaluator-library-title">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="evaluator-library-title">Evaluator library</h2>
          </div>
          <div className="member-panel-actions">
            <span className="member-role muted">{q.data ? `${q.data.length} evaluators` : '…'}</span>
          </div>
        </div>
        <div className="catalog-toolbar ds-panel-toolbar ds-panel-toolbar-filters">
          <div className="catalog-toolbar-row">
            <label className="search-field catalog-search">
              <span>Search evaluators</span>
              <div>
                <SearchIcon />
                <input
                  placeholder="Search name, tag..."
                  aria-label="Search evaluators"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </label>
            <div className="tag-filter-wrap">
              <button
                aria-expanded={tagOpen}
                aria-haspopup="menu"
                className="secondary-button"
                ref={tagBtnRef}
                type="button"
                onClick={() => setTagOpen((v) => !v)}
              >
                Nhãn{tagFilter.length ? ` (${tagFilter.length})` : ''}
                <ChevronDownIcon />
              </button>
              {tagOpen && (
                <div className="tag-filter-pop" role="menu">
                  {allTags.length === 0 && <p className="muted">Chưa có nhãn nào.</p>}
                  {allTags.map((t) => (
                    <label key={t}>
                      <input
                        checked={tagFilter.includes(t)}
                        type="checkbox"
                        onChange={(e) =>
                          setTagFilter((prev) =>
                            e.target.checked ? [...prev, t] : prev.filter((x) => x !== t)
                          )
                        }
                      />
                      <TagChip tag={t} />
                    </label>
                  ))}
                </div>
              )}
            </div>
            <button
              className="secondary-button"
              disabled={!hasFilter}
              type="button"
              onClick={() => {
                setSearch('');
                setTagFilter([]);
              }}
            >
              Xóa bộ lọc
            </button>
          </div>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="ds-data-table">
            {/* table-layout:fixed KHÔNG đọc width đặt trên td — chỉ colgroup mới
                chia được cột. Thiếu colgroup thì 7 cột chia đều, mà Version ("v1.0")
                và Output ("Scoring") thừa chỗ trong khi Name đã sát mép.

                Chia theo % chứ không phải px + 1 cột co giãn: mọi cột ở đây đều là
                nội dung NGẮN và cố định (chip, pill, ngày), nên nếu để Name nuốt toàn
                bộ chỗ thừa thì trên màn rộng nó phình ~1000px và tên nằm cách nhãn
                cả gang tay. Theo %, chỗ thừa chia đều cho mọi cột ở mọi bề rộng. */}
            <colgroup>
              <col style={{ width: '26%' }} />
              <col style={{ width: '20%' }} />
              <col style={{ width: '11%' }} />
              <col style={{ width: '9%' }} />
              <col style={{ width: '13%' }} />
              <col style={{ width: '11%' }} />
              <col style={{ width: '10%' }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Nhãn</th>
                <th scope="col">Output</th>
                <th scope="col">Version</th>
                <th scope="col">Nguồn</th>
                <th scope="col">Status</th>
                <th scope="col">Updated</th>
              </tr>
            </thead>
            <tbody>
              {tableBody({ ...q, data: filtered }, 7, (evaluators) =>
                evaluators.map((ev) => (
                  <tr
                    key={ev.id}
                    data-clickable="true"
                    style={{ cursor: 'pointer' }}
                    tabIndex={0}
                    onClick={() => open(ev)}
                    onKeyDown={(e) => e.key === 'Enter' && open(ev)}
                  >
                    {/* <strong> chứ không phải .table-name-button: class đó cho
                        font-weight 650, trong khi tên ở bảng LLM Models và Connectors
                        bọc <strong> nên ra 700 — lệch đúng một nấc đậm. */}
                    <td className="cell-clip" title={ev.name}>
                      <strong>{ev.name}</strong>
                    </td>
                    <td>
                      <div className="inline-tags">
                        {(ev.tags || []).length
                          ? ev.tags.map((t) => <TagChip key={t} tag={t} />)
                          : '—'}
                      </div>
                    </td>
                    <td className="cell-clip">{ev.output || '—'}</td>
                    {/* .chip/.mono/.muted không có tác dụng trong ô của bảng này (đo
                        computed style: vẫn Geist 14px màu foreground) — đó là lý do
                        bảng này lệch font so với LLM Models và Connectors. Cột kiểu
                        mã/mốc thời gian dùng .mono-cell như hai bảng kia. */}
                    <td className="mono-cell cell-clip">{ev.version || '—'}</td>
                    <td className="cell-clip">
                      {ev.source === 'system' ? 'Hệ thống' : 'Nội bộ'}
                    </td>
                    <td>
                      <button
                        className={`status-toggle ${ev.status === 'active' ? 'is-active' : ''}`}
                        disabled={busy === ev.code}
                        title={`Nhấn để chuyển sang ${ev.status === 'active' ? 'Draft' : 'Active'}`}
                        type="button"
                        onClick={(e) => toggleStatus(ev, e)}
                      >
                        {ev.status === 'active' ? 'Active' : 'Draft'}
                      </button>
                    </td>
                    <td className="mono-cell cell-clip">
                      {ev.source === 'internal' ? fmtRelative(ev.updated_at) : fmtDate(ev.updated_at)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
      {addOpen && (
        <AddEvaluatorModal
          onClose={() => setAddOpen(false)}
          onSaved={(ev) => {
            setAddOpen(false);
            q.reload();
            navigate(`/projects/${slug}/setup/metrics/${ev.code}`);
          }}
        />
      )}
    </div>
  );
}
