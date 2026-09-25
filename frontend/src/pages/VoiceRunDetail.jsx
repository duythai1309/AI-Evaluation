import { useEffect, useMemo, useState } from 'react';
import { useParams } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { StatusPill } from '../components/StatusPill.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtDateTime } from '../utils/format.js';
import WordDiff from '../components/voice/WordDiff.jsx';
import { useAudioBlob } from '../components/voice/useAudioBlob.js';
import { voiceApi } from '../components/voice/voiceApi.js';
import '../assets/pages/voice.css';

const percent = (value) => value == null ? '—' : `${(Number(value) * 100).toFixed(1)}%`;

function MetricCard({ label, value, detail, tone }) {
  return <div className={`voice-metric-card ${tone ? `is-${tone}` : ''}`}><span>{label}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

function ResultDetail({ result }) {
  const audio = useAudioBlob(result.clip_id);
  return (
    <div className="voice-result-detail">
      <div className="voice-result-audio">
        <span>Audio</span>
        {audio.loading ? <small>Đang tải…</small> : audio.error ? <small>Không tải được audio</small> : <audio controls preload="metadata" src={audio.url || undefined} />}
      </div>
      {result.error ? (
        <div className="voice-result-error" role="alert"><strong>Clip lỗi</strong><span>{result.error}</span></div>
      ) : (
        <>
          <div className="voice-transcript-pair">
            <div><span>Reference</span><p>{result.reference || '—'}</p></div>
            <div><span>Hypothesis</span><p>{result.hypothesis || 'Không nhận diện được lời nói'}</p></div>
          </div>
          <div className="voice-diff-block"><span>Word diff</span><WordDiff alignment={result.alignment} /></div>
          <dl className="voice-result-meta">
            <div><dt>Command</dt><dd>{result.command || '—'}</dd></div>
            <div><dt>Wake detected / expected</dt><dd><b className={result.wake_detected === result.wake_expected ? 'voice-text-success' : 'voice-text-danger'}>{result.wake_detected ? 'Yes' : 'No'}</b> / {result.wake_expected ? 'Yes' : 'No'}</dd></div>
            <div><dt>Latency</dt><dd>{result.latency_ms == null ? '—' : `${result.latency_ms.toLocaleString()} ms`}</dd></div>
            <div><dt>S / D / I</dt><dd>{result.subs} / {result.dels} / {result.ins}</dd></div>
          </dl>
        </>
      )}
    </div>
  );
}

export default function VoiceRunDetail() {
  const { runId } = useParams();
  const { slug } = useProject();
  const base = `/projects/${slug}/voice`;
  const query = useApi(() => voiceApi.voiceRun(runId), [runId]);
  const [onlyWrong, setOnlyWrong] = useState(false);
  const [onlyErrors, setOnlyErrors] = useState(false);
  const [expanded, setExpanded] = useState(null);

  const active = ['queued', 'running'].includes(query.data?.status);
  useEffect(() => {
    if (!active) return undefined;
    const timer = setInterval(query.reload, 1500);
    return () => clearInterval(timer);
  }, [active, query.reload]);

  const results = useMemo(() => (query.data?.results || [])
    .filter((result) => !onlyWrong || (result.wer != null && result.wer > 0))
    .filter((result) => !onlyErrors || Boolean(result.error))
    .sort((a, b) => (b.wer ?? -1) - (a.wer ?? -1)), [query.data?.results, onlyErrors, onlyWrong]);

  if (query.loading && !query.data) return <div className="voice-page-loading"><span className="ds-state-spinner" /> Đang tải kết quả run…</div>;
  if (query.error) return <div className="ds-state" role="alert"><span className="ds-state-title">Không mở được voice run</span><span className="ds-state-sub">{query.error.message}</span></div>;

  const run = query.data;
  const progress = run?.clips_total ? Math.round(run.done_count / run.clips_total * 100) : 0;
  const config = run?.jarvis_config || {};

  return (
    <div className="page-shell voice-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Voice Eval', to: base }, { label: run?.name || 'Run' }]}
        title={run?.name || 'Voice run'}
        subtitle={`Tạo ${fmtDateTime(run?.created_at)} · ${run?.clips_total ?? 0} clip`}
        description="WER và CER được tính trên transcript đã chuẩn hóa; cấu hình Jarvis được chụp tại thời điểm chạy."
        meta={run && <StatusPill status={run.status} progress={progress} />}
      />

      {active && (
        <section className="voice-live-progress" aria-live="polite">
          <div><strong>{run.status === 'queued' ? 'Run đang chờ' : 'Jarvis đang nhận diện audio'}</strong><span>{run.done_count}/{run.clips_total} clip · {progress}%</span></div>
          <progress max={Math.max(run.clips_total, 1)} value={run.done_count} />
        </section>
      )}
      {run?.status === 'failed' && <div className="voice-result-error voice-run-error" role="alert"><strong>Run thất bại</strong><span>{run.error || 'Jarvis Ear không thể hoàn tất run này.'}</span></div>}

      <section className="voice-metric-grid" aria-label="Số liệu run">
        <MetricCard label="Word error rate" value={percent(run?.wer)} detail="WER corpus" tone={run?.wer > .2 ? 'warning' : 'success'} />
        <MetricCard label="Character error rate" value={percent(run?.cer)} detail="Bỏ khoảng trắng" />
        <MetricCard label="Wake accuracy" value={percent(run?.wake_accuracy)} detail="Detected = expected" tone={run?.wake_accuracy === 1 ? 'success' : undefined} />
        <MetricCard label="Clip lỗi" value={run?.error_count ?? '—'} detail={`${run?.done_count ?? 0} đã xử lý`} tone={run?.error_count ? 'danger' : undefined} />
      </section>

      <section className="voice-config-card">
        <div><span>Locale</span><strong>{config.locale || '—'}</strong></div>
        <div><span>Wake words</span><strong>{config.wake_words?.join(', ') || '—'}</strong></div>
        <div><span>Silence</span><strong>{config.silence_ms == null ? '—' : `${config.silence_ms} ms`}</strong></div>
        <div><span>Follow</span><strong>{config.follow_ms == null ? '—' : `${config.follow_ms} ms`}</strong></div>
      </section>

      <section className="voice-results-section">
        <div className="voice-results-heading">
          <div><h2>Clip results</h2><p>Sắp theo WER cao nhất để ưu tiên lỗi lớn.</p></div>
          <div className="voice-filter-group">
            <label><input checked={onlyWrong} type="checkbox" onChange={(e) => setOnlyWrong(e.target.checked)} /> Chỉ clip sai</label>
            <label><input checked={onlyErrors} type="checkbox" onChange={(e) => setOnlyErrors(e.target.checked)} /> Chỉ clip lỗi</label>
          </div>
        </div>
        <div className="table-shell voice-table-shell">
          <table className="voice-table voice-results-table">
            <thead><tr><th>Clip</th><th>WER</th><th>CER</th><th>Wake</th><th>Latency</th><th aria-label="Mở chi tiết" /></tr></thead>
            <tbody>
              {!results.length ? (
                <tr><td colSpan={6}><div className="ds-state empty-intro"><span className="ds-state-title">{active ? 'Kết quả sẽ xuất hiện khi từng clip hoàn tất.' : 'Không có clip phù hợp bộ lọc.'}</span></div></td></tr>
              ) : results.map((result) => {
                const open = expanded === result.clip_id;
                return [
                  <tr key={result.clip_id} className={`voice-result-row ${result.error ? 'has-error' : ''}`} tabIndex={0} onClick={() => setExpanded(open ? null : result.clip_id)} onKeyDown={(e) => e.key === 'Enter' && setExpanded(open ? null : result.clip_id)}>
                    <td><strong>{result.filename}</strong><span className="voice-cell-sub">{result.error || `${result.ref_words} reference words`}</span></td>
                    <td><span className={result.wer > 0 ? 'voice-text-danger' : 'voice-text-success'}>{percent(result.wer)}</span></td>
                    <td>{percent(result.cer)}</td>
                    <td>{result.error ? '—' : result.wake_detected === result.wake_expected ? <span className="voice-text-success">Match</span> : <span className="voice-text-danger">Mismatch</span>}</td>
                    <td>{result.latency_ms == null ? '—' : `${result.latency_ms.toLocaleString()} ms`}</td>
                    <td><button aria-expanded={open} aria-label={`${open ? 'Đóng' : 'Mở'} ${result.filename}`} className="ghost-button btn-sm" type="button">{open ? '−' : '+'}</button></td>
                  </tr>,
                  open && <tr key={`${result.clip_id}-detail`} className="voice-result-detail-row"><td colSpan={6}><ResultDetail result={result} /></td></tr>,
                ];
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
