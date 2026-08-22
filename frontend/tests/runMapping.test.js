import test from 'node:test';
import assert from 'node:assert/strict';
import {
  guessColumn,
  isNeedSatisfied,
  mappingProblem,
  missingNeeds,
} from '../src/components/runMapping.js';

test('expected_output is not guessed as output', () => {
  const columns = ['input', 'expected_output'];
  assert.equal(guessColumn(columns, ['response', 'output']), '');
  assert.equal(guessColumn(columns, ['expected', 'expected_output']), 'expected_output');
});

test('known real output columns are guessed exactly', () => {
  assert.equal(guessColumn(['input', 'model-output'], ['output', 'model_output']), 'model-output');
});

test('missing output blocks the run', () => {
  assert.equal(
    mappingProblem({ output: '', expected: 'expected_output' }),
    'Dataset chưa có cột output thật để chấm.'
  );
});

test('using expected as output blocks the run', () => {
  assert.match(
    mappingProblem({ output: 'expected_output', expected: 'expected_output' }),
    /hai cột khác nhau/
  );
});

test('missing expected is allowed when the evaluation set does not need reference', () => {
  assert.equal(
    mappingProblem({ output: 'output_col', expected: '' }, { requireExpected: false }),
    ''
  );
});

test('same output/expected column still blocks even when expected is optional', () => {
  assert.match(
    mappingProblem({ output: 'col', expected: 'col' }, { requireExpected: false }),
    /hai cột khác nhau/
  );
});

test('column-source need satisfied by exact-name column', () => {
  const need = { field: 'scope_spec', source: 'column' };
  assert.equal(isNeedSatisfied(need, ['scope_spec'], { input: '', output: '', expected: '', extra: {} }), true);
});

test('column-source need satisfied by explicit extra mapping', () => {
  const need = { field: 'scope_spec', source: 'column' };
  const mapping = { input: '', output: '', expected: '', extra: { scope_spec: 'pham_vi' } };
  assert.equal(isNeedSatisfied(need, ['pham_vi'], mapping), true);
});

test('column-source need unsatisfied without column or mapping', () => {
  const need = { field: 'scope_spec', source: 'column' };
  const mapping = { input: '', output: '', expected: '', extra: {} };
  assert.equal(isNeedSatisfied(need, [], mapping), false);
});

test('mapped-source need reads mapping[source] like input/output/expected', () => {
  const need = { field: 'question', source: 'input' };
  assert.equal(isNeedSatisfied(need, [], { input: 'question_col', output: '', expected: '', extra: {} }), true);
  assert.equal(isNeedSatisfied(need, [], { input: '', output: '', expected: '', extra: {} }), false);
});

test('missingNeeds filters to only unsatisfied needs, preserving order', () => {
  const needs = [
    { field: 'question', source: 'input' },
    { field: 'scope_spec', source: 'column' },
    { field: 'expected_flagged', source: 'column' },
  ];
  const mapping = { input: 'q', output: 'o', expected: 'e', extra: { scope_spec: 'sc' } };
  const result = missingNeeds(needs, [], mapping);
  assert.deepEqual(result.map((n) => n.field), ['expected_flagged']);
});
