const normalizeColumn = (value) =>
  String(value || '').trim().toLowerCase().replace(/[\s-]+/g, '_');

/** Chỉ khớp TOÀN BỘ tên cột; `expected_output` không được nhận nhầm là `output`. */
export function guessColumn(columns, candidates) {
  const wanted = new Set(candidates.map(normalizeColumn));
  return columns.find((column) => wanted.has(normalizeColumn(column))) || '';
}

// `requireExpected`: chỉ ép buộc map Expected khi evaluation set đang chọn có
// evaluator THỰC SỰ cần đáp án chuẩn (answer-correctness, context-recall...) —
// còn lại (mặc định Golden-match/LLM-judge generic, hoặc set không đọc reference)
// thì bỏ trống Expected vẫn cho qua, Golden-match tự ra "không tính được" cho
// dòng thiếu chứ không chặn cả run.
export function mappingProblem(mapping, { requireExpected = true } = {}) {
  if (!mapping.output) return 'Dataset chưa có cột output thật để chấm.';
  if (requireExpected && !mapping.expected) {
    return 'Dataset chưa có cột expected output để đối chiếu.';
  }
  if (mapping.expected && mapping.output === mapping.expected) {
    return 'Output và Expected phải là hai cột khác nhau; không được chấm đáp án chuẩn như output thật.';
  }
  return '';
}

// Field 'column'-source thoả bằng cột trùng tên HOẶC cột đã map trong mapping.extra.
// Field 'input'/'output'/'expected' thoả bằng chính ô mapping tương ứng.
export function isNeedSatisfied(need, columns, mapping) {
  if (need.source === 'column') {
    return columns.includes(need.field) || Boolean(mapping.extra?.[need.field]);
  }
  return Boolean(mapping[need.source]);
}

export function missingNeeds(needs, columns, mapping) {
  return needs.filter((n) => !isNeedSatisfied(n, columns, mapping));
}
