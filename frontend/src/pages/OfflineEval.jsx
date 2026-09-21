import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import NewRunDrawer from '../components/NewRunDrawer.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, SearchIcon, EllipsisIcon } from '../components/Icons.jsx';
import { StatusPill, ScoreCell } from '../components/StatusPill.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber, fmtRelative } from '../utils/format.js';

export default function OfflineEval() {
  const q = useApi(api.offlineEvals);
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('all');
  const [datasetFilter, setDatasetFilter] = useState('all');
  const [showNewRun, setShowNewRun] = useState(false);
  const [menuFor, setMenuFor] = useState(null); // {id, top, right}
  // Tick để so sánh judge — chỉ có nghĩa khi các run cùng dataset + cùng evaluation
  // set và chỉ khác LLM judge. Backend kiểm lại và từ chối nếu không phải vậy.
  const [picked, setPicked] = useState([]);

  // "Run Eval" trên một dataset điều hướng tới đây kèm ?new=1&dataset=<code> — mở thẳng
  // drawer New run với dataset đó chọn sẵn, thay vì đổ người dùng xuống danh sách run
  // rồi bắt tự bấm "New run" và dò lại dataset vừa đứng.
  const [params, setParams] = useSearchParams();
  // Giữ dataset vào STATE chứ không đọc thẳng từ URL mỗi lần render: ngay dưới đây ta
  // xoá param đi, mà `setShowNewRun(true)` và `setParams(...)` batch chung một render —
  // đọc thẳng từ URL thì drawer nhận `open=true` cùng lúc giá trị đã về rỗng, và luôn
  // rơi về dataset đầu danh sách. Chép ra state trước khi xoá thì giá trị sống sót.
  const [presetDataset, setPresetDataset] = useState('');
  useEffect(() => {
    if (params.get('new') !== '1') return;
    setPresetDataset(params.get('dataset') ?? '');
    setShowNewRun(true);
    // Xoá param ngay sau khi dùng: để lại thì F5 hay bấm Back sẽ bật lại drawer, và
    // URL đó copy cho người khác cũng mở drawer một cách khó hiểu.
    const next = new URLSearchParams(params);
    next.delete('new');
    next.delete('dataset');
    setParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Poll khi có run đang chạy để cập nhật tiến độ
  const hasActive = (q.data ?? []).some((r) => r.status === 'running' || r.status === 'queued');
  useEffect(() => {
    if (!hasActive) return;
    const t = setInterval(q.reload, 2500);
    return () => clearInterval(t);
  }, [hasActive, q.reload]);

  useEffect(() => {
    const reloadRuns = () => q.reload();
    window.addEventListener('assistant:offline-run-result', reloadRuns);
    return () => window.removeEventListener('assistant:offline-run-result', reloadRuns);
  }, [q.reload]);

  useEffect(() => {
    if (!menuFor) return;
    const close = () => setMenuFor(null);
    document.addEventListener('click', close);
    document.addEventListener('scroll', close, true);
    return () => {
      document.removeEventListener('click', close);
      document.removeEventListener('scroll', close, true);
    };
  }, [menuFor]);

  const datasetNames = useMemo(
    () => [...new Set((q.data ?? []).map((r) => r.dataset).filter(Boolean))],
    [q.data]
  );

  const filtered = useMemo(() => {
    if (!q.data) return null;
    return q.data.filter((r) => {
      if (status !== 'all' && r.status !== status) return false;
      if (datasetFilter !== 'all' && r.dataset !== datasetFilter) return false;
      if (search && !`${r.name} ${r.id} ${r.dataset || ''}`.toLowerCase().includes(search.toLowerCase())) return false;
      return true;
    });
  }, [q.data, search, status, datasetFilter]);

  const counts = useMemo(() => {
    const c = { done: 0, running: 0, queued: 0, failed: 0 };
    (q.data || []).forEach((r) => {
      const s = r.status === 'pending' ? 'queued' : r.status;
      if (s in c) c[s] += 1;
    });
    return c;
  }, [q.data]);

  const open = (r) => navigate(`${BASE}/runs/${r.id}`);

  const { run: act } = useAction();

  async function remove(r) {
    setMenuFor(null);
    if (!(await confirmDialog(`Xóa run "${r.name}"?`))) return;
    act(r.id, () => api.deleteRun(r.id), {
      success: `Đã xóa run "${r.name}"`,
      error: 'Không xóa được run',
      then: q.reload,
    });
  }

  return (
    <div className="page-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval' }]}
        title="Offline Eval"
        subtitle={`${q.data?.length ?? '…'} experiment run — full dataset chạy trên executor + evaluator. Bắt đầu từ New run, hoặc từ Run Eval trên một dataset.`}
        actions={
          <>
          {picked.length >= 2 && (
            <>
              <button
                className="secondary-button"
                type="button"
                onClick={() => navigate(`${BASE}/runs/compare-judges?runs=${picked.join(',')}`)}
              >
                ⚖ So sánh judge ({picked.length})
              </button>
              <button
                className="primary-button"
                title="Bảng radar: mỗi evaluator một trục — tối đa 8 run"
                type="button"
                onClick={() => navigate(`${BASE}/runs/compare?runs=${picked.slice(0, 8).join(',')}`)}
              >
                So sánh ({picked.length})
              </button>
            </>
          )}
          {/* Mở từ nút này là bắt đầu lại từ đầu — xoá preset của lần "Run Eval"
              trước, nếu không thì nó cứ ép mãi dataset cũ. */}
          <button
            className="primary-button"
            type="button"
            onClick={() => {
              setPresetDataset('');
              setShowNewRun(true);
            }}
          >
            <PlusIcon />
            New run
          </button>
          </>
        }
      />
      <div className="runs-list-client dataset-module">
        <div aria-label="Bộ lọc run" className="toolbar" role="toolbar" style={{ marginBottom: 12 }}>
          <label className="search">
            <SearchIcon size={14} />
            <span className="sr-only">Tìm run</span>
            <input
              autoComplete="off"
              placeholder="Tìm theo tên run, dataset, executor…"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          <select aria-label="Lọc status" className="btn ghost" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">Status: All</option>
            <option value="done">done</option>
            <option value="running">running</option>
            <option value="queued">queued</option>
            <option value="failed">failed</option>
          </select>
          <select
            aria-label="Lọc dataset"
            className="btn ghost"
            value={datasetFilter}
            onChange={(e) => setDatasetFilter(e.target.value)}
          >
            <option value="all">Dataset: Tất cả dataset</option>
            {datasetNames.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
          <div className="spacer" />
          <div aria-live="polite" className="list-summary">
            <span>{counts.done} done</span>
            <span>{counts.running} running</span>
            <span>{counts.queued} queued</span>
            <span>{counts.failed} failed</span>
          </div>
        </div>
        <div className="tbl-wrap">
          <div className="tbl-scroll">
            <table className="tbl">
              <thead>
                <tr>
                  <th aria-label="Chọn run để so sánh" scope="col" style={{ width: 36 }} />
                  <th scope="col">Run name</th>
                  <th scope="col">Dataset</th>
                  <th className="right" scope="col">Avg score</th>
                  <th scope="col">Status</th>
                  <th scope="col">Started</th>
                  <th aria-label="Row actions" className="col-actions" scope="col" />
                </tr>
              </thead>
              <tbody>
                {tableBody({ ...q, data: filtered }, 7, (runs) =>
                  runs.map((r) => (
                    <tr
                      key={r.id}
                      style={{ cursor: 'pointer' }}
                      tabIndex={0}
                      onClick={() => open(r)}
                      onKeyDown={(e) => e.key === 'Enter' && open(r)}
                    >
                      {/* stopPropagation: hàng có onClick mở run, tick không được kéo theo */}
                      <td onClick={(e) => e.stopPropagation()}>
                        <input
                          aria-label={`Chọn ${r.name} để so sánh judge`}
                          checked={picked.includes(r.id)}
                          disabled={r.status !== 'done'}
                          title={r.status === 'done' ? 'Chọn để so sánh judge' : 'Run chưa chạy xong'}
                          type="checkbox"
                          onChange={() =>
                            setPicked((prev) =>
                              prev.includes(r.id) ? prev.filter((x) => x !== r.id) : [...prev, r.id]
                            )
                          }
                        />
                      </td>
                      <td>
                        <div className="run-name">
                          <span className="n">{r.name}</span>
                          <span className="id">{r.id}</span>
                        </div>
                      </td>
                      <td>
                        <div className="dataset-cell">
                          <span className="dn">{r.dataset || '—'}</span>
                          <span className="dv">
                            {r.rows_total != null ? `${fmtNumber(r.rows_total)} rows` : r.evaluator_set}
                          </span>
                        </div>
                      </td>
                      <td className="right">
                        <ScoreCell score={r.avg_score} />
                      </td>
                      <td>
                        <StatusPill status={r.status} />
                        {r.status === 'running' && r.rows_total != null && (
                          <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                            {r.done_count}/{r.rows_total} row
                          </div>
                        )}
                        {r.status === 'failed' && r.error && (
                          <div className="muted" style={{ fontSize: 12, marginTop: 2 }}>
                            {String(r.error).slice(0, 40)}
                          </div>
                        )}
                      </td>
                      <td className="muted mono">{fmtRelative(r.created_at)}</td>
                      <td className="col-actions">
                        <div className="row-menu-wrap">
                          <button
                            aria-expanded={menuFor?.id === r.id}
                            aria-haspopup="menu"
                            aria-label={`Thêm hành động cho ${r.name}`}
                            className="btn icon ghost"
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              const rect = e.currentTarget.getBoundingClientRect();
                              setMenuFor(
                                menuFor?.id === r.id
                                  ? null
                                  : { id: r.id, top: rect.bottom + 4, right: window.innerWidth - rect.right }
                              );
                            }}
                          >
                            <EllipsisIcon />
                          </button>
                          {menuFor?.id === r.id && (
                            <div
                              className="row-menu"
                              role="menu"
                              style={{ position: 'fixed', top: menuFor.top, right: menuFor.right }}
                            >
                              <button role="menuitem" type="button" onClick={() => open(r)}>Open</button>
                              <button className="danger" role="menuitem" type="button" onClick={() => remove(r)}>
                                Delete
                              </button>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <div className="pag">
            <span>{filtered?.length ?? 0} run</span>
          </div>
        </div>
      </div>
      <NewRunDrawer
        initialDatasetCode={presetDataset}
        open={showNewRun}
        runs={q.data ?? []}
        onClose={() => setShowNewRun(false)}
        onStarted={(run) => {
          setShowNewRun(false);
          navigate(`${BASE}/runs/${run.id}`);
        }}
      />
    </div>
  );
}
