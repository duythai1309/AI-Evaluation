import assert from 'node:assert/strict';
import test from 'node:test';

import { parseTabularFile } from '../src/utils/parseTabularFile.js';

test('parses CSV with quoted fields and comma escape', () => {
  const csv = 'question,expected\n"Nghỉ thai sản được bao lâu?","6 tháng"\n"Có ""phụ cấp"" không?","Có"\n';
  const result = parseTabularFile('data.csv', csv);
  assert.deepEqual(result.columns, ['question', 'expected']);
  assert.deepEqual(result.rows, [
    { question: 'Nghỉ thai sản được bao lâu?', expected: '6 tháng' },
    { question: 'Có "phụ cấp" không?', expected: 'Có' },
  ]);
  assert.equal(result.rejects.length, 0);
});

test('CSV row with wrong column count is rejected, not silently dropped', () => {
  const csv = 'question,expected\n"Q1","A1"\n"Q2 thiếu cột"\n';
  const result = parseTabularFile('data.csv', csv);
  assert.equal(result.rows.length, 1);
  assert.equal(result.rejects.length, 1);
  assert.match(result.rejects[0].reason, /Số cột/);
});

test('parses JSONL, one object per line', () => {
  const jsonl = '{"question":"Q1","expected":"A1"}\n{"question":"Q2","expected":"A2"}\n';
  const result = parseTabularFile('data.jsonl', jsonl);
  assert.deepEqual(result.columns, ['question', 'expected']);
  assert.equal(result.rows.length, 2);
});

test('JSONL line that is not a JSON object is rejected', () => {
  const jsonl = '{"question":"Q1"}\n[1,2,3]\nnot json\n';
  const result = parseTabularFile('data.jsonl', jsonl);
  assert.equal(result.rows.length, 1);
  assert.equal(result.rejects.length, 2);
});

test('parses a JSON array of objects, keeps native types (not stringified)', () => {
  const json = JSON.stringify([
    { conversation: [{ role: 'user', content: 'Hi' }], expected_flagged: true },
    { conversation: [{ role: 'user', content: 'Yo' }], expected_flagged: false },
  ]);
  const result = parseTabularFile('data.json', json);
  assert.equal(result.rows.length, 2);
  assert.ok(Array.isArray(result.rows[0].conversation));
  assert.equal(result.rows[0].expected_flagged, true);
});

test('unsupported extension throws a clear error', () => {
  assert.throws(() => parseTabularFile('data.xlsx', ''), /Chưa hỗ trợ định dạng/);
});
