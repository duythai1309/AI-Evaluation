import { useMemo, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import AddTagModal, { tagChipStyle } from '../components/AddTagModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, PenIcon, TrashIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';

const KIND_LABEL = { run: 'Run', evaluator: 'Bộ đánh giá', dataset: 'Nguồn dữ liệu' };
const PER_PAGE = 10;

// "2026-06-16T15:28:50+00:00" -> "2026-06-16 15:28:50" (giờ local)
function fmtCreatedAt(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '—';
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

export default function TagsLabels() {
  const q = useApi(api.tags);
  const [search, setSearch] = useState('');
  const [kindFilter, setKindFilter] = useState('all');
  const [page, setPage] = useState(0);
  const [modal, setModal] = useState(null); // null | {tag: null} (thêm) | {tag} (sửa)
  const { run, pending: deleting } = useAction();

  async function remove(tag) {
    if (!(await confirmDialog(`Xóa nhãn "${tag.name}"?`))) return;
    run(tag.id, () => api.deleteTag(tag.id), {
      success: `Đã xóa nhãn "${tag.name}"`,
      error: 'Không xóa được nhãn',
      then: q.reload,
    });
  }

  const hasFilter = search !== '' || kindFilter !== 'all';

  const filtered = useMemo(() => {
    if (!q.data) return null;
    return q.data.filter((t) => {
      if (search && !t.name.toLowerCase().includes(search.toLowerCase())) return false;
      if (kindFilter !== 'all' && t.kind !== kindFilter) return false;
      return true;
    });
  }, [q.data, search, kindFilter]);

  const pageCount = Math.max(1, Math.ceil((filtered?.length ?? 0) / PER_PAGE));
  const safePage = Math.min(page, pageCount - 1);
  const paged = filtered?.slice(safePage * PER_PAGE, (safePage + 1) * PER_PAGE);

  return (
    <div className="page-shell ds-page-shell setup-page">
      <PageHeader
        breadcrumbs={[{ label: 'Workspace' }]}
        title="Nhãn"
        subtitle="Danh mục nhãn dùng chung cho dataset, evaluator và mô hình chấm điểm."
        actions={
          <button className="primary-button" type="button" onClick={() => setModal({ tag: null })}>
            <PlusIcon />
            Thêm nhãn
          </button>
        }
      />
      <section className="workspace-panel ds-workbench-panel" aria-labelledby="tag-list-title">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="tag-list-title" className="sr-only">Nhãn</h2>
          </div>
          <div className="member-panel-actions">
            <span className="member-role muted">{q.data ? `${filtered?.length ?? 0} nhãn` : '… nhãn'}</span>
          </div>
        </div>
        <div
          className="ds-panel-toolbar ds-panel-toolbar-filters members-ds-toolbar tags-ds-toolbar"
          aria-label="Bộ lọc nhãn"
          role="group"
        >
          <label className="members-ds-field members-ds-search">
            <span>Tên nhãn</span>
            <div className="members-ds-control">
              <SearchIcon />
              <input
                aria-label="Tìm theo tên nhãn"
                placeholder="Tên nhãn"
                type="search"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
              />
            </div>
          </label>
          <label className="members-ds-field">
            <span>Danh mục</span>
            <select
              value={kindFilter}
              onChange={(e) => {
                setKindFilter(e.target.value);
                setPage(0);
              }}
            >
              <option value="all">Tất cả</option>
              <option value="dataset">Nguồn dữ liệu</option>
              <option value="run">Run</option>
              <option value="evaluator">Bộ đánh giá</option>
            </select>
          </label>
          <button
            className="secondary-button members-reset-button"
            disabled={!hasFilter}
            type="button"
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
            onClick={() => {
              setSearch('');
              setKindFilter('all');
              setPage(0);
            }}
          >
            <svg fill="none" height="14" viewBox="0 0 24 24" width="14">
              <path
                d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
              />
            </svg>
            Xóa bộ lọc
          </button>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="ds-data-table">
            {/* .ds-data-table là table-layout:fixed, mà fixed KHÔNG đọc width đặt
                trên td — chỉ colgroup mới chia được cột. Thiếu colgroup thì 5 cột
                chia đều 223px: Danh mục và Thao tác thừa chỗ, còn Mô tả thiếu. */}
            <colgroup>
              <col style={{ width: 200 }} />
              <col style={{ width: 150 }} />
              <col />
              <col style={{ width: 190 }} />
              <col style={{ width: 110 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Tên nhãn</th>
                <th scope="col">Danh mục</th>
                <th scope="col">Mô tả</th>
                <th scope="col">Ngày tạo</th>
                <th scope="col">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {tableBody(
                { ...q, data: paged },
                5,
                (tags) =>
                  tags.map((t) => (
                    <tr key={t.id}>
                      <td>
                        <span className="tag-chip" style={{ ...tagChipStyle(t.color), fontWeight: 600 }}>
                          {t.name}
                        </span>
                      </td>
                      <td>{KIND_LABEL[t.kind] ?? t.kind}</td>
                      {/* Trước đây cắt ba chấm bằng span maxWidth:280 cứng. Cột chỉ
                          rộng 223px nên span tràn 69px, mà td mặc định overflow
                          visible -> chữ mô tả vẽ đè lên cột Ngày tạo. Cắt ngay trên
                          td để luôn bám đúng bề rộng cột thật, dài bao nhiêu cũng
                          không lấn sang ô bên cạnh. */}
                      <td
                        title={t.description || undefined}
                        style={{
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                          color: 'var(--muted-foreground, #737373)',
                        }}
                      >
                        {t.description || '—'}
                      </td>
                      <td className="mono-cell">{fmtCreatedAt(t.created_at)}</td>
                      <td>
                        {/* .member-actions mặc định justify-content:flex-end nên hai
                            nút dạt hẳn ra mép phải, cách tiêu đề "Thao tác" 137px
                            và trông như không thuộc cột nào. Kéo về đầu cột cho
                            thẳng hàng với tiêu đề, giống Models và Connectors. */}
                        <div className="member-actions" style={{ justifyContent: 'flex-start' }}>
                          <button
                            aria-label={`Sửa nhãn: ${t.name}`}
                            className="ghost-button btn-sm member-icon-action"
                            title={`Sửa nhãn: ${t.name}`}
                            type="button"
                            onClick={() => setModal({ tag: t })}
                          >
                            <PenIcon size={16} />
                          </button>
                          <button
                            aria-label={`Xóa nhãn: ${t.name}`}
                            className="ghost-button btn-sm member-icon-action member-icon-action-danger"
                            disabled={deleting === t.id}
                            title={`Xóa nhãn: ${t.name}`}
                            type="button"
                            onClick={() => remove(t)}
                          >
                            <TrashIcon size={16} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )),
                hasFilter ? 'Không có nhãn khớp bộ lọc.' : 'Chưa có nhãn — bấm "Thêm nhãn" để tạo.'
              )}
            </tbody>
          </table>
        </div>
        <div
          style={{
            display: 'flex',
            justifyContent: 'flex-end',
            alignItems: 'center',
            gap: 8,
            padding: '12px 16px',
          }}
        >
          <button
            aria-label="Trang trước"
            className="ghost-button btn-sm icon-button"
            disabled={safePage === 0}
            type="button"
            onClick={() => setPage((p) => Math.max(0, p - 1))}
          >
            ‹
          </button>
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              minWidth: 32,
              height: 32,
              borderRadius: 8,
              border: '1px solid var(--border, #e5e5e5)',
              fontSize: 13,
              fontWeight: 600,
            }}
          >
            {safePage + 1}
          </span>
          <button
            aria-label="Trang sau"
            className="ghost-button btn-sm icon-button"
            disabled={safePage + 1 >= pageCount}
            type="button"
            onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
          >
            ›
          </button>
        </div>
      </section>
      <AddTagModal open={Boolean(modal)} tag={modal?.tag ?? null} onClose={() => setModal(null)} onDone={q.reload} />
    </div>
  );
}
