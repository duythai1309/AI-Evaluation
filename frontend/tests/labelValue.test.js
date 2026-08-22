import assert from 'node:assert/strict';
import test from 'node:test';

import { labelKind, labelText, parseBooleanCell, parseLabelLines } from '../src/components/databuilder/labelValue.js';

test('labelKind classifies boolean/list/text by declared field type', () => {
  assert.equal(labelKind('boolean'), 'boolean');
  assert.equal(labelKind('list[string]'), 'list');
  assert.equal(labelKind('list[{name, args}]'), 'list');
  assert.equal(labelKind('string'), 'text');
});

test('labelText round-trips through parseLabelLines for list values', () => {
  const value = ['gọi tool A', { name: 'search', args: { q: 'x' } }];
  const text = labelText(value, 'list');
  assert.deepEqual(parseLabelLines(text), value);
});

test('labelText renders boolean as true/false string, undefined as empty', () => {
  assert.equal(labelText(true, 'boolean'), 'true');
  assert.equal(labelText(false, 'boolean'), 'false');
  assert.equal(labelText(undefined, 'boolean'), '');
});

test('parseBooleanCell accepts common truthy spellings, case-insensitive', () => {
  for (const v of ['true', 'TRUE', '1', 'yes', 'có', 'Co']) assert.equal(parseBooleanCell(v), true, v);
  for (const v of ['false', '0', 'no', 'không', '', undefined, null]) assert.equal(parseBooleanCell(v), false, String(v));
});

test('parseLabelLines keeps plain strings for lines that are not valid JSON', () => {
  assert.deepEqual(parseLabelLines('đã gọi tool search\n"đã trả kết quả"'), ['đã gọi tool search', 'đã trả kết quả']);
});
