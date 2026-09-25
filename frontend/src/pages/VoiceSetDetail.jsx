import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { LoadingRow, ErrorRow, EmptyRow } from '../components/DataState.jsx';
import { StatusPill } from '../components/StatusPill.jsx';
import { toast } from '../components/Toaster.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtDateTime } from '../utils/format.js';
import AudioDropzone from '../components/voice/AudioDropzone.jsx';
import ClipList from '../components/voice/ClipList.jsx';
import AnnotatePanel from '../components/voice/AnnotatePanel.jsx';
import { voiceApi } from '../components/voice/voiceApi.js';
import '../assets/pages/voice.css';

const percent = (value) => value == null ? '—' : `${(Number(value) * 100).toFixed(1)}%`;

export default function VoiceSetDetail() {
  const { setId } = useParams();
  const { slug } = useProject();
  const navigate = useNavigate();
  const base = `/projects/${slug}/voice`;
  const detail = useApi(() => voiceApi.voiceSet(setId), [setId]);
  const runs = useApi(() => voiceApi.voiceRuns(setId), [setId]);
  const engine = useApi(voiceApi.voiceEngine);
  const [tab, setTab] = useState('clips');
  const [selectedId, setSelectedId] = useState(null);
  const [pickedRuns, setPickedRuns] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [rejected, setRejected] = useState([]);
  const [starting, setStarting] = useState(false);
  const annotateRef = useRef(null);

  const clips = detail.data?.clips ?? [];
  const annotated = clips.filter((clip) => clip.reference?.trim()).length;
  const selectedIndex = Math.max(0, clips.findIndex((clip) => clip.id === selectedId));
  const selected = clips[selectedIndex] || null;

  useEffect(() => {
    if (!clips.length) setSelectedId(null);
    else if (!clips.some((clip) => clip.id === selectedId)) setSelectedId(clips[0].id);
  }, [clips, selectedId]);

  const hasActiveRun = (runs.data ?? []).some((run) => ['queued', 'running'].includes(run.status));
  useEffect(() => {
    if (!hasActiveRun) return undefined;
    const timer = setInterval(runs.reload, 1500);
    return () => clearInterval(timer);
  }, [hasActiveRun, runs.reload]);

  useEffect(() => {
    if (tab !== 'clips') return undefined;
    const onKeyDown = (event) => {
      const editing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
        || document.activeElement?.isContentEditable;
      if (event.key === ' ' && !editing) {
        event.preventDefault();
        annotateRef.current?.togglePlayback();
      }
      if (event.altKey && event.key === 'ArrowDown') {
        event.preventDefault();
        setSelectedId(clips[Math.min(selectedIndex + 1, clips.length - 1)]?.id || null);
      }
      if (event.altKey && event.key === 'ArrowUp') {
        event.preventDefault();
        setSelectedId(clips[Math.max(selectedIndex - 1, 0)]?.id || null);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    return () => document.removeEventListener('keydown', onKeyDown);
  }, [clips, selectedIndex, tab]);

  async function upload(files) {
    if (!files.length) return;
    setUploading(true);
    setRejected([]);
    try {
      const response = await voiceApi.uploadVoiceClips(setId, files);
      setRejected(response.rejected || []);
      if (response.clips.length) {
        toast.success(`Đã upload ${response.clips.length} clip`);
        setSelectedId(response.clips[0].id);
        detail.reload();
      }
      if (response.rejected?.length) toast.info(`${response.rejected.length} file bị từ chối`);
    } catch (error) {
      toast.error(`Upload thất bại: ${error.message}`);
    } finally {
      setUploading(false);
    }
  }

  async function saveReference(reference, moveNext = false) {
    if (!selected) return;
    const updated = await voiceApi.updateVoiceClip(selected.id, { reference });
    detail.reload();
    if (moveNext) {
      const next = clips[Math.min(selectedIndex + 1, clips.length - 1)];
      if (next && next.id !== selected.id) setSelectedId(next.id);
    }
    return updated;
  }

  async function removeClip(clip) {
    if (!(await confirmDialog({ title: 'Xóa audio clip', message: `Xóa “${clip.filename}” khỏi voice set?`, confirmLabel: 'Xóa clip' }))) return;
    try {
      await voiceApi.deleteVoiceClip(clip.id);
      toast.success('Đã xóa clip');
      detail.reload();
    } catch (error) {
      toast.error(`Không xóa được clip: ${error.message}`);
    }
  }

  async function startRun() {
    setStarting(true);
    try {
      const run = await voiceApi.createVoiceRun(setId, { only_annotated: true });
      toast.success('Run đã được đưa vào hàng chờ');
      runs.reload();
      navigate(`${base}/runs/${run.id}`);
    } catch (error) {
      toast.error(`Không bắt đầu được run: ${error.message}`);
    } finally {
      setStarting(false);
    }
  }

  const runDisabledReason = useMemo(() => {
    if (engine.loading) return 'Đang kiểm tra Jarvis Ear';
    if (!engine.data?.available) return engine.data?.error || 'Jarvis Ear chưa sẵn sàng';
    if (!annotated) return 'Cần gán nhãn ít nhất một clip';
    return '';
  }, [annotated, engine.data, engine.loading]);

  if (detail.loading && !detail.data) return <div className="voice-page-loading"><span className="ds-state-spinner" /> Đang tải voice set…</div>;
  if (detail.error) return <div className="ds-state" role="alert"><span className="ds-state-title">Không mở được voice set</span><span className="ds-state-sub">{detail.error.message}</span></div>;

  return (
    <div className="page-shell voice-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Voice Eval', to: base }, { label: detail.data?.name || 'Voice set' }]}
        title={detail.data?.name || 'Voice set'}
        subtitle={`${clips.length} clip · ${annotated} đã gán nhãn`}
        description="Reference là câu tiếng Anh người dùng thực sự nói trong audio."
      />

      <div className="tabs voice-tabs" role="tablist">
        <button aria-selected={tab === 'clips'} className={`tab ${tab === 'clips' ? 'tab-active' : ''}`} role="tab" type="button" onClick={() => setTab('clips')}>Clips / Annotate</button>
        <button aria-selected={tab === 'runs'} className={`tab ${tab === 'runs' ? 'tab-active' : ''}`} role="tab" type="button" onClick={() => setTab('runs')}>Runs <span className="voice-tab-count">{runs.data?.length ?? 0}</span></button>
      </div>

      {tab === 'clips' ? (
        <div className="voice-clips-tab">
          <AudioDropzone busy={uploading} rejected={rejected} onFiles={upload} />
          <div className="voice-annotation-progress">
            <div><strong>Đã gán nhãn {annotated}/{clips.length}</strong><span>{clips.length ? Math.round(annotated / clips.length * 100) : 0}% hoàn tất</span></div>
            <progress max={Math.max(clips.length, 1)} value={annotated} />
          </div>
          {clips.length ? (
            <div className="voice-annotate-layout">
              <ClipList clips={clips} selectedId={selected?.id} onDelete={removeClip} onSelect={setSelectedId} />
              <AnnotatePanel ref={annotateRef} clip={selected} hasNext={selectedIndex < clips.length - 1} onSave={saveReference} />
            </div>
          ) : (
            <div className="empty-intro voice-empty-clips"><h2 className="empty-intro-title">Chưa có audio clip</h2><p>Kéo file vào vùng upload phía trên để bắt đầu gán reference.</p></div>
          )}
        </div>
      ) : (
        <section className="voice-runs-tab">
          <div className="voice-runs-toolbar">
            <div>
              <h2>Jarvis runs</h2>
              <p>Mỗi run ghi lại cấu hình Jarvis và chỉ xử lý các clip đã gán nhãn.</p>
            </div>
            <div className="voice-runs-actions">
              <button className="secondary-button" disabled={pickedRuns.length !== 2} type="button" onClick={() => navigate(`${base}/compare?runs=${pickedRuns.join(',')}`)}>Compare {pickedRuns.length ? `(${pickedRuns.length}/2)` : ''}</button>
              <button className="primary-button" disabled={Boolean(runDisabledReason) || starting} title={runDisabledReason} type="button" onClick={startRun}>{starting ? 'Đang tạo…' : 'Run with Jarvis'}</button>
            </div>
          </div>
          {runDisabledReason && <p className="voice-run-disabled-note">{runDisabledReason}</p>}
          <div className="table-shell voice-table-shell">
            <table className="voice-table">
              <thead><tr><th aria-label="Chọn run" /><th>Run</th><th>Status</th><th>WER</th><th>Tiến độ</th><th>Ngày tạo</th></tr></thead>
              <tbody>
                {runs.loading ? <LoadingRow colSpan={6} /> : runs.error ? <ErrorRow colSpan={6} error={runs.error} /> : !runs.data?.length ? <EmptyRow colSpan={6} label="Chưa có run nào." /> : runs.data.map((run) => (
                  <tr key={run.id} className="voice-clickable-row" onClick={() => navigate(`${base}/runs/${run.id}`)}>
                    <td><input aria-label={`Chọn ${run.name}`} checked={pickedRuns.includes(run.id)} disabled={!pickedRuns.includes(run.id) && pickedRuns.length >= 2} type="checkbox" onClick={(e) => e.stopPropagation()} onChange={(e) => setPickedRuns((current) => e.target.checked ? [...current, run.id] : current.filter((id) => id !== run.id))} /></td>
                    <td><Link className="voice-set-link" to={`${base}/runs/${run.id}`}>{run.name}</Link></td>
                    <td><StatusPill status={run.status} progress={run.clips_total ? Math.round(run.done_count / run.clips_total * 100) : 0} /></td>
                    <td><strong>{percent(run.wer)}</strong></td>
                    <td>{run.done_count}/{run.clips_total}</td>
                    <td>{fmtDateTime(run.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
