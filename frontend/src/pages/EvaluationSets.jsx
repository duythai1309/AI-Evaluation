import { useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, TrashIcon } from '../components/Icons.jsx';
import AddEvaluationSuiteModal from '../components/AddEvaluationSuiteModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtDate } from '../utils/format.js';

export default function EvaluationSets() {
  const q = useApi(api.evaluationSets);
  const navigate = useNavigate();
  const { slug } = useProject();
  const [search, setSearch] = useState('');
  const [addOpen, setAddOpen] = useState(false);
  const { run, pending: busy } = useAction();

  const filtered = useMemo(() => {
    if (!q.data) return null;
    if (!search) return q.data;
    const s = search.toLowerCase();
    return q.data.filter(
      (x) => x.name.toLowerCase().includes(s) || (x.description || '').toLowerCase().includes(s)
    );
  }, [q.data, search]);

  const open = (s) => navigate(`/projects/${slug}/setup/evaluators/${s.id}`);

  async function remove(s, e) {
    e.stopPropagation();
    if (!(await confirmDialog(`Xóa evaluation set "${s.name}" và toàn bộ versions?`))) return;
    run(s.id, () => api.deleteEvaluationSet(s.id), {
      success: `Đã xóa evaluation set "${s.name}"`,
      error: 'Không xóa được evaluation set',
      then: q.reload,
    });
  }

  return (
    <div className="page-shell ds-page-shell setup-page">
      <PageHeader
        description="Bấm vào một evaluation set để xem chi tiết và cấu hình."
        breadcrumbs={[{ label: 'Setup' }]}
        title="Evaluation Set"
        subtitle="Mỗi evaluation set là một bộ tiêu chí gồm nhiều evaluator."
        actions={
          <button className="primary-button" type="button" onClick={() => setAddOpen(true)}>
            <PlusIcon />
            Tạo evaluation suite
          </button>
        }
      />
      <section className="workspace-panel ds-workbench-panel" aria-labelledby="ev-selector-title">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="ev-selector-title">Danh mục evaluation set</h2>
          </div>
          <div className="member-panel-actions">
            <span className="member-role muted">
              {q.data ? `${q.data.length} evaluation set` : '…'}
            </span>
          </div>
        </div>
        <div className="catalog-toolbar ds-panel-toolbar ds-panel-toolbar-filters">
          <div className="catalog-toolbar-row">
            <label className="search-field catalog-search">
              <span>Tìm evaluation set</span>
              <div>
                <SearchIcon />
                <input
                  aria-label="Tìm evaluation set"
                  placeholder="Tìm tên, mô tả..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
              </div>
            </label>
            <button
              className="secondary-button"
              disabled={!search}
              type="button"
              onClick={() => setSearch('')}
            >
              Xóa bộ lọc
            </button>
          </div>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="ds-data-table">
            {/* Cột "Hành động" trước đây đặt width:80 — không đủ cho chính chữ
                tiêu đề (cần ~100px kể cả padding), nên chữ tràn ra khỏi ô. Chuyển
                bề rộng sang colgroup cho thống nhất với các bảng khác.

                Chia theo % chứ không phải px + 1 cột co giãn (cùng lý do đã ghi ở
                bảng Evaluators): 4 cột kia đều là nội dung ngắn cố định, để tên nuốt
                toàn bộ chỗ thừa thì trên màn rộng nó phình hơn 1300px. */}
            <colgroup>
              <col style={{ width: '40%' }} />
              <col style={{ width: '12%' }} />
              <col style={{ width: '15%' }} />
              <col style={{ width: '18%' }} />
              <col style={{ width: '15%' }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Evaluation Set</th>
                <th scope="col">Version</th>
                <th scope="col">Evaluator</th>
                <th scope="col">Cập nhật</th>
                <th scope="col">Hành động</th>
              </tr>
            </thead>
            <tbody>
              {tableBody({ ...q, data: filtered }, 5, (sets) =>
                sets.map((s) => (
                  <tr
                    key={s.id}
                    style={{ cursor: 'pointer' }}
                    tabIndex={0}
                    title="Xem chi tiết"
                    onClick={() => open(s)}
                    onKeyDown={(e) => e.key === 'Enter' && open(s)}
                  >
                    {/* <strong> chứ không phải .table-name-button: class đó cho weight
                        650, còn tên ở LLM Models / Connectors / Evaluators đều là 700. */}
                    <td className="cell-clip" title={s.name}>
                      <strong>{s.name}</strong>
                    </td>
                    {/* .chip/.mono/.muted không có tác dụng trong ô của bảng này (đo
                        computed style: vẫn Geist 14px màu foreground) — cột kiểu mã và
                        mốc thời gian phải dùng .mono-cell như các bảng còn lại. */}
                    <td className="mono-cell cell-clip">{s.version || '—'}</td>
                    <td>
                      <span className="member-role muted" style={{ whiteSpace: 'nowrap' }}>
                        {s.evaluator_count ?? 0} evaluator
                      </span>
                    </td>
                    <td className="mono-cell cell-clip">
                      {s.version ? fmtDate(s.updated_at) : 'Chưa publish'}
                    </td>
                    <td>
                      <button
                        aria-label="Xóa evaluation set"
                        className="ghost-button btn-sm setup-danger-action"
                        disabled={busy === s.id}
                        title="Xóa evaluation set"
                        type="button"
                        onClick={(e) => remove(s, e)}
                      >
                        <TrashIcon size={13} />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
      {addOpen && (
        <AddEvaluationSuiteModal
          onClose={() => setAddOpen(false)}
          onSaved={(s) => {
            setAddOpen(false);
            q.reload();
            navigate(`/projects/${slug}/setup/evaluators/${s.id}`);
          }}
        />
      )}
    </div>
  );
}
