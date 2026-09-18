import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useProject } from '../context/ProjectContext.jsx';
import { toast } from '../components/Toaster.jsx';
import PageHeader from '../components/PageHeader.jsx';

const fmt = (value, digits = 2) => (value == null ? '—' : Number(value).toFixed(digits));
const pct = (value) => (value == null ? '—' : `${Math.round(value * 100)}%`);

// tau_b = judge có xếp thứ tự giống mốc so sánh không. Đây là chỉ số quyết định:
// lệch điểm đều thì chỉnh ngưỡng là xong, còn sai thứ tự thì không cứu được.
function tauVerdict(tau) {
  if (tau == null) return { label: 'không tính được', tone: 'na' };
  if (tau >= 0.7) return { label: 'bám sát người', tone: 'good' };
  if (tau >= 0.4) return { label: 'khớp một phần', tone: 'warn' };
  return { label: 'gần như ngẫu nhiên', tone: 'bad' };
}

function Bar({ value, tone }) {
  // tau chạy −1…1 nhưng phần âm nghĩa là xếp ngược hẳn — hiếm và luôn là loại bỏ,
  // nên kẹp về 0 cho thanh đọc được thay vì vẽ nửa thanh cho giá trị 0.
  const width = value == null ? 0 : Math.max(0, Math.min(1, value)) * 100;
  return (
    <span className="jc-bar">
      <span className={`jc-bar-fill is-${tone}`} style={{ width: `${width}%` }} />
    </span>
  );
}

function Question({ index, title, why, children }) {
  return (
    <section className="jc-question">
      <div className="jc-question-head">
        <span className="jc-question-num">{index}</span>
        <div>
          <h3>{title}</h3>
          <p>{why}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

export default function JudgeCompare() {
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;
  const [params] = useSearchParams();
  const runIds = useMemo(
    () => (params.get('runs') || '').split(',').map((s) => s.trim()).filter(Boolean),
    [params]
  );
  const q = useApi(() => api.compareJudges(runIds), [params.get('runs')]);
  const d = q.data;
  const [exporting, setExporting] = useState(false);
  const [showRaw, setShowRaw] = useState(false);

  useEffect(() => {
    document.title = 'So sánh LLM judge';
  }, []);

  async function downloadDisagreements() {
    setExporting(true);
    try {
      const { blob, filename } = await api.judgeDisagreementsFile(runIds.slice(0, 2), 30);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename || 'bat-dong.csv';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (error) {
      toast.error(`Không tải được file: ${error.message}`);
    } finally {
      setExporting(false);
    }
  }

  if (runIds.length < 2) {
    return (
      <div className="page-shell runs-page">
        <PageHeader
          breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval', to: `${BASE}/runs` }]}
          title="So sánh LLM judge"
        />
        <div className="empty-intro">
          <p className="empty-intro-title" role="alert">Cần chọn ít nhất 2 run để so sánh judge.</p>
          <div className="empty-intro-actions">
            <Link className="secondary-button" to={`${BASE}/runs`}>← Về danh sách Offline Eval</Link>
          </div>
        </div>
      </div>
    );
  }
  if (q.error) {
    return (
      <div className="page-shell runs-page">
        <PageHeader
          breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval', to: `${BASE}/runs` }]}
          title="So sánh LLM judge"
        />
        <p className="form-alert" role="alert">{q.error.message}</p>
        <div>
          <Link className="secondary-button" to={`${BASE}/runs`}>← Về danh sách Offline Eval</Link>
        </div>
      </div>
    );
  }

  const nameOf = (id) => {
    const run = d?.runs?.find((r) => r.id === id);
    return run?.judge || run?.name || id;
  };
  const ranking = d?.ranking ?? [];
  const winner = ranking[0];
  const pair = d?.pairs?.[0];

  // Evaluator nào THỰC SỰ chấm được: phải có nhãn người (n > 0). Trước đây các
  // evaluator thiếu nhãn vẫn chiếm một hàng toàn dấu "—", khiến người đọc tưởng
  // judge chấm hỏng thay vì hiểu là dataset chưa có mốc để so.
  const scored = d?.evaluators?.filter((e) =>
    ranking.some((r) => (r.metrics.find((m) => m.evaluator === e)?.n ?? 0) > 0)
  ) ?? [];
  const unlabeled = d?.evaluators?.filter((e) => !scored.includes(e)) ?? [];
  const metricOf = (run, evaluator) => run.metrics.find((m) => m.evaluator === evaluator);

  // "Nới tay đều" (thứ tự đúng, điểm cao hơn) khác hẳn "bất đồng thật" (sai thứ tự).
  // Ca đầu chỉnh ngưỡng là dùng được, ca sau phải đổi judge — phải nói rõ ra.
  const winnerTau = winner?.mean_tau_b;
  const lenient = winner?.verdict?.false_pass ?? 0;
  // Verdict pass/fail chỉ đáng tin khi nhãn người và Evaluation Set cùng phạm vi
  // tiêu chí. Thiếu tiêu chí thì "đạt-nhầm" phồng lên vì lý do ngoài judge.
  const blindSpots = d?.verdict_blind_spots ?? [];
  const verdictTrusted = blindSpots.length === 0;

  return (
    <div className="page-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Offline Eval', to: `${BASE}/runs` }]}
        title="So sánh LLM judge"
        subtitle={
          d
            ? `${d.runs.map((r) => r.judge || r.name).join(' vs ')} · ${d.dataset_code} · ${d.evaluation_set}`
            : 'Đang tải…'
        }
        actions={<Link className="secondary-button" to={`${BASE}/runs`}>← Danh sách run</Link>}
      />

      {q.loading && <p className="muted">Đang tính…</p>}

      {d?.same_judge && (
        <section className="jc-note is-warn">
          <strong>Hai run này dùng cùng một judge model.</strong>
          <p>
            Bảng dưới đang đo <em>độ ổn định</em> của một model chạy hai lần, không phải so hai model.
          </p>
        </section>
      )}

      {/* ── KẾT LUẬN: câu trả lời phải nằm ngay đầu trang, không bắt đọc 4 bảng ── */}
      {winner && d?.has_human_labels && (
        <section className={`jc-verdict ${lenient > 0 && verdictTrusted ? 'is-caveat' : ''}`}>
          <div className="jc-verdict-main">
            <span className="jc-verdict-eyebrow">Kết luận</span>
            <h2>
              Dùng <b>{winner.judge || winner.run_name}</b> làm judge
            </h2>
            <p>
              Bám thứ tự chấm của người sát hơn hẳn — tau_b <b>{fmt(winner.mean_tau_b)}</b>
              {ranking[1] && (
                <> so với <b>{fmt(ranking[1].mean_tau_b)}</b> của {ranking[1].judge || ranking[1].run_name}</>
              )}
              . Đây là chỉ số quyết định vì sai thứ tự thì không ngưỡng nào cứu được.
            </p>
          </div>
          {lenient > 0 && verdictTrusted && (
            <div className="jc-verdict-caveat">
              <span className="jc-verdict-eyebrow">Lưu ý trước khi dùng</span>
              <p>
                Judge này <b>tha cho {lenient} câu</b> mà người đã chấm trượt. Đây là lỗi đắt
                nhất — kiểm tra lại các trace đó trước khi tin kết quả.
              </p>
            </div>
          )}
        </section>
      )}

      {d && !d.has_human_labels && (
        <section className="jc-note is-warn">
          <strong>Chưa kết luận được judge nào chấm đúng hơn.</strong>
          <p>
            Dataset <code>{d.dataset_code}</code> không có cột <code>expected_metric_bands</code> hay{' '}
            <code>expected_verdict</code> — không có mốc nào để so ngoài chính các judge với nhau.
          </p>
          <button className="primary-button" disabled={exporting} type="button" onClick={downloadDisagreements}>
            {exporting ? 'Đang tạo…' : '⬇ Tải trace bất đồng để chấm tay (CSV)'}
          </button>
        </section>
      )}

      {/* ── Ba câu hỏi, mỗi câu một khối, thay cho bảng số không có diễn giải ── */}
      {d?.has_human_labels && scored.map((evaluator) => (
        <div className="jc-evaluator" key={evaluator}>
          <h2 className="jc-evaluator-title">
            Tiêu chí <code>{evaluator}</code>
            <span className="muted">
              {ranking[0] && ` · ${metricOf(ranking[0], evaluator)?.n ?? 0} trace có nhãn người`}
            </span>
          </h2>

          <Question
            index={1}
            title="Judge nào xếp thứ tự giống người hơn?"
            why="Quan trọng nhất. Xếp đúng câu nào tốt hơn câu nào thì lệch điểm còn chỉnh được; xếp sai thì không."
          >
            <div className="jc-rows">
              {ranking.map((run) => {
                const m = metricOf(run, evaluator);
                const v = tauVerdict(m?.tau_b);
                return (
                  <div className="jc-row" key={run.run_id}>
                    <span className="jc-row-name">{run.judge || run.run_name}</span>
                    <Bar value={m?.tau_b} tone={v.tone} />
                    <span className={`jc-row-value is-${v.tone}`}>{fmt(m?.tau_b)}</span>
                    <span className="jc-row-label">{v.label}</span>
                  </div>
                );
              })}
            </div>
          </Question>

          <Question
            index={2}
            title="Judge nào chấm đúng mức điểm?"
            why="Đo lệch tuyệt đối so với band người gán. Lệch đều mà thứ tự đúng thì hiệu chỉnh ngưỡng là dùng được."
          >
            <div className="jc-rows">
              {ranking.map((run) => {
                const m = metricOf(run, evaluator);
                return (
                  <div className="jc-row" key={run.run_id}>
                    <span className="jc-row-name">{run.judge || run.run_name}</span>
                    <span className="jc-row-fact">
                      <b>{pct(m?.band_hit)}</b> rơi đúng band người gán
                    </span>
                    <span className="jc-row-fact">
                      lệch trung bình <b>{fmt(m?.mae)}</b> điểm
                    </span>
                    {m?.skipped > 0 && (
                      <span className="jc-row-label">{m.skipped} ô judge chưa chấm được</span>
                    )}
                  </div>
                );
              })}
            </div>
          </Question>
        </div>
      ))}

      {blindSpots.length > 0 && (
        <section className="jc-note is-warn">
          <strong>Con số đạt/trượt dưới đây KHÔNG quy được cho judge</strong>
          <p>
            Người gán nhãn <code>expected_verdict</code> dựa trên{' '}
            {(d.labeled_evaluators ?? []).map((e) => <code key={e}>{e}</code>)}, nhưng Evaluation
            Set của run chỉ chạy {(d.evaluators ?? []).map((e) => <code key={e}>{e}</code>)}. Những
            câu người chấm trượt vì{' '}
            {blindSpots.map((e) => <code key={e}>{e}</code>)} sẽ bị tính là judge "đạt-nhầm", dù
            judge chưa từng được yêu cầu đánh giá {blindSpots.length > 1 ? 'các tiêu chí đó' : 'tiêu chí đó'}.
          </p>
          <p>
            Muốn con số này đáng tin: chạy lại với Evaluation Set đủ{' '}
            {(d.labeled_evaluators ?? []).length} tiêu chí, hoặc bỏ qua khối dưới và chỉ dựa vào
            phần xếp thứ tự ở trên.
          </p>
        </section>
      )}

      {d?.has_human_labels && (
        <Question
          index={3}
          title="Judge nào kết luận đạt/trượt giống người?"
          why={
            verdictTrusted
              ? 'Áp all-pass rule lên cả bộ tiêu chí. Đạt-nhầm (judge tha cho câu người chấm trượt) là lỗi đắt nhất — nó làm bạn tin nhầm cả hệ thống.'
              : 'Đang lệch phạm vi tiêu chí (xem cảnh báo trên) — đọc để tham khảo, đừng dùng để chọn judge.'
          }
        >
          <div className="jc-rows">
            {ranking.map((run) => {
              const v = run.verdict;
              return (
                <div className="jc-row" key={run.run_id}>
                  <span className="jc-row-name">{run.judge || run.run_name}</span>
                  <span className="jc-row-fact">trùng <b>{pct(v?.agreement)}</b></span>
                  <span className="jc-row-fact">kappa <b>{fmt(v?.kappa)}</b></span>
                  <span className={`jc-row-fact ${v?.false_pass ? 'is-bad' : ''}`}>
                    đạt-nhầm <b>{v?.false_pass ?? 0}</b>
                  </span>
                  <span className="jc-row-fact">trượt-nhầm <b>{v?.false_fail ?? 0}</b></span>
                </div>
              );
            })}
          </div>
        </Question>
      )}

      {/* Evaluator thiếu nhãn: nói thẳng vì sao, thay cho một hàng toàn dấu "—" */}
      {unlabeled.length > 0 && (
        <section className="jc-note">
          <strong>Không xếp hạng được: {unlabeled.map((e) => <code key={e}>{e}</code>)}</strong>
          <p>
            Dataset <code>{d.dataset_code}</code> không có band người gán cho{' '}
            {unlabeled.length > 1 ? 'các tiêu chí này' : 'tiêu chí này'} trong cột{' '}
            <code>expected_metric_bands</code>, nên không có mốc để so. Điểm judge cho{' '}
            {unlabeled.length > 1 ? 'chúng' : 'nó'} vẫn hiện ở báo cáo run, chỉ là không dùng để
            xếp hạng judge được.
          </p>
        </section>
      )}

      {/* ── Đối đầu: chỉ giữ phần nói được điều mà bảng xếp hạng không nói ── */}
      {pair && (
        <section className="jc-headtohead">
          <h2>
            Hai judge khác nhau thế nào
            <span className="muted"> · {pair.shared_rows} trace chung</span>
          </h2>
          <p className="jc-headtohead-lead">
            Kết luận đạt/trượt trùng nhau <b>{pct(pair.verdict_agreement)}</b> ·{' '}
            {nameOf(pair.run_a)} cho đạt <b>{pair.pass_count_a}</b> ·{' '}
            {nameOf(pair.run_b)} cho đạt <b>{pair.pass_count_b}</b>
          </p>
          <div className="jc-rows">
            {pair.metrics.map((m) => {
              const identical = m.mae === 0 && m.big_gap === 0;
              const v = tauVerdict(m.tau_b);
              return (
                <div className="jc-row jc-row-block" key={m.evaluator}>
                  <span className="jc-row-name"><code>{m.evaluator}</code></span>
                  {identical ? (
                    <span className="jc-row-label">
                      hai judge chấm y hệt nhau ({fmt(m.mean_a)} cho mọi trace) — tiêu chí này
                      không phân biệt được model nào tốt hơn
                    </span>
                  ) : (
                    <>
                      <span className="jc-row-fact">
                        {nameOf(pair.run_b)} chấm cao hơn <b>{m.delta > 0 ? '+' : ''}{fmt(m.delta)}</b>
                      </span>
                      <span className={`jc-row-fact is-${v.tone}`}>
                        thứ tự trùng nhau tau_b <b>{fmt(m.tau_b)}</b>
                      </span>
                      <span className="jc-row-fact">
                        <b>{m.big_gap}</b>/{m.n} trace lệch ≥ 0.25 điểm
                      </span>
                    </>
                  )}
                </div>
              );
            })}
          </div>
          <p className="jc-hint">
            Chênh lệch trung bình nhỏ mà tau_b thấp = hai judge <b>bất đồng về chính câu nào tốt</b>,
            không phải một bên nới tay đều. Trường hợp này chỉnh ngưỡng không giải quyết được.
          </p>
        </section>
      )}

      <div className="jc-footer">
        <button className="secondary-button" disabled={exporting} type="button" onClick={downloadDisagreements}>
          {exporting ? 'Đang tạo…' : '⬇ Tải trace bất đồng để chấm tay (CSV)'}
        </button>
        <button className="outline-button" type="button" onClick={() => setShowRaw((v) => !v)}>
          {showRaw ? 'Ẩn số liệu thô' : 'Xem số liệu thô'}
        </button>
      </div>

      {showRaw && d?.has_human_labels && (
        <section className="dataset-module" style={{ marginTop: 16 }}>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead>
                <tr>
                  <th>Judge</th>
                  <th>Evaluator</th>
                  <th className="right">n</th>
                  <th className="right">bỏ</th>
                  <th className="right">tau_b</th>
                  <th className="right">spearman</th>
                  <th className="right">band_hit</th>
                  <th className="right">mae</th>
                </tr>
              </thead>
              <tbody>
                {ranking.flatMap((run) =>
                  run.metrics.map((m) => (
                    <tr key={`${run.run_id}-${m.evaluator}`}>
                      <td>{run.judge || run.run_name}</td>
                      <td><code>{m.evaluator}</code></td>
                      <td className="right">{m.n}</td>
                      <td className="right">{m.skipped}</td>
                      <td className="right">{fmt(m.tau_b, 3)}</td>
                      <td className="right">{fmt(m.spearman, 3)}</td>
                      <td className="right">{pct(m.band_hit)}</td>
                      <td className="right">{fmt(m.mae, 3)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
