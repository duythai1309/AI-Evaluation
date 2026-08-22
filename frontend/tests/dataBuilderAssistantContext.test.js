import test from 'node:test';
import assert from 'node:assert/strict';

import {
  applyDataBuilderActionResult,
  attachDataBuilderContext,
  dataBuilderActionContextFromStorage,
  dataBuilderContextFromStorage,
  summarizeDataBuilderState,
} from '../src/features/assistant/dataBuilderContext.js';

test('summarizes Data Builder draft without sending full generated rows', () => {
  const summary = summarizeDataBuilderState({
    step: 3,
    evaluators: ['faithfulness'],
    rootTopic: 'Hỗ trợ khách hàng',
    purpose: 'quality',
    targetTotal: 20,
    topics: [{ selected: true }, { selected: false }],
    items: [
      { id: 'g1', question: 'Xin chào', output: '', tags: { topic: 'greeting' } },
      { id: 'g2', question: 'Xin chào', output: 'Chào bạn', tags: { topic: 'greeting' } },
    ],
  });

  assert.equal(summary.step, 'inputs');
  assert.equal(summary.generated_count, 2);
  assert.equal(summary.missing_by_field.output, 1);
  assert.equal(summary.exact_duplicate_input_count, 2);
  assert.equal(summary.sample_inputs[0].input, 'Xin chào');
  assert.equal('items' in summary, false);
});

test('reads the draft namespace for only the active project', () => {
  const storage = {
    getItem(key) {
      assert.equal(key, 'data-builder:demo');
      return JSON.stringify({ step: 0, items: [] });
    },
  };
  assert.equal(dataBuilderContextFromStorage('demo', storage).step, 'evaluator');
});

test('builds server-only action context with connector and bounded items', () => {
  const storage = {
    getItem(key) {
      if (key === 'data-builder-connector:demo') return 'connector-1';
      if (key === 'data-builder-action:demo') {
        return JSON.stringify({ spec: { total: 1 }, wizard: { root_topic: 'Support' } });
      }
      return JSON.stringify({
        step: 1,
        evaluators: ['faithfulness'],
        appDescription: 'Ứng dụng hỗ trợ',
        rootTopic: 'Support',
        toneSpec: 'Lịch sự',
        scopeSpec: 'Chỉ sản phẩm A',
        purpose: 'stress',
        targetTotal: 30,
        topics: [{ name: 'billing', selected: true }],
        dsName: 'Support eval',
        items: [{ id: 'g1', question: 'Q' }],
      });
    },
  };
  assert.deepEqual(dataBuilderActionContextFromStorage('demo', storage), {
    step: 'context',
    evaluators: ['faithfulness'],
    app_description: 'Ứng dụng hỗ trợ',
    root_topic: 'Support',
    tone_spec: 'Lịch sự',
    scope_spec: 'Chỉ sản phẩm A',
    purpose: 'stress',
    target_total: 30,
    topics: [{ name: 'billing', selected: true }],
    dataset_name: 'Support eval',
    connector_id: 'connector-1',
    item_count: 1,
    items: [{ id: 'g1', question: 'Q' }],
    spec: { total: 1 },
    model: null,
    wizard: { root_topic: 'Support' },
  });
});

test('attaches project Data Builder draft while user is on Evaluation Sets', () => {
  const storage = {
    getItem(key) {
      if (key === 'data-builder:demo') {
        return JSON.stringify({
          step: 3,
          evaluators: ['accuracy'],
          rootTopic: 'Support',
          items: [{ id: 'g1', question: 'Q1' }],
        });
      }
      return null;
    },
  };

  const attached = attachDataBuilderContext(
    { page: 'evaluation_sets', ui_state: { evaluation_set: { code: 'set-1' } } },
    'demo',
    storage
  );

  assert.equal(attached.context.page, 'evaluation_sets');
  assert.equal(attached.context.ui_state.data_builder.generated_count, 1);
  assert.equal(attached.context.ui_state.evaluation_set.code, 'set-1');
  assert.equal(attached.action_context.data_builder.items[0].id, 'g1');
  // Người dùng đang ở Evaluation Sets, không phải Data Builder — model phải nhận
  // ra draft này không phải màn hình đang mở để không lỡ trả lời sai trang.
  assert.equal(attached.context.ui_state.data_builder.is_current_page, false);
});

test('marks the draft as the current page when the user is actually on Data Builder', () => {
  const storage = {
    getItem(key) {
      if (key === 'data-builder:demo') {
        return JSON.stringify({ step: 1, items: [{ id: 'g1', question: 'Q1' }] });
      }
      return null;
    },
  };

  const attached = attachDataBuilderContext(
    { page: 'data_builder', ui_state: {} },
    'demo',
    storage
  );

  assert.equal(attached.context.ui_state.data_builder.is_current_page, true);
});

test('applies generated outputs back to the project browser draft', () => {
  let saved;
  let dispatched;
  const storage = {
    getItem: () => JSON.stringify({ step: 4, items: [{ id: 'old' }] }),
    setItem: (_key, value) => { saved = JSON.parse(value); },
  };
  const eventTarget = { dispatchEvent: (event) => { dispatched = event.detail; } };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    assert.equal(applyDataBuilderActionResult(
      'demo',
      {
        operation: 'generate_outputs',
        updates: [{ id: 'old', field: 'output', value: 'A' }],
      },
      storage,
      eventTarget
    ), true);
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  assert.equal(saved.items[0].output, 'A');
  assert.equal(dispatched.operation, 'generate_outputs');
});

test('replaces browser inputs after approved regeneration completes', () => {
  let saved;
  const storage = {
    getItem: () => JSON.stringify({ items: [{ id: 'old' }] }),
    setItem: (_key, value) => { saved = JSON.parse(value); },
  };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    applyDataBuilderActionResult(
      'demo',
      { operation: 'regenerate_inputs', items: [{ id: 'new', question: 'New' }] },
      storage,
      { dispatchEvent() {} }
    );
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  assert.equal(saved.items[0].id, 'new');
});

test('applies approved Data Builder configuration without touching generated items', () => {
  const saved = {};
  const storage = {
    getItem: () => JSON.stringify({ rootTopic: 'Old', items: [] }),
    setItem: (key, value) => { saved[key] = value; },
  };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    applyDataBuilderActionResult(
      'demo',
      {
        operation: 'update_data_builder_draft',
        patch: { rootTopic: 'Support', targetTotal: 30, connectorId: 'connector-2' },
      },
      storage,
      { dispatchEvent() {} }
    );
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  const draft = JSON.parse(saved['data-builder:demo']);
  assert.equal(draft.rootTopic, 'Support');
  assert.equal(draft.targetTotal, 30);
  assert.equal('connectorId' in draft, false);
  assert.equal(saved['data-builder-connector:demo'], 'connector-2');
});

test('merges approved topic suggestions and distributes the requested total', () => {
  let saved;
  const storage = {
    getItem: () => JSON.stringify({
      targetTotal: 20,
      purpose: 'quality',
      topics: [{ name: 'existing', label: 'Existing', axis: 'content', selected: true }],
    }),
    setItem: (_key, value) => { saved = JSON.parse(value); },
  };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    applyDataBuilderActionResult(
      'demo',
      {
        operation: 'suggest_data_builder_topics',
        replace: false,
        content_topics: [{ name: 'billing', label: 'Billing', axis: 'content' }],
        failure_topics: [{ name: 'hallucination', label: 'Hallucination', axis: 'failure' }],
      },
      storage,
      { dispatchEvent() {} }
    );
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  assert.deepEqual(saved.topics.map((topic) => topic.name), [
    'existing', 'billing', 'hallucination',
  ]);
  assert.equal(saved.topics.reduce((total, topic) => total + topic.count, 0), 20);
});

test('clears only unsaved Data Builder items after approval', () => {
  let saved;
  const storage = {
    getItem: () => JSON.stringify({ rootTopic: 'Support', items: [{ id: 'g1' }] }),
    setItem: (_key, value) => { saved = JSON.parse(value); },
  };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    applyDataBuilderActionResult(
      'demo',
      { operation: 'clear_data_builder_items', cleared_count: 1 },
      storage,
      { dispatchEvent() {} }
    );
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  assert.deepEqual(saved.items, []);
  assert.equal(saved.rootTopic, 'Support');
});

test('does not replay save results into browser draft', () => {
  let writes = 0;
  const applied = applyDataBuilderActionResult(
    'demo',
    { operation: 'save_data_builder_dataset', dataset_code: 'd1' },
    { getItem: () => '{}', setItem: () => { writes += 1; } },
    { dispatchEvent() {} }
  );
  assert.equal(applied, false);
  assert.equal(writes, 0);
});

test('patches and removes exact generated items after approval', () => {
  let state = { items: [{ id: 'g1', question: 'Old' }, { id: 'g2', question: 'Keep' }] };
  const storage = {
    getItem: () => JSON.stringify(state),
    setItem: (_key, value) => { state = JSON.parse(value); },
  };
  const previousCustomEvent = globalThis.CustomEvent;
  globalThis.CustomEvent = class CustomEvent {
    constructor(_name, init) { this.detail = init.detail; }
  };
  try {
    applyDataBuilderActionResult(
      'demo',
      { operation: 'patch_data_builder_item', item_id: 'g1', patch: { question: 'New' } },
      storage,
      { dispatchEvent() {} }
    );
    applyDataBuilderActionResult(
      'demo',
      { operation: 'remove_data_builder_item', item_id: 'g2' },
      storage,
      { dispatchEvent() {} }
    );
  } finally {
    globalThis.CustomEvent = previousCustomEvent;
  }
  assert.deepEqual(state.items, [{ id: 'g1', question: 'New' }]);
});
