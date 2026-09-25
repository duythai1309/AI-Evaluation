import { useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { StatusPill } from '../components/StatusPill.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtDateTime } from '../utils/format.js';
import WordDiff from '../components/voice/WordDiff.jsx';
import { voiceApi } from '../components/voice/voiceApi.js';
import '../assets/pages/voice.css';

const percent = (value) => value == null ? '—' : `${(Number(value) * 100).toFixed(1)}%`;

export default function VoiceCompare() {
  const [params] = useSearchParams();
  const { slug } = useProject();
  const base = `/projects/${slug}/voice`;
  const runIds = useMemo(() => (params.get('runs') || '').split(',').filter(Boolean).slice(0, 4), [params]);
  const query = useApi(() => runIds.length >= 2
    ? voiceApi.compareVoiceRuns(runIds)
    : Promise.reject(new Error('Chọn từ 2 đến 4 run để so sánh')), [runIds.join(',')]);
  const [onlyWerDifferent, setOnlyWerDifferent] = useState(true);

  const clips = useMemo(() => (query.data?.clips || []).filter((clip) => {
    if (!onlyWerDifferent) return true;
    const values = (query.data?.runs || []).map((run) => {
      const result = clip.results?.[run.id];
      if (!result) return 'missing';
      if (result.error) return `error:${result.error}`;
      return result.wer == null ? 'null' : Number(result.wer).toFixed(6);
    });
    return new Set(values).size > 1;
  }), [onlyWerDifferent, query.data]);

  if (query.loading && !query.data) return <div className="voice-page-loading"><span className="ds-state-spinner" /> Đang tải so sánh…</div>;
  if (query.error) return (
    <div className="page-shell voice-page">
      <PageHeader breadcrumbs={[{ label: 'Runs' }, { label: 'Voice Eval', to: base }, { label: 'Compare' }]} title="Compare voice runs" />
      <div className="ds-state" role="alert"><span className="ds-state-title">Không thể so sánh các run</span><span className="ds-state-sub">{query.error.message}</span><Link className="primary-button" to={base}>Về Voice Eval</Link></div>
    </div>
  );

  const runs = query.data?.runs || [];

  return (
    <div className="page-shell voice-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Voice Eval', to: base }, { label: 'Compare' }]}
        title="Compare voice runs"
        subtitle={`${runs.length} cấu hình Jarvis · ${query.data?.clips?.length ?? 0} clip chung`}
        description="So sánh metric cấp run và alignment theo từ trên cùng reference."
      />

      <section className="voice-compare-summary">
        <div className="table-shell voice-table-shell">
          <table className="voice-compare-metrics">
            <thead><tr><th>Metric</th>{runs.map((run) => <th key={run.id}><Link to={`${base}/runs/${run.id}`}>{run.name}</Link><StatusPill status={run.status} /></th>)}</tr></thead>
            <tbody>
              <tr><th>WER</th>{runs.map((run) => <td key={run.id}><strong>{percent(run.wer)}</strong></td>)}</tr>
              <tr><th>CER</th>{runs.map((run) => <td key={run.id}>{percent(run.cer)}</td>)}</tr>
              <tr><th>Wake accuracy</th>{runs.map((run) => <td key={run.id}>{percent(run.wake_accuracy)}</td>)}</tr>
              <tr><th>Clip lỗi</th>{runs.map((run) => <td key={run.id}>{run.error_count}/{run.clips_total}</td>)}</tr>
              <tr><th>Locale</th>{runs.map((run) => <td key={run.id}>{run.jarvis_config?.locale || '—'}</td>)}</tr>
              <tr><th>Wake words</th>{runs.map((run) => <td key={run.id}>{run.jarvis_config?.wake_words?.join(', ') || '—'}</td>)}</tr>
              <tr><th>Ngày tạo</th>{runs.map((run) => <td key={run.id}>{fmtDateTime(run.created_at)}</td>)}</tr>
            </tbody>
          </table>
        </div>
      </section>

      <section className="voice-compare-clips">
        <div className="voice-results-heading">
          <div><h2>Clip differences</h2><p>{clips.length} clip đang hiển thị</p></div>
          <label className="voice-compare-toggle"><input checked={onlyWerDifferent} type="checkbox" onChange={(e) => setOnlyWerDifferent(e.target.checked)} /> Chỉ clip có WER khác nhau</label>
        </div>
        {!clips.length ? (
          <div className="empty-intro voice-compare-empty"><h3 className="empty-intro-title">Không có WER khác nhau</h3><p>Tắt bộ lọc để xem mọi clip trong các run.</p></div>
        ) : (
          <div className="voice-compare-clip-list">
            {clips.map((clip) => (
              <article key={clip.clip_id} className="voice-compare-clip">
                <header><div><h3>{clip.filename}</h3><p>{clip.reference || 'Không có reference'}</p></div></header>
                <div className="voice-compare-result-grid" style={{ '--voice-run-count': runs.length }}>
                  {runs.map((run) => {
                    const result = clip.results?.[run.id];
                    return (
                      <section key={run.id} className="voice-compare-result">
                        <div className="voice-compare-result-heading"><strong>{run.name}</strong><span className={result?.wer > 0 ? 'voice-text-danger' : 'voice-text-success'}>WER {percent(result?.wer)}</span></div>
                        {!result ? <p className="voice-muted">Clip không có trong run này.</p> : result.error ? <div className="voice-result-error"><span>{result.error}</span></div> : <><WordDiff alignment={result.alignment} /><p className="voice-compare-hyp"><span>Hypothesis</span>{result.hypothesis || '—'}</p></>}
                      </section>
                    );
                  })}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
