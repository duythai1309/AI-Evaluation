import { fmtScore } from '../utils/format.js';

/**
 * Heatmap metric × case — dùng chung cho Offline Eval (RunDetail) và Online Eval
 * (OnlineEvalDetail).
 *
 * Bucket là TỪNG CASE cụ thể (đánh số theo thứ tự trong danh sách), không gộp theo
 * chủ đề: không có cột category nào đáng tin để nhóm, và số thứ tự vẫn đủ để soi ra
 * case/khoảng case nào đang kéo tụt một metric.
 *
 * Hàng metric lấy nguyên thứ tự caller truyền vào — cả hai trang đều sắp yếu→mạnh
 * nên metric cần ưu tiên luôn nổi lên trên cùng.
 *
 * Hai trang khác nhau ở nhãn cột và nội dung tooltip (offline có số thứ tự câu trong
 * dataset, online có trace id), nên phần đó nhận qua props thay vì fork component.
 */

// Màu lấy từ token --heat-* (assets/pages/runs.css) — tông error/warning/success của
// Kiln, để đổi theme chỉ cần sửa CSS chứ không đụng vào đây.
const HEAT_BANDS = [
  { max: 0.24, bg: 'var(--heat-1-bg)', fg: 'var(--heat-1-fg)' }, // đỏ đậm
  { max: 0.49, bg: 'var(--heat-2-bg)', fg: 'var(--heat-2-fg)' }, // đỏ nhạt
  { max: 0.74, bg: 'var(--heat-3-bg)', fg: 'var(--heat-3-fg)' }, // vàng
  { max: Infinity, bg: 'var(--heat-4-bg)', fg: 'var(--heat-4-fg)' }, // xanh lá
];

export function heatColor(value) {
  const v = Math.max(0, Math.min(1, Number(value)));
  return HEAT_BANDS.find((band) => v <= band.max);
}

export default function RunHeatmap({
  metrics,
  rows,
  onOpenRow,
  columnLabel = (row, i) => i + 1,
  cellTitle,
  heading = 'Heatmap điểm theo câu hỏi',
  description = 'Mỗi cột là 1 case theo đúng thứ tự · mỗi ô là điểm evaluator đó chấm case đó · bấm ô để mở trace.',
}) {
  if (!rows.length || !metrics.length) return null;
  return (
    <section className="workspace-panel">
      <div className="panel-toolbar ds-panel-toolbar">
        <div>
          <h2>{heading}</h2>
          <p>{description}</p>
        </div>
      </div>
      <div className="run-heatmap-wrap">
        <table className="run-heatmap-table">
          <thead>
            <tr>
              <th className="run-heatmap-corner">Metric</th>
              {rows.map((row, i) => (
                // eslint-disable-next-line react/no-array-index-key
                <th key={i}>{columnLabel(row, i)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric}>
                <th className="run-heatmap-rowhead">{metric}</th>
                {rows.map((row, i) => {
                  const raw = row.criteria_scores?.[metric];
                  const value = raw == null ? null : Number(raw);
                  const color = value == null || !Number.isFinite(value) ? null : heatColor(value);
                  return (
                    <td
                      className="run-heatmap-cell"
                      // eslint-disable-next-line react/no-array-index-key
                      key={i}
                      onClick={() => onOpenRow(row, i)}
                      onKeyDown={(event) => event.key === 'Enter' && onOpenRow(row, i)}
                      style={color ? { background: color.bg, color: color.fg } : undefined}
                      tabIndex={0}
                      title={cellTitle(row, i, metric, value)}
                    >
                      {value == null || !Number.isFinite(value) ? '–' : fmtScore(value)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="run-heatmap-legend">
        <span className="muted">Điểm thấp</span>
        <i className="run-heatmap-legend-bar" />
        <span className="muted">Điểm cao</span>
        <span className="muted run-heatmap-legend-note">
          0.00 → 1.00 · dấu – = judge lỗi/timeout · bấm ô để mở trace
        </span>
      </div>
    </section>
  );
}
