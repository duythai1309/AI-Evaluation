import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { StatusPill, ScoreCell } from '../components/StatusPill.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtNumber, fmtScore } from '../utils/format.js';
import OfflineTraceDetail from '../components/OfflineTraceDetail.jsx';
import {
  PASS,
  SEVERE,
  VERDICT_LABELS,
  hasErrorCell,
  metricStatsOf,
  rowVerdict,
  scoresOf,
} from '../utils/runVerdict.js';
import RunHeatmap from '../components/RunHeatmap.jsx';
import PageHeader from '../components/PageHeader.jsx';

const scorePct = (value) => {
  const n = Number(value);
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(100, Math.round(n * 100)));
};

// --- Đọc reasoning của judge -------------------------------------------------
// Judge trả markdown-lite: '## <Trục>: ...', **đậm**, `code`, và các bước đánh số
// viết liền một mạch. Dự án chỉ có react/react-dom/react-router — không kéo thêm
// thư viện markdown ~40KB cho đúng ba cú pháp này.

// Bản phẳng cho ô bảng: bỏ ký hiệu markdown, gộp khoảng trắng.
const flattenReason = (s) =>
  String(s ?? '')
    .replace(/##\s*/g, ' · ')
    .replace(/\*\*/g, '')
    .replace(/`/g, '')
    .replace(/\s+/g, ' ')
    .trim();

// '## A: ... ## B: ...' -> [{title, body}]. Không có '##' thì trả về một khối.
function splitSections(text) {
  const raw = String(text ?? '').trim();
  if (!raw) return [];
  const parts = raw.split(/##\s+/).map((s) => s.trim()).filter(Boolean);
  if (parts.length <= 1) return [{ title: null, body: raw }];
  return parts.map((part) => {
    const m = part.match(/^([^:\n]{1,60}):\s*([\s\S]*)$/);
    return m ? { title: m[1].trim(), body: m[2].trim() } : { title: null, body: part };
  });
}

// Judge viết '1. **X:** ... 2. **Y:** ...' liền một dòng — tách ra để đọc được.
const splitSteps = (body) =>
  String(body)
    .replace(/\s(\d{1,2})\.\s+(?=\*\*)/g, '\n$1. ')
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);

// **đậm** và `code` -> node React.
function renderInline(text) {
  const out = [];
  const re = /\*\*(.+?)\*\*|`([^`]+)`/g;
  let last = 0;
  let m;
  let key = 0;
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1] != null) out.push(<strong key={key++}>{m[1]}</strong>);
    else out.push(<code className="mono" key={key++} style={{ fontSize: '0.92em' }}>{m[2]}</code>);
    last = re.lastIndex;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// Judge crash (tool_calls rỗng, hết quota…) khác hẳn "chấm xong và trượt", nhưng
// backend trả cả hai về cùng một dòng kết quả. Nhận diện để UI không tô đỏ như nhau.
const isJudgeError = (r) => r.judge == null && /^judge (lỗi|không|trả)/i.test(String(r.reason ?? ''));

// Cắt 2 dòng trong bảng — nội dung đầy đủ xem ở modal chi tiết.
// PHẢI bọc trong <div>: `display:-webkit-box` (bắt buộc để -webkit-line-clamp chạy)
// đặt thẳng lên <td> sẽ lấy mất tư cách table-cell của ô, làm toàn bộ cột lệch
// một nấc so với header.
const clamp2 = {
  display: '-webkit-box',
  WebkitLineClamp: 2,
  WebkitBoxOrient: 'vertical',
  overflow: 'hidden',
  // Bắt buộc: design-system có rule toàn cục `th,td{white-space:nowrap}` và <div>
  // con kế thừa nó — thiếu dòng này thì chữ không xuống dòng, clamp 2 dòng vô
  // nghĩa và ô bị cắt cụt giữa từ ở đúng một dòng.
  whiteSpace: 'normal',
  wordBreak: 'break-word',
  lineHeight: 1.45,
};

const Clamp = ({ children, style }) => <div style={{ ...clamp2, ...style }}>{children}</div>;

// Trang chi tiết 1 run — Overall (số liệu) + Logs (kết quả từng row); poll khi đang chạy.
export default function RunDetail() {
  const { runId } = useParams();
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const q = useApi(() => api.runDetail(runId), [runId]);
  const d = q.data;
  const [tab, setTab] = useState('overall');
  const [detail, setDetail] = useState(null); // row đang mở modal chi tiết
  // Bảng Logs trước đây render TOÀN BỘ results: run vài nghìn dòng là dựng
  // vài nghìn <tr> một lượt và treo trình duyệt. Cắt theo trang như bảng khác.
  const [logPage, setLogPage] = useState(0);
  const [logPerPage, setLogPerPage] = useState(25);
  const [logVerdict, setLogVerdict] = useState('all');
  const [runInsight, setRunInsight] = useState(null);
  const [insightLoading, setInsightLoading] = useState(false);
  const [insightError, setInsightError] = useState('');
  const [retrying, setRetrying] = useState(false);
  const [reportBusy, setReportBusy] = useState(null); // 'view' | 'download'

  const active = d?.status === 'running' || d?.status === 'queued';
  const reportReady = d?.status === 'done' || d?.status === 'failed';
  useEffect(() => {
    if (!active) return;
    const t = setInterval(q.reload, 2000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, runId]);

  useEffect(() => {
    const applyAssistantResult = (event) => {
      const result = event.detail || {};
      if (result.run_id !== runId) return;
      if (result.operation === 'delete_offline_run') {
        navigate(`${BASE}/runs`);
        return;
      }
      if (result.operation === 'generate_offline_run_insights') {
        setRunInsight(null);
        setInsightError('');
      }
      q.reload();
    };
    window.addEventListener('assistant:offline-run-result', applyAssistantResult);
    return () => window.removeEventListener('assistant:offline-run-result', applyAssistantResult);
  }, [BASE, navigate, q.reload, runId]);

  // Toast khi run đang theo dõi chuyển sang hoàn tất / thất bại
  const [notifiedStatus, setNotifiedStatus] = useState(null);
  useEffect(() => {
    if (!d?.status || d.status === notifiedStatus) return;
    if (notifiedStatus && (d.status === 'done' || d.status === 'failed')) {
      if (d.status === 'done') {
        toast.success(`Run "${d.name ?? runId}" hoàn tất — ${d.pass_count ?? 0}/${d.rows_total ?? 0} pass`);
      } else {
        toast.error(`Run "${d.name ?? runId}" thất bại${d.error ? `: ${d.error}` : ''}`);
      }
    }
    setNotifiedStatus(d.status);
  }, [d?.status, d, notifiedStatus, runId]);

  const results = useMemo(() => d?.results ?? [], [d]);
  const evaluatorColumns = useMemo(() => {
    const keys = new Set();
    results.forEach((r) => Object.keys(r.criteria_scores ?? {}).forEach((key) => keys.add(key)));
    return Array.from(keys);
  }, [results]);
  const verdicts = useMemo(() => new Map(results.map((r) => [r.index, rowVerdict(r)])), [results]);
  const failed = useMemo(() => results.filter((r) => verdicts.get(r.index) !== 'pass'), [results, verdicts]);
  const allPassCount = results.length - failed.length;
  // Ô lỗi (điểm null do timeout/rớt kết nối lúc gọi judge) — khác với "failed":
  // một trace vẫn có thể fail hợp lệ (điểm thấp thật) mà không có ô nào lỗi mạng.
  const errorRows = useMemo(() => results.filter(hasErrorCell), [results]);
  const severeCount = useMemo(
    () => results.filter((row) => scoresOf(row).some((value) => value < SEVERE)).length,
    [results]
  );
  const metricStats = useMemo(() => metricStatsOf(results), [results]);
  const logCounts = useMemo(() => ({
    all: results.length,
    pass: results.filter((r) => verdicts.get(r.index) === 'pass').length,
    warn: results.filter((r) => verdicts.get(r.index) === 'warn').length,
    fail: results.filter((r) => verdicts.get(r.index) === 'fail').length,
  }), [results, verdicts]);
  const filteredLogs = useMemo(
    () => (logVerdict === 'all' ? results : results.filter((r) => verdicts.get(r.index) === logVerdict)),
    [results, logVerdict, verdicts]
  );
  const logPageCount = Math.max(1, Math.ceil(filteredLogs.length / logPerPage));
  const logSafePage = Math.min(logPage, logPageCount - 1);
  const pagedResults = useMemo(
    () => filteredLogs.slice(logSafePage * logPerPage, (logSafePage + 1) * logPerPage),
    [filteredLogs, logSafePage, logPerPage]
  );
  const passPct = results.length ? Math.round((allPassCount / results.length) * 100) : 0;

  useEffect(() => {
    if (Number(d?.insight_summary?.schema_version || 0) >= 2) {
      setRunInsight(d.insight_summary);
      return;
    }
    if (d?.status !== 'done' || failed.length === 0 || runInsight || insightLoading || insightError) return;
    setInsightLoading(true);
    api.runInsights(runId)
      .then(setRunInsight)
      .catch((error) => setInsightError(error.message))
      .finally(() => setInsightLoading(false));
  }, [d?.insight_summary, d?.status, failed.length, insightError, insightLoading, runId, runInsight]);

  async function retryFailed() {
    setRetrying(true);
    try {
      const res = await api.retryFailedRun(runId);
      toast.success(`Đang chấm lại ${res.retrying} ô lỗi…`);
      q.reload();
    } catch (error) {
      toast.error(error.message);
    } finally {
      setRetrying(false);
    }
  }

  // Báo cáo phải đi qua fetch có Bearer token rồi mới dựng blob — <a href> thẳng
  // tới endpoint sẽ nhận 401 vì access token nằm trong RAM, không phải cookie.
  async function withReportBlob(kind, params, use, onError) {
    if (reportBusy) return;
    setReportBusy(kind);
    try {
      const { blob, filename } = await api.runReportFile(runId, params);
      const url = URL.createObjectURL(blob);
      use(url, filename);
      // Giữ URL đủ lâu cho tab mới đọc xong rồi mới thu hồi.
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (error) {
      onError?.();
      toast.error(`Không mở được báo cáo: ${error.message}`);
    } finally {
      setReportBusy(null);
    }
  }

  function openReport() {
    // Mở tab NGAY trong user gesture; nếu đợi fetch xong mới open thì popup blocker chặn.
    const win = window.open('', '_blank');
    if (win) win.document.write('<!doctype html><meta charset="utf-8"><title>Đang tải báo cáo…</title>');
    withReportBlob(
      'view',
      {},
      (url) => {
        if (win) win.location.replace(url);
        else toast.error('Trình duyệt đã chặn tab mới — hãy cho phép popup cho trang này.');
      },
      () => win?.close()
    );
  }

  function downloadReport() {
    withReportBlob('download', { download: 1 }, (url, filename) => {
      const a = document.createElement('a');
      a.href = url;
      a.download = filename || `report-${runId}.html`;
      a.click();
    });
  }

  if (q.error) {
    return (
      <div className="page-shell ds-page-shell runs-page">
        <p className="form-alert" role="alert">{q.error.message}</p>
        <Link className="secondary-button" to={`${BASE}/runs`}>← Về danh sách Offline Eval</Link>
      </div>
    );
  }

  return (
    <div className="page-shell ds-page-shell evaluator-detail run-detail-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval', to: `${BASE}/runs` }]}
        title={`Run #${runId} · ${d?.name ?? '…'}`}
        meta={d && <StatusPill status={d.status} />}
        description={`📦 ${d?.dataset ?? '—'} · ⚖ ${d?.evaluator_set ?? '—'}`}
        actions={
          <>
            <button
              className="secondary-button"
              title="Mở bảng radar so sánh, run này đã được chọn sẵn"
              type="button"
              onClick={() => navigate(`${BASE}/runs/compare?runs=${runId}&pick=1`)}
            >
              So sánh với run khác
            </button>
            {!active && errorRows.length > 0 && (
              <button
                className="secondary-button"
                disabled={retrying}
                title={`${errorRows.length} trace có ít nhất 1 tiêu chí bị lỗi mạng/timeout lúc chấm`}
                type="button"
                onClick={retryFailed}
              >
                {retrying ? 'Đang gửi lại…' : `↻ Chạy lại ${errorRows.length} ô lỗi`}
              </button>
            )}
            {/* Báo cáo lấy dữ liệu ĐÃ LƯU của run — chỉ hiện khi run dừng hẳn, vì
                endpoint từ chối run đang chạy (số liệu còn thay đổi từng giây). */}
            {reportReady && (
              <>
                <button
                  className="secondary-button"
                  disabled={!!reportBusy}
                  onClick={openReport}
                  title="Mở báo cáo Overall + Logs + Insight trong tab mới"
                  type="button"
                >
                  {reportBusy === 'view' ? 'Đang tải…' : '📄 Xem báo cáo'}
                </button>
                <button
                  className="primary-button"
                  disabled={!!reportBusy}
                  onClick={downloadReport}
                  title="Tải file .html về máy — mở offline vẫn đầy đủ"
                  type="button"
                >
                  {reportBusy === 'download' ? 'Đang tải…' : '⬇ Tải HTML'}
                </button>
              </>
            )}
          </>
        }
      />

      {/* Tabs */}
      <div className="run-tabs-row">
        <div className="modal-tabs" style={{ padding: 0 }}>
          <button className={tab === 'overall' ? 'is-active' : ''} type="button" onClick={() => setTab('overall')}>
            Overall
          </button>
          <button className={tab === 'logs' ? 'is-active' : ''} type="button" onClick={() => setTab('logs')}>
            Logs {results.length ? results.length : ''}
          </button>
          <button className={tab === 'insights' ? 'is-active' : ''} type="button" onClick={() => setTab('insights')}>
            Insights
          </button>
        </div>
      </div>

      {tab === 'overall' && (
        <>
          <RunConclusion
            allPassCount={allPassCount}
            failedCount={failed.length}
            insight={runInsight}
            insightError={insightError}
            insightLoading={insightLoading}
            metricStats={metricStats}
            passPct={passPct}
            severeCount={severeCount}
            total={results.length}
          />
          <section className="workspace-panel">
            <div className="panel-toolbar ds-panel-toolbar">
              <div>
                <h2>Số liệu run</h2>
                <p>
                  {runId} · Golden-match + LLM-judge (connector) · {fmtNumber(d?.rows_total)} trace
                </p>
              </div>
              <div className="member-panel-actions">
                <div style={{ textAlign: 'right' }}>
                  {/* Token của hệ thống thay cho mã màu gõ tay: cùng ngưỡng 0.75 với
                      mọi chỗ khác, đạt thì --success-fg, không đạt thì --destructive. */}
                  <p
                    className="upload-stat-value"
                    style={{ margin: 0, color: passPct >= PASS * 100 ? 'var(--success-fg)' : 'var(--destructive)' }}
                  >
                    {passPct}%
                  </p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>ALL-PASS RULE · {allPassCount}/{results.length} đạt</p>
                </div>
              </div>
            </div>
            <div className="panel-body">
              <div className="upload-stats">
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Điểm trung bình</p>
                  <p className="upload-stat-value mono">{d?.avg_score != null ? fmtScore(d.avg_score) : '—'}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>ngưỡng đạt {PASS} theo từng trace</p>
                </div>
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Cần ưu tiên</p>
                  <p className="upload-stat-value mono">{severeCount}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>có ít nhất một metric &lt; 0.50</p>
                </div>
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Tổng trace</p>
                  <p className="upload-stat-value mono">{fmtNumber(d?.rows_total)}</p>
                  <p className="muted" style={{ margin: 0, fontSize: 12 }}>đã chấm trong run</p>
                </div>
              </div>
              {d?.rows_total > 0 && (
                <>
                  <div className="run-score-bar">
                    <span style={{ flex: allPassCount || 0, background: 'var(--success-fg)' }} />
                    <span style={{ flex: failed.length || 0, background: 'var(--destructive)' }} />
                  </div>
                  <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                    🟢 Đạt {allPassCount} · 🔴 Không đạt {failed.length} · mọi metric phải ≥ {PASS}
                  </p>
                </>
              )}
            </div>
          </section>

          <RunIssues
            failedCount={failed.length}
            insight={runInsight}
            insightError={insightError}
            insightLoading={insightLoading}
            onOpenTrace={setDetail}
            results={results}
          />

          <RunHeatmap
            cellTitle={(row, i, metric, value) => `Câu #${row.index + 1}${row.input ? ` — ${row.input}` : ''}\n${metric}: ${value == null ? 'judge lỗi/timeout' : value.toFixed(2)}`}
            columnLabel={(row) => row.index + 1}
            description="Mỗi cột là 1 câu trong dataset theo đúng thứ tự · mỗi ô là điểm evaluator đó chấm câu đó · bấm ô để mở trace."
            metrics={metricStats.map((m) => m.key)}
            onOpenRow={setDetail}
            rows={results}
          />
        </>
      )}

      {tab === 'insights' && (
        <RunInsights
          insight={runInsight}
          insightError={insightError}
          insightLoading={insightLoading}
          metricStats={metricStats}
          onOpenTrace={setDetail}
          results={results}
        />
      )}

      {tab === 'logs' && (
        <section className="workspace-panel">
          <div className="panel-toolbar ds-panel-toolbar">
            <div>
              <h2>Logs</h2>
              <p>Kết quả chấm từng trace — golden = token-F1 vs đáp án chuẩn, judge = LLM qua connector.</p>
            </div>
          </div>
          <div className="offline-log-filters" aria-label="Lọc log theo kết quả">
            <div className="offline-log-filter-group">
              {[
                ['all', 'All', logCounts.all],
                ['pass', VERDICT_LABELS.pass, logCounts.pass],
                ['warn', VERDICT_LABELS.warn, logCounts.warn],
                ['fail', VERDICT_LABELS.fail, logCounts.fail],
              ].map(([value, label, count]) => (
                <button
                  aria-pressed={logVerdict === value}
                  className={`offline-log-filter ${logVerdict === value ? 'is-active' : ''} is-${value}`}
                  key={value}
                  type="button"
                  onClick={() => { setLogVerdict(value); setLogPage(0); }}
                >
                  {label} <span>{count}</span>
                </button>
              ))}
            </div>
            <span className="offline-logs-showing">Showing {filteredLogs.length}/{results.length} traces</span>
          </div>
          <div className="table-shell ds-table-frame" style={{ overflowX: 'auto' }}>
            {/* 808 = 860 cũ trừ 52px của cột nút ⋯ đã bỏ, để phần dôi ra về cột Reason. */}
            <table
              className="ds-data-table"
              style={{ minWidth: 808 + evaluatorColumns.length * 132 }}
            >
              {/* .ds-data-table đặt table-layout:fixed. Ở chế độ đó bề rộng cột do
                  HÀNG ĐẦU quyết định, còn max-width/min-width inline trên <td> bị
                  BỎ QUA — 8 cột chia đều ~107px khiến ô Reason (2.000+ ký tự) tụt
                  thành cột chữ dọc cao hàng nghìn pixel. <colgroup> là chỗ duy nhất
                  cấp được bề rộng thật. */}
              <colgroup>
                <col style={{ width: 44 }} />
                <col style={{ width: '18%' }} />
                <col style={{ width: '22%' }} />
                <col style={{ width: 74 }} />
                {evaluatorColumns.map((key) => (
                  <col key={key} style={{ width: 132 }} />
                ))}
                <col style={{ width: 96 }} />
                <col style={{ width: 92 }} />
                <col />
              </colgroup>
              {/* Bỏ .mono ở <th>: class đó KHÔNG có định nghĩa nào áp được vào ô của
                  .ds-data-table (đo computed style: vẫn Geist 14px), nên nó chỉ làm
                  người đọc code tưởng hàng tiêu đề có phông riêng. */}
              <thead>
                <tr>
                  <th>#</th>
                  <th>Input</th>
                  <th>Output</th>
                  <th title="Token-F1 giữa output và đáp án chuẩn">Golden</th>
                  {evaluatorColumns.map((key) => (
                    <th key={key} title={`Điểm evaluator ${key}`}>
                      {key}
                    </th>
                  ))}
                  <th title={`Trung bình các metric có được · ngưỡng đạt ${PASS}`}>Score</th>
                  <th>Verdict</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {pagedResults.map((r) => {
                  const verdict = verdicts.get(r.index);
                  const errored = hasErrorCell(r) || r.score == null || r.verdict === 'error';
                  // Một lần bấm là mở chi tiết, giống mọi bảng bấm được khác trong app
                  // (Evaluators, Evaluation Sets: onClick trên <tr>). Trước đây phải
                  // nhấp ĐÚP hoặc bấm nút ⋯ — không có dấu hiệu nào cho biết hàng bấm
                  // được, nên thao tác xem chi tiết coi như ẩn. Hàng không còn phần tử
                  // bấm được nào bên trong nên không cần chặn nổi bọt sự kiện.
                  return (
                    <tr
                      key={r.index}
                      className="offline-log-row"
                      data-clickable="true"
                      title="Xem chi tiết trace"
                      tabIndex={0}
                      onClick={() => setDetail(r)}
                      onKeyDown={(event) => event.key === 'Enter' && setDetail(r)}
                    >
                      <td className="mono-cell">{r.index + 1}</td>
                      <td><Clamp>{r.input || '—'}</Clamp></td>
                      <td className="muted"><Clamp>{r.output || '—'}</Clamp></td>
                      <td className="mono-cell">{r.golden != null ? fmtScore(r.golden) : '—'}</td>
                      {evaluatorColumns.map((key) => {
                        const value = r.criteria_scores?.[key];
                        const pct = scorePct(value);
                        return (
                          <td key={key}>
                            {value == null ? (
                              <span className="mono-cell">—</span>
                            ) : (
                              <div style={{ display: 'grid', gap: 6 }}>
                                {/* .mono trần không có tác dụng trong ô của bảng này,
                                    nên hai con số dưới đây vẫn là Geist trong khi các
                                    cột số khác đã là Geist Mono — khai báo thẳng biến
                                    phông. Màu lấy token thay cho #15803d/#b91c1c. */}
                                <span
                                  className="mono-num"
                                  style={{ fontSize: 12, fontWeight: 700, color: 'var(--foreground)' }}
                                >
                                  {fmtScore(value)}
                                </span>
                                <div className="criteria-bar" style={{ width: 70 }}>
                                  <span
                                    style={{
                                      width: `${pct}%`,
                                      background: pct >= PASS * 100 ? 'var(--success-fg)' : 'var(--destructive)',
                                    }}
                                  />
                                </div>
                                <span
                                  className="mono-num"
                                  style={{
                                    fontSize: 12,
                                    color: pct >= PASS * 100 ? 'var(--success-fg)' : 'var(--destructive)',
                                  }}
                                >
                                  {pct}%
                                </span>
                              </div>
                            )}
                          </td>
                        );
                      })}
                      {/* Kèm ngưỡng ngay tại chỗ: nhìn 0.74 đơn độc không biết thiếu bao nhiêu */}
                      <td className="mono-cell">
                        {r.score != null ? (
                          <>
                            <ScoreCell score={r.score} />
                            <span style={{ fontSize: 11 }}> /{PASS}</span>
                          </>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td>
                        {/* 'Chưa chấm được' KHÁC 'chấm xong và trượt' — cùng tô đỏ thì
                            người đọc tưởng model trả lời tệ, trong khi là lỗi hệ thống.
                            Nhãn vẫn theo đúng thang của báo cáo, chỗ khác biệt nói bằng
                            màu và tooltip chứ không đổi kết luận. */}
                        <span
                          className={`status-toggle ${
                            errored ? '' : verdict === 'pass' ? 'is-active' : 'is-error'
                          }`}
                          style={
                            errored
                              ? {
                                  background: 'var(--warning-bg)',
                                  borderColor: 'var(--warning-border)',
                                  color: 'var(--warning-fg)',
                                }
                              : undefined
                          }
                          title={errored ? 'Có tiêu chí chưa chấm được (timeout/rớt kết nối)' : undefined}
                        >
                          {VERDICT_LABELS[verdict]}
                          {errored ? ' · lỗi chấm' : ''}
                        </span>
                      </td>
                      <td className="muted">
                        <Clamp style={{ fontSize: 12.5 }}>{flattenReason(r.reason) || '—'}</Clamp>
                      </td>
                    </tr>
                  );
                })}
                {results.length === 0 && (
                  <tr>
                    {/* 7 cột cố định (#, Input, Output, Golden, Score, Verdict,
                        Reason) + 1 cột cho mỗi evaluator. */}
                    <td className="muted" colSpan={7 + evaluatorColumns.length}>
                      {active ? 'Run đang chạy — kết quả sẽ hiện khi hoàn tất.' : 'Chưa có kết quả.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          {results.length > 0 && (
            <div className="ds-detail-pager">
              <span className="muted">
                Hiển thị{' '}
                <strong>
                  {fmtNumber(logSafePage * logPerPage + 1)}–
                  {fmtNumber(Math.min((logSafePage + 1) * logPerPage, results.length))}
                </strong>{' '}
                / {fmtNumber(results.length)} trace
              </span>
              <div style={{ flex: 1 }} />
              <label className="muted">
                Dòng / trang{' '}
                <select
                  className="ds-select"
                  value={logPerPage}
                  onChange={(e) => {
                    setLogPerPage(Number(e.target.value));
                    setLogPage(0);
                  }}
                >
                  {[25, 50, 100, 200].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
              <button
                aria-label="Trang trước"
                className="icon-button"
                disabled={logSafePage === 0}
                type="button"
                onClick={() => setLogPage((v) => Math.max(v - 1, 0))}
              >
                ‹
              </button>
              <span className="muted" style={{ fontSize: 13 }}>
                {logSafePage + 1} / {logPageCount}
              </span>
              <button
                aria-label="Trang sau"
                className="icon-button"
                disabled={logSafePage >= logPageCount - 1}
                type="button"
                onClick={() => setLogPage((v) => Math.min(v + 1, logPageCount - 1))}
              >
                ›
              </button>
            </div>
          )}
        </section>
      )}

      {detail && (
        <OfflineTraceDetail
          row={detail}
          verdict={verdicts.get(detail.index)}
          verdictLabel={VERDICT_LABELS[verdicts.get(detail.index)]}
          onClose={() => setDetail(null)}
        />
      )}
    </div>
  );
}

function RunIssues({ failedCount, insight, insightError, insightLoading, onOpenTrace, results }) {
  if (failedCount === 0) return null;
  const byId = new Map();
  results.forEach((row) => {
    byId.set(String(row.row_id || `trace-${row.index + 1}`), row);
    byId.set(`trace-${row.index + 1}`, row);
  });
  const findings = insight?.findings ?? [];
  return <section className="workspace-panel run-issues-panel">
    <div className="panel-toolbar ds-panel-toolbar"><div><h2>Vấn đề & cách xử lý <span className="chip">{findings.length || failedCount}</span></h2><p>Bấm vào một vấn đề để xem reason tổng hợp, bằng chứng và hành động đề xuất.</p></div></div>
    {insightLoading && <div className="run-issues-status"><span className="run-insights-spinner" /> Đang nhóm các reason thành vấn đề chính…</div>}
    {insightError && <div className="run-issues-status is-error">{insightError}</div>}
    {!insightLoading && findings.length > 0 && <div className="run-issue-list">{findings.map((finding, index) => {
      const rows = (finding.trace_ids || []).map((id) => byId.get(String(id))).filter(Boolean);
      const critical = finding.severity === 'critical';
      return <details className={`run-issue-row ${critical ? 'is-critical' : 'is-warning'}`} key={`${finding.title}-${index}`}>
        <summary className="run-issue-head"><span className="run-issue-rank">{index + 1}</span><span className="run-issue-title">{finding.title}</span><span className="run-issue-count">{finding.trace_ids?.length || 0} trace</span><span className="run-issue-chevron">⌄</span></summary>
        <div className="run-issue-detail">
          <div className="run-issue-meta"><span>{critical ? 'Nghiêm trọng' : finding.severity === 'context' ? 'Bối cảnh' : 'Cần cải thiện'}</span>{(finding.metrics || []).map((metric) => <code key={metric}>{metric}</code>)}</div>
          <section className="run-issue-block"><strong>Reason tổng hợp</strong><p>{finding.summary}</p></section>
          {finding.evidence?.length > 0 && <section className="run-issue-block"><strong>Dạng lỗi & bằng chứng tiêu biểu</strong><div className="run-issue-evidence">{finding.evidence.map((item, evidenceIndex) => <div key={evidenceIndex}><span>{evidenceIndex + 1}</span><p>{item}</p></div>)}</div></section>}
          <section className="run-issue-block"><strong>{finding.trace_ids?.length || 0} trace bị ảnh hưởng — bấm để mở log</strong><div className="run-trace-chip-grid">{rows.map((row) => <button key={row.index} title={row.reason || 'Mở trace'} type="button" onClick={() => onOpenTrace(row)}>Trace #{row.index + 1}</button>)}</div></section>
          <section className="run-issue-fix"><span>Fix</span><p>{finding.recommendation || 'Rà soát các trace bị ảnh hưởng và xử lý nguyên nhân chung được nêu ở trên.'}</p></section>
        </div>
      </details>;
    })}</div>}
  </section>;
}

// 4 dải RỜI RẠC — nền nhạt (pastel) + chữ đậm cùng tông, hợp với card nền sáng của
// trang (bản nền 900/950 trước đậm quá, thành mảng tối giữa các panel sáng). Vẫn
// đúng 4 vùng đỏ đậm/đỏ nhạt/vàng/xanh lá, chỉ đổi độ sáng nền cho khớp theme sáng.
function RunConclusion({ allPassCount, failedCount, insight, insightError, insightLoading, metricStats, passPct, severeCount, total }) {
  if (failedCount === 0) return metricStats.length > 0 ? <MetricOverview metricStats={metricStats} /> : null;
  const weakest = metricStats[0];
  return <>
    <section className={`run-insight-hero ${passPct >= 75 ? 'is-good' : 'is-risk'}`}>
      <div className="run-insight-copy">
        <p className="run-insight-eyebrow">AI INSIGHTS · KẾT LUẬN RUN</p>
        <h2>{insight?.headline || (insightLoading ? 'Đang tổng hợp reasoning của các trace fail…' : `${allPassCount}/${total} trace đạt tiêu chí (all-pass rule)`)}</h2>
        <p>{insight?.narrative || insightError || `Một trace chỉ Pass khi mọi evaluator có điểm ≥ ${PASS}. Điểm trung bình cao không bù cho một tiêu chí bị trượt.${weakest ? ` Tiêu chí cần ưu tiên nhất là ${weakest.key} (${fmtScore(weakest.avg)}).` : ''}`}</p>
        <div className="run-insight-chips">
          <span><strong>{metricStats.filter((m) => m.avg < PASS).length}/{metricStats.length}</strong> tiêu chí trung bình dưới ngưỡng</span>
          <span><strong>{severeCount}</strong> trace nghiêm trọng</span>
          <span><strong>{insight?.failed_trace_count ?? failedCount}</strong> trace cần xem lại</span>
          {insight?.model && <span>Model <strong>{insight.model}</strong></span>}
        </div>
      </div>
      <div className="run-insight-score"><strong>{passPct}%</strong><span>Tỷ lệ đạt</span><div><i style={{ width: `${passPct}%` }} /></div><small>{allPassCount}/{total} đạt</small></div>
    </section>
    {insight?.recommendations?.length > 0 && <section className="run-conclusion-recommendations"><strong>Đề xuất từ kết luận tổng</strong><ol>{insight.recommendations.map((item, index) => <li key={index}>{item}</li>)}</ol></section>}
    {metricStats.length > 0 && <MetricOverview metricStats={metricStats} />}
  </>;
}

function MetricOverview({ metricStats }) {
  return <section className="workspace-panel">
    <div className="panel-toolbar ds-panel-toolbar"><div><h2>Điểm theo tiêu chí</h2><p>Trung bình điểm thật của từng evaluator · sắp xếp thấp đến cao.</p></div></div>
    <div className="overall-metric-grid">{metricStats.map((metric) => <div className="overall-metric" key={metric.key}><div><strong>{metric.key}</strong><span>{fmtScore(metric.avg)}</span></div><div><i style={{ width: `${scorePct(metric.avg)}%` }} /></div><small>{metric.pass}/{metric.count} đạt · {metric.severe} nghiêm trọng</small></div>)}</div>
  </section>;
}

function RunInsights({ insight, insightError, insightLoading, metricStats, onOpenTrace, results }) {
  if (insightLoading) return <section className="workspace-panel"><div className="run-insights-state"><span className="run-insights-spinner" /><h2>Đang tổng hợp Insights</h2><p>LLM đang gom reason theo nguyên nhân gốc và tạo đề xuất riêng cho từng nhóm.</p></div></section>;
  if (insightError) return <section className="workspace-panel"><div className="run-insights-state is-error"><h2>Chưa tạo được Insights</h2><p>{insightError}</p></div></section>;
  if (insight?.findings?.length) {
    const rowById = new Map();
    results.forEach((row) => {
      rowById.set(String(row.row_id || `trace-${row.index + 1}`), row);
      rowById.set(`trace-${row.index + 1}`, row);
    });
    return <section className="workspace-panel">
      <div className="panel-toolbar ds-panel-toolbar"><div><h2>AI Insights</h2><p>Reason tổng hợp và đề xuất theo từng nhóm lỗi · tạo bởi {insight.model || 'LLM đã cấu hình'}.</p></div></div>
      <div className="run-findings">{insight.findings.map((finding, index) => {
        const rows = (finding.trace_ids || []).map((id) => rowById.get(String(id))).filter(Boolean);
        return <article className={`run-finding ${finding.severity === 'critical' ? 'is-critical' : 'is-warning'}`} key={`${finding.title}-${index}`}>
          {/* Tiêu chí bị ảnh hưởng nằm ngay hàng đầu dưới dạng chip, giống hàng meta
              của "Vấn đề & cách xử lý" bên tab Overall. Trước đây nó là một dòng chữ
              trần đứng riêng dưới tiêu đề, cách xa mức độ và số trace mà nó thuộc về. */}
          <div className="run-finding-top">
            <span>{index + 1}</span>
            <b>{finding.severity === 'critical' ? 'Nghiêm trọng' : finding.severity === 'context' ? 'Bối cảnh' : 'Cần cải thiện'}</b>
            {(finding.metrics || []).map((metric) => <code key={metric}>{metric}</code>)}
            <small>{finding.trace_ids?.length || 0} trace bị ảnh hưởng</small>
          </div>
          <h3>{finding.title}</h3>
          <div className="run-finding-evidence"><strong>Reason tổng hợp</strong><p className="run-finding-summary">{finding.summary}</p>{finding.evidence?.length > 0 && <details><summary>Các biểu hiện lỗi tiêu biểu ({finding.evidence.length})</summary>{finding.evidence.map((item, i) => <p key={i}>{item}</p>)}</details>}<strong>Trace tiêu biểu</strong><div className="run-trace-chip-grid">{rows.map((row) => <button key={row.index} title={row.reason || 'Mở chi tiết trace'} type="button" onClick={() => onOpenTrace(row)}>Trace #{row.index + 1}</button>)}</div></div>
          <div className="run-finding-reco"><strong>Đề xuất</strong><p>{finding.recommendation || 'Rà soát các trace liên quan và xử lý nguyên nhân chung được nêu trong reason tổng hợp.'}</p></div>
        </article>;
      })}</div>
    </section>;
  }
  const findings = metricStats.filter((metric) => metric.rows.length).slice(0, 5);
  return <section className="workspace-panel">
    <div className="panel-toolbar ds-panel-toolbar"><div><h2>AI Insights</h2><p>Diễn giải từ điểm và reasoning thật của run; không dùng dữ liệu mẫu.</p></div></div>
    <div className="run-findings">
      {findings.map((metric, index) => {
        const examples = metric.rows.slice(0, 3);
        return <article className={`run-finding ${metric.avg < 0.5 ? 'is-critical' : 'is-warning'}`} key={metric.key}>
          <div className="run-finding-top">
            <span>{index + 1}</span>
            <b>{metric.avg < 0.5 ? 'Nghiêm trọng' : 'Cần cải thiện'}</b>
            <code>{metric.key}</code>
            <small>{metric.rows.length} trace bị ảnh hưởng</small>
          </div>
          <h3>{metric.key} là một trong các tiêu chí yếu nhất</h3>
          <p>Điểm trung bình {fmtScore(metric.avg)} · {metric.pass}/{metric.count} trace đạt ngưỡng {PASS} · {metric.severe} trace dưới 0.50.</p>
          <div className="run-finding-evidence"><strong>Trace và reasoning tiêu biểu</strong><div className="run-trace-chip-grid">{examples.map((row) => <button key={row.index} title={row.criteria_reasons?.[metric.key] || row.reason || 'Không có reasoning'} type="button" onClick={() => onOpenTrace(row)}>Trace #{row.index + 1}</button>)}</div></div>
          <div className="run-finding-reco"><strong>Đề xuất</strong><p>Rà soát nhóm trace dưới ngưỡng của <code>{metric.key}</code>, ưu tiên điểm dưới 0.50 và đối chiếu reasoning với hội thoại thật.</p></div>
        </article>;
      })}
      {findings.length === 0 && <p className="muted">Không phát hiện tiêu chí nào dưới ngưỡng {PASS}.</p>}
    </div>
  </section>;
}

// Modal chi tiết một trace — nơi ĐỌC reasoning đầy đủ. Bảng chỉ để quét nhanh;
// nhồi 2.000 ký tự vào một ô bảng thì không có bề rộng nào cứu được.
function LegacyTraceDetailModal({ row, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const judgeErr = isJudgeError(row);
  const errored = row.verdict === 'error' || row.score == null;
  const sections = splitSections(row.reason);

  const field = (label, value, mono) =>
    value ? (
      <div>
        <p className="rubric-section-label" style={{ margin: '0 0 4px' }}>{label}</p>
        <div
          className={mono ? 'mono' : undefined}
          style={{
            background: 'var(--surface-wash)',
            border: '1px solid var(--border)',
            borderRadius: 'var(--radius-sm)',
            padding: '10px 12px',
            fontSize: 13,
            lineHeight: 1.6,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
            maxHeight: 200,
            overflowY: 'auto',
          }}
        >
          {value}
        </div>
      </div>
    ) : null;

  const metric = (label, value, hint) => (
    <div style={{ minWidth: 92 }}>
      <p className="rubric-section-label" style={{ margin: '0 0 2px' }}>{label}</p>
      <p className="mono" style={{ margin: 0, fontSize: 18, fontWeight: 650 }}>{value}</p>
      {hint && <p className="muted" style={{ margin: '2px 0 0', fontSize: 11.5 }}>{hint}</p>}
    </div>
  );

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section
        aria-modal="true"
        className="prototype-modal"
        role="dialog"
        style={{ width: 'min(860px, 100% - 2rem)', maxWidth: 860, maxHeight: '88vh', display: 'flex', flexDirection: 'column' }}
      >
        <div className="modal-header" style={{ display: 'flex', alignItems: 'center', gap: 12, paddingRight: 24 }}>
          <h2 style={{ margin: 0, fontSize: 17 }}>Trace #{row.index + 1}</h2>
          <span
            className={`status-toggle ${errored ? '' : row.verdict === 'pass' ? 'is-active' : 'is-error'}`}
            style={
              errored
                ? { background: 'var(--warning-bg)', borderColor: 'var(--warning-border)', color: 'var(--warning-fg)' }
                : undefined
            }
          >
            {errored ? 'lỗi' : row.verdict}
          </span>
          <button
            aria-label="Đóng"
            className="link-button"
            style={{ marginLeft: 'auto', color: 'var(--muted-foreground)', fontSize: 18 }}
            type="button"
            onClick={onClose}
          >
            ✕
          </button>
        </div>

        <div className="modal-body" style={{ padding: '0 24px 24px', gap: 16, overflowY: 'auto' }}>
          <div style={{ display: 'flex', gap: 24, flexWrap: 'wrap', alignItems: 'flex-start' }}>
            {metric('Golden', row.golden != null ? fmtScore(row.golden) : '—', 'token-F1 vs đáp án chuẩn')}
            {metric('Judge', row.judge != null ? fmtScore(row.judge) : judgeErr ? '⚠' : '—', judgeErr ? 'không chấm được' : 'LLM-as-judge')}
            {metric(
              'Score',
              row.score != null ? fmtScore(row.score) : '—',
              row.score != null ? `ngưỡng đạt ${PASS}` : null,
            )}
          </div>

          {/* Điểm tổng là TRUNG BÌNH các metric — thiếu một metric thì con số còn lại
              gánh toàn bộ, và đó thường là lý do thật khiến trace trượt. */}
          {judgeErr && (
            <p
              style={{
                margin: 0,
                padding: '8px 12px',
                borderRadius: 'var(--radius-sm)',
                background: 'var(--warning-bg)',
                border: '1px solid var(--warning-border)',
                color: 'var(--warning-fg)',
                fontSize: 12.5,
              }}
            >
              Judge không chấm được trace này — điểm tổng chỉ tính từ Golden-match, không phản ánh chất lượng nội dung.
            </p>
          )}

          {field('Input', row.input)}
          {field('Output', row.output)}
          {field('Đáp án chuẩn', row.expected)}

          {sections.length > 0 && (
            <div>
              <p className="rubric-section-label" style={{ margin: '0 0 6px' }}>Reasoning của judge</p>
              <div style={{ display: 'grid', gap: 12 }}>
                {sections.map((sec, i) => (
                  <div
                    key={i}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: 'var(--radius-sm)',
                      overflow: 'hidden',
                    }}
                  >
                    {sec.title && (
                      <p
                        style={{
                          margin: 0,
                          padding: '7px 12px',
                          background: 'var(--surface-wash)',
                          borderBottom: '1px solid var(--border)',
                          fontSize: 12.5,
                          fontWeight: 650,
                        }}
                      >
                        {sec.title}
                      </p>
                    )}
                    <div style={{ padding: '10px 12px', display: 'grid', gap: 6 }}>
                      {splitSteps(sec.body).map((line, j) => (
                        <p key={j} style={{ margin: 0, fontSize: 13, lineHeight: 1.65 }}>
                          {renderInline(line)}
                        </p>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
