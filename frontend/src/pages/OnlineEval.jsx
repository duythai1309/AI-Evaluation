import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { EllipsisIcon, ActivityIcon } from '../components/Icons.jsx';
import { StatusPill } from '../components/StatusPill.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { fmtDateTime } from '../utils/format.js';
import { useProject } from '../context/ProjectContext.jsx';

const FILTERS = [
  { key: 'all', label: 'Tất cả' },
  { key: 'done', label: 'Đã xong' },
  { key: 'running', label: 'Đang chạy' },
  { key: 'pending', label: 'Đang chờ' },
  { key: 'failed', label: 'Thất bại' },
];

function PassRateCell({ run }) {
  if (run.pass_rate == null) return <span className="muted">—</span>;
  const rate = Number(run.pass_rate);
  return (
    <div style={{ display: 'grid', gap: 4, justifyItems: 'end' }}>
      <span className={`score-cell ${rate >= 75 ? 's-hi' : rate >= 50 ? 's-mid' : 's-lo'}`}>
        {rate}%
      </span>
      {run.pass_label && (
        <span className="muted mono" style={{ fontSize: 11 }}>
          {run.pass_label}
        </span>
      )}
    </div>
  );
}

export default function OnlineEval() {
  const q = useApi(api.onlineEvals);
  const { slug } = useProject();
  const navigate = useNavigate();
  const [filter, setFilter] = useState('all');
  const [menuFor, setMenuFor] = useState(null);
  const { run: act } = useAction();

  const items = q.data?.items ?? null;
  const counts = q.data?.counts ?? {};

  const filtered = useMemo(() => {
    if (!items) return null;
    if (filter === 'all') return items;
    return items.filter((r) => r.status === filter);
  }, [items, filter]);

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

  const open = (r) => navigate(`/projects/${slug}/production/evals/${r.id}`);

  async function remove(r) {
    setMenuFor(null);
    if (!(await confirmDialog(`Xóa lần chạy "${r.name}"?`))) return;
    act(r.id, () => api.deleteOnlineEval(r.id), {
      success: `Đã xóa lần chạy "${r.name}"`,
      error: 'Không xóa được lần chạy',
      then: q.reload,
    });
  }

  return (
    <div className="page-shell ds-page-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Production' }, { label: 'Online Eval' }]}
        title="Online Eval"
        subtitle={`${counts.all ?? '…'} phiên đánh giá online — chấm liên tục trên traffic thật.`}
        actions={
          <Link className="primary-button" to={`/projects/${slug}/production/setup`}>
            <ActivityIcon /> Thiết lập production eval
          </Link>
        }
      />
      <div className="online-runs-list-client dataset-module stack">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              className={`badge ${filter === f.key ? 'badge-active' : ''}`}
              onClick={() => setFilter(f.key)}
            >
              {f.label} ({f.key === 'all' ? counts.all ?? 0 : counts[f.key] ?? 0})
            </button>
          ))}
        </div>
        <div className="tbl-wrap">
          <div className="tbl-scroll">
            <table className="tbl">
              <thead>
                <tr>
                  <th scope="col">Lần chạy</th>
                  <th scope="col">Nguồn dữ liệu</th>
                  <th className="right" scope="col">
                    Tỷ lệ đạt
                  </th>
                  <th scope="col">Status</th>
                  <th scope="col">Bắt đầu</th>
                  <th aria-label="Row actions" className="col-actions" scope="col" />
                </tr>
              </thead>
              <tbody>
                {tableBody({ ...q, data: filtered }, 6, (runs) =>
                  runs.map((r) => (
                    <tr
                      key={r.id}
                      style={{ cursor: 'pointer' }}
                      tabIndex={0}
                      onClick={() => open(r)}
                      onKeyDown={(e) => e.key === 'Enter' && open(r)}
                    >
                      <td>
                        <div className="run-name">
                          <span className="n">{r.name}</span>
                          <span className="id">{r.id}</span>
                        </div>
                      </td>
                      <td className="muted">{r.source || '—'}</td>
                      <td className="right">
                        <PassRateCell run={r} />
                      </td>
                      <td>
                        <StatusPill status={r.status} progress={r.progress} />
                      </td>
                      <td className="muted mono">{fmtDateTime(r.started_at)}</td>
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
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button role="menuitem" type="button" onClick={() => open(r)}>Mở</button>
                              <button className="danger" role="menuitem" type="button" onClick={() => remove(r)}>
                                Xóa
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
            <span>{filtered?.length ?? 0} phiên</span>
          </div>
        </div>
      </div>
    </div>
  );
}
