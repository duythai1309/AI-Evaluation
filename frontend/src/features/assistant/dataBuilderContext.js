import { distribute } from '../../components/databuilder/datasetPurpose.js';

const STEP_KEYS = ['evaluator', 'context', 'topics', 'inputs', 'outputs', 'review'];

const slugKey = (value) => String(value || '')
  .normalize('NFD')
  .replace(/[̀-ͯ]/g, '')
  .replace(/đ/gi, 'd')
  .toLowerCase()
  .replace(/[^a-z0-9]+/g, ' ')
  .trim();

const withoutGeneratedTraps = (topics) => (topics || []).filter(
  (topic) => !(topic?.axis === 'failure' && topic?.parentTopic)
);

const hasValue = (value) => (
  typeof value === 'boolean'
  || (Array.isArray(value) ? value.length > 0 : Boolean(value && String(value).trim()))
);

const inputText = (item) => {
  if (typeof item?.question === 'string') return item.question;
  if (typeof item?.task === 'string') return item.task;
  if (Array.isArray(item?.conversation)) {
    return item.conversation.map((turn) => turn?.content || '').join(' ');
  }
  return '';
};

export function summarizeDataBuilderState(state) {
  if (!state || typeof state !== 'object') return null;
  const items = Array.isArray(state.items) ? state.items : [];
  const topics = Array.isArray(state.topics) ? state.topics : [];
  const fields = [...new Set(items.flatMap((item) => Object.keys(item || {})))].sort();
  const missingByField = Object.fromEntries(
    fields
      .filter((field) => !['id', 'tags'].includes(field))
      .map((field) => [field, items.filter((item) => !hasValue(item?.[field])).length])
  );
  const fingerprints = new Map();
  items.forEach((item) => {
    const text = inputText(item).trim().toLocaleLowerCase('vi');
    if (text) fingerprints.set(text, (fingerprints.get(text) || 0) + 1);
  });
  return {
    source: 'browser_draft',
    step: STEP_KEYS[Number(state.step)] || 'unknown',
    evaluators: Array.isArray(state.evaluators) ? state.evaluators.slice(0, 20) : [],
    root_topic: String(state.rootTopic || '').slice(0, 500),
    purpose: String(state.purpose || '').slice(0, 80),
    target_total: Number(state.targetTotal) || 0,
    selected_topic_count: topics.filter((topic) => topic?.selected).length,
    generated_count: items.length,
    fields,
    missing_by_field: missingByField,
    exact_duplicate_input_count: [...fingerprints.values()]
      .filter((count) => count > 1)
      .reduce((total, count) => total + count, 0),
    sample_inputs: items.slice(0, 5).map((item) => ({
      id: String(item?.id || '').slice(0, 120),
      input: inputText(item).replace(/\s+/g, ' ').trim().slice(0, 300),
      topic: String(item?.tags?.topic || '').slice(0, 120),
    })),
  };
}

export function dataBuilderContextFromStorage(slug, storage = globalThis.localStorage) {
  if (!slug || !storage) return null;
  try {
    const raw = storage.getItem(`data-builder:${slug}`);
    return raw ? summarizeDataBuilderState(JSON.parse(raw)) : null;
  } catch {
    return null;
  }
}

export function dataBuilderActionContextFromStorage(
  slug,
  storage = globalThis.localStorage
) {
  if (!slug || !storage) return null;
  try {
    const raw = storage.getItem(`data-builder:${slug}`);
    if (!raw) return null;
    const state = JSON.parse(raw);
    const items = Array.isArray(state.items) ? state.items.slice(0, 500) : [];
    const actionDraftRaw = storage.getItem(`data-builder-action:${slug}`);
    const actionDraft = actionDraftRaw ? JSON.parse(actionDraftRaw) : {};
    return {
      step: STEP_KEYS[Number(state.step)] || 'unknown',
      evaluators: Array.isArray(state.evaluators) ? state.evaluators.slice(0, 20) : [],
      app_description: String(state.appDescription || '').slice(0, 2000),
      root_topic: String(state.rootTopic || '').slice(0, 1000),
      tone_spec: String(state.toneSpec || '').slice(0, 2000),
      scope_spec: String(state.scopeSpec || '').slice(0, 4000),
      purpose: String(state.purpose || 'quality').slice(0, 80),
      target_total: Number(state.targetTotal) || 0,
      topics: Array.isArray(state.topics) ? state.topics.slice(0, 200) : [],
      dataset_name: String(state.dsName || '').slice(0, 160),
      connector_id: storage.getItem(`data-builder-connector:${slug}`) || '',
      item_count: Array.isArray(state.items) ? state.items.length : 0,
      items,
      spec: actionDraft.spec || null,
      model: actionDraft.model || null,
      wizard: actionDraft.wizard || null,
    };
  } catch {
    return null;
  }
}

export function attachDataBuilderContext(
  appContext,
  slug,
  storage = globalThis.localStorage
) {
  const summary = dataBuilderContextFromStorage(slug, storage);
  const actionDraft = dataBuilderActionContextFromStorage(slug, storage);
  // is_current_page cho model biết draft này có phải màn hình đang mở hay không —
  // draft nằm trong browser storage nên vẫn gửi kèm ở MỌI trang, nhưng nếu người
  // dùng đang ở trang khác và hỏi mơ hồ ("giờ tôi phải làm gì"), model dễ tưởng
  // nhầm draft (khối dữ liệu có cấu trúc, nhiều field) là thứ đang hiển thị trên
  // màn hình thật — trong khi thực ra chỉ là tàn dư từ lần trước ghé Data Builder.
  const dataBuilder = summary
    ? { ...summary, is_current_page: appContext?.page === 'data_builder' }
    : null;
  return {
    context: dataBuilder
      ? {
          ...appContext,
          ui_state: { ...(appContext?.ui_state || {}), data_builder: dataBuilder },
        }
      : appContext,
    action_context: actionDraft ? { data_builder: actionDraft } : {},
  };
}

export function applyDataBuilderActionResult(
  slug,
  result,
  storage = globalThis.localStorage,
  eventTarget = globalThis.window
) {
  if (
    !slug
    || !storage
    || ![
      'generate_outputs',
      'regenerate_inputs',
      'update_data_builder_draft',
      'suggest_data_builder_topics',
      'clear_data_builder_items',
      'patch_data_builder_item',
      'remove_data_builder_item',
    ].includes(result?.operation)
  ) return false;
  try {
    const key = `data-builder:${slug}`;
    const current = JSON.parse(storage.getItem(key) || '{}');
    let next = current;
    if (result.operation === 'regenerate_inputs') {
      next = { ...current, items: Array.isArray(result.items) ? result.items : [] };
    } else if (result.operation === 'generate_outputs') {
      const updates = new Map(
        (result.updates || []).map((update) => [String(update.id), update])
      );
      const items = (current.items || []).map((item) => {
        const update = updates.get(String(item?.id));
        return update ? { ...item, [update.field]: update.value } : item;
      });
      next = { ...current, items };
    } else if (result.operation === 'update_data_builder_draft') {
      const patch = { ...(result.patch || {}) };
      if (patch.connectorId) {
        storage.setItem(`data-builder-connector:${slug}`, patch.connectorId);
        delete patch.connectorId;
      }
      next = { ...current, ...patch };
    } else if (result.operation === 'clear_data_builder_items') {
      next = { ...current, items: [] };
    } else if (result.operation === 'patch_data_builder_item') {
      next = {
        ...current,
        items: (current.items || []).map((item) => (
          String(item?.id) === String(result.item_id)
            ? { ...item, ...(result.patch || {}) }
            : item
        )),
      };
    } else if (result.operation === 'remove_data_builder_item') {
      next = {
        ...current,
        items: (current.items || []).filter(
          (item) => String(item?.id) !== String(result.item_id)
        ),
      };
    } else if (result.operation === 'suggest_data_builder_topics') {
      const incoming = [
        ...(result.content_topics || []),
        ...(result.failure_topics || []),
      ].map((topic) => ({
        ...topic,
        name: slugKey(topic.name || topic.label),
        selected: true,
        count: 0,
      })).filter((topic) => topic.name);
      const previous = result.replace
        ? []
        : withoutGeneratedTraps(current.topics || []);
      const byName = new Map(previous.map((topic) => [topic.name, topic]));
      incoming.forEach((topic) => {
        if (!byName.has(topic.name)) byName.set(topic.name, topic);
      });
      const topics = [
        ...distribute(
          [...byName.values()],
          Number(current.targetTotal) || 80,
          current.purpose || 'quality'
        ),
        ...(result.replace
          ? []
          : (current.topics || []).filter(
            (topic) => topic?.axis === 'failure' && topic?.parentTopic
          )),
      ];
      next = { ...current, topics };
    }
    storage.setItem(key, JSON.stringify(next));
    eventTarget?.dispatchEvent?.(
      new CustomEvent('assistant:data-builder-result', { detail: result })
    );
    return true;
  } catch {
    return false;
  }
}
