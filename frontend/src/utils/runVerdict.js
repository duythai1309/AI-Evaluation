// Kết luận của một trace Offline Eval.
//
// Bản sao JS của backend/app/services/run_eval/report.py — trang Run detail và
// báo cáo HTML phải nói CÙNG một kết luận về cùng một trace. Sửa một bên thì
// phải sửa bên kia; frontend/tests/runVerdict.test.js giữ hai bên bằng nhau.
export const PASS = 0.75;
export const SEVERE = 0.5;

export const VERDICT_LABELS = { pass: 'Đạt', warn: 'Không đạt', fail: 'Ưu tiên' };

// Ô null = judge CHƯA chấm được (timeout/rớt kết nối), không phải điểm 0. Phải
// lọc bằng `!= null` trước khi ép kiểu: Number(null) === 0 và 0 lọt qua
// Number.isFinite, nên ô lỗi sẽ bị tính thành 0 điểm và kéo tụt mọi con số.
export const scoresOf = (row) =>
  Object.values(row.criteria_scores ?? {})
    .filter((value) => value != null)
    .map(Number)
    .filter(Number.isFinite);

export const hasErrorCell = (row) =>
  Object.values(row.criteria_scores ?? {}).some((value) => value == null);

// All-pass rule: MỌI evaluator phải ≥ ngưỡng, điểm trung bình cao không bù được.
export const tracePassesAll = (row) => {
  if (row.verdict === 'error' || row.score == null) return false;
  const scores = scoresOf(row);
  return scores.length ? scores.every((score) => score >= PASS) : row.verdict === 'pass';
};

// 3 mức như báo cáo. `row.verdict` từ engine là luật KHÁC (trung bình các metric
// ≥ 0.75) nên không dùng để hiển thị: nó nói "pass" cho trace mà thẻ Overall
// ngay phía trên đang đếm là trượt.
export const rowVerdict = (row) => {
  if (hasErrorCell(row) || row.score == null || row.verdict === 'error') return 'fail';
  if (tracePassesAll(row)) return 'pass';
  return scoresOf(row).some((score) => score < SEVERE) ? 'fail' : 'warn';
};

// Trung bình từng tiêu chí — ô chưa chấm được đếm riêng vào `na`, không vào avg.
export function metricStatsOf(results) {
  const metrics = new Map();
  results.forEach((row) =>
    Object.entries(row.criteria_scores ?? {}).forEach(([key, raw]) => {
      const current =
        metrics.get(key) ?? { key, total: 0, count: 0, pass: 0, severe: 0, na: 0, rows: [] };
      metrics.set(key, current);
      const value = raw == null ? null : Number(raw);
      if (value == null || !Number.isFinite(value)) {
        current.na += 1;
        return;
      }
      current.total += value;
      current.count += 1;
      current.pass += value >= PASS ? 1 : 0;
      current.severe += value < SEVERE ? 1 : 0;
      if (value < PASS) current.rows.push(row);
    })
  );
  return Array.from(metrics.values())
    .filter((metric) => metric.count)
    .map((metric) => ({ ...metric, avg: metric.total / metric.count }))
    .sort((a, b) => a.avg - b.avg);
}
