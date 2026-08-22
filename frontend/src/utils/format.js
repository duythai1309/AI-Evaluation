// Các hàm format dùng chung cho pages.
const nf = new Intl.NumberFormat('en-US');

export const fmtNumber = (n) => (n == null ? '—' : nf.format(n));

export function fmtDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleDateString('vi-VN');
}

export function fmtDateTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return `${d.toLocaleDateString('vi-VN')} ${d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })}`;
}

export const fmtScore = (score) => (score == null ? '—' : Number(score).toFixed(2));

// "hôm nay" / "N ngày trước" / "N tuần trước" cho mốc gần, còn lại dd/mm/yyyy
export function fmtRelative(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  const days = Math.floor((Date.now() - d.getTime()) / 86400000);
  if (days <= 0) return 'hôm nay';
  if (days < 7) return `${days} ngày trước`;
  if (days < 30) return `${Math.floor(days / 7)} tuần trước`;
  return d.toLocaleDateString('vi-VN');
}

export function scoreClass(score) {
  if (score == null) return 's-na';
  const s = Number(score);
  return s >= 0.8 ? 's-hi' : s >= 0.5 ? 's-mid' : 's-lo';
}

export function initials(name) {
  return String(name || '')
    .split(/\s+/)
    .map((w) => w[0])
    .join('')
    .slice(-2)
    .toUpperCase();
}
