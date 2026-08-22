// Nhãn ground-truth (expected_flagged/success_criteria/expected_tools/key_points) —
// kiểu boolean hoặc list, khác văn bản tự do. Dùng chung giữa StepTable (sửa tay
// từng dòng) và UploadInputsPanel (map cột lúc nhập file) để hai nơi không lệch
// nhau cách hiểu boolean/list.
export const labelKind = (type) => (type === 'boolean' ? 'boolean' : type?.startsWith('list') ? 'list' : 'text');

export const labelText = (value, kind) => {
  if (kind === 'boolean') return value === true ? 'true' : value === false ? 'false' : '';
  if (kind === 'list') {
    if (!Array.isArray(value)) return '';
    return value.map((x) => (typeof x === 'object' && x ? JSON.stringify(x) : x)).join('\n');
  }
  return value == null ? '' : String(value);
};

// Mỗi dòng một phần tử; dòng nào gõ được JSON hợp lệ (dùng cho expected_tools dạng
// {name, args}) thì giữ nguyên object, còn lại giữ chuỗi thô (đủ cho success_criteria).
export const parseLabelLines = (raw) =>
  raw
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean)
    .map((line) => {
      try {
        return JSON.parse(line);
      } catch {
        return line;
      }
    });

// Giá trị boolean từ 1 ô CSV/JSON — dùng khi map cột nhãn lúc upload (không có ô
// chọn true/false như bảng sửa tay, phải tự suy từ chữ trong ô).
export const parseBooleanCell = (raw) =>
  ['true', '1', 'yes', 'y', 'có', 'co'].includes(String(raw ?? '').trim().toLowerCase());
