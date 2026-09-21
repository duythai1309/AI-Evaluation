import { seriesColor } from './radarMath.js';

// Legend bên phải radar: chấm màu + tên run (+ dataset nhỏ); bấm để ẩn/hiện;
// run best có badge NEW BEST (như Kiln).
export default function CompareLegend({ series, hidden, bestId, onToggle }) {
  const hiddenSet = hidden ?? new Set();
  return (
    <ul className="compare-legend" aria-label="Các run đang so sánh">
      {series.map((s, i) => {
        const isBest = s.run_id === bestId;
        const off = hiddenSet.has(s.run_id);
        return (
          <li className={`compare-legend-row ${off ? 'is-hidden' : ''} ${isBest ? 'is-best' : ''}`} key={s.run_id}>
            <button
              aria-pressed={!off}
              className="compare-legend-btn"
              title={off ? 'Hiện run này trên radar' : 'Ẩn run này khỏi radar'}
              type="button"
              onClick={() => onToggle?.(s.run_id)}
            >
              <span className="compare-legend-dot" style={{ background: seriesColor(i, isBest) }} />
              <span className="compare-legend-text">
                <span className="compare-legend-name">{s.name}</span>
                {s.dataset && <span className="compare-legend-sub">{s.dataset}</span>}
              </span>
              {isBest && <span className="compare-best-badge">NEW BEST</span>}
            </button>
          </li>
        );
      })}
    </ul>
  );
}
