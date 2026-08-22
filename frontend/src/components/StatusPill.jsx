import { fmtScore, scoreClass } from '../utils/format.js';

const STATUS_LABEL = {
  done: 'hoàn tất',
  running: 'đang chạy',
  pending: 'đang chờ',
  queued: 'đang chờ',
  failed: 'thất bại',
};

const STATUS_CLASS = { pending: 'queued' };

// Pill trạng thái run: done | running | pending | failed (+ progress khi đang chạy)
export function StatusPill({ status, progress }) {
  const cls = STATUS_CLASS[status] || status;
  return (
    <div className="status-cell">
      <span className={`status-pill s-${cls}`}>
        <span aria-hidden="true" className="dot" />
        {STATUS_LABEL[status] || status}
      </span>
      {status === 'running' && progress != null && <span className="progress">{progress}%</span>}
    </div>
  );
}

export function ScoreCell({ score }) {
  return <span className={`score-cell ${scoreClass(score)}`}>{fmtScore(score)}</span>;
}
