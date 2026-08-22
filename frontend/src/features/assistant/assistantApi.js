import {
  API_BASE,
  getAccessToken,
  refreshAccessToken,
} from '../../utils/api.js';

const headers = () => ({
  'Content-Type': 'application/json',
  ...(getAccessToken() ? { Authorization: `Bearer ${getAccessToken()}` } : {}),
});

async function explainError(response) {
  try {
    const body = await response.json();
    const detail = body?.detail;
    if (typeof detail === 'string') return detail;
    if (detail?.message) return detail.message;
  } catch {
    // response không phải JSON
  }
  return `Evalain API trả về HTTP ${response.status}`;
}

async function authenticatedFetch(url, options, retried = false) {
  const response = await fetch(url, {
    ...options,
    headers: { ...headers(), ...(options?.headers || {}) },
    credentials: 'include',
  });
  if (response.status === 401 && !retried) {
    await refreshAccessToken();
    return authenticatedFetch(url, options, true);
  }
  return response;
}

async function jsonRequest(url, options = {}) {
  const response = await authenticatedFetch(url, options);
  if (!response.ok) throw new Error(await explainError(response));
  return response.json();
}

const root = (slug) => `${API_BASE}/projects/${encodeURIComponent(slug)}/assistant`;

export const assistantApi = {
  listModels: (slug) =>
    jsonRequest(`${API_BASE}/projects/${encodeURIComponent(slug)}/models`),

  stageDatasetImport: (slug, payload) =>
    jsonRequest(`${root(slug)}/dataset-imports`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  createSession: (slug, payload = {}) =>
    jsonRequest(`${root(slug)}/sessions`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listSessions: (slug) => jsonRequest(`${root(slug)}/sessions`),

  getSession: (slug, sessionId) =>
    jsonRequest(`${root(slug)}/sessions/${encodeURIComponent(sessionId)}`),

  updateSessionModel: (slug, sessionId, modelCode) =>
    jsonRequest(
      `${root(slug)}/sessions/${encodeURIComponent(sessionId)}/model`,
      {
        method: 'PATCH',
        body: JSON.stringify({ model_code: modelCode || null }),
      }
    ),

  deleteSession: (slug, sessionId) =>
    jsonRequest(`${root(slug)}/sessions/${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
    }),

  decideTool: (slug, sessionId, toolCallId, decision) =>
    jsonRequest(
      `${root(slug)}/sessions/${encodeURIComponent(sessionId)}/tool-decisions`,
      {
        method: 'POST',
        body: JSON.stringify({ tool_call_id: toolCallId, decision }),
      }
    ),

  async streamMessage(slug, sessionId, payload, onEvent, signal) {
    const response = await authenticatedFetch(
      `${root(slug)}/sessions/${encodeURIComponent(sessionId)}/messages`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
        signal,
      }
    );
    if (!response.ok) throw new Error(await explainError(response));
    if (!response.body) throw new Error('Trình duyệt không hỗ trợ streaming response');

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    const consume = (block) => {
      const data = block
        .split('\n')
        .filter((line) => line.startsWith('data:'))
        .map((line) => line.slice(5).trimStart())
        .join('\n');
      if (!data) return;
      onEvent(JSON.parse(data));
    };

    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const blocks = buffer.split(/\r?\n\r?\n/);
      buffer = blocks.pop() || '';
      blocks.forEach(consume);
      if (done) break;
    }
    if (buffer.trim()) consume(buffer);
  },
};
