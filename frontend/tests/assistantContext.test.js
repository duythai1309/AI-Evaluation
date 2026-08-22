import test from 'node:test';
import assert from 'node:assert/strict';

import {
  contextForPath,
  isAssistantAvailableForPath,
} from '../src/features/assistant/assistantContext.js';

test('extracts dataset resource from detail route', () => {
  assert.deepEqual(
    contextForPath('/projects/demo/runs/datasets/support-v1'),
    {
      route: '/projects/demo/runs/datasets/support-v1',
      page: 'datasets',
      resources: { dataset_code: 'support-v1' },
      ui_state: {},
    }
  );
});

test('extracts run id before matching the runs listing page', () => {
  const context = contextForPath('/projects/demo/runs/run-123');
  assert.equal(context.page, 'offline_evaluation');
  assert.equal(context.resources.run_id, 'run-123');
});

test('maps Data Builder to product knowledge feature id', () => {
  const context = contextForPath('/projects/demo/data/data-builder');
  assert.equal(context.page, 'data_builder');
  assert.deepEqual(context.resources, {});
});

test('upload route is a dataset page, not a dataset named upload', () => {
  const context = contextForPath('/projects/demo/runs/datasets/upload');
  assert.equal(context.page, 'datasets');
  assert.deepEqual(context.resources, {});
});

test('datasets listing is not mistaken for an Offline Run detail', () => {
  assert.deepEqual(
    contextForPath('/projects/demo/runs/datasets'),
    {
      route: '/projects/demo/runs/datasets',
      page: 'datasets',
      resources: {},
      ui_state: {},
    }
  );
});

test('golden dataset route is not mistaken for an Offline Run detail', () => {
  assert.deepEqual(
    contextForPath('/projects/demo/runs/golden'),
    {
      route: '/projects/demo/runs/golden',
      page: 'golden_datasets',
      resources: {},
      ui_state: {},
    }
  );
});

test('Eval Evalain explicitly blocks the global AI while other features allow it', () => {
  assert.equal(
    isAssistantAvailableForPath('/projects/demo/data/evalain'),
    false
  );
  assert.equal(
    isAssistantAvailableForPath('/projects/demo/runs/datasets'),
    true
  );
});
