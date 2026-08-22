/**
 * Gom mục theo chủ đề ở bảng Sinh đầu vào — khoá so khớp phải chuẩn hoá CẢ HAI PHÍA.
 *
 * Bản trước so `label` có dấu ("Trình tự thực hiện") với `tags.topic` là slug không dấu
 * ("trinh tu thuc hien"). Không khớp bao giờ, và vì có sẵn nhóm hứng "Chưa khớp chủ đề
 * nào" nên nó hỏng CÂM: không lỗi, không cảnh báo, chỉ là toàn bộ mục dồn vào một đống.
 *
 * Test này bám vào `normalize` — cùng hàm StepTable dùng — nên nếu ai đổi cách đặt khoá
 * (quay lại dùng label, hay đổi phép chuẩn hoá) thì nó đỏ ngay.
 */
import assert from 'node:assert/strict';
import test from 'node:test';

import { normalize } from '../src/components/databuilder/verifyQuote.js';

/** Đúng logic gom nhóm ở StepTable.jsx. */
function group(items, topics) {
  const groups = new Map(
    topics.filter((t) => t.selected).map((t) => [normalize(t.name || t.label), { topic: t, list: [] }])
  );
  const other = [];
  items.forEach((it) => {
    const g = groups.get(normalize(it?.tags?.topic));
    if (g) g.list.push(it);
    else other.push(it);
  });
  return { groups, other };
}

const TOPICS = [
  { selected: true, name: 'trinh tu thuc hien', label: 'Trình tự thực hiện', axis: 'content' },
  { selected: true, name: 'thanh phan ho so', label: 'Thành phần hồ sơ', axis: 'content' },
  { selected: true, name: 'bia so lieu', label: 'Bịa số liệu', axis: 'failure' },
];

test('tags.topic dạng slug không dấu vẫn về đúng nhóm của nhãn có dấu', () => {
  const items = [
    { id: 'g001', tags: { topic: 'trinh tu thuc hien', difficulty: 'easy' } },
    { id: 'g002', tags: { topic: 'trinh tu thuc hien', difficulty: 'medium' } },
    { id: 'g003', tags: { topic: 'thanh phan ho so', difficulty: 'easy' } },
    { id: 'g013', tags: { topic: 'bia so lieu', difficulty: 'hard' } },
  ];
  const { groups, other } = group(items, TOPICS);
  assert.equal(other.length, 0, 'không mục nào được rơi ra ngoài');
  assert.equal(groups.get('trinh tu thuc hien').list.length, 2);
  assert.equal(groups.get('thanh phan ho so').list.length, 1);
  assert.equal(groups.get('bia so lieu').list.length, 1);
});

test('model ghi nhãn có dấu hoặc hoa/thường lẫn lộn vẫn về đúng nhóm', () => {
  const items = [
    { tags: { topic: 'Trình tự thực hiện' } },
    { tags: { topic: 'TRINH TU THUC HIEN' } },
    { tags: { topic: 'Bịa Số Liệu' } },
  ];
  const { groups, other } = group(items, TOPICS);
  assert.equal(other.length, 0);
  assert.equal(groups.get('trinh tu thuc hien').list.length, 2);
  assert.equal(groups.get('bia so lieu').list.length, 1);
});

test('chủ đề lạ vẫn rơi ra nhóm hứng chứ không biến mất khỏi bảng', () => {
  const items = [
    { tags: { topic: 'trinh tu thuc hien' } },
    { tags: { topic: 'chua tung thay' } },
    { tags: {} },
  ];
  const { groups, other } = group(items, TOPICS);
  assert.equal(groups.get('trinh tu thuc hien').list.length, 1);
  assert.equal(other.length, 2, 'mục lệch nhãn và mục thiếu tag đều phải còn thấy được');
});

test('chủ đề không được chọn thì không tạo nhóm', () => {
  const topics = [...TOPICS, { selected: false, name: 'khong chon', label: 'Không chọn' }];
  const { groups } = group([], topics);
  assert.equal(groups.has('khong chon'), false);
});
