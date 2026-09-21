import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import RadarChart from '../components/compare/RadarChart.jsx';
import CompareLegend from '../components/compare/CompareLegend.jsx';
import CompareTable from '../components/compare/CompareTable.jsx';
import { pickBest } from '../components/compare/radarMath.js';
import { AlertTriangleIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtRelative } from '../utils/format.js';

const MAX_RUNS = 8;
const MIN_AXES = 3;

// Drawer chọn run: chỉ run `done`, tối đa 8. "Áp dụng" đổi ?runs= trên URL —
// trang tự tải lại, không giữ state riêng để URL luôn copy/chia sẻ được.
function PickRunsDrawer({ runs, initial, onClose, onApply }) {
  const [picked, setPicked] = useState(initial);
  const done = (runs ?? []).filter((r) => r.status === 'done');
  const toggle = (id) =>
    setPicked((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  const full = picked.length >= MAX_RUNS;
  return (
    <div className="drawer-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <aside aria-modal="true" className="run-drawer compare-drawer" role="dialog">
        <div className="run-drawer-head">
          <div>
            <h2>Chọn run để so sánh</h2>
            <p className="muted">Chỉ run đã chạy xong · tối đa {MAX_RUNS} run · đã chọn {picked.length}</p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>
        <div className="run-drawer-body">
          {done.length === 0 && <p className="muted">Chưa có run nào chạy xong.</p>}
          {done.map((r) => {
            const on = picked.includes(r.id);
            return (
              <label className={`compare-pick-row ${on ? 'is-on' : ''}`} key={r.id}>
                <input
                  checked={on}
                  disabled={!on && full}
                  type="checkbox"
                  onChange={() => toggle(r.id)}
                />
                <span className="compare-pick-text">
                  <span className="compare-pick-name">{r.name}</span>
                  <span className="compare-pick-sub">
                    {r.dataset} · {r.evaluator_set} · {fmtRelative(r.created_at)}
                  </span>
                </span>
              </label>
            );
          })}
        </div>
        <div className="run-drawer-foot">
          <button className="secondary-button" type="button" onClick={onClose}>Huỷ</button>
          <button
            className="primary-button"
            disabled={picked.length < 2}
            type="button"
            onClick={() => onApply(picked)}
          >
            So sánh {picked.length >= 2 ? `(${picked.length})` : ''}
          </button>
        </div>
      </aside>
    </div>
  );
}

export default function RunCompare() {
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const runsParam = params.get('runs') || '';
  const runIds = useMemo(
    () => [...new Set(runsParam.split(',').map((s) => s.trim()).filter(Boolean))],
    [runsParam]
  );
  const enough = runIds.length >= 2;
  const q = useApi(() => (enough ? api.compareRuns(runIds) : Promise.resolve(null)), [runsParam]);
  const list = useApi(api.offlineEvals);
  const d = q.data;

  const [hidden, setHidden] = useState(() => new Set());
  // Từ Run detail tới với ?pick=1 → drawer mở sẵn để chọn run thứ hai.
  const [picking, setPicking] = useState(() => params.get('pick') === '1' || runIds.length < 2);
  useEffect(() => {
    setHidden(new Set());
  }, [runsParam]);

  useEffect(() => {
    document.title = 'So sánh run';
  }, []);

  const axes = d?.axes ?? [];
  const series = d?.series ?? [];
  const bestId = d ? (d.best_run_id ?? pickBest(series)) : null;
  const datasets = [...new Set(series.map((s) => s.dataset).filter(Boolean))];
  const subtitle = d
    ? `${series.length} run · dataset ${datasets.length === 1 ? datasets[0] : `${datasets.length} dataset khác nhau`}`
    : enough
      ? 'Đang tải…'
      : 'Chọn ít nhất 2 run đã chạy xong';

  const toggle = (id) =>
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  function apply(ids) {
    setPicking(false);
    navigate(`${BASE}/runs/compare?runs=${ids.join(',')}`, { replace: true });
  }

  return (
    <div className="page-shell runs-page compare-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval', to: `${BASE}/runs` }]}
        title="So sánh run"
        subtitle={subtitle}
        description="Mỗi evaluator một trục, điểm là trung bình các row của run. Bấm tên run trong legend để ẩn/hiện."
        actions={
          <button className="secondary-button" type="button" onClick={() => setPicking(true)}>
            Chọn run khác
          </button>
        }
      />

      {!enough && (
        <div className="empty-intro">
          <p className="empty-intro-title">Cần chọn ít nhất 2 run để so sánh.</p>
          <div className="empty-intro-actions">
            <button className="primary-button" type="button" onClick={() => setPicking(true)}>Chọn run</button>
            <Link className="secondary-button" to={`${BASE}/runs`}>← Về danh sách Offline Eval</Link>
          </div>
        </div>
      )}

      {enough && q.error && (
        <>
          <p className="form-alert" role="alert">{q.error.message}</p>
          <div>
            <Link className="secondary-button" to={`${BASE}/runs`}>← Về danh sách Offline Eval</Link>
          </div>
        </>
      )}

      {enough && q.loading && !d && <p className="muted">Đang tính…</p>}

      {d && (
        <>
          {axes.length >= MIN_AXES ? (
            <section className="compare-grid">
              <RadarChart axes={axes} bestId={bestId} hidden={hidden} series={series} />
              <CompareLegend bestId={bestId} hidden={hidden} series={series} onToggle={toggle} />
            </section>
          ) : (
            <div className="callout compare-callout" role="status">
              <span className="callout-icon"><AlertTriangleIcon size={18} /></span>
              <div>
                <div className="callout-title">Cần ≥ {MIN_AXES} evaluator để vẽ radar</div>
                <div className="callout-text">
                  Các run này mới có {axes.length} evaluator chung. Chọn run chạy với evaluation set nhiều
                  evaluator hơn, hoặc xem bảng điểm bên dưới.
                </div>
              </div>
            </div>
          )}
          <CompareTable axes={axes} bestId={bestId} series={series} />
        </>
      )}

      {picking && (
        <PickRunsDrawer
          initial={runIds}
          runs={list.data}
          onApply={apply}
          onClose={() => setPicking(false)}
        />
      )}
    </div>
  );
}
