// API client cho Eval Platform backend (FastAPI).
// Base URL đổi được qua .env: VITE_API_BASE=http://localhost:8000/api
import { singleFlight } from './singleFlight.js';

export const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000/api';

// Project đang mở — ProjectProvider set theo URL (/projects/:slug/...).
// ES module live binding: importer luôn thấy giá trị mới nhất.
export const DEFAULT_PROJECT_SLUG = 'greenfood-support';
export let PROJECT_SLUG = DEFAULT_PROJECT_SLUG;
export function setProjectSlug(slug) {
  PROJECT_SLUG = slug || DEFAULT_PROJECT_SLUG;
}

// Access token sống trong RAM, KHÔNG vào localStorage vì XSS đọc được localStorage.
// Mất sau mỗi lần F5 — AuthContext dựng lại bằng refresh cookie httpOnly.
let accessToken = null;
export const setAccessToken = (t) => {
  accessToken = t || null;
};
export const getAccessToken = () => accessToken;

// AuthContext đăng ký hàm này để đưa người dùng về /login khi refresh cũng hỏng.
let sessionExpiredHandler = () => {};
export function onSessionExpired(cb) {
  sessionExpiredHandler = cb || (() => {});
}

function withAuth(options = {}) {
  const headers = { ...(options.headers || {}) };
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  return { ...options, headers, credentials: 'include' };
}

// detail của FastAPI có thể là chuỗi hoặc object {message, code}
async function readDetail(res) {
  try {
    const body = await res.json();
    const d = body.detail;
    if (typeof d === 'string') return { detail: d, code: null };
    if (d && typeof d === 'object') return { detail: d.message || '', code: d.code || null };
  } catch {
    /* body không phải JSON */
  }
  return { detail: '', code: null };
}

export const refreshAccessToken = singleFlight(async () => {
  const res = await fetchOrExplain(`${API_BASE}/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) {
    accessToken = null;
    throw new Error('Phiên đăng nhập đã hết hạn');
  }
  const data = await res.json();
  accessToken = data.access_token;
  return data;
});

// fetch() chỉ reject khi request KHÔNG đi tới nơi (server tắt, sai API_BASE, mất
// mạng, hoặc response bị chặn vì thiếu header CORS). Lúc đó message là đúng một
// chuỗi tiếng Anh "Failed to fetch" — không method, không path, không lý do — nên
// mọi màn hình hiển thị e.message đều báo y hệt nhau và người dùng không biết
// nhìn vào đâu. Đổi thành câu nói rõ đang gọi cái gì và cần kiểm tra gì.
async function fetchOrExplain(url, options) {
  try {
    return await fetch(url, options);
  } catch (e) {
    const err = new Error(
      `Không gọi được API ${options?.method || 'GET'} ${url} — server không phản hồi. ` +
        'Kiểm tra backend còn chạy không (uvicorn ở cổng 8000) và VITE_API_BASE có đúng không.'
    );
    err.status = 0;
    err.code = 'network_error';
    err.cause = e;
    throw err;
  }
}

async function request(path, options, retried = false) {
  const res = await fetchOrExplain(`${API_BASE}${path}`, withAuth(options));

  // 401 = access token hết hạn -> refresh rồi thử lại đúng một lần.
  // 403/404 KHÔNG retry: thiếu quyền hoặc không phải member, refresh vô ích.
  if (res.status === 401 && !retried && !path.startsWith('/auth/')) {
    try {
      await refreshAccessToken();
    } catch {
      sessionExpiredHandler();
      throw new Error('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.');
    }
    return request(path, options, true);
  }

  if (!res.ok) {
    const { detail, code } = await readDetail(res);
    const err = new Error(
      detail || `API ${options?.method || 'GET'} ${path} → ${res.status}`
    );
    err.status = res.status;
    err.code = code;
    throw err;
  }
  return res.json();
}

// Endpoint trả file (không phải JSON). Điều hướng thẳng bằng <a href> sẽ 401 vì
// access token sống trong RAM chứ không phải cookie — phải fetch có header rồi
// dựng blob URL. Giữ nguyên đường 401 -> refresh -> thử lại một lần như request().
async function requestFile(path, retried = false) {
  const res = await fetchOrExplain(`${API_BASE}${path}`, withAuth({}));

  if (res.status === 401 && !retried) {
    try {
      await refreshAccessToken();
    } catch {
      sessionExpiredHandler();
      throw new Error('Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.');
    }
    return requestFile(path, true);
  }

  if (!res.ok) {
    const { detail, code } = await readDetail(res);
    const err = new Error(detail || `API GET ${path} → ${res.status}`);
    err.status = res.status;
    err.code = code;
    throw err;
  }

  const disposition = res.headers.get('content-disposition') || '';
  const match = disposition.match(/filename="?([^"]+)"?/i);
  return { blob: await res.blob(), filename: match ? match[1] : null };
}

const p = (path) => `/projects/${PROJECT_SLUG}${path}`;

const json = (method, body) => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const api = {
  // Auth
  register: (payload) => request('/auth/register', json('POST', payload)),
  verifyEmail: (token) => request('/auth/verify-email', json('POST', { token })),
  resendVerification: (email) =>
    request('/auth/resend-verification', json('POST', { email })),
  login: (payload) => request('/auth/login', json('POST', payload)),
  logout: () => request('/auth/logout', { method: 'POST' }),
  me: () => request('/auth/me'),
  forgotPassword: (email) => request('/auth/forgot-password', json('POST', { email })),
  resetPassword: (payload) => request('/auth/reset-password', json('POST', payload)),
  // Meta
  projects: () => request('/projects'),
  createProject: (payload) => request('/projects', json('POST', payload)),
  overview: () => request(p('/overview')),
  // Workspace
  members: () => request(p('/members')),
  inviteMember: (payload) => request(p('/members'), json('POST', payload)),
  updateMember: (id, payload) => request(p(`/members/${id}`), json('PATCH', payload)),
  deleteMember: (id) => request(p(`/members/${id}`), { method: 'DELETE' }),
  tags: () => request(p('/tags')),
  createTag: (payload) => request(p('/tags'), json('POST', payload)),
  updateTag: (id, payload) => request(p(`/tags/${id}`), json('PATCH', payload)),
  deleteTag: (id) => request(p(`/tags/${id}`), { method: 'DELETE' }),
  // Setup
  modelCatalog: () => request('/model-catalog'),
  models: () => request(p('/models')),
  createModel: (payload) => request(p('/models'), json('POST', payload)),
  updateModel: (code, payload) => request(p(`/models/${code}`), json('PATCH', payload)),
  deleteModel: (code) => request(p(`/models/${code}`), { method: 'DELETE' }),
  testModel: (code) => request(p(`/models/${code}/test`), { method: 'POST' }),
  connectors: () => request(p('/connectors')),
  createConnector: (payload) => request(p('/connectors'), json('POST', payload)),
  updateConnector: (id, payload) => request(p(`/connectors/${id}`), json('PATCH', payload)),
  deleteConnector: (id) => request(p(`/connectors/${id}`), { method: 'DELETE' }),
  testConnector: (id, payload = {}) =>
    request(p(`/connectors/${id}/test`), json('POST', { input: 'Xin chào, đây là test từ UI.', ...payload })),
  // Evaluators (library có versioning — trang Setup / Evaluators)
  evaluators: () => request(p('/evaluators')),
  evaluatorDetail: (code, version) =>
    request(p(`/evaluators/${code}${version ? `?version=${encodeURIComponent(version)}` : ''}`)),
  createEvaluator: (payload) => request(p('/evaluators'), json('POST', payload)),
  uploadEvaluator: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(p('/evaluators/upload'), { method: 'POST', body: fd });
  },
  updateEvaluator: (code, payload) => request(p(`/evaluators/${code}`), json('PATCH', payload)),
  saveEvaluatorVersion: (code, payload) =>
    request(p(`/evaluators/${code}/versions`), json('POST', payload)),
  deleteEvaluator: (code) => request(p(`/evaluators/${code}`), { method: 'DELETE' }),
  evaluatorTemplates: () => request('/evaluator-templates'),
  // Evaluation Sets (bộ tiêu chí gồm nhiều evaluator — versioned)
  evaluationSets: () => request(p('/evaluation-sets')),
  createEvaluationSet: (payload) => request(p('/evaluation-sets'), json('POST', payload)),
  evaluationSetDetail: (id, version) =>
    request(p(`/evaluation-sets/${id}${version ? `?version=${encodeURIComponent(version)}` : ''}`)),
  updateEvaluationSet: (id, payload) => request(p(`/evaluation-sets/${id}`), json('PUT', payload)),
  deleteEvaluationSet: (id) => request(p(`/evaluation-sets/${id}`), { method: 'DELETE' }),
  // Runs
  datasets: () => request(p('/datasets')),
  createDataset: (payload) => request(p('/datasets'), json('POST', payload)),
  // Flow Upload Dataset (3 bước) — FE parse file, Confirm gửi columns + rows
  importDataset: (payload) => request(p('/datasets/import'), json('POST', payload)),
  datasetRows: (code, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '')
    ).toString();
    return request(p(`/datasets/${code}/rows${qs ? `?${qs}` : ''}`));
  },
  createDatasetRow: (code, payload) => request(p(`/datasets/${code}/rows`), json('POST', payload)),
  updateDatasetRow: (code, rowId, payload) =>
    request(p(`/datasets/${code}/rows/${rowId}`), json('PUT', payload)),
  deleteDatasetRow: (code, rowId) =>
    request(p(`/datasets/${code}/rows/${rowId}`), { method: 'DELETE' }),
  updateDatasetMetadata: (code, payload) =>
    request(p(`/datasets/${code}`), json('PATCH', payload)),
  updateDatasetColumns: (code, payload) =>
    request(p(`/datasets/${code}/columns`), json('PUT', payload)),
  datasetVersions: (code) => request(p(`/datasets/${code}/versions`)),
  duplicateDataset: (code) => request(p(`/datasets/${code}/duplicate`), { method: 'POST' }),
  deleteDataset: (code) => request(p(`/datasets/${code}`), { method: 'DELETE' }),
  offlineEvals: () => request(p('/offline-evals')),
  // Run eval engine (drawer New run 4 bước) — chạy nền, poll runDetail để theo tiến độ
  startRun: (payload) => request(p('/offline-evals/run'), json('POST', payload)),
  // Set này đòi trường nào — chặn chạy khi dataset thiếu, tránh judge chấm không căn cứ
  evalSetInputRequirements: (setId) =>
    request(p(`/evaluation-sets/${setId}/input-requirements`)),
  runDetail: (id) => request(p(`/offline-evals/${id}`)),
  runInsights: (id) => request(p(`/offline-evals/${id}/insights`), { method: 'POST' }),
  // Báo cáo run (Overall + Logs + Insight) — 1 file HTML self-contained. Trả blob
  // chứ không trả URL: <a href> điều hướng thẳng thì không mang được Bearer token
  // nên endpoint đáp 401. `download=1` để lấy kèm tên file từ Content-Disposition.
  // So sánh các run chỉ khác nhau LLM judge. Không gọi LLM: đọc lại điểm đã lưu.
  compareJudges: (runIds) =>
    request(p(`/offline-evals/compare-judges?runs=${encodeURIComponent(runIds.join(','))}`)),
  // Bảng radar so nhiều run (mỗi evaluator một trục) — không gọi LLM, 2–8 run.
  compareRuns: (runIds) =>
    request(p(`/offline-evals/compare?runs=${encodeURIComponent(runIds.join(','))}`)),
  // CSV các trace hai judge bất đồng nhất, chừa cột trống cho người chấm tay —
  // trả blob vì <a href> thẳng tới endpoint không mang được Bearer token.
  judgeDisagreementsFile: (runIds, limit = 30) =>
    requestFile(
      p(`/offline-evals/compare-judges/disagreements?runs=${encodeURIComponent(runIds.join(','))}&limit=${limit}`)
    ),
  runReportFile: (id, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v)
    ).toString();
    return requestFile(p(`/offline-evals/${id}/report${qs ? `?${qs}` : ''}`));
  },
  // Chấm lại CHỈ các ô lỗi (điểm null do timeout/rớt kết nối) — không đụng ô đã chấm được
  retryFailedRun: (id) => request(p(`/offline-evals/${id}/retry-failed`), { method: 'POST' }),
  deleteRun: (id) => request(p(`/offline-evals/${id}`), { method: 'DELETE' }),
  // Voice Eval — upload audio, gán reference và chạy đúng pipeline Jarvis Ear.
  voiceEngine: () => request(p('/voice/engine')),
  voiceSets: () => request(p('/voice/sets')),
  createVoiceSet: (payload) => request(p('/voice/sets'), json('POST', payload)),
  voiceSet: (id) => request(p(`/voice/sets/${id}`)),
  updateVoiceSet: (id, payload) => request(p(`/voice/sets/${id}`), json('PATCH', payload)),
  deleteVoiceSet: (id) => request(p(`/voice/sets/${id}`), { method: 'DELETE' }),
  uploadVoiceClips: (setId, files) => {
    const fd = new FormData();
    Array.from(files).forEach((file) => fd.append('files', file));
    return request(p(`/voice/sets/${setId}/clips`), { method: 'POST', body: fd });
  },
  updateVoiceClip: (id, payload) => request(p(`/voice/clips/${id}`), json('PATCH', payload)),
  deleteVoiceClip: (id) => request(p(`/voice/clips/${id}`), { method: 'DELETE' }),
  voiceClipAudio: (id) => requestFile(p(`/voice/clips/${id}/audio`)).then(({ blob }) => blob),
  createVoiceRun: (setId, payload = {}) =>
    request(p(`/voice/sets/${setId}/runs`), json('POST', payload)),
  voiceRuns: (setId) =>
    request(p(`/voice/runs${setId ? `?set_id=${encodeURIComponent(setId)}` : ''}`)),
  voiceRun: (id) => request(p(`/voice/runs/${id}`)),
  deleteVoiceRun: (id) => request(p(`/voice/runs/${id}`), { method: 'DELETE' }),
  compareVoiceRuns: (runIds) =>
    request(p(`/voice/compare?runs=${encodeURIComponent(runIds.join(','))}`)),
  // Golden Dataset (MongoDB) — ground-truth items đã được người review
  goldenDatasets: () => request(p('/golden-datasets')),
  createGoldenDataset: (payload) => request(p('/golden-datasets'), json('POST', payload)),
  // Ghi cả bộ câu trong 1 request — idempotent, chạy lại không tạo dataset rác
  bulkGoldenDataset: (payload) => request(p('/golden-datasets/bulk'), json('POST', payload)),
  deleteGoldenDataset: (code) => request(p(`/golden-datasets/${code}`), { method: 'DELETE' }),
  // Xuất sang Datasets — đường DUY NHẤT để bộ câu chạy được engine offline eval
  exportGoldenToDataset: (code, payload = {}) =>
    request(p(`/golden-datasets/${code}/export`), json('POST', payload)),
  goldenItems: (code, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '' && v !== 'all')
    ).toString();
    return request(p(`/golden-datasets/${code}/items${qs ? `?${qs}` : ''}`));
  },
  createGoldenItem: (code, payload) =>
    request(p(`/golden-datasets/${code}/items`), json('POST', payload)),
  updateGoldenItem: (code, id, payload) =>
    request(p(`/golden-datasets/${code}/items/${id}`), json('PATCH', payload)),
  deleteGoldenItem: (code, id) =>
    request(p(`/golden-datasets/${code}/items/${id}`), { method: 'DELETE' }),
  // Định dạng Data Source nhận được — lấy từ backend để FE khỏi chép lại danh sách đuôi
  dataSourceFormats: () => request(p('/data-source/formats')),
  // Import seed backend/datasets/golden_dataset.jsonl — idempotent
  importGolden: (payload = {}) => request(p('/golden-datasets/import'), json('POST', payload)),
  // Golden Suites — bộ dataset gồm nhiều bộ câu (chạy eval cả bộ)
  goldenSuites: () => request(p('/golden-suites')),
  createGoldenSuite: (payload) => request(p('/golden-suites'), json('POST', payload)),
  updateGoldenSuite: (code, payload) => request(p(`/golden-suites/${code}`), json('PATCH', payload)),
  deleteGoldenSuite: (code) => request(p(`/golden-suites/${code}`), { method: 'DELETE' }),
  goldenSuiteItems: (code, params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v != null && v !== '' && v !== 'all')
    ).toString();
    return request(p(`/golden-suites/${code}/items${qs ? `?${qs}` : ''}`));
  },
  // Chạy LLM-as-a-Judge: {items, prompt, name?, model_code?} — có thể chạy lâu (gọi LLM thật)
  runLlmScore: (payload) => request(p('/offline-evals/llm-score'), json('POST', payload)),
  // Production
  onlineEvals: () => request(p('/online-evals')),
  onlineEvalDetail: (id) => request(p(`/online-evals/${id}`)),
  onlineEvalInsights: (id) => request(p(`/online-evals/${id}/insights`), { method: 'POST' }),
  deleteOnlineEval: (id) => request(p(`/online-evals/${id}`), { method: 'DELETE' }),
  // Online Eval Setup — nguồn dữ liệu + phiên đánh giá online
  onlineSetup: () => request(p('/online-setup')),
  createLangfuseConfig: (payload) => request(p('/langfuse-configs'), json('POST', payload)),
  updateLangfuseConfig: (id, payload) => request(p(`/langfuse-configs/${id}`), json('PATCH', payload)),
  syncLangfuseLogs: (id, limit = 100) =>
    request(p(`/langfuse-configs/${id}/sync?limit=${encodeURIComponent(limit)}`), { method: 'POST' }),
  createOnlineSource: (payload) => request(p('/online-sources'), json('POST', payload)),
  updateOnlineSource: (id, payload) => request(p(`/online-sources/${id}`), json('PATCH', payload)),
  deleteOnlineSource: (id) => request(p(`/online-sources/${id}`), { method: 'DELETE' }),
  testOnlineSource: (id) => request(p(`/online-sources/${id}/test`), { method: 'POST' }),
  syncOnlineSource: (id) => request(p(`/online-sources/${id}/sync`), { method: 'POST' }),
  createOnlineSession: (payload) => request(p('/online-sessions'), json('POST', payload)),
  updateOnlineSession: (id, payload) => request(p(`/online-sessions/${id}`), json('PATCH', payload)),
  deleteOnlineSession: (id) => request(p(`/online-sessions/${id}`), { method: 'DELETE' }),
  runOnlineSession: (id) => request(p(`/online-sessions/${id}/run`), { method: 'POST' }),
  // Data Source — upload dữ liệu app (.md/.json) vào backend/data_source/<slug>/
  dataSourceFiles: () => request(p('/data-source/files')),
  uploadDataSourceFile: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request(p('/data-source/upload'), { method: 'POST', body: fd });
  },
  dataSourceFileUrl: (name) => `${API_BASE}${p(`/data-source/files/${encodeURIComponent(name)}`)}`,
  deleteDataSourceFile: (name) =>
    request(p(`/data-source/files/${encodeURIComponent(name)}`), { method: 'DELETE' }),
  // Evaluators Builder — chat với AI build bộ file evaluator (.md/.rubrics.json/.reference.json)
  evaluatorsBuilderChat: (payload) => request(p('/evaluators-builder/chat'), json('POST', payload)),
  evaluatorsBuilderFeedback: (payload) =>
    request(p('/evaluators-builder/feedback'), json('POST', payload)),
  // Data Builder — wizard từng bước, mỗi lượt tự mang đủ ngữ cảnh (không giữ phiên chat)
  // Catalog evaluator + schema item suy từ input_variables — màn chọn loại eval
  dataBuilderTargets: () => request(p('/data-builder/targets')),
  dataBuilderSuggestTopics: (payload) => request(p('/data-builder/topics'), json('POST', payload)),
  // Tách 1 chủ đề thành chủ đề con hẹp hơn — chủ đề rộng thì model sinh loanh quanh
  dataBuilderSubtopics: (payload) => request(p('/data-builder/subtopics'), json('POST', payload)),
  dataBuilderInputs: (payload) => request(p('/data-builder/inputs'), json('POST', payload)),
  // Sinh output bằng cách gọi THẬT connector (AI của khách hàng) — không qua LLM
  dataBuilderConnectorOutputs: (payload) => request(p('/data-builder/connector-outputs'), json('POST', payload)),
  // Nhập dữ liệu thật từ 1 phiên Evalain đã xong (đọc lại, không gọi sống) thay vì
  // gọi connector cho agent bên thứ ba. `evaluators` quyết định hình dạng trả về:
  // agentic -> {task, output=trajectory, expected_tools}; còn lại -> {question, output}.
  dataBuilderAssistantSessions: () => request(p('/data-builder/assistant-sessions')),
  dataBuilderImportAssistantSession: (sessionId, evaluators) =>
    request(p(`/data-builder/assistant-sessions/${sessionId}/import`), json('POST', { evaluators })),
  // Kế hoạch bộ dữ liệu: chia ô (chủ đề × độ khó × loại), lô kế tiếp, báo cáo nghiệm
  // thu. Thuần tính toán ở backend, không gọi LLM — gọi trước mỗi lô và ở cuối mẻ.
  dataBuilderPlan: (payload) => request(p('/data-builder/plan'), json('POST', payload)),
};
