const fileSize = (bytes) => bytes >= 1024 * 1024
  ? `${(bytes / 1024 / 1024).toFixed(1)} MB`
  : `${Math.max(1, Math.round(bytes / 1024))} KB`;

export default function ClipList({ clips, selectedId, onSelect, onDelete }) {
  return (
    <aside className="voice-clip-list" aria-label="Audio clips">
      <div className="voice-clip-list-title"><h2>Clips</h2><span>{clips.length}</span></div>
      <div className="voice-clip-items">
        {clips.map((clip, index) => (
          <button key={clip.id} aria-current={clip.id === selectedId ? 'true' : undefined} className={`voice-clip-item ${clip.id === selectedId ? 'is-selected' : ''}`} type="button" onClick={() => onSelect(clip.id)}>
            <span className={`voice-clip-state ${clip.reference?.trim() ? 'is-annotated' : ''}`} aria-label={clip.reference?.trim() ? 'Đã gán nhãn' : 'Chưa gán nhãn'}>{clip.reference?.trim() ? '✓' : index + 1}</span>
            <span className="voice-clip-copy"><strong title={clip.filename}>{clip.filename}</strong><small>{fileSize(clip.size_bytes)} · {clip.reference?.trim() ? 'Đã gán nhãn' : 'Chưa gán nhãn'}</small></span>
            <span className="voice-clip-delete" role="button" tabIndex={0} aria-label={`Xóa ${clip.filename}`} onClick={(e) => { e.stopPropagation(); onDelete(clip); }} onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); onDelete(clip); } }}>×</span>
          </button>
        ))}
      </div>
    </aside>
  );
}
