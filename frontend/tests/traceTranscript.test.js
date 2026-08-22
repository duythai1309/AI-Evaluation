import test from 'node:test';
import assert from 'node:assert/strict';
import { parseTranscript } from '../src/components/traceTranscript.js';

// Nguyên văn một trace Langfuse trong DB dev — đúng thứ đang đổ ra màn hình.
const REAL_INPUT = JSON.stringify({
  system_prompt:
    'Bạn là bộ phân tích ý định cho Trợ lý Một cửa AI (F21).\nĐọc tin nhắn mới, trả về JSON thuần.',
  user_prompt: JSON.stringify([
    {
      role: 'user',
      content: JSON.stringify({
        message: 'mình đang hỏi tiếp câu trên',
        context: {
          session_status: 'new',
          selected_procedure: null,
          selected_case: null,
          has_pending_candidates: false,
          has_pending_cases: false,
        },
        recent_history: [
          { role: 'user', content: 'xin chào' },
          { role: 'assistant', content: 'Ừ, mình nghe đây. Bạn kể tiếp cho mình biết bạn đang cần gì nhé.' },
          { role: 'user', content: 'mình đang hỏi tiếp câu trên' },
        ],
      }),
    },
  ]),
});

test('input text thuần của trace offline giữ nguyên', () => {
  const plain = 'Thủ tục cấp bản sao Trích lục hộ tịch có mã thủ tục thế nào?';
  const r = parseTranscript(plain);
  assert.equal(r.kind, 'text');
  assert.equal(r.text, plain);
});

test('bóc được đúng các lượt chat từ JSON lồng 3 tầng', () => {
  const r = parseTranscript(REAL_INPUT);
  assert.equal(r.kind, 'chat');
  assert.deepEqual(
    r.turns.map((t) => t.text),
    [
      'xin chào',
      'Ừ, mình nghe đây. Bạn kể tiếp cho mình biết bạn đang cần gì nhé.',
      'mình đang hỏi tiếp câu trên',
    ]
  );
  assert.deepEqual(r.turns.map((t) => t.role), ['user', 'assistant', 'user']);
});

test('không còn ký tự escape trong nội dung hiển thị', () => {
  const r = parseTranscript(REAL_INPUT);
  for (const t of r.turns) {
    assert.ok(!t.text.includes('\\"'), `còn escape: ${t.text}`);
    assert.ok(!t.text.includes('{"'), `còn JSON thô: ${t.text}`);
  }
});

test('message mới lặp lại cuối recent_history thì không nhân đôi', () => {
  const r = parseTranscript(REAL_INPUT);
  assert.equal(r.turns.filter((t) => t.text === 'mình đang hỏi tiếp câu trên').length, 1);
});

test('system prompt tách riêng, không lẫn vào hội thoại', () => {
  const r = parseTranscript(REAL_INPUT);
  assert.match(r.systemPrompt, /bộ phân tích ý định/);
  assert.ok(!r.turns.some((t) => t.text.includes('bộ phân tích ý định')));
});

test('context bỏ hết giá trị null/false, chỉ giữ cái mang tin', () => {
  const r = parseTranscript(REAL_INPUT);
  assert.deepEqual(r.context, [['session_status', 'new']]);
});

test('giữ nguyên văn ở raw để xem lại', () => {
  assert.equal(parseTranscript(REAL_INPUT).raw, REAL_INPUT);
});

test('JSON lạ không moi được lượt chat -> trả text thô, không nuốt dữ liệu', () => {
  const odd = '{"foo":{"bar":1}}';
  const r = parseTranscript(odd);
  assert.equal(r.kind, 'text');
  assert.equal(r.text, odd);
});

test('mảng messages phẳng kiểu OpenAI cũng đọc được', () => {
  const r = parseTranscript(JSON.stringify([
    { role: 'user', content: 'chào bạn' },
    { role: 'assistant', content: 'mình nghe đây' },
  ]));
  assert.equal(r.kind, 'chat');
  assert.deepEqual(r.turns.map((t) => t.text), ['chào bạn', 'mình nghe đây']);
});

test('giá trị rỗng không làm vỡ', () => {
  assert.equal(parseTranscript('').kind, 'text');
  assert.equal(parseTranscript(null).kind, 'text');
  assert.equal(parseTranscript(undefined).text, '');
});
