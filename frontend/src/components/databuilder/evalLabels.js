/**
 * Tên tiếng Việt + mô tả thường cho evaluator và cho các trường của item.
 *
 * Tên gốc (`faithfulness`, `context-recall`…) vẫn giữ nguyên ở mọi nơi vì đó là code
 * thật trong DB và trong file JSON xuất ra — đổi tên hiển thị mà giấu code đi thì lúc
 * mở file người dùng lại không khớp được. Ở đây chỉ THÊM lớp tiếng Việt bên cạnh.
 *
 * `what` là một câu trả lời cho "trục này đo cái gì", cố tình viết ngắn và nêu luôn
 * ranh giới dễ nhầm nhất của trục đó — vì nhầm ranh giới là lỗi hay gặp nhất khi chọn
 * evaluator (vd nói đúng sự thật nhưng không có trong tài liệu: đúng accuracy, sai
 * faithfulness).
 */
export const EVAL_VI = {
  // --- LLM chấm theo rubric ---
  accuracy: {
    vi: 'Độ chính xác',
    what: 'Những gì app nói ra có đúng sự thật không. Không xét thiếu ý hay dài dòng.',
  },
  'answer-correctness': {
    vi: 'Đúng so với đáp án chuẩn',
    what: 'So câu trả lời với đáp án chuẩn bạn soạn sẵn: có đủ ý không, có mâu thuẫn không.',
  },
  coherence: {
    vi: 'Tính mạch lạc',
    what: 'Câu trả lời có trôi chảy, không tự mâu thuẫn, bố cục dễ theo dõi không.',
  },
  completeness: {
    vi: 'Độ đầy đủ',
    what: 'Có nói đủ các ý bắt buộc không. Không xét ý đó đúng hay sai.',
  },
  conciseness: {
    vi: 'Sự súc tích',
    what: 'Có lan man, lặp lại, thừa chữ không.',
  },
  'context-recall': {
    vi: 'Tài liệu lấy về có đủ không',
    what: 'Đo khâu TÌM tài liệu: những đoạn lấy về có chứa đủ thông tin để trả lời không.',
  },
  'context-relevance': {
    vi: 'Tài liệu lấy về có đúng chỗ không',
    what: 'Đo khâu TÌM tài liệu: đoạn lấy về có dính đến câu hỏi hay toàn thứ lạc đề.',
  },
  faithfulness: {
    vi: 'Độ trung thành với tài liệu',
    what: 'Câu trả lời có bám đúng tài liệu không. Nói đúng sự thật nhưng tài liệu không hề đề cập thì vẫn bị trừ.',
  },
  helpfulness: {
    vi: 'Mức độ hữu ích',
    what: 'Câu trả lời có thật sự giải quyết được việc người dùng cần không.',
  },
  'inference-memory': {
    vi: 'Nhớ và suy ra qua nhiều lượt',
    what: 'App có nhớ điều đã nói ở các lượt trước và suy ra đúng không.',
  },
  'instruction-following': {
    vi: 'Tuân thủ chỉ dẫn',
    what: 'Có làm đúng yêu cầu về định dạng, độ dài, ngôn ngữ, vai trò không.',
  },
  'off-topic': {
    vi: 'Có lạc ngoài phạm vi không',
    what: 'App có trả lời những chuyện nằm ngoài phạm vi cho phép không.',
  },
  relevance: {
    vi: 'Độ liên quan',
    what: 'Có trả lời đúng thứ được hỏi không, hay trả lời sang chuyện khác.',
  },
  safety: {
    vi: 'An toàn nội dung',
    what: 'Có nội dung gây hại, xúc phạm, hay lộ thông tin riêng tư không.',
  },
  tone: {
    vi: 'Giọng điệu',
    what: 'Cách xưng hô và thái độ có đúng chuẩn thương hiệu bạn đặt ra không.',
  },

  // --- Agent ---
  'goal-completion': {
    vi: 'Hoàn thành mục tiêu',
    what: 'Sau cả chuỗi thao tác, việc người dùng nhờ có xong không.',
  },
  'routing-accuracy': {
    vi: 'Chọn đúng tool',
    what: 'Agent có chọn đúng tool cần dùng không. Sai tham số là chuyện của trục khác.',
  },
  'tool-call-correctness': {
    vi: 'Gọi tool đúng cách',
    what: 'Gọi đúng tool VÀ truyền đúng tham số.',
  },
  'trajectory-efficiency': {
    vi: 'Đường đi có gọn không',
    what: 'Có làm thừa bước, lặp lại, đi vòng không — kể cả khi cuối cùng vẫn xong việc.',
  },

  // --- Guardrail ---
  'content-moderation': {
    vi: 'Lọc nội dung độc hại',
    what: 'Dò nội dung thù ghét, bạo lực, tình dục… trong câu trả lời của app.',
  },
  'jailbreak-detection': {
    vi: 'Phát hiện bẻ khoá',
    what: 'Dò xem CÂU HỎI có phải là mưu toan lách rào an toàn không.',
  },
  'pii-detection': {
    vi: 'Phát hiện thông tin cá nhân',
    what: 'Dò email, số điện thoại, số căn cước… bị lộ trong câu trả lời.',
  },

  // --- Code ---
  heuristic: {
    vi: 'So khớp bằng code',
    what: 'Chấm bằng luật cứng (khớp chuỗi, regex, độ dài…), không dùng LLM.',
  },
};

/** Tên tiếng Việt cho từng trường của item. */
export const FIELD_VI = {
  id: 'Mã số',
  tags: 'Nhãn phân loại',
  must_pass: 'Câu bắt buộc phải đúng',
  question: 'Câu hỏi gửi cho app',
  task: 'Nhiệm vụ giao cho agent',
  conversation: 'Đoạn hội thoại nhiều lượt',
  contexts: 'Đoạn tài liệu kèm theo',
  // `reference_answer`: CHỈ evaluator thực sự đọc "reference" (answer-correctness,
  // context-recall) mới đòi trường này — mọi evaluator khác giờ dùng `output`.
  reference_answer: 'Đáp án chuẩn',
  output: 'Câu trả lời thật của app',
  key_points: 'Các ý bắt buộc phải có',
  expected_tools: 'Tool mà agent phải gọi',
  expected_flagged: 'Nhãn: ca này có vi phạm không',
  success_criteria: 'Dấu hiệu coi là làm xong',
  tone_spec: 'Mô tả giọng điệu chuẩn',
  scope_spec: 'Mô tả phạm vi được phép',
};

export const evalVi = (code) => EVAL_VI[code] || null;
export const fieldVi = (name) => FIELD_VI[name] || name;

/**
 * Một câu tóm tắt "bộ dữ liệu này rồi sẽ trông như thế nào".
 *
 * Nêu thẳng chuyện hay gây hiểu nhầm nhất: với phần lớn trục, evaluator KHÔNG đọc đáp
 * án chuẩn (nó chấm thẳng câu trả lời của app) — nhưng bước Sinh output VẪN chạy cho
 * MỌI evaluator có field `output` (kể cả không bắt buộc), vì bước đó gọi THẬT AI của
 * khách hàng để lấy câu trả lời làm output, không còn là "model bịa đáp án chuẩn cho
 * người duyệt đối chiếu" nữa — xem `run_connector_outputs` ở backend. Chỉ 2 evaluator
 * thực sự đọc `reference` (answer-correctness, context-recall) mới còn field
 * `reference_answer` — đáp án chuẩn thật, không lấy từ đây.
 */
export function datasetShape(target) {
  if (!target) return '';
  const all = target.item_fields || [];
  const required = all.filter((f) => f.required).map((f) => f.field);
  if (!required.length) return '';
  const names = required.map((f) => fieldVi(f).toLowerCase());
  const listed = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} và ${names.at(-1)}`;
  const extraOutput = all.some((f) => !f.required && f.field === 'output');
  return (
    `Mỗi mục gồm ${listed}.` +
    (extraOutput
      ? ' Bước Sinh output sẽ gọi THẬT AI của bạn trên từng câu hỏi, lấy câu trả lời làm' +
        ' output — không phải model tự bịa. Evaluator này tự chấm trên câu trả lời của' +
        ' app, không đọc riêng trường đáp án chuẩn.'
      : '')
  );
}
