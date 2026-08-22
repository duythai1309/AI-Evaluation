/**
 * Bóc hội thoại có nghĩa ra khỏi trường `input`/`output` của một trace.
 *
 * Trace lấy từ Langfuse gói hội thoại thành JSON LỒNG NHIỀU TẦNG, mỗi tầng lại là
 * một CHUỖI JSON nằm trong tầng trước:
 *
 *   input  ->  {"system_prompt": "...", "user_prompt": "<chuỗi JSON>"}
 *   user_prompt   ->  [{"role": "user", "content": "<chuỗi JSON>"}]
 *   content       ->  {"message": "...", "context": {...}, "recent_history": [...]}
 *
 * Đổ thẳng chuỗi đó ra màn hình thì người đọc nhận được một khối `\"` và `\\\"`
 * dài hàng nghìn ký tự — thứ duy nhất họ cần là mấy lượt chat bên trong.
 *
 * Hàm này KHÔNG vứt dữ liệu đi: phần không phải hội thoại (system prompt, context
 * phiên) được trả về riêng để UI thu gọn lại, và `raw` luôn được giữ để xem lại
 * nguyên văn. Trace offline có `input` là câu hỏi text thuần — khi đó trả kind
 * 'text' và UI hiển thị y như cũ.
 */

/** Parse JSON, trả về undefined thay vì ném lỗi. */
function tryParse(value) {
  if (typeof value !== 'string') return undefined;
  const trimmed = value.trim();
  if (!trimmed || !'{['.includes(trimmed[0])) return undefined;
  try {
    return JSON.parse(trimmed);
  } catch {
    return undefined;
  }
}

/** Chuỗi JSON có thể lồng nhiều lớp — bóc cho tới khi ra object/array thật. */
function unwrap(value, depth = 0) {
  if (depth > 4) return value;
  const parsed = tryParse(value);
  return parsed === undefined ? value : unwrap(parsed, depth + 1);
}

const isTurn = (t) => t && typeof t === 'object' && typeof t.role === 'string';

/** Nội dung một lượt chat: có thể là text, hoặc lại là JSON bọc {message,...}. */
function turnText(content) {
  const inner = unwrap(content);
  if (typeof inner === 'string') return inner;
  if (inner && typeof inner === 'object' && typeof inner.message === 'string') return inner.message;
  return typeof content === 'string' ? content : JSON.stringify(content);
}

/** Bỏ giá trị rỗng/null khỏi context — chúng chỉ làm nhiễu, không mang tin. */
function meaningfulContext(context) {
  if (!context || typeof context !== 'object' || Array.isArray(context)) return [];
  return Object.entries(context)
    .filter(([, v]) => v !== null && v !== undefined && v !== '' && v !== false)
    .map(([k, v]) => [k, typeof v === 'object' ? JSON.stringify(v) : String(v)]);
}

/** Gộp các lượt liền nhau trùng hệt nhau (message mới thường lặp lại cuối history). */
function dedupeAdjacent(turns) {
  return turns.filter(
    (t, i) => i === 0 || t.role !== turns[i - 1].role || t.text !== turns[i - 1].text
  );
}

/**
 * @returns {{kind:'text', text:string, raw:string}
 *         | {kind:'chat', turns:Array<{role:string,text:string}>,
 *            systemPrompt:string|null, context:Array<[string,string]>, raw:string}}
 */
export function parseTranscript(value) {
  const raw = typeof value === 'string' ? value : value == null ? '' : JSON.stringify(value);
  const root = unwrap(value);

  // Không phải JSON -> câu hỏi text thuần của trace offline, giữ nguyên.
  if (!root || typeof root !== 'object') return { kind: 'text', text: raw, raw };

  let systemPrompt = null;
  let payload = root;

  if (!Array.isArray(root)) {
    if (typeof root.system_prompt === 'string' && root.system_prompt.trim()) {
      systemPrompt = root.system_prompt.trim();
    }
    // user_prompt / messages / prompt: chỗ chứa mảng lượt chat thật
    payload = unwrap(root.user_prompt ?? root.messages ?? root.prompt ?? root);
  }

  /** @type {Array<{role:string,text:string}>} */
  let turns = [];
  let context = [];

  const collect = (node) => {
    if (Array.isArray(node)) {
      node.forEach(collect);
      return;
    }
    if (!node || typeof node !== 'object') return;

    if (isTurn(node)) {
      const inner = unwrap(node.content);
      // content bọc {message, context, recent_history} -> lịch sử mới là hội thoại
      if (inner && typeof inner === 'object' && !Array.isArray(inner)) {
        if (Array.isArray(inner.recent_history)) {
          inner.recent_history.filter(isTurn).forEach((t) =>
            turns.push({ role: t.role, text: turnText(t.content) })
          );
        }
        if (typeof inner.message === 'string' && inner.message.trim()) {
          turns.push({ role: node.role, text: inner.message.trim() });
        }
        if (!context.length) context = meaningfulContext(inner.context);
        return;
      }
      turns.push({ role: node.role, text: turnText(node.content) });
      return;
    }

    if (Array.isArray(node.recent_history)) {
      node.recent_history.filter(isTurn).forEach((t) =>
        turns.push({ role: t.role, text: turnText(t.content) })
      );
      if (typeof node.message === 'string' && node.message.trim()) {
        turns.push({ role: 'user', text: node.message.trim() });
      }
      if (!context.length) context = meaningfulContext(node.context);
    }
  };

  collect(payload);
  turns = dedupeAdjacent(turns.filter((t) => t.text && t.text.trim()));

  // Không moi được lượt chat nào mà cũng chẳng có system prompt -> đừng vờ như
  // đã hiểu cấu trúc; trả text thô để người dùng vẫn đọc được nguyên văn.
  if (!turns.length && !systemPrompt) return { kind: 'text', text: raw, raw };

  return { kind: 'chat', turns, systemPrompt, context, raw };
}
