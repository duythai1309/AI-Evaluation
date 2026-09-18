import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { StatusPill } from '../components/StatusPill.jsx';
import { ActivityIcon, AlertTriangleIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber, fmtScore, fmtDateTime } from '../utils/format.js';
import OfflineTraceDetail from '../components/OfflineTraceDetail.jsx';
import RunHeatmap from '../components/RunHeatmap.jsx';
import PageHeader from '../components/PageHeader.jsx';

const PASS = 0.75;
const onlineTracePasses = (trace) => {
  if (trace.score == null) return false;
  const scores = Object.values(trace.criteria_scores ?? {}).map(Number).filter(Number.isFinite);
  return scores.length ? scores.every((score) => score >= PASS) : Number(trace.score) >= PASS;
};

const SEGMENTS = [
  { key: 'all', label: 'Tất cả' },
  { key: 'single', label: 'Single-turn' },
  { key: 'multi', label: 'Multi-turn' },
];

// Giải thích theo từng trạng thái khi run chưa có dashboard
const EMPTY_STATE = {
  pending: {
    title: 'Đang chờ đến lượt chạy',
    sub: 'Run đã được xếp hàng. Dashboard và Logs xuất hiện ngay khi bắt đầu chấm.',
  },
  running: {
    title: 'Đang chấm',
    sub: 'Dashboard dựng xong khi toàn bộ trace được chấm điểm.',
  },
  failed: {
    title: 'Lần chạy thất bại trước khi chấm xong',
    sub: 'Không có dữ liệu để dựng dashboard. Kiểm tra judge model và nguồn trace ở phần cấu hình.',
  },
};

const VERDICT_STYLE = {
  'Đạt': 'is-active',
  'Cần sửa': 'is-warn',
  'Không đạt': 'is-error',
};

const compactText = (value, fallback = '—') => {
  if (value == null || value === '') return fallback;
  if (typeof value === 'string') return value;
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
};

const prettyJson = (value) => {
  if (value == null || value === '') return '—';
  if (typeof value !== 'string') return JSON.stringify(value, null, 2);
  try {
    return JSON.stringify(JSON.parse(value), null, 2);
  } catch {
    return value;
  }
};

const parseMaybeJson = (value) => {
  if (typeof value !== 'string') return value;
  const text = value.trim();
  if (!text || !['{', '['].includes(text[0])) return value;
  try {
    return JSON.parse(text);
  } catch {
    return value;
  }
};

const displayValue = (value) => {
  const parsed = parseMaybeJson(value);
  if (parsed && typeof parsed === 'object') {
    return Array.isArray(parsed) ? `${parsed.length} items` : `${Object.keys(parsed).length} fields`;
  }
  return parsed;
};

const flattenJsonRows = (value, base = '', rows = []) => {
  const parsed = parseMaybeJson(value);
  if (parsed == null || typeof parsed !== 'object') {
    rows.push({ path: base || 'value', value: parsed });
    return rows;
  }
  const entries = Array.isArray(parsed) ? parsed.map((v, i) => [String(i), v]) : Object.entries(parsed);
  if (!entries.length) rows.push({ path: base || 'value', value: parsed });
  entries.forEach(([key, child]) => {
    const path = base ? `${base}.${key}` : key;
    const parsedChild = parseMaybeJson(child);
    if (parsedChild && typeof parsedChild === 'object') {
      rows.push({ path, value: displayValue(parsedChild) });
      flattenJsonRows(parsedChild, path, rows);
    } else {
      rows.push({ path, value: parsedChild });
    }
  });
  return rows;
};

const clampStyle = {
  display: '-webkit-box',
  WebkitLineClamp: 4,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  wordBreak: 'break-word',
  whiteSpace: 'pre-wrap',
};

const scorePct = (value) => {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, Math.round(n * 100)));
};

const averageCriteriaScores = (criteriaScores) => {
  if (!criteriaScores || typeof criteriaScores !== 'object' || Array.isArray(criteriaScores)) return null;
  const rawValues = Object.values(criteriaScores);
  if (!rawValues.length) return null;
  const values = rawValues.map((value) => {
    if (value == null || value === '') return 0;
    const score = Number(value);
    return Number.isFinite(score) ? score : 0;
  });
  if (!values.length) return null;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
};

const detailPreStyle = {
  margin: '6px 0 0',
  maxHeight: 220,
  overflow: 'auto',
  whiteSpace: 'pre-wrap',
  wordBreak: 'break-word',
  background: 'var(--base-200)',
  border: '1px solid var(--border)',
  borderRadius: 'var(--radius-btn)',
  padding: 10,
  fontSize: 12,
  lineHeight: 1.55,
};

const detailTableStyle = {
  border: '1px solid var(--border)',
  borderRadius: 'var(--radius-btn)',
  overflow: 'hidden',
  background: 'var(--base-100)',
};

const detailCellStyle = {
  borderTop: '1px solid var(--base-200)',
  padding: '7px 10px',
  verticalAlign: 'top',
  wordBreak: 'break-word',
  whiteSpace: 'pre-wrap',
  fontSize: 12.5,
};

const traceTextStyle = {
  maxWidth: '100%',
  minWidth: 0,
  overflow: 'hidden',
  overflowWrap: 'anywhere',
  wordBreak: 'break-all',
  whiteSpace: 'normal',
  lineHeight: 1.35,
};

function FormattedDetailSection({ title, value }) {
  const parsed = parseMaybeJson(value);
  const isStructured = parsed && typeof parsed === 'object';
  return (
    <section style={{ display: 'grid', gap: 8 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <strong style={{ fontSize: 14 }}>{title}</strong>
        <span style={{ flex: 1 }} />
        <button
          className="icon-button"
          type="button"
          aria-label={`Copy ${title}`}
          onClick={() => navigator.clipboard?.writeText(prettyJson(value))}
          style={{ width: 28, height: 28 }}
        >
          ⧉
        </button>
      </div>
      {isStructured ? (
        <div style={detailTableStyle}>
          <table className="ds-data-table" style={{ tableLayout: 'fixed', minWidth: 0 }}>
            <colgroup>
              <col style={{ width: '36%' }} />
              <col />
            </colgroup>
            <thead>
              <tr>
                <th>Path</th>
                <th>Value</th>
              </tr>
            </thead>
            <tbody>
              {flattenJsonRows(parsed).map((row) => (
                <tr key={`${title}-${row.path}`}>
                  <td className="mono" style={detailCellStyle}>{row.path}</td>
                  <td className="mono" style={{ ...detailCellStyle, color: 'var(--success-fg)' }}>{prettyJson(row.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ background: 'var(--base-200)', border: '1px solid var(--border)', borderRadius: 'var(--radius-btn)', padding: '10px 12px', whiteSpace: 'pre-wrap', wordBreak: 'break-word', lineHeight: 1.55 }}>
          {compactText(value)}
        </div>
      )}
    </section>
  );
}

// Trang chi tiết 1 lần chạy Online Eval — Dashboard (insights, số liệu, vấn đề,
// điểm theo tiêu chí) + Logs (bảng trace production có filter).
export default function OnlineEvalDetail() {
  const { evalId } = useParams();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const q = useApi(() => api.onlineEvalDetail(evalId), [evalId]);
  const d = q.data;
  // Log là dữ liệu chuẩn hoá từ online_eval_traces, không còn nằm trong online_evals.detail.
  const detail = d?.detail ?? null;

  const [tab, setTab] = useState('dashboard');
  const [segment, setSegment] = useState('all');
  const [logSearch, setLogSearch] = useState('');
  const [logVerdict, setLogVerdict] = useState('all');
  const [selectedLog, setSelectedLog] = useState(null);
  const [detailMode, setDetailMode] = useState('formatted');
  const [onlineInsight, setOnlineInsight] = useState(null);
  const [insightLoading, setInsightLoading] = useState(false);
  const [insightError, setInsightError] = useState('');

  const traces = useMemo(() => d?.traces ?? [], [d]);
  const failedTraces = useMemo(() => traces.filter((trace) => !onlineTracePasses(trace)), [traces]);
  const logCounts = useMemo(() => ({ all: traces.length, pass: traces.length - failedTraces.length, fail: failedTraces.length }), [failedTraces.length, traces.length]);
  const evaluatorColumns = useMemo(() => {
    const fromDetail = (detail?.criteria ?? []).map((c) => c?.key).filter(Boolean);
    if (fromDetail.length) return fromDetail;
    const keys = new Set();
    traces.forEach((t) => Object.keys(t.criteria_scores ?? {}).forEach((key) => keys.add(key)));
    return keys.size ? Array.from(keys) : ['judge_score'];
  }, [detail, traces]);
  const segTraces = useMemo(
    () => (segment === 'all' ? traces : traces.filter((t) => t.turn_type === segment)),
    [traces, segment]
  );
  const criterionAverages = useMemo(() => {
    const valuesByCriterion = new Map();
    segTraces.forEach((trace) => {
      Object.entries(trace.criteria_scores ?? {}).forEach(([key, rawValue]) => {
        const value = Number(rawValue);
        if (!Number.isFinite(value)) return;
        const values = valuesByCriterion.get(key) ?? [];
        values.push(value);
        valuesByCriterion.set(key, values);
      });
    });
    return Array.from(valuesByCriterion.entries())
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([key, values]) => ({
        key,
        score: values.reduce((sum, value) => sum + value, 0) / values.length,
        rowCount: values.length,
      }));
  }, [segTraces]);
  // Heatmap xếp metric YẾU NHẤT lên đầu (khác `criterionAverages` xếp theo bảng chữ
  // cái cho danh sách bên trên) — cùng ý đồ với heatmap Offline Eval: tiêu chí đang
  // kéo tụt run phải là hàng đầu tiên người đọc nhìn thấy.
  const heatmapMetrics = useMemo(
    () => criterionAverages.slice().sort((a, b) => a.score - b.score).map((c) => c.key),
    [criterionAverages]
  );
  const segmentAverage = useMemo(() => {
    const scores = segTraces
      .map((trace) => averageCriteriaScores(trace.criteria_scores))
      .filter((score) => score != null);
    if (!scores.length) return null;
    return scores.reduce((sum, score) => sum + score, 0) / scores.length;
  }, [segTraces]);
  const filteredLogs = useMemo(() => {
    let out = traces;
    if (logVerdict === 'pass') out = out.filter(onlineTracePasses);
    if (logVerdict === 'fail') out = out.filter((trace) => !onlineTracePasses(trace));
    if (logSearch) {
      const s = logSearch.toLowerCase();
      out = out.filter((t) =>
        `${t.trace} ${t.session} ${t.user} ${t.topic} ${t.input} ${t.output} ${t.reason}`.toLowerCase().includes(s)
      );
    }
    return out;
  }, [traces, logSearch, logVerdict]);
  const detailSections = useMemo(() => {
    if (!selectedLog) return [];
    return [
      ['output_text', selectedLog.output_text ?? selectedLog.output],
      ['judge_reason', selectedLog.reason],
      ['criteria_reasons', selectedLog.criteria_reasons],
    ];
  }, [selectedLog]);

  const stats = detail?.stats ?? null;
  const insight = detail?.insight ?? null;

  useEffect(() => {
    if (Number(d?.insight_summary?.schema_version || 0) >= 2) {
      setOnlineInsight(d.insight_summary);
      return;
    }
    if (d?.status !== 'done' || failedTraces.length === 0 || onlineInsight || insightLoading || insightError) return;
    setInsightLoading(true);
    api.onlineEvalInsights(evalId).then(setOnlineInsight).catch((error) => setInsightError(error.message)).finally(() => setInsightLoading(false));
  }, [d?.insight_summary, d?.status, evalId, failedTraces.length, insightError, insightLoading, onlineInsight]);
  const segCounts = useMemo(() => {
    const c = { pass: 0, warn: 0, fail: 0 };
    segTraces.forEach((t) => {
      if (t.verdict === 'Đạt') c.pass += 1;
      else if (t.verdict === 'Cần sửa') c.warn += 1;
      else c.fail += 1;
    });
    return c;
  }, [segTraces]);

  if (q.error) {
    return (
      <div className="page-shell ds-page-shell runs-page">
        <p className="form-alert" role="alert">{q.error.message}</p>
        <Link className="secondary-button" to={`${BASE}/production/evals`}>← Về danh sách Online Eval</Link>
      </div>
    );
  }

  // Ô meta: bỏ hẳn ô rỗng thay vì in "—". API trả detail=null với run chưa chấm
  // xong, nên trước đây 5 ô cứng gần như luôn là một hàng dấu gạch ngang.
  const metaCells = [
    { label: 'Nguồn', value: d?.source },
    {
      // Run đang chờ thì chưa chạy — gọi "Bắt đầu" sẽ ngược với chính nhãn
      // trạng thái "đang chờ" ngay bên cạnh.
      label: d?.status === 'pending' ? 'Xếp hàng' : 'Bắt đầu',
      value: d?.started_at ? fmtDateTime(d.started_at) : null,
      mono: true,
    },
    { label: 'Môi trường', value: detail?.meta?.environment },
    { label: 'Judge model', value: detail?.meta?.model },
    { label: 'Điểm TB', value: d?.avg_score != null ? fmtScore(d.avg_score) : null, mono: true },
    { label: 'Traces', value: traces.length ? fmtNumber(traces.length) : detail?.meta?.cases, mono: true },
  ].filter((c) => c.value != null && c.value !== '' && c.value !== '—');

  return (
    <div className="page-shell ds-page-shell evaluator-detail runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Production' }, { label: 'Online Eval', to: `${BASE}/production/evals` }]}
        title={d?.name ?? '…'}
        meta={d && <StatusPill status={d.status} progress={d.progress} />}
        subtitle="Dashboard để đọc tín hiệu của lần chạy; Logs để truy vết từng case production."
      />

      {/* Dải meta — chỉ render ô có dữ liệu thật. Trước đây in cứng 5 ô kèm emoji
          (📦 🤖 ◎ ⚠) mà detail.meta luôn null, nên gần như luôn là một hàng dấu
          gạch ngang: không nói được gì, lại làm người đọc tưởng dữ liệu bị lỗi.
          Nhãn viết chữ thay cho emoji — emoji hiện khác nhau tuỳ hệ điều hành,
          riêng ⚠ còn mang nghĩa cảnh báo trong khi nó chỉ đếm số trace. */}
      {metaCells.length > 0 && (
      <div className="run-meta-bar">
        {metaCells.length > 0 && (
          <dl className="run-meta-cells">
            {metaCells.map((c) => (
              <div className="run-meta-cell" key={c.label}>
                <dt>{c.label}</dt>
                <dd className={c.mono ? 'mono' : undefined}>{c.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
      )}

      <div className="modal-tabs" style={{ padding: 0 }}>
        <button className={tab === 'dashboard' ? 'is-active' : ''} type="button" onClick={() => setTab('dashboard')}>
          Dashboard
        </button>
        <button className={tab === 'logs' ? 'is-active' : ''} type="button" onClick={() => setTab('logs')}>
          Logs {traces.length || ''}
        </button>
        <button className={tab === 'insights' ? 'is-active' : ''} type="button" onClick={() => setTab('insights')}>Insights</button>
      </div>

      {/* Trạng thái rỗng: trước là một câu trần nằm lệch góc panel trống lớn,
          không cho biết phải làm gì tiếp. Dùng mẫu .ds-state (icon + tiêu đề +
          giải thích) như trạng thái rỗng của các bảng khác. */}
      {tab === 'dashboard' && !detail && !q.loading && (
        <section className="workspace-panel">
          <div className="ds-state">
            {d?.status === 'running' ? (
              <span className="ds-state-spinner" />
            ) : d?.status === 'failed' ? (
              <AlertTriangleIcon size={26} />
            ) : (
              <ActivityIcon size={26} />
            )}
            <p className="ds-state-title">{EMPTY_STATE[d?.status]?.title ?? 'Chưa có dashboard chi tiết'}</p>
            <p className="ds-state-sub">
              {EMPTY_STATE[d?.status]?.sub ??
                'Lần chạy này không trả về dữ liệu chấm điểm nên chưa dựng được dashboard.'}
              {d?.status === 'running' && d?.progress != null && ` Hiện ở ${d.progress}%.`}
            </p>
            {d?.status === 'failed' && (
              <Link className="secondary-button" to={`${BASE}/production/setup`}>
                Kiểm tra cấu hình Online Eval
              </Link>
            )}
          </div>
        </section>
      )}

      {tab === 'dashboard' && detail && (
        <>
          {/* AI Insights */}
          {failedTraces.length > 0 && <section className="run-insight-hero is-risk">
            <div className="insight-main">
              <p className="run-insight-eyebrow">AI INSIGHTS · KẾT LUẬN RUN</p>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <h2 style={{ margin: 0 }}>{onlineInsight?.headline || (insightLoading ? 'Đang tổng hợp reasoning từ Langfuse traces…' : insight?.headline)}</h2>
              </div>
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.65, color: 'var(--muted-foreground)' }}>{onlineInsight?.narrative || insightError || insight?.narrative}</p>
            </div>
            <div className="run-insight-score"><strong>{Math.round(logCounts.pass * 100 / Math.max(traces.length, 1))}%</strong><span>Tỷ lệ đạt</span><div><i style={{width:`${logCounts.pass * 100 / Math.max(traces.length,1)}%`}} /></div><small>{logCounts.pass}/{traces.length} đạt</small></div>
          </section>}

          {/* Số liệu run */}
          <section className="workspace-panel">
            <div className="panel-toolbar ds-panel-toolbar">
              <div>
                <h2>Số liệu run</h2>
                <p>
                  {d?.id} · {detail?.meta?.judge} · {detail?.meta?.window}
                </p>
              </div>
              <div className="seg-toggle">
                {SEGMENTS.map((s) => (
                  <button
                    className={segment === s.key ? 'is-active' : ''}
                    key={s.key}
                    type="button"
                    onClick={() => setSegment(s.key)}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="panel-body">
              <div className="upload-stats">
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Điểm trung bình</p>
                  <p className="upload-stat-value mono">{segmentAverage == null ? '—' : fmtScore(segmentAverage)}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>
                    trung bình {segTraces.filter((trace) => averageCriteriaScores(trace.criteria_scores) != null).length} row có điểm · ngưỡng đạt 0.75
                  </p>
                </div>
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Cần ưu tiên</p>
                  <p className="upload-stat-value mono">{segment === 'all' ? stats?.priority : segCounts.warn}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>≥ 2 tiêu chí dưới 0.50</p>
                </div>
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Tổng case</p>
                  <p className="upload-stat-value mono">
                    {segment === 'all' ? fmtNumber(stats?.total) : segTraces.length}
                  </p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>đã chấm trong run</p>
                </div>
              </div>
              {stats && segment === 'all' ? (
                <>
                  <div className="run-score-bar">
                    <span style={{ flex: stats.pass, background: 'var(--success)' }} />
                    <span style={{ flex: stats.fail, background: 'var(--warning)' }} />
                    <span style={{ flex: stats.priority, background: 'var(--error)' }} />
                    <span style={{ flex: Math.max(stats.total - stats.pass - stats.fail - stats.priority, 0), background: 'var(--base-200)' }} />
                  </div>
                  <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                    🟢 Đạt {stats.pass} · 🟤 Không đạt {stats.fail} · 🔴 Cần ưu tiên {stats.priority} · ≥ 2 tiêu chí dưới 0.50
                  </p>
                </>
              ) : (
                <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                  🟢 Đạt {segCounts.pass} · 🟡 Cần sửa {segCounts.warn} · 🔴 Không đạt {segCounts.fail} · trong {segTraces.length} trace mẫu
                </p>
              )}
            </div>
          </section>

          <OnlineIssues insight={onlineInsight} insightError={insightError} insightLoading={insightLoading} onOpenTrace={setSelectedLog} traces={traces} />

          {/* Điểm theo tiêu chí */}
          <section className="workspace-panel">
            <div className="panel-toolbar ds-panel-toolbar">
              <div>
                <h2>Điểm theo tiêu chí <span className="chip">{criterionAverages.length}</span></h2>
                <p>trung bình cộng các row có điểm · thang 0-1 · ngưỡng đạt 0.75</p>
              </div>
            </div>
            <div className="criteria-grid">
              {criterionAverages.map((c) => (
                  <div className="criteria-item" key={c.key}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className="mono" style={{ fontWeight: 700, fontSize: 13.5 }}>{c.key}</span>
                      <span className="spacer" style={{ flex: 1 }} />
                      <div className="criteria-bar">
                        <span
                          style={{
                            width: `${c.score * 100}%`,
                            background: c.score >= 0.75 ? 'var(--success)' : 'var(--warning)',
                          }}
                        />
                      </div>
                      <span className="mono" style={{ fontWeight: 700 }}>{fmtScore(c.score)}</span>
                    </div>
                    <p className="muted" style={{ margin: '6px 0 0', fontSize: 12.5 }}>
                      {fmtNumber(c.rowCount)} row có kết quả chấm cho tiêu chí này
                    </p>
                  </div>
                ))}
              {criterionAverages.length === 0 && (
                <p className="muted" style={{ margin: 0 }}>Chưa có row nào chứa điểm theo tiêu chí.</p>
              )}
            </div>
          </section>

          {/* Chạy trên `segTraces` chứ không phải `traces`: heatmap phải theo đúng
              bộ lọc Tất cả / Single-turn / Multi-turn như mọi khối khác của tab này,
              nếu không thì đổi segment mà heatmap đứng yên là mâu thuẫn thấy được. */}
          <RunHeatmap
            cellTitle={(trace, i, metric, value) => {
              const head = `Trace #${i + 1}${trace.trace ? ` · ${trace.trace}` : ''}`;
              const input = trace.input ? `\n${String(trace.input).slice(0, 160)}` : '';
              return `${head}${input}\n${metric}: ${value == null ? 'judge lỗi/timeout' : value.toFixed(2)}`;
            }}
            description="Mỗi cột là 1 trace theo đúng thứ tự trong run · mỗi ô là điểm evaluator đó chấm trace đó · bấm ô để mở trace."
            heading="Heatmap điểm theo trace"
            metrics={heatmapMetrics}
            onOpenRow={setSelectedLog}
            rows={segTraces}
          />
        </>
      )}

      {tab === 'logs' && d && (
        <section className="workspace-panel">
          <div className="panel-toolbar ds-panel-toolbar" style={{ flexWrap: 'wrap', gap: 10 }}>
            <label className="field-stack" style={{ flex: 1, minWidth: 240 }}>
              <span className="field-label">Tìm theo trace, session, người dùng hoặc chủ đề</span>
              <input
                className="ds-input"
                placeholder="Tìm theo trace, session, người dùng hoặc chủ đề"
                value={logSearch}
                onChange={(e) => setLogSearch(e.target.value)}
              />
            </label>
          </div>
          <div className="offline-log-filters"><div className="offline-log-filter-group">{[['all','All',logCounts.all],['pass','Pass',logCounts.pass],['fail','Fail',logCounts.fail]].map(([value,label,count]) => <button aria-pressed={logVerdict === value} className={`offline-log-filter ${logVerdict === value ? 'is-active' : ''} is-${value}`} key={value} type="button" onClick={() => setLogVerdict(value)}>{label} <span>{count}</span></button>)}</div><span className="offline-logs-showing">Showing {filteredLogs.length}/{traces.length} traces</span></div>
          <div className="table-shell ds-table-frame" style={{ overflowX: 'auto' }}>
            <table className="ds-data-table" style={{ tableLayout: 'fixed', minWidth: Math.max(1080, 930 + evaluatorColumns.length * 132) }}>
              <colgroup>
                <col style={{ width: 44 }} />
                <col style={{ width: '21%' }} />
                <col style={{ width: '25%' }} />
                {evaluatorColumns.map((key) => (
                  <col key={key} style={{ width: 132 }} />
                ))}
                <col style={{ width: 96 }} />
                <col style={{ width: 110 }} />
                <col />
              </colgroup>
              <thead>
                <tr>
                  <th className="mono">#</th>
                  <th>Input</th>
                  <th>Output</th>
                  {evaluatorColumns.map((key) => (
                    <th className="mono" key={key}>{key}</th>
                  ))}
                  <th className="mono">Score</th>
                  <th>Verdict</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {filteredLogs.map((t, i) => {
                  const rowScore = averageCriteriaScores(t.criteria_scores);
                  // Một lần bấm là mở chi tiết, giống bảng Logs của Offline Eval và
                  // mọi bảng bấm được khác trong app. Nhấp ĐÚP không để lại dấu hiệu
                  // nào cho biết hàng bấm được, nên thao tác xem chi tiết coi như ẩn.
                  // Hàng không có phần tử bấm được nào bên trong nên không cần chặn
                  // nổi bọt sự kiện.
                  return (
                    <tr
                      key={t.trace ?? i}
                      className="offline-log-row"
                      data-clickable="true"
                      style={{ verticalAlign: 'top' }}
                      title="Xem chi tiết trace"
                      tabIndex={0}
                      onClick={() => setSelectedLog(t)}
                      onKeyDown={(event) => event.key === 'Enter' && setSelectedLog(t)}
                    >
                      <td className="muted mono">{i + 1}</td>
                      <td>
                        <div style={clampStyle}>{compactText(t.input)}</div>
                        <div className="muted mono" style={{ ...traceTextStyle, fontSize: 11.5, marginTop: 6 }}>{t.trace}</div>
                      </td>
                      <td className="muted">
                        <div style={clampStyle}>{compactText(t.output_text ?? t.output)}</div>
                      </td>
                      {evaluatorColumns.map((key) => {
                        const value = t.criteria_scores?.[key] ?? (key === 'judge_score' ? (t.judge ?? t.score) : null);
                        const pct = scorePct(value);
                        return (
                          <td key={key}>
                            {value == null ? (
                              <span className="muted mono">—</span>
                            ) : (
                              <div style={{ display: 'grid', gap: 6 }}>
                                <span className="mono" style={{ fontSize: 12, fontWeight: 700 }}>{fmtScore(value)}</span>
                                <div className="criteria-bar" style={{ width: 70 }}>
                                  <span style={{ width: `${pct}%`, background: pct >= 75 ? 'var(--success)' : 'var(--error)' }} />
                                </div>
                                <span className="mono" style={{ fontSize: 12, color: pct >= 75 ? 'var(--success-fg)' : 'var(--error)' }}>{pct}%</span>
                              </div>
                            )}
                          </td>
                        );
                      })}
                      <td className="mono">
                        {rowScore == null ? (
                          <span className="muted">—</span>
                        ) : (
                          <>
                            <span style={{ fontWeight: 700 }}>{fmtScore(rowScore)}</span>
                            <span className="muted" style={{ fontSize: 11 }}> /0.75</span>
                          </>
                        )}
                      </td>
                      <td>
                        <span className={`status-toggle ${VERDICT_STYLE[t.verdict] ?? ''}`}>{t.verdict}</span>
                      </td>
                      <td className="muted">
                        <div style={{ ...clampStyle, fontSize: 13, lineHeight: 1.5 }}>
                          {compactText(t.reason || (t.verdict === 'Đạt' ? 'Câu trả lời đạt ngưỡng đánh giá.' : 'Câu trả lời chưa đạt ngưỡng đánh giá.'))}
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {filteredLogs.length === 0 && (
                  <tr>
                    <td className="muted" colSpan={6 + evaluatorColumns.length}>Không có trace nào khớp bộ lọc.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {tab === 'insights' && <OnlineInsights insight={onlineInsight} insightError={insightError} insightLoading={insightLoading} onOpenTrace={setSelectedLog} traces={traces} />}
      {false && selectedLog && (
        <aside
          aria-label="Chi tiết log"
          aria-modal="false"
          role="dialog"
          style={{
            position: 'fixed',
            top: 0,
            right: 0,
            width: 'min(560px, 96vw)',
            height: '100dvh',
            zIndex: 80,
            background: 'var(--base-100)',
            borderLeft: 0,
            boxShadow: 'var(--shadow-xl)',
            display: 'flex',
            flexDirection: 'column',
          }}
        >
          <div
            style={{
              borderBottom: '1px solid var(--border)',
              padding: '14px 18px',
              display: 'flex',
              alignItems: 'flex-start',
              gap: 12,
            }}
          >
            <div style={{ minWidth: 0 }}>
              <p className="eval-back-link" style={{ margin: 0 }}>LOG DETAIL</p>
              <h2 style={{ margin: '4px 0 0', fontSize: 17 }}>Trace {selectedLog.trace}</h2>
              <p className="muted mono" style={{ margin: '4px 0 0', fontSize: 12 }}>
                {selectedLog.session} · {selectedLog.time} · {selectedLog.ttlt}
              </p>
            </div>
            <span style={{ flex: 1 }} />
            <button className="icon-button" type="button" aria-label="Đóng" onClick={() => setSelectedLog(null)}>
              ✕
            </button>
          </div>

          <div style={{ borderBottom: '1px solid var(--border)', padding: '8px 18px', background: 'var(--base-200)' }}>
            <div style={{ display: 'inline-flex', border: '1px solid var(--border)', borderRadius: 'var(--radius-btn)', overflow: 'hidden', background: 'var(--base-200)' }}>
              {['formatted', 'json'].map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setDetailMode(mode)}
                  style={{
                    border: 0,
                    padding: '6px 10px',
                    fontWeight: 700,
                    background: detailMode === mode ? 'var(--base-100)' : 'transparent',
                    color: detailMode === mode ? 'var(--base-content)' : 'var(--muted-foreground)',
                    cursor: 'pointer',
                  }}
                >
                  {mode === 'formatted' ? 'Formatted' : 'JSON'}
                </button>
              ))}
            </div>
          </div>

          <div style={{ overflowY: 'auto', padding: 18, display: 'grid', gap: 16 }}>
            {detailMode === 'formatted' ? (
              detailSections.map(([title, value]) => (
                <FormattedDetailSection key={title} title={title} value={value} />
              ))
            ) : detailSections.map(([title, value]) => (
              <section key={title} style={{ display: 'grid', gap: 6 }}>
                <strong style={{ fontSize: 13 }}>{title}</strong>
                <pre className="mono" style={detailPreStyle}>{prettyJson(value)}</pre>
              </section>
            ))}
            {false && [
              ['Câu hỏi người dùng', selectedLog.input],
              ['Câu trả lời của chat', selectedLog.output],
              ['Lý do judge', selectedLog.reason || (selectedLog.verdict === 'Đạt' ? 'Câu trả lời đạt ngưỡng đánh giá.' : 'Câu trả lời chưa đạt ngưỡng đánh giá.')],
              ['Điểm & kết luận', {
                verdict: selectedLog.verdict,
                score: selectedLog.score,
                judge: selectedLog.judge,
                criteria_scores: selectedLog.criteria_scores,
                worst_criterion: selectedLog.worst_criterion,
                worst_pct: selectedLog.worst_pct,
              }],
              ['Full row JSON', selectedLog],
            ].map(([title, value]) => (
              <section key={title} style={{ display: 'grid', gap: 6 }}>
                <strong style={{ fontSize: 13 }}>{title}</strong>
                <pre className="mono" style={detailPreStyle}>{prettyJson(value)}</pre>
              </section>
            ))}
          </div>
        </aside>
      )}
      {selectedLog && <OfflineTraceDetail row={{
        ...selectedLog,
        index: Math.max(0, traces.indexOf(selectedLog)),
        row_id: selectedLog.trace,
        output: selectedLog.output_text ?? selectedLog.output,
        score: averageCriteriaScores(selectedLog.criteria_scores),
        verdict: onlineTracePasses(selectedLog) ? 'pass' : 'fail',
      }} showGolden={false} onClose={() => setSelectedLog(null)} />}
    </div>
  );
}

function OnlineInsights({ insight, insightError, insightLoading, onOpenTrace, traces }) {
  if (insightLoading) return <section className="workspace-panel"><div className="run-insights-state"><span className="run-insights-spinner" /><h2>Đang tổng hợp Online Insights</h2><p>LLM đang nhóm reasoning từ các Langfuse trace đã lưu trong database.</p></div></section>;
  if (insightError) return <section className="workspace-panel"><div className="run-insights-state is-error"><h2>Chưa tạo được Insights</h2><p>{insightError}</p></div></section>;
  if (!insight?.findings?.length) return <section className="workspace-panel"><div className="run-insights-state"><h2>Không có trace fail</h2><p>Run này không cần tạo AI Insights.</p></div></section>;
  const byId = new Map(traces.map((trace) => [String(trace.trace), trace]));
  return <section className="workspace-panel"><div className="panel-toolbar ds-panel-toolbar"><div><h2>AI Insights</h2><p>Reason tổng hợp và đề xuất từ Langfuse traces đã lưu DB · {insight.model}</p></div></div><div className="run-findings">{insight.findings.map((finding,index) => {
    const rows = (finding.trace_ids || []).map((id) => byId.get(String(id))).filter(Boolean);
    return <article className={`run-finding ${finding.severity === 'critical' ? 'is-critical' : 'is-warning'}`} key={`${finding.title}-${index}`}><div className="run-finding-top"><span>{index+1}</span><b>{finding.severity === 'critical' ? 'Nghiêm trọng' : 'Cần cải thiện'}</b>{(finding.metrics || []).map((metric) => <code key={metric}>{metric}</code>)}<small>{finding.trace_ids?.length || 0} trace</small></div><h3>{finding.title}</h3><div className="run-finding-evidence"><strong>Reason tổng hợp</strong><p className="run-finding-summary">{finding.summary}</p>{finding.evidence?.length > 0 && <details><summary>Các biểu hiện lỗi tiêu biểu ({finding.evidence.length})</summary>{finding.evidence.map((item,i)=><p key={i}>{item}</p>)}</details>}<strong>Trace tiêu biểu</strong><div className="run-trace-chip-grid">{rows.map((row)=><button key={row.trace} type="button" title={row.reason || 'Mở trace'} onClick={()=>onOpenTrace(row)}>{row.trace}</button>)}</div></div><div className="online-insight-fix"><strong>Đề xuất</strong><p>{finding.recommendation}</p></div></article>;
  })}</div></section>;
}

function OnlineIssues({ insight, insightError, insightLoading, onOpenTrace, traces }) {
  if (!traces.some((trace) => !onlineTracePasses(trace))) return null;
  const findings = insight?.findings ?? [];
  const byId = new Map(traces.map((trace) => [String(trace.trace), trace]));
  return <section className="workspace-panel run-issues-panel"><div className="panel-toolbar ds-panel-toolbar"><div><h2>Vấn đề & cách xử lý <span className="chip">{findings.length}</span></h2><p>Bấm vào một vấn đề để xem reason tổng hợp, bằng chứng Langfuse và hành động đề xuất.</p></div></div>
    {insightLoading && <div className="run-issues-status"><span className="run-insights-spinner" /> Đang nhóm các reason thành vấn đề chính…</div>}
    {insightError && <div className="run-issues-status is-error">{insightError}</div>}
    {!insightLoading && findings.length > 0 && <div className="run-issue-list">{findings.map((finding,index)=>{
      const rows=(finding.trace_ids||[]).map((id)=>byId.get(String(id))).filter(Boolean);const critical=finding.severity==='critical';
      return <details className={`run-issue-row ${critical?'is-critical':'is-warning'}`} key={`${finding.title}-${index}`}><summary className="run-issue-head"><span className="run-issue-rank">{index+1}</span><span className="run-issue-title">{finding.title}</span><span className="run-issue-count">{finding.trace_ids?.length||0} trace</span><span className="run-issue-chevron">⌄</span></summary><div className="run-issue-detail"><div className="run-issue-meta"><span>{critical?'Nghiêm trọng':'Cần cải thiện'}</span>{(finding.metrics||[]).map((metric)=><code key={metric}>{metric}</code>)}</div><section className="run-issue-block"><strong>Reason tổng hợp</strong><p>{finding.summary}</p></section>{finding.evidence?.length>0&&<section className="run-issue-block"><strong>Dạng lỗi & bằng chứng tiêu biểu</strong><div className="run-issue-evidence">{finding.evidence.map((item,i)=><div key={i}><span>{i+1}</span><p>{item}</p></div>)}</div></section>}<section className="run-issue-block"><strong>{finding.trace_ids?.length||0} trace Langfuse bị ảnh hưởng — bấm để mở log</strong><div className="run-trace-chip-grid">{rows.map((row)=><button key={row.trace} type="button" title={row.reason||'Mở trace'} onClick={()=>onOpenTrace(row)}>{row.trace}</button>)}</div></section><section className="run-issue-fix"><span>Fix</span><p>{finding.recommendation||'Rà soát các trace bị ảnh hưởng và xử lý nguyên nhân chung.'}</p></section></div></details>;
    })}</div>}
  </section>;
}
