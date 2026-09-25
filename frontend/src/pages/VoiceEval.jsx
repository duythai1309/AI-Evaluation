import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { StatusPill } from '../components/StatusPill.jsx';
import { toast } from '../components/Toaster.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtRelative } from '../utils/format.js';
import { voiceApi } from '../components/voice/voiceApi.js';
import '../assets/pages/voice.css';

const percent = (value) => value == null ? '—' : `${(Number(value) * 100).toFixed(1)}%`;

function NewSetDialog({ onClose, onCreated }) {
  const [name, setName] = useState('');
  const [saving, setSaving] = useState(false);

  async function submit(event) {
    event.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    try {
      const created = await voiceApi.createVoiceSet({ name: name.trim() });
      toast.success('Đã tạo voice set');
      onCreated(created);
    } catch (error) {
      toast.error(`Không tạo được voice set: ${error.message}`);
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop voice-modal-backdrop" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <form aria-labelledby="new-voice-set-title" aria-modal="true" className="prototype-modal voice-modal" role="dialog" onSubmit={submit}>
        <div className="modal-header">
          <div>
            <h2 id="new-voice-set-title">New voice set</h2>
            <p>Tạo một bộ audio để gán reference và đo độ chính xác Jarvis.</p>
          </div>
          <button aria-label="Đóng" className="ghost-button btn-sm" type="button" onClick={onClose}>×</button>
        </div>
        <label className="modal-field">
          <span>Tên voice set</span>
          <input autoFocus className="ds-input" maxLength={100} placeholder="Ví dụ: Office commands" value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose}>Hủy</button>
          <button className="primary-button" disabled={!name.trim() || saving} type="submit">{saving ? 'Đang tạo…' : 'Tạo set'}</button>
        </div>
      </form>
    </div>
  );
}

export default function VoiceEval() {
  const navigate = useNavigate();
  const { slug } = useProject();
  const base = `/projects/${slug}/voice`;
  const sets = useApi(voiceApi.voiceSets);
  const engine = useApi(voiceApi.voiceEngine);
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState(null);

  async function remove(set) {
    const confirmed = await confirmDialog({
      title: 'Xóa voice set',
      message: `Xóa “${set.name}”? Toàn bộ clip, audio và kết quả run trong set cũng sẽ bị xóa.`,
      confirmLabel: 'Xóa set',
      danger: true,
    });
    if (!confirmed) return;
    setDeleting(set.id);
    try {
      await voiceApi.deleteVoiceSet(set.id);
      toast.success(`Đã xóa “${set.name}”`);
      sets.reload();
    } catch (error) {
      toast.error(`Không xóa được voice set: ${error.message}`);
    } finally {
      setDeleting(null);
    }
  }

  const config = engine.data?.config;

  return (
    <div className="page-shell voice-page">
      <PageHeader
        breadcrumbs={[{ label: 'Runs' }, { label: 'Voice Eval' }]}
        title="Voice Eval"
        subtitle="Đo Jarvis nghe đúng đến đâu trên các file audio đã gán reference."
        description="Upload clip tiếng Anh, gán câu nói thật rồi chạy qua đúng pipeline Jarvis Ear."
        actions={<button className="primary-button" type="button" onClick={() => setCreating(true)}>+ New voice set</button>}
      />

      <section className={`voice-engine-banner ${engine.data?.available ? 'is-ready' : 'is-unavailable'}`} aria-live="polite">
        <span className="voice-engine-icon" aria-hidden="true">{engine.data?.available ? '✓' : '!'}</span>
        <div>
          <h2>{engine.loading ? 'Đang kiểm tra Jarvis Ear…' : engine.data?.available ? 'Jarvis Ear sẵn sàng' : 'Jarvis Ear chưa sẵn sàng'}</h2>
          {engine.error ? (
            <p>{engine.error.message}</p>
          ) : engine.data ? (
            <p>
              {engine.data.available ? 'Các run mới có thể bắt đầu.' : engine.data.error || 'Không tìm thấy binary.'}
              {config && <> Locale <strong>{config.locale}</strong> · Wake words <strong>{config.wake_words.join(', ')}</strong></>}
            </p>
          ) : null}
        </div>
      </section>

      <section className="voice-section">
        <div className="section-header voice-section-header">
          <div><h2>Voice sets</h2><p>{sets.data?.length ?? 0} bộ audio kiểm thử</p></div>
        </div>
        <div className="table-shell voice-table-shell">
          <table className="voice-table">
            <thead>
              <tr><th>Tên set</th><th>Clip</th><th>Đã gán nhãn</th><th>WER gần nhất</th><th>Run gần nhất</th><th aria-label="Hành động" /></tr>
            </thead>
            <tbody>
              {tableBody(sets, 6, (rows) => rows.map((set) => (
                <tr key={set.id} className="voice-clickable-row" onClick={() => navigate(`${base}/sets/${set.id}`)}>
                  <td><Link className="voice-set-link" to={`${base}/sets/${set.id}`}>{set.name}</Link><span className="voice-cell-sub">Tạo {fmtRelative(set.created_at)}</span></td>
                  <td>{set.clips_total}</td>
                  <td><span className="voice-annotation-count">{set.annotated_count}/{set.clips_total}</span></td>
                  <td><strong className="voice-metric-value">{percent(set.last_run?.wer)}</strong></td>
                  <td>{set.last_run ? <div><span>{set.last_run.name}</span><StatusPill status={set.last_run.status} /></div> : <span className="voice-muted">Chưa có run</span>}</td>
                  <td className="voice-row-actions">
                    <button className="ghost-button btn-sm voice-delete-button" disabled={deleting === set.id} type="button" onClick={(e) => { e.stopPropagation(); remove(set); }}>{deleting === set.id ? 'Đang xóa…' : 'Xóa'}</button>
                  </td>
                </tr>
              )), 'Chưa có voice set. Tạo set đầu tiên để bắt đầu.')}
            </tbody>
          </table>
        </div>
      </section>
      {creating && <NewSetDialog onClose={() => setCreating(false)} onCreated={(set) => navigate(`${base}/sets/${set.id}`)} />}
    </div>
  );
}
