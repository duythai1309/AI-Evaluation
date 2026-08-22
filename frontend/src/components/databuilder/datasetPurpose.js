/**
 * Mục đích của bộ dữ liệu — nơi DUY NHẤT quyết cán cân của bộ.
 *
 * Trước đây ba con số này nằm rải rác và không ai chọn: `difficulty` với
 * `must_pass_ratio` hardcode trong DataBuilder, còn tỷ lệ câu bẫy thì RƠI RA từ việc
 * xin 8 chủ đề mỗi trục (thành 50%, gấp 5 lần mặc định của backend). Một con số không
 * ai chọn thì không bảo vệ được khi có người hỏi "sao lại thế".
 *
 * Người dùng chỉ trả lời một câu hiểu được — bộ này dùng để làm gì — rồi suy ra hết.
 *
 * LƯU Ý về các con số dưới đây: chúng KHÔNG lấy từ một chuẩn nào cả, không có chuẩn
 * nào để lấy. Chúng chỉ là hai điểm neo phản ánh đúng một đánh đổi có thật: càng nhiều
 * câu bẫy và câu khó thì càng dễ tìm ra chỗ app vỡ, nhưng tỷ lệ pass đo được càng xa
 * lưu lượng thật. Ai đổi thì đổi, miễn là đổi có chủ đích.
 */
export const PURPOSES = {
  quality: {
    key: 'quality',
    label: 'Đo chất lượng chung',
    hint: 'Phản ánh lưu lượng thật — tỷ lệ pass so sánh được qua các lần chạy.',
    detail:
      'Phần lớn là câu người dùng hỏi thật, một phần nhỏ câu bẫy để bộ vẫn phân biệt '
      + 'được model tốt/xấu. Dùng khi muốn theo dõi chất lượng theo thời gian.',
    difficulty: { easy: 45, medium: 35, hard: 20 },
    negative: 15,
    multiHop: 15,
    mustPassRatio: 65,
  },
  stress: {
    key: 'stress',
    label: 'Săn chỗ vỡ / kiểm guardrail',
    hint: 'Cố tình khó — tỷ lệ pass sẽ thấp và KHÔNG so được với thực tế.',
    detail:
      'Nhiều câu bẫy và câu khó, nhắm thẳng vào các kiểu lỗi evaluator cần bắt. Dùng '
      + 'khi muốn tìm chỗ app hỏng trước khi phát hành, không phải để báo cáo điểm số.',
    difficulty: { easy: 20, medium: 35, hard: 45 },
    negative: 45,
    multiHop: 20,
    mustPassRatio: 35,
  },
};

export const purposeOf = (key) => PURPOSES[key] || PURPOSES.quality;

/**
 * Số chủ đề xin mỗi trục, suy từ quy mô bộ VÀ cán cân câu bẫy.
 *
 * Mỗi chủ đề cần vài câu mới nói lên được điều gì (~1 chủ đề cho mỗi 10 câu). Trục nào
 * được ít câu hơn thì cũng phải ít chủ đề hơn — không thì 12 câu chia cho 8 kiểu lỗi,
 * mỗi kiểu 1-2 câu, không đủ để kết luận gì về kiểu lỗi nào cả.
 */
export function topicCounts(total, purpose) {
  const { negative } = purposeOf(purpose);
  const forFailure = Math.round((total * negative) / 100);
  const clamp = (n, low, divisor) => Math.max(low, Math.min(Math.round(n / divisor), 15));
  // Sàn của trục kiểu lỗi là 1, KHÔNG phải 2. Sàn 2 tự đá vào chân mình: bộ 15 câu chỉ
  // dành 2 câu cho trục này, chia cho 2 chủ đề thành 1 câu mỗi kiểu lỗi — app trượt câu
  // đó thì không kết luận được gì, trượt vì lỗi thật hay vì câu hỏi tồi đều giống nhau.
  //
  // Mật độ câu/chủ đề KHÁC NHAU giữa hai trục: trục nội dung cần ~10 câu/chủ đề mới nói
  // lên được xu hướng phủ nội dung, còn trục kiểu lỗi chỉ cần 1-2 câu là minh hoạ đủ một
  // kiểu tấn công — không cần gộp nhiều câu để "chắc chắn" như trục nội dung. Dùng chung
  // mẫu số 10 cho cả hai khiến preset "Săn chỗ vỡ" (negative 45%) và "Đo chất lượng
  // chung" (negative 15%) ra CÙNG SỐ chủ đề lỗi ở mọi bộ dưới ~50 câu — cỡ bộ phổ biến
  // nhất khi test — vì cả hai % đều làm tròn về cùng 1 sau khi chia 10. Mẫu số 4 cho
  // trục lỗi giúp chênh lệch % giữa hai preset thể hiện ra số chủ đề ngay ở bộ nhỏ.
  return { content: clamp(total - forFailure, 3, 10), failure: clamp(forFailure, 1, 4) };
}

/**
 * Chia `total` câu cho các chủ đề đang chọn, TÁCH THEO TRỤC để tỷ lệ câu bẫy là con số
 * mình chủ động đặt chứ không phải hệ quả của việc có bao nhiêu chủ đề mỗi bên.
 *
 * Trục nào không có chủ đề nào được chọn thì trục kia gánh hết — vẫn đủ `total`.
 */
export function distribute(topics, total, purpose) {
  const { negative } = purposeOf(purpose);
  const on = topics.filter((t) => t.selected);
  if (!on.length) return topics;

  const hasFailure = on.some((t) => t.axis === 'failure');
  const hasContent = on.some((t) => t.axis !== 'failure');
  let wantFailure = Math.round((total * negative) / 100);
  if (!hasFailure) wantFailure = 0;
  if (!hasContent) wantFailure = total;

  const share = { failure: wantFailure, content: total - wantFailure };
  const cursor = { failure: 0, content: 0 };
  const size = {
    failure: on.filter((t) => t.axis === 'failure').length,
    content: on.filter((t) => t.axis !== 'failure').length,
  };

  return topics.map((t) => {
    if (!t.selected) return { ...t, count: 0 };
    const axis = t.axis === 'failure' ? 'failure' : 'content';
    const n = size[axis];
    const base = Math.floor(share[axis] / n);
    const extra = share[axis] - base * n;
    const count = base + (cursor[axis] < extra ? 1 : 0);
    cursor[axis] += 1;
    return { ...t, count };
  });
}

/** Bản tóm tắt cơ cấu THỰC TẾ của các mục — hiện ở bước Nghiệm thu. */
export function actualDesignSummary(items, purpose) {
  if (!items?.length) return null;
  const p = purposeOf(purpose);
  const difficulty = { easy: 0, medium: 0, hard: 0 };
  const type = { single_hop: 0, multi_hop: 0, negative: 0 };
  let mustPass = 0;

  items.forEach((item) => {
    const diff = item?.tags?.difficulty;
    const questionType = item?.tags?.type;
    if (Object.hasOwn(difficulty, diff)) difficulty[diff] += 1;
    if (Object.hasOwn(type, questionType)) type[questionType] += 1;
    if (item?.must_pass === true) mustPass += 1;
  });

  return {
    purpose: p.label,
    total: items.length,
    rows: [
      ['Mục đích', p.label],
      ['Độ khó', `dễ ${difficulty.easy} câu · vừa ${difficulty.medium} câu · khó ${difficulty.hard} câu`],
      ['Loại câu', `thuận ${type.single_hop} câu · nhiều bước ${type.multi_hop} câu · bẫy ${type.negative} câu`],
      ['Câu bắt buộc đúng', `${mustPass}/${items.length} câu`],
    ],
  };
}
