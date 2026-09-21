import { useState } from 'react';
import { axisLabelPos, polygonPath, polygonPoints, seriesColor } from './radarMath.js';

// Radar so sánh run — SVG thuần, không thư viện. Mẫu: radar của Kiln (lục giác,
// lưới đa giác nhạt, một đường primary nổi, các đường khác nhạt).
//
// Props:
//   axes:   [{ code, label }]          — ≥ 3 trục; ít hơn thì trang không render chart này
//   series: [{ run_id, name, scores, coverage }]
//   hidden: Set<run_id>                — series bị ẩn từ legend
//   bestId: run_id nổi màu primary
//   onHover?: (info | null) => void    — info = { run, axis, value, coverage }

const SIZE = 520;
const CX = SIZE / 2;
const CY = SIZE / 2;
const RADIUS = 188;
const RINGS = 5;
const LABEL_GAP = 22;

// Nhãn dài → 2 dòng, cắt ở khoảng trắng gần giữa nhất (Kiln: "Assignee\nAccuracy").
function splitLabel(label, max = 13) {
  const text = String(label ?? '');
  if (text.length <= max || !text.includes(' ')) return [text];
  const words = text.split(' ');
  let best = [text, ''];
  let bestGap = Infinity;
  for (let i = 1; i < words.length; i += 1) {
    const a = words.slice(0, i).join(' ');
    const b = words.slice(i).join(' ');
    const gap = Math.abs(a.length - b.length);
    if (gap < bestGap) {
      bestGap = gap;
      best = [a, b];
    }
  }
  return best;
}

export default function RadarChart({ axes, series, hidden, bestId, onHover }) {
  const [tip, setTip] = useState(null);
  const n = axes.length;
  const hiddenSet = hidden ?? new Set();

  const rings = Array.from({ length: RINGS }, (_, i) =>
    polygonPath(polygonPoints(Array(n).fill((i + 1) / RINGS), CX, CY, RADIUS))
  );
  const outer = polygonPoints(Array(n).fill(1), CX, CY, RADIUS);

  // Vẽ best sau cùng để nó nổi lên trên các đường nhạt.
  const visible = series.filter((s) => !hiddenSet.has(s.run_id));
  const ordered = [...visible.filter((s) => s.run_id !== bestId), ...visible.filter((s) => s.run_id === bestId)];
  const colorOf = (s) => seriesColor(series.findIndex((x) => x.run_id === s.run_id), s.run_id === bestId);

  function show(run, axis, point, value) {
    const coverage = run.coverage?.[axis.code] ?? 0;
    const info = { run, axis, value, coverage, x: point.x, y: point.y };
    setTip(info);
    onHover?.(info);
  }
  function hide() {
    setTip(null);
    onHover?.(null);
  }

  return (
    <div className="radar-wrap">
      <svg className="radar-svg" role="img" viewBox={`0 0 ${SIZE} ${SIZE}`} aria-label="Radar so sánh run">
        {/* nền lục giác nhạt + lưới */}
        <path className="radar-ring is-outer" d={rings[RINGS - 1]} />
        {rings.slice(0, -1).map((d, i) => (
          <path className="radar-ring" d={d} key={i} />
        ))}
        {outer.map((p, i) => (
          <line className="radar-axis" key={axes[i].code} x1={CX} x2={p.x} y1={CY} y2={p.y} />
        ))}

        {/* nhãn trục */}
        {axes.map((axis, i) => {
          const pos = axisLabelPos(i, n, CX, CY, RADIUS, LABEL_GAP);
          const lines = splitLabel(axis.label);
          const lineH = 17;
          let firstDy = 0;
          if (pos.baseline === 'bottom') firstDy = -(lines.length - 1) * lineH;
          else if (pos.baseline === 'middle') firstDy = -((lines.length - 1) * lineH) / 2;
          return (
            <text
              className="radar-label"
              dominantBaseline={pos.baseline === 'top' ? 'hanging' : pos.baseline === 'bottom' ? 'auto' : 'middle'}
              key={axis.code}
              textAnchor={pos.anchor}
              x={pos.x}
              y={pos.y}
            >
              {lines.map((line, j) => (
                <tspan dy={j === 0 ? firstDy : lineH} key={j} x={pos.x}>
                  {line}
                </tspan>
              ))}
            </text>
          );
        })}

        {/* đa giác từng run */}
        {ordered.map((s) => {
          const values = axes.map((a) => s.scores?.[a.code] ?? null);
          const pts = polygonPoints(values, CX, CY, RADIUS);
          const color = colorOf(s);
          const isBest = s.run_id === bestId;
          const closed = pts.every(Boolean);
          return (
            <g className={`radar-series ${isBest ? 'is-best' : ''}`} key={s.run_id}>
              <path
                d={polygonPath(pts)}
                fill={closed ? color : 'none'}
                // Best 6% như spec; các run nhạt chồng lên nhau 6% sẽ đục tâm — hạ còn 3%.
                fillOpacity={closed ? (isBest ? 0.06 : 0.03) : 0}
                stroke={color}
              />
              {pts.map((p, i) =>
                p ? (
                  <circle
                    aria-label={`${s.name} · ${axes[i].label} · ${Number(values[i]).toFixed(2)} (${s.coverage?.[axes[i].code] ?? 0} rows)`}
                    className="radar-dot"
                    cx={p.x}
                    cy={p.y}
                    fill={color}
                    key={axes[i].code}
                    r={5}
                    tabIndex={0}
                    onBlur={hide}
                    onFocus={() => show(s, axes[i], p, values[i])}
                    onMouseEnter={() => show(s, axes[i], p, values[i])}
                    onMouseLeave={hide}
                  />
                ) : null
              )}
            </g>
          );
        })}
      </svg>

      {tip && (
        <div
          className="radar-tip"
          role="status"
          style={{ left: `${(tip.x / SIZE) * 100}%`, top: `${(tip.y / SIZE) * 100}%` }}
        >
          <b>{tip.run.name}</b> · {tip.axis.label} · {Number(tip.value).toFixed(2)}{' '}
          <span className="muted">({tip.coverage} rows)</span>
        </div>
      )}
    </div>
  );
}
