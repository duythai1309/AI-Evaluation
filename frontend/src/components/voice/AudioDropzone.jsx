import { useRef, useState } from 'react';

export default function AudioDropzone({ busy, rejected, onFiles }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);

  function take(files) {
    setDragging(false);
    onFiles(Array.from(files || []));
  }

  return (
    <div>
      <button
        className={`voice-dropzone ${dragging ? 'is-dragging' : ''}`}
        disabled={busy}
        type="button"
        onClick={() => inputRef.current?.click()}
        onDragEnter={(e) => { e.preventDefault(); setDragging(true); }}
        onDragOver={(e) => e.preventDefault()}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false); }}
        onDrop={(e) => { e.preventDefault(); take(e.dataTransfer.files); }}
      >
        <span className="voice-dropzone-icon" aria-hidden="true">↑</span>
        <span><strong>{busy ? 'Đang upload…' : 'Kéo audio vào đây hoặc chọn file'}</strong><small>MP3, MP4, M4A hoặc WAV · tối đa 25 MB mỗi file · clip tối đa 55 giây</small></span>
      </button>
      <input ref={inputRef} hidden multiple accept=".mp3,.mp4,.m4a,.wav,audio/*" type="file" onChange={(e) => { take(e.target.files); e.target.value = ''; }} />
      {rejected?.length > 0 && (
        <div className="voice-rejected-files" role="alert">
          <strong>{rejected.length} file không được upload</strong>
          <ul>{rejected.map((item, index) => <li key={`${item.filename}-${index}`}><span>{item.filename}</span> — {item.reason}</li>)}</ul>
        </div>
      )}
    </div>
  );
}
