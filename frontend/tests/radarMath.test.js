import assert from 'node:assert/strict';
import test from 'node:test';
import {
  axisLabelPos,
  pickBest,
  polygonPath,
  polygonPoints,
  seriesColor,
} from '../src/components/compare/radarMath.js';

const near = (a, b, msg) => assert.ok(Math.abs(a - b) < 1e-9, `${msg}: ${a} ≠ ${b}`);

test('polygonPoints: trục đầu ở đỉnh trên, đi theo chiều kim đồng hồ', () => {
  const pts = polygonPoints([1, 1, 1, 1], 100, 100, 50);
  assert.equal(pts.length, 4);
  near(pts[0].x, 100, 'top.x'); near(pts[0].y, 50, 'top.y');
  near(pts[1].x, 150, 'right.x'); near(pts[1].y, 100, 'right.y');
  near(pts[2].x, 100, 'bottom.x'); near(pts[2].y, 150, 'bottom.y');
  near(pts[3].x, 50, 'left.x'); near(pts[3].y, 100, 'left.y');
});

test('polygonPoints: giá trị tỉ lệ với bán kính, null giữ chỗ bằng null, ngoài 0–1 bị kẹp', () => {
  const pts = polygonPoints([0.5, null, 2, -1], 0, 0, 100);
  near(pts[0].y, -50, 'nửa bán kính');
  assert.equal(pts[1], null);
  near(pts[2].y, 100, 'kẹp về 1');
  near(pts[3].x, 0, 'kẹp về 0 → tâm'); near(pts[3].y, 0, 'kẹp về 0 → tâm');
});

test('polygonPath: đủ điểm thì khép kín, thiếu điểm thì hở tại chỗ thiếu', () => {
  const full = polygonPath(polygonPoints([1, 1, 1], 0, 0, 10));
  assert.ok(full.startsWith('M'));
  assert.ok(full.trim().endsWith('Z'));
  const open = polygonPath(polygonPoints([1, null, 1, 1], 0, 0, 10));
  assert.ok(!open.includes('Z'));
  // 4 trục thiếu 1 → chỉ còn đoạn 2→3 và 3→0, tức 1 lệnh M và 2 lệnh L
  assert.equal((open.match(/M/g) || []).length, 1);
  assert.equal((open.match(/L/g) || []).length, 2);
  assert.equal(polygonPath([null, null]), '');
});

test('axisLabelPos: nhãn nằm ngoài vòng, neo chữ theo phía', () => {
  const top = axisLabelPos(0, 4, 100, 100, 50, 12);
  near(top.y, 38, 'trên: cách vòng 12px');
  assert.equal(top.anchor, 'middle');
  const right = axisLabelPos(1, 4, 100, 100, 50, 12);
  assert.ok(right.x > 150);
  assert.equal(right.anchor, 'start');
  const left = axisLabelPos(3, 4, 100, 100, 50, 12);
  assert.ok(left.x < 50);
  assert.equal(left.anchor, 'end');
});

test('pickBest: overall cao nhất, hoà thì run mới nhất, toàn null thì null', () => {
  assert.equal(
    pickBest([{ run_id: 'a', overall: 0.4 }, { run_id: 'b', overall: 0.9 }]),
    'b'
  );
  assert.equal(
    pickBest([
      { run_id: 'a', overall: 0.9, created_at: '2026-09-19T10:00:00' },
      { run_id: 'b', overall: 0.9, created_at: '2026-09-21T10:00:00' },
    ]),
    'b'
  );
  assert.equal(pickBest([{ run_id: 'a', overall: null }, { run_id: 'b', overall: null }]), null);
  assert.equal(pickBest([]), null);
});

test('seriesColor: best lấy primary, các run khác nhạt dần theo thứ tự', () => {
  assert.equal(seriesColor(0, true), '#415CF5');
  assert.equal(seriesColor(3, true), '#415CF5');
  assert.equal(seriesColor(0, false), '#7dc4e8');
  assert.notEqual(seriesColor(1, false), seriesColor(0, false));
  // quá bảng màu thì quay vòng chứ không undefined
  assert.equal(typeof seriesColor(40, false), 'string');
});
