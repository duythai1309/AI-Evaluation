import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import { toast } from '../Toaster.jsx';
import { useAudioBlob } from './useAudioBlob.js';

const AnnotatePanel = forwardRef(function AnnotatePanel({ clip, hasNext, onSave }, ref) {
  const audioRef = useRef(null);
  const [draft, setDraft] = useState(clip?.reference || '');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(true);
  const audio = useAudioBlob(clip?.id);

  useEffect(() => {
    setDraft(clip?.reference || '');
    setSaved(true);
  }, [clip?.id, clip?.reference]);

  async function save(moveNext = false) {
    if (!clip || saving || (saved && !moveNext)) return;
    setSaving(true);
    try {
      await onSave(draft, moveNext);
      setSaved(true);
    } catch (error) {
      toast.error(`Không lưu được reference: ${error.message}`);
    } finally {
      setSaving(false);
    }
  }

  useImperativeHandle(ref, () => ({
    togglePlayback() {
      const player = audioRef.current;
      if (!player) return;
      if (player.paused) player.play().catch(() => {});
      else player.pause();
    },
  }));

  if (!clip) return null;

  return (
    <section className="voice-annotate-panel">
      <div className="voice-annotate-heading">
        <div><span>Đang gán nhãn</span><h2>{clip.filename}</h2></div>
        <span className={`voice-save-state ${saving ? 'is-saving' : ''}`}>{saving ? 'Đang lưu…' : saved ? 'Đã lưu' : 'Chưa lưu'}</span>
      </div>

      <div className="voice-audio-player">
        {audio.loading ? <p>Đang tải audio…</p> : audio.error ? <p role="alert">Không tải được audio: {audio.error.message}</p> : <audio ref={audioRef} controls preload="metadata" src={audio.url || undefined} />}
        <small><kbd>Space</kbd> phát / dừng khi không nhập text</small>
      </div>

      <label className="voice-reference-field">
        <span>Reference transcript</span>
        <textarea
          className="ds-textarea"
          placeholder="Nhập chính xác câu tiếng Anh được nói trong clip…"
          rows={6}
          value={draft}
          onBlur={() => save(false)}
          onChange={(e) => { setDraft(e.target.value); setSaved(false); }}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
              e.preventDefault();
              save(true);
            }
          }}
        />
      </label>
      <div className="voice-annotate-footer">
        <p><kbd>Alt</kbd> + <kbd>↑</kbd>/<kbd>↓</kbd> đổi clip</p>
        <button className="primary-button" disabled={saving} type="button" onClick={() => save(true)}>{saving ? 'Đang lưu…' : hasNext ? 'Lưu & clip tiếp theo' : 'Lưu reference'} <span className="voice-key-hint">⌘↵</span></button>
      </div>
    </section>
  );
});

export default AnnotatePanel;
