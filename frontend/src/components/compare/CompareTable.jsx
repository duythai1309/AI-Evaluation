import { seriesColor } from './radarMath.js';

const fmt = (v) => (v == null ? '—' : Number(v).toFixed(2));

// Bảng run × evaluator + cột Tổng. Ô cao nhất mỗi cột in đậm; null → "—".
export default function CompareTable({ axes, series, bestId }) {
  const maxOf = (pick) => {
    const vals = series.map(pick).filter((v) => v != null);
    return vals.length ? Math.max(...vals) : null;
  };
  const colMax = axes.map((a) => maxOf((s) => s.scores?.[a.code] ?? null));
  const overallMax = maxOf((s) => s.overall);

  return (
    <div className="tbl-wrap compare-table">
      <div className="tbl-scroll">
        <table className="tbl">
          <thead>
            <tr>
              <th scope="col">Run</th>
              {axes.map((a) => (
                <th className="right" key={a.code} scope="col" title={a.code}>
                  {a.label}
                </th>
              ))}
              <th className="right" scope="col">Tổng</th>
            </tr>
          </thead>
          <tbody>
            {series.map((s, i) => (
              <tr key={s.run_id}>
                <td>
                  <div className="run-name compare-table-run">
                    <span className="compare-legend-dot" style={{ background: seriesColor(i, s.run_id === bestId) }} />
                    <span className="n">{s.name}</span>
                    <span className="id">{s.run_id}</span>
                  </div>
                </td>
                {axes.map((a, j) => {
                  const v = s.scores?.[a.code] ?? null;
                  const top = v != null && colMax[j] != null && v === colMax[j];
                  return (
                    <td
                      className={`right ${top ? 'is-top' : ''}`}
                      key={a.code}
                      title={v == null ? 'Run này không có evaluator này' : `${s.coverage?.[a.code] ?? 0} rows góp điểm`}
                    >
                      {fmt(v)}
                    </td>
                  );
                })}
                <td className={`right ${s.overall != null && s.overall === overallMax ? 'is-top' : ''}`}>
                  {fmt(s.overall)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
