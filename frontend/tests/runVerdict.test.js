import assert from 'node:assert/strict';
import test from 'node:test';
import {
  VERDICT_LABELS,
  hasErrorCell,
  metricStatsOf,
  rowVerdict,
  scoresOf,
} from '../src/utils/runVerdict.js';

// Ba trace phơi ra đúng ba chỗ trang Run detail từng lệch với báo cáo HTML.
// Số kỳ vọng dưới đây lấy từ chính backend: compute_stats() trong
// services/run_eval/report.py chạy trên cùng bộ dữ liệu này.
const RESULTS = [
  // Trung bình = 0.75 nên engine ghi verdict "pass", nhưng accuracy 0.6 < ngưỡng
  { index: 0, score: 0.75, verdict: 'pass', criteria_scores: { faithfulness: 0.9, accuracy: 0.6 } },
  // Có ô null (judge timeout) — không phải điểm 0
  { index: 1, score: 0.8, verdict: 'pass', criteria_scores: { faithfulness: 0.8, accuracy: null } },
  { index: 2, score: 0.4, verdict: 'fail', criteria_scores: { faithfulness: 0.4, accuracy: 0.4 } },
];

test('all-pass rule thắng verdict trung bình của engine', () => {
  assert.equal(RESULTS[0].verdict, 'pass'); // engine nói pass…
  assert.equal(rowVerdict(RESULTS[0]), 'warn'); // …nhưng có metric dưới ngưỡng
  assert.equal(VERDICT_LABELS[rowVerdict(RESULTS[0])], 'Không đạt');
});

test('trace có ô chưa chấm được là "Ưu tiên", không phải "Đạt"', () => {
  assert.ok(hasErrorCell(RESULTS[1]));
  assert.equal(rowVerdict(RESULTS[1]), 'fail');
});

test('ô null không bị tính thành 0 điểm', () => {
  // Number(null) === 0 nên lọc sai là accuracy tụt từ 0.50 xuống 0.33
  assert.deepEqual(scoresOf(RESULTS[1]), [0.8]);
  const accuracy = metricStatsOf(RESULTS).find((m) => m.key === 'accuracy');
  assert.equal(accuracy.avg, 0.5);
  assert.equal(accuracy.count, 2);
  assert.equal(accuracy.na, 1);
  assert.equal(accuracy.severe, 1);
});

test('tổng hợp khớp compute_stats() của báo cáo HTML', () => {
  const verdicts = RESULTS.map(rowVerdict);
  assert.equal(verdicts.filter((v) => v === 'pass').length, 0);
  assert.equal(verdicts.filter((v) => v === 'warn').length, 1);
  assert.equal(verdicts.filter((v) => v === 'fail').length, 2);
  assert.equal(RESULTS.filter((r) => scoresOf(r).some((s) => s < 0.5)).length, 1); // severe
  assert.equal(RESULTS.filter(hasErrorCell).length, 1); // error
  assert.deepEqual(
    metricStatsOf(RESULTS).map((m) => [m.key, Number(m.avg.toFixed(4))]),
    [['accuracy', 0.5], ['faithfulness', 0.7]]
  );
});
