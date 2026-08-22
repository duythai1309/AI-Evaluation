import { matchPath } from 'react-router-dom';

const PAGE_ROUTES = [
  { pattern: '/projects/:slug/runs/datasets/upload', page: 'datasets' },
  { pattern: '/projects/:slug/runs/datasets/:code', page: 'datasets', key: 'dataset_code', param: 'code' },
  // Route tĩnh phải đứng trước `/runs/:runId`, nếu không `datasets` và `golden`
  // sẽ bị hiểu nhầm thành Run ID.
  { pattern: '/projects/:slug/runs/golden', page: 'golden_datasets' },
  { pattern: '/projects/:slug/runs/datasets', page: 'datasets' },
  { pattern: '/projects/:slug/setup/metrics/:code', page: 'evaluators', key: 'evaluator_code', param: 'code' },
  { pattern: '/projects/:slug/setup/evaluators/:id', page: 'evaluation_sets', key: 'evaluation_set_id', param: 'id' },
  { pattern: '/projects/:slug/runs/:runId', page: 'offline_evaluation', key: 'run_id', param: 'runId' },
  { pattern: '/projects/:slug/production/evals/:evalId', page: 'online_evaluation', key: 'online_eval_id', param: 'evalId' },
  { pattern: '/projects/:slug/data/data-builder', page: 'data_builder' },
  { pattern: '/projects/:slug/data/builder', page: 'evaluator_builder' },
  { pattern: '/projects/:slug/data/sources', page: 'data_sources' },
  { pattern: '/projects/:slug/setup/metrics', page: 'evaluators' },
  { pattern: '/projects/:slug/setup/evaluators', page: 'evaluation_sets' },
  { pattern: '/projects/:slug/runs', page: 'offline_evaluation' },
  { pattern: '/projects/:slug/production/evals', page: 'online_evaluation' },
  { pattern: '/projects/:slug/production/setup', page: 'online_setup' },
  { pattern: '/projects/:slug/setup/models', page: 'models' },
  { pattern: '/projects/:slug/setup/agents', page: 'connectors' },
  { pattern: '/projects/:slug/members', page: 'members' },
  { pattern: '/projects/:slug/settings/tags-labels', page: 'tags_labels' },
  { pattern: '/projects/:slug', page: 'overview' },
];

const ASSISTANT_BLOCKED_ROUTES = [
  '/projects/:slug/data/evalain',
];

export function isAssistantAvailableForPath(pathname) {
  return !ASSISTANT_BLOCKED_ROUTES.some((pattern) =>
    matchPath({ path: pattern, end: true }, pathname)
  );
}

export function contextForPath(pathname) {
  for (const item of PAGE_ROUTES) {
    const match = matchPath({ path: item.pattern, end: true }, pathname);
    if (!match) continue;
    const resources = item.key ? { [item.key]: match.params[item.param] } : {};
    return { route: pathname, page: item.page, resources, ui_state: {} };
  }
  return { route: pathname, page: null, resources: {}, ui_state: {} };
}

export const SUGGESTIONS = {
  data_builder: ['Data Builder hoạt động như thế nào?', 'Giải thích cách sinh input và output'],
  datasets: ['Dataset cần những field nào?', 'Giải thích cách chuẩn bị dataset để chạy eval'],
  evaluators: ['Evaluator này dùng để làm gì?', 'Làm sao chọn evaluator phù hợp?'],
  evaluation_sets: ['Evaluation Set hoạt động như thế nào?', 'Dataset cần gì để chạy set này?'],
  offline_evaluation: ['Offline Evaluation hoạt động như thế nào?', 'Tôi nên kiểm tra gì khi run bị lỗi?'],
  online_evaluation: ['Online Evaluation dùng khi nào?', 'Giải thích luồng production evaluation'],
  models: ['Cách cấu hình LLM Model?', 'Tại sao cần Test model?'],
  connectors: ['Connector hoạt động như thế nào?', 'Cách kiểm tra input mapping của endpoint?'],
  members: ['Các vai trò trong project khác nhau thế nào?', 'Ai có thể thay đổi cấu hình?'],
  tags_labels: ['Tags và Labels dùng để làm gì?', 'Nên tổ chức nhãn như thế nào?'],
  data_sources: ['Data Sources dùng để làm gì?', 'Nguồn dữ liệu được dùng trong Data Builder thế nào?'],
  golden_datasets: ['Golden Dataset khác Dataset thế nào?', 'Làm sao dùng golden data để chạy eval?'],
  online_setup: ['Cách thiết lập Online Evaluation?', 'Tôi cần chuẩn bị mapping nào?'],
  overview: ['Tôi nên bắt đầu từ đâu?', 'Giải thích các feature chính của platform'],
};
