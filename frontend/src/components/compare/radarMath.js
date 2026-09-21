// Hình học cho RadarChart — thuần hàm, không đụng DOM, để test bằng node --test.
//
// Quy ước: trục 0 ở đỉnh trên, các trục kế tiếp đi theo chiều kim đồng hồ
// (giống radar của Kiln). Giá trị 0–1 tương ứng tâm → vòng ngoài.

// Best luôn là primary; các run khác nhạt dần theo thứ tự (Kiln: một đường nổi, còn lại mờ).
export const BEST_COLOR = '#415CF5';
export const SERIES_COLORS = ['#7dc4e8', '#c9c9cf', '#d9d9de', '#e6e6ea', '#b8bcc9', '#d0d4e0', '#dfe2eb'];

export function seriesColor(rank, isBest) {
  if (isBest) return BEST_COLOR;
  return SERIES_COLORS[rank % SERIES_COLORS.length];
}

export function axisAngle(index, count) {
  return -Math.PI / 2 + (2 * Math.PI * index) / count;
}

const clamp01 = (v) => Math.min(1, Math.max(0, Number(v)));

export function pointAt(index, count, value, cx, cy, r) {
  const angle = axisAngle(index, count);
  const radius = r * clamp01(value);
  return { x: cx + radius * Math.cos(angle), y: cy + radius * Math.sin(angle) };
}

// null (trục run này không có điểm) → null giữ chỗ, để đa giác hở đúng chỗ đó.
export function polygonPoints(values, cx, cy, r) {
  const n = values.length;
  return values.map((v, i) => (v == null || Number.isNaN(Number(v)) ? null : pointAt(i, n, v, cx, cy, r)));
}

// Path SVG: đủ điểm thì khép kín (Z); thiếu điểm thì chỉ nối các cặp kề nhau
// đều có giá trị, nên hình hở tại trục thiếu thay vì "kéo" qua tâm gây hiểu nhầm.
export function polygonPath(points) {
  const n = points.length;
  if (!n) return '';
  const fmt = (p) => `${round(p.x)} ${round(p.y)}`;
  if (points.every(Boolean)) {
    return `M${points.map(fmt).join(' L')} Z`;
  }
  const parts = [];
  let open = false;
  for (let i = 0; i < n; i += 1) {
    const a = points[i];
    const b = points[(i + 1) % n];
    if (!a || !b) {
      open = false;
      continue;
    }
    if (!open) {
      parts.push(`M${fmt(a)}`);
      open = true;
    }
    parts.push(`L${fmt(b)}`);
  }
  return parts.join(' ');
}

// Vị trí nhãn trục: ngoài vòng `gap` px, neo chữ theo phía để không đè lên lưới.
export function axisLabelPos(index, count, cx, cy, r, gap = 14) {
  const angle = axisAngle(index, count);
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const x = cx + (r + gap) * cos;
  const y = cy + (r + gap) * sin;
  let anchor = 'middle';
  if (cos > 0.15) anchor = 'start';
  else if (cos < -0.15) anchor = 'end';
  // Nhãn phía trên đẩy lên, phía dưới đẩy xuống — để cả 2 dòng chữ nằm ngoài vòng.
  let baseline = 'middle';
  if (sin < -0.85) baseline = 'bottom';
  else if (sin > 0.85) baseline = 'top';
  return { x, y, anchor, baseline };
}

// Cùng luật với backend compare.py: overall cao nhất, hoà → created_at mới nhất.
export function pickBest(series) {
  let best = null;
  for (const s of series) {
    if (s.overall == null) continue;
    if (
      best === null ||
      s.overall > best.overall ||
      (s.overall === best.overall && String(s.created_at ?? '') > String(best.created_at ?? ''))
    ) {
      best = s;
    }
  }
  return best ? best.run_id : null;
}

function round(v) {
  return Math.round(v * 100) / 100;
}
