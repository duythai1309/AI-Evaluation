import assert from 'node:assert/strict';
import test from 'node:test';

import { actualDesignSummary } from '../src/components/databuilder/datasetPurpose.js';

test('summarizes the actual dataset using integer question counts', () => {
  const items = [
    { tags: { difficulty: 'easy', type: 'single_hop' }, must_pass: true },
    { tags: { difficulty: 'easy', type: 'single_hop' }, must_pass: true },
    { tags: { difficulty: 'easy', type: 'single_hop' }, must_pass: true },
    { tags: { difficulty: 'easy', type: 'multi_hop' }, must_pass: true },
    { tags: { difficulty: 'easy', type: 'negative' }, must_pass: true },
    { tags: { difficulty: 'medium', type: 'single_hop' }, must_pass: true },
    { tags: { difficulty: 'medium', type: 'single_hop' }, must_pass: false },
    { tags: { difficulty: 'medium', type: 'multi_hop' }, must_pass: false },
    { tags: { difficulty: 'medium', type: 'negative' }, must_pass: false },
    { tags: { difficulty: 'hard', type: 'single_hop' }, must_pass: false },
  ];

  assert.deepEqual(actualDesignSummary(items, 'quality'), {
    purpose: 'Đo chất lượng chung',
    total: 10,
    rows: [
      ['Mục đích', 'Đo chất lượng chung'],
      ['Độ khó', 'dễ 5 câu · vừa 4 câu · khó 1 câu'],
      ['Loại câu', 'thuận 6 câu · nhiều bước 2 câu · bẫy 2 câu'],
      ['Câu bắt buộc đúng', '6/10 câu'],
    ],
  });
});
