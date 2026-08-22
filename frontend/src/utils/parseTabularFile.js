// Parse file dạng bảng ở browser (CSV/JSONL/JSON) — dùng chung giữa Upload Dataset
// và Data Builder (chế độ "Tôi đã có sẵn đầu vào"), để hai nơi đọc file theo đúng
// một luật thay vì hai bản chép tay dễ lệch nhau.

// CSV parser nhỏ hỗ trợ quoted fields ("a,b" và "" escape)
function parseCSV(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQ = false;
  for (let i = 0; i < text.length; i += 1) {
    const c = text[i];
    if (inQ) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"';
          i += 1;
        } else inQ = false;
      } else field += c;
    } else if (c === '"') inQ = true;
    else if (c === ',') {
      row.push(field);
      field = '';
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i += 1;
      row.push(field);
      if (row.some((x) => x !== '')) rows.push(row);
      row = [];
      field = '';
    } else field += c;
  }
  row.push(field);
  if (row.some((x) => x !== '')) rows.push(row);
  return rows;
}

// Trả về {columns, rows, rejects, lines} — rows: object theo cột; rejects: [{line, reason}]
export function parseTabularFile(name, text) {
  const ext = name.toLowerCase().split('.').pop();
  const rejects = [];
  if (ext === 'csv') {
    const raw = parseCSV(text);
    if (raw.length < 2) throw new Error('File CSV cần dòng header + ít nhất 1 dòng dữ liệu.');
    const columns = raw[0].map((c) => c.trim());
    const rows = [];
    raw.slice(1).forEach((r, i) => {
      if (r.length !== columns.length) {
        rejects.push({ line: i + 2, reason: `Số cột ${r.length} ≠ header (${columns.length})` });
        return;
      }
      rows.push(Object.fromEntries(columns.map((c, j) => [c, r[j]])));
    });
    return { columns, rows, rejects, lines: raw.length - 1 };
  }
  if (ext === 'jsonl') {
    const lines = text.split(/\r?\n/).filter((l) => l.trim() !== '');
    const rows = [];
    lines.forEach((l, i) => {
      try {
        const obj = JSON.parse(l);
        if (obj && typeof obj === 'object' && !Array.isArray(obj)) rows.push(obj);
        else rejects.push({ line: i + 1, reason: 'Dòng không phải JSON object' });
      } catch {
        rejects.push({ line: i + 1, reason: 'JSON không hợp lệ' });
      }
    });
    if (!rows.length) throw new Error('File JSONL không có dòng hợp lệ nào.');
    const columns = [...new Set(rows.flatMap((r) => Object.keys(r)))];
    return { columns, rows, rejects, lines: lines.length };
  }
  if (ext === 'json') {
    let data;
    try {
      data = JSON.parse(text);
    } catch (e) {
      throw new Error(`File JSON không hợp lệ: ${e.message}`);
    }
    if (!Array.isArray(data)) throw new Error('File JSON phải là mảng các object.');
    const rows = data.filter((r) => r && typeof r === 'object' && !Array.isArray(r));
    if (!rows.length) throw new Error('Mảng JSON không có object hợp lệ nào.');
    const columns = [...new Set(rows.flatMap((r) => Object.keys(r)))];
    return { columns, rows, rejects, lines: data.length };
  }
  throw new Error(`Chưa hỗ trợ định dạng .${ext} — dùng CSV, JSONL hoặc JSON.`);
}
