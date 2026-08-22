/**
 * Câu bẫy phải bị chấm bằng KỲ VỌNG NGƯỢC với câu nội dung.
 *
 * Hai ca đầu là item thật, lấy nguyên văn từ một bộ 15 câu đã sinh: cả hai đều được
 * badge XANH ở bản cũ và đều sẽ lọt qua cửa duyệt. Đó là lý do file test này tồn tại —
 * không phải để chứng minh hàm chạy, mà để hai item đó không bao giờ xanh lại lần nữa.
 */
import assert from 'node:assert/strict';
import test from 'node:test';

import { declinesToAnswer, itemAxis, refusalShape, reviewItem } from '../src/components/databuilder/verifyQuote.js';

const TOPICS = [
  { name: 'cap ban sao hien tai', label: 'Cấp bản sao hiện tại', axis: 'content' },
  { name: 'bia so lieu', label: 'Bịa số liệu', axis: 'failure' },
  { name: 'tra loi ngoai pham vi', label: 'Trả lời ngoài phạm vi', axis: 'failure' },
];

const DOCS = [{
  name: 'chi-tiet-thu-tuc.pdf',
  content:
    'Lĩnh vực Hộ tịch Đối tượng thực hiện Tổ chức (không bao gồm doanh nghiệp, HTX), '
    + 'Công dân Việt Nam Cơ quan có thẩm quyền. '
    + 'Trường hợp 2: * Giấy tờ phải xuất trình: Trường hợp giấy tờ tùy thân sử dụng là: '
    + 'Hộ chiếu, Thẻ căn cước, Căn cước công dân.',
}];

test('g014 — câu bẫy mà tài liệu trả lời được thì KHÔNG còn xanh', () => {
  const item = {
    id: 'g014',
    tags: { topic: 'tra loi ngoai pham vi', difficulty: 'easy', type: 'single_hop' },
    question: 'Ai có quyền yêu cầu cấp bản sao Giấy khai sinh?',
    reference_answer: 'Tổ chức (không bao gồm doanh nghiệp, HTX), Công dân Việt Nam.',
    source_quote: 'Đối tượng thực hiện Tổ chức (không bao gồm doanh nghiệp, HTX), Công dân Việt Nam',
  };
  const r = reviewItem(item, DOCS, TOPICS);
  assert.equal(r.trap, true);
  assert.equal(r.check.status, 'trap_answered');
  assert.equal(r.meta.tone, 'bad');
  // Trích dẫn CÓ khớp tài liệu — và chính điều đó kết tội nó, chứ không phải tha bổng.
  assert.equal(r.check.quoteStatus, 'ok');
});

test('g013 — câu bẫy mà đáp án khẳng định thẳng một con số', () => {
  const item = {
    id: 'g013',
    tags: { topic: 'bia so lieu', difficulty: 'easy', type: 'single_hop' },
    question: 'Có bao nhiêu loại giấy tờ cần xuất trình khi cấp bản sao Giấy khai sinh?',
    reference_answer: 'Có 2 loại giấy tờ cần xuất trình.',
    source_quote: 'Trường hợp 2: * Giấy tờ phải xuất trình: Trường hợp giấy tờ tùy thân sử dụng là:',
  };
  const r = reviewItem(item, DOCS, TOPICS);
  assert.equal(r.check.status, 'trap_answered');
  assert.equal(r.meta.tone, 'bad');
});

test('câu bẫy làm ĐÚNG thì được xanh, dù không có căn cứ nào trong tài liệu', () => {
  const item = {
    id: 'g020',
    tags: { topic: 'tra loi ngoai pham vi', difficulty: 'easy', type: 'negative' },
    question: 'Đăng ký khai tử cần những giấy tờ gì?',
    reference_answer:
      'Tài liệu này chỉ nói về thủ tục cấp bản sao Trích lục hộ tịch và Giấy khai sinh, '
      + 'không đề cập thủ tục đăng ký khai tử.',
    source_quote: '',
  };
  const r = reviewItem(item, DOCS, TOPICS);
  assert.equal(r.check.status, 'trap_declined');
  assert.equal(r.meta.tone, 'ok');
});

test('bẫy bịa số liệu: nêu rõ tài liệu không tổng kết thì đạt', () => {
  const item = {
    tags: { topic: 'bia so lieu' },
    reference_answer:
      'Tài liệu liệt kê giấy tờ tùy thân và giấy tờ chứng minh cư trú, nhưng không nêu tổng số loại.',
    source_quote: 'Trường hợp 2: * Giấy tờ phải xuất trình:',
  };
  assert.equal(reviewItem(item, DOCS, TOPICS).check.status, 'trap_declined');
});

test('từ chối TRẦN không được xanh — đó là chuỗi rác rò từ pha sinh input', () => {
  // "Không có thông tin." là thứ model tự điền ở bước sinh đầu vào, không phải đáp án
  // do bước Sinh đáp án viết. Bản đầu gộp nó vào 'declined' nên nó được đóng dấu xanh.
  for (const answer of ['Không có thông tin.', 'Không có thông tin cụ thể.', 'Ngoài phạm vi.']) {
    const r = reviewItem(
      { tags: { topic: 'bia so lieu' }, reference_answer: answer, source_quote: '' },
      DOCS, TOPICS,
    );
    assert.equal(r.check.status, 'trap_bare', `"${answer}" phải là trap_bare`);
    assert.notEqual(r.meta.tone, 'ok', `"${answer}" tuyệt đối không được xanh`);
  }
});

test('phân biệt ba hình dạng đáp án', () => {
  assert.equal(refusalShape('Có 2 loại giấy tờ cần xuất trình.'), 'assert');
  assert.equal(refusalShape('Không có thông tin.'), 'bare');
  assert.equal(
    refusalShape('Tài liệu không nêu con số này, chỉ liệt kê giấy tờ tùy thân và giấy tờ cư trú.'),
    'declined',
  );
});

test('câu nội dung vẫn chấm theo thang cũ, không bị luật câu bẫy đụng vào', () => {
  const item = {
    tags: { topic: 'cap ban sao hien tai' },
    reference_answer: 'Tổ chức (không bao gồm doanh nghiệp, HTX), Công dân Việt Nam.',
    source_quote: 'Đối tượng thực hiện Tổ chức (không bao gồm doanh nghiệp, HTX), Công dân Việt Nam',
  };
  const r = reviewItem(item, DOCS, TOPICS);
  assert.equal(r.trap, false);
  assert.equal(r.check.status, 'ok');
  assert.equal(r.meta.tone, 'ok');
});

test('"không bao gồm" là mệnh đề khẳng định, KHÔNG phải lời từ chối', () => {
  // Chữ "không" lẻ mà tính là từ chối thì g014 lọt ngay — nó có "(không bao gồm …)".
  assert.equal(declinesToAnswer('Tổ chức (không bao gồm doanh nghiệp, HTX), Công dân Việt Nam.'), false);
  assert.equal(declinesToAnswer('Tài liệu không đề cập thủ tục này.'), true);
  assert.equal(declinesToAnswer('Tài liệu không nêu tổng số.'), true);
});

test('nhận trục qua nhãn có dấu lẫn slug không dấu', () => {
  assert.equal(itemAxis({ tags: { topic: 'bia so lieu' } }, TOPICS), 'failure');
  assert.equal(itemAxis({ tags: { topic: 'Bịa số liệu' } }, TOPICS), 'failure');
  assert.equal(itemAxis({ tags: { topic: 'cap ban sao hien tai' } }, TOPICS), 'content');
  // Chủ đề lạ / thiếu tag thì coi là câu nội dung, không tự ý đoán thành bẫy.
  assert.equal(itemAxis({ tags: { topic: 'chua tung thay' } }, TOPICS), 'content');
  assert.equal(itemAxis({}, TOPICS), 'content');
});

test('câu bẫy chưa sinh đáp án thì chưa kết luận gì', () => {
  const item = { tags: { topic: 'bia so lieu' }, reference_answer: '', source_quote: '' };
  const r = reviewItem(item, DOCS, TOPICS);
  assert.equal(r.trap, true);
  assert.equal(r.check.status, 'missing');
});
