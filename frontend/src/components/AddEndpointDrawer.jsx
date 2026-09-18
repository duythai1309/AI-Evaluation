import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useFormDraft } from '../hooks/useFormDraft.js';
import DraftRestoredNote from './DraftRestoredNote.jsx';

const METHODS = ['POST', 'GET', 'PUT', 'PATCH', 'DELETE'];

const DEFAULT_TEMPLATE = `{
  "thread_id": "{{threadId}}",
  "messages": {{messages}}
}`;

const initialForm = {
  name: '',
  method: 'POST',
  endpoint_url: '',
  body_template: DEFAULT_TEMPLATE,
  auth_type: 'none',
  // auth_config theo backend apply_connector_auth
  token: '',
  header_name: 'x-api-key',
  api_key: '',
  username: '',
  password: '',
  output_path: '',
};

// Map connector từ API -> form (drawer "Edit endpoint")
function formFromConnector(c) {
  const cfg = c.auth_config || {};
  return {
    name: c.name || '',
    method: c.method || 'POST',
    endpoint_url: c.endpoint || '',
    body_template: c.body_template ?? DEFAULT_TEMPLATE,
    auth_type: c.auth_type || 'none',
    token: cfg.token || cfg.bearer_token || '',
    header_name: cfg.name || cfg.header_name || 'x-api-key',
    api_key: cfg.key || cfg.api_key || '',
    username: cfg.username || '',
    password: cfg.password || '',
    output_path: c.output_path || '',
  };
}

// Drawer "New endpoint" / "Edit endpoint" — connector=null nghĩa là tạo mới.
// Tabs: Body (template + variables + output path) / Auth / Headers / Test (chỉ khi edit).
export default function AddEndpointDrawer({ open, connector = null, onClose, onCreated }) {
  const editing = Boolean(connector);
  const [form, setForm] = useState(initialForm);
  const [headers, setHeaders] = useState([{ key: '', value: '' }]);
  const [tab, setTab] = useState('body');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  // Biến cho tab Test — giá trị thay vào template khi Send Request
  const [threadVar, setThreadVar] = useState('test-thread-123');
  const [testMessages, setTestMessages] = useState([{ role: 'user', content: 'Hello' }]);

  useEffect(() => {
    if (!open) return;
    setForm(connector ? formFromConnector(connector) : initialForm);
    const headerRows = Object.entries(connector?.headers || {}).map(([key, value]) => ({ key, value }));
    setHeaders(headerRows.length ? headerRows : [{ key: '', value: '' }]);
    setTab('body');
    setError(null);
    setTestResult(null);
    setThreadVar('test-thread-123');
    setTestMessages([{ role: 'user', content: 'Hello' }]);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // onClose cố tình không nằm trong deps — identity đổi mỗi render cha sẽ reset form đang nhập
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, connector]);

  // Đóng drawer không mất chữ đã gõ. token/api_key/password CỐ TÌNH không vào
  // draft: bí mật nằm trong localStorage là đúng thứ dự án tránh vì XSS đọc được.
  const baseForm = connector ? formFromConnector(connector) : initialForm;
  const baseHeaderRows = Object.entries(connector?.headers || {}).map(([key, value]) => ({ key, value }));
  const baseHeaders = baseHeaderRows.length ? baseHeaderRows : [{ key: '', value: '' }];
  const dirty =
    JSON.stringify(form) !== JSON.stringify(baseForm) ||
    JSON.stringify(headers) !== JSON.stringify(baseHeaders);
  // eslint-disable-next-line no-unused-vars
  const { token: _t, api_key: _k, password: _p, ...draftableForm } = form;
  const draft = useFormDraft({
    name: `connector:${connector?.id ?? 'new'}`,
    open,
    dirty,
    value: { form: draftableForm, headers },
    onRestore: (d) => {
      if (d.form) setForm((f) => ({ ...f, ...d.form, token: f.token, api_key: f.api_key, password: f.password }));
      if (Array.isArray(d.headers)) setHeaders(d.headers);
    },
  });

  function discardDraft() {
    draft.clear();
    setForm(baseForm);
    setHeaders(baseHeaders);
  }

  function cancel() {
    draft.clear();
    onClose();
  }

  if (!open) return null;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const setHeader = (i, field) => (e) =>
    setHeaders((rows) => rows.map((row, idx) => (idx === i ? { ...row, [field]: e.target.value } : row)));

  function authConfig() {
    switch (form.auth_type) {
      case 'bearer':
        return { token: form.token };
      case 'api_key':
        return { name: form.header_name || 'x-api-key', key: form.api_key };
      case 'basic':
        return { username: form.username, password: form.password };
      default:
        return {};
    }
  }

  function payloadFromForm() {
    return {
      name: form.name.trim(),
      endpoint_url: form.endpoint_url.trim(),
      method: form.method,
      body_template: form.body_template || null,
      auth_type: form.auth_type,
      auth_config: authConfig(),
      headers: Object.fromEntries(headers.filter((h) => h.key.trim()).map((h) => [h.key.trim(), h.value])),
      output_path: form.output_path.trim() || null,
    };
  }

  async function save() {
    if (!form.name.trim() || !form.endpoint_url.trim()) {
      setError('Cần điền Endpoint Name và Endpoint URL.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        await api.updateConnector(connector.id, payloadFromForm());
        toast.success(`Đã cập nhật endpoint "${form.name.trim()}"`);
      } else {
        await api.createConnector(payloadFromForm());
        toast.success(`Đã thêm endpoint "${form.name.trim()}"`);
      }
      draft.clear();
      onCreated();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  // Input gửi cho agent = nội dung message user cuối cùng trong danh sách test
  function testInput() {
    const lastUser = [...testMessages].reverse().find((m) => m.role === 'user');
    return lastUser?.content || 'Xin chào, đây là test từ UI.';
  }

  // Body (rendered) cho Request Preview — thay {{...}} như backend sẽ làm khi chạy thật
  function renderedBody() {
    return (form.body_template || '')
      .replace(/\{\{input\}\}/g, testInput())
      .replace(/\{\{threadId\}\}/g, threadVar)
      .replace(/\{\{messages\}\}/g, JSON.stringify(testMessages, null, 2));
  }

  // Test tab: lưu cấu hình hiện tại rồi test call — kết quả hiện ngay trong drawer
  async function runTest() {
    if (!editing) return;
    setTesting(true);
    setTestResult(null);
    setError(null);
    try {
      await api.updateConnector(connector.id, payloadFromForm());
      const r = await api.testConnector(connector.id, {
        input: testInput(),
        thread_id: threadVar,
        messages: testMessages,
      });
      setTestResult(r);
      if (r.healthy) toast.success(`Test endpoint "${form.name}" hoàn tất — Healthy`);
      else toast.error(`Test endpoint "${form.name}" hoàn tất — Unhealthy`);
      onCreated(); // reload danh sách để cập nhật status/last test
    } catch (err) {
      setError(err.message);
      toast.error(`Không test được endpoint: ${err.message}`);
    } finally {
      setTesting(false);
    }
  }

  const tabs = [
    ['body', 'Body'],
    ['auth', 'Auth'],
    ['headers', 'Headers'],
    ...(editing ? [['test', 'Test']] : []),
  ];

  return (
    <>
      <button type="button" className="drawer-scrim is-open" aria-label="Đóng" onClick={onClose} />
      <aside aria-labelledby="agent-drawer-title" aria-modal="true" className="drawer-panel agent-drawer-panel setup-drawer is-open" role="dialog">
        <div className="drawer-head">
          <h2 id="agent-drawer-title">{editing ? 'Edit endpoint' : 'New endpoint'}</h2>
          <button aria-label="Close" className="drawer-close" type="button" onClick={onClose}>
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
          </button>
        </div>
        <div className="agent-drawer-body">
          <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
          <label className="modal-field">
            Endpoint Name
            <input placeholder="Enter endpoint name" value={form.name} onChange={set('name')} />
          </label>
          <div className="agent-request-row">
            <label className="modal-field">
              Method
              <select aria-label="HTTP method" value={form.method} onChange={set('method')}>
                {METHODS.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
            <label className="modal-field">
              Endpoint URL
              <input placeholder="https://api.example.com/agent/chat" value={form.endpoint_url} onChange={set('endpoint_url')} />
            </label>
          </div>

          <div className="agent-tabs" role="tablist" aria-label="Endpoint configuration tabs">
            {tabs.map(([key, label]) => (
              <button
                key={key}
                className={`agent-tab ${tab === key ? 'active' : ''}`}
                role="tab"
                aria-selected={tab === key}
                type="button"
                onClick={() => setTab(key)}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === 'body' && (
            <div className="agent-tab-panel">
              <div>
                <h3>Request Body Template</h3>
                <p className="modal-helper">JSON body dùng biến {'{{...}}'}, giá trị được thay khi chạy thật.</p>
              </div>
              <textarea
                className="agent-code-editor"
                spellCheck={false}
                rows={6}
                value={form.body_template}
                onChange={set('body_template')}
              />
              <div className="agent-variable-card">
                <strong>Available Variables</strong>
                <p>
                  <span className="variable-token">{'{{input}}'}</span> Nội dung người dùng gửi cho agent
                </p>
                <p>
                  <span className="variable-token">{'{{threadId}}'}</span> Mã định danh cuộc hội thoại
                </p>
                <p>
                  <span className="variable-token">{'{{messages}}'}</span> Mảng tin nhắn theo định dạng OpenAI
                </p>
              </div>
              <label className="modal-field">
                Output Path (JSONPath)
                <input
                  placeholder="$.choices[0].message.content"
                  value={form.output_path}
                  onChange={set('output_path')}
                />
              </label>
              <p className="modal-helper">Đường dẫn lấy câu trả lời dạng text từ response API.</p>
              <p className="agent-note">Lưu ý: Endpoint phải trả về dạng text.</p>
              <div>
                <h3>Scenario Mappings</h3>
                <p className="modal-helper">Khớp field từ scenario vào input của connector khi dùng làm scenario target.</p>
              </div>
              <div className="agent-variable-card">
                <strong>INPUTS</strong>
                {['input', 'messages', 'threadId'].map((field) => (
                  <p key={field} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span
                      style={{
                        flex: 'none',
                        fontSize: 11,
                        fontWeight: 700,
                        padding: '1px 6px',
                        borderRadius: 6,
                        border: '1px solid var(--border, #e5e5e5)',
                        color: 'var(--muted-foreground, #737373)',
                      }}
                    >
                      T Text
                    </span>
                    <span className="variable-token">{field}</span>
                    <span style={{ color: 'var(--muted-foreground, #737373)' }}>=</span>
                    <span>Agent Inputs.{field}</span>
                  </p>
                ))}
              </div>
            </div>
          )}

          {tab === 'auth' && (
            <div className="agent-tab-panel">
              <label className="modal-field">
                Authentication type
                <select value={form.auth_type} onChange={set('auth_type')}>
                  <option value="none">None</option>
                  <option value="bearer">Bearer token</option>
                  <option value="api_key">API key header</option>
                  <option value="basic">Basic auth</option>
                </select>
              </label>
              {form.auth_type === 'bearer' && (
                <>
                  <label className="modal-field">
                    Token
                    <input type="password" placeholder="Bearer token" value={form.token} onChange={set('token')} autoComplete="new-password" />
                  </label>
                  <p className="modal-helper">
                    Saved tokens are masked after creation. Paste a new token only when rotating credentials.
                  </p>
                </>
              )}
              {form.auth_type === 'api_key' && (
                <>
                  <label className="modal-field">
                    Header name
                    <input placeholder="x-api-key" value={form.header_name} onChange={set('header_name')} />
                  </label>
                  <label className="modal-field">
                    API key
                    <input type="password" placeholder="Dán API key" value={form.api_key} onChange={set('api_key')} autoComplete="new-password" />
                  </label>
                </>
              )}
              {form.auth_type === 'basic' && (
                <>
                  <label className="modal-field">
                    Username
                    <input value={form.username} onChange={set('username')} />
                  </label>
                  <label className="modal-field">
                    Password
                    <input type="password" value={form.password} onChange={set('password')} autoComplete="new-password" />
                  </label>
                </>
              )}
            </div>
          )}

          {tab === 'headers' && (
            <div className="agent-tab-panel">
              <div>
                <h3>Extra HTTP Headers</h3>
                <p className="modal-helper">Header bổ sung gửi kèm khi test/gọi endpoint.</p>
              </div>
              {/* Hai ô này nằm ngoài .modal-field nên design-system không style —
                  trước đây rơi về mặc định trình duyệt (góc vuông, viền xám 2px),
                  lệch hẳn so với các khung khác. .form-input ở index.css. */}
              {headers.map((h, i) => (
                <div key={i} style={{ display: 'flex', gap: 8 }}>
                  <input className="form-input" placeholder="Header" value={h.key} onChange={setHeader(i, 'key')} style={{ flex: 1 }} />
                  <input className="form-input" placeholder="Giá trị" value={h.value} onChange={setHeader(i, 'value')} style={{ flex: 2 }} />
                  <button
                    className="secondary-button"
                    type="button"
                    aria-label="Xoá header"
                    onClick={() => setHeaders((rows) => rows.filter((_, idx) => idx !== i))}
                  >
                    ✕
                  </button>
                </div>
              ))}
              <button
                className="secondary-button"
                type="button"
                onClick={() => setHeaders((rows) => [...rows, { key: '', value: '' }])}
              >
                + Thêm header
              </button>
            </div>
          )}

          {tab === 'test' && editing && (
            <div className="agent-tab-panel">
              <label className="modal-field">
                <span className="variable-token">{'{{threadId}}'}</span>
                <input value={threadVar} onChange={(e) => setThreadVar(e.target.value)} />
              </label>
              <div className="modal-field">
                <span className="variable-token">{'{{messages}}'}</span>
                {testMessages.map((m, i) => (
                  <div key={i} style={{ display: 'flex', gap: 8, marginTop: 6 }}>
                    <select
                      aria-label="Role"
                      value={m.role}
                      style={{ width: 110 }}
                      onChange={(e) =>
                        setTestMessages((rows) => rows.map((row, idx) => (idx === i ? { ...row, role: e.target.value } : row)))
                      }
                    >
                      <option value="user">User</option>
                      <option value="assistant">Assistant</option>
                      <option value="system">System</option>
                    </select>
                    <input
                      placeholder="Nội dung message"
                      value={m.content}
                      style={{ flex: 1 }}
                      onChange={(e) =>
                        setTestMessages((rows) => rows.map((row, idx) => (idx === i ? { ...row, content: e.target.value } : row)))
                      }
                    />
                    <button
                      aria-label="Xoá message"
                      className="secondary-button"
                      disabled={testMessages.length <= 1}
                      type="button"
                      onClick={() => setTestMessages((rows) => rows.filter((_, idx) => idx !== i))}
                    >
                      ✕
                    </button>
                  </div>
                ))}
                <button
                  className="secondary-button"
                  style={{ marginTop: 8 }}
                  type="button"
                  onClick={() => setTestMessages((rows) => [...rows, { role: 'user', content: '' }])}
                >
                  + Add
                </button>
              </div>

              <div>
                <h3>Request Preview</h3>
              </div>
              <div className="agent-variable-card" style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12.5 }}>
                <p>
                  <strong>{form.method}</strong> {form.endpoint_url || '—'}
                </p>
                <p style={{ margin: '6px 0 2px' }}>Headers:</p>
                <p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>
                  {['Content-Type: application/json', ...headers.filter((h) => h.key.trim()).map((h) => `${h.key.trim()}: ${h.value}`)].join('\n')}
                </p>
                <p style={{ margin: '6px 0 2px' }}>Body (rendered):</p>
                <p style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word', margin: 0 }}>{renderedBody()}</p>
              </div>
              {form.output_path.trim() && (
                <p className="modal-helper">
                  Output sẽ được trích xuất bằng JSONPath: <code>{form.output_path.trim()}</code>
                </p>
              )}
              <button className="secondary-button" type="button" disabled={testing} onClick={runTest}>
                {testing ? 'Đang gửi…' : 'Send Request'}
              </button>
              {testResult && (
                <div className="agent-variable-card">
                  <strong>
                    {testResult.healthy ? '🟢 Healthy' : '🔴 Unhealthy'}
                    {testResult.response?.status_code != null && ` · HTTP ${testResult.response.status_code}`}
                  </strong>
                  <p>{testResult.message}</p>
                  {testResult.response?.output && (
                    <p style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                      {String(testResult.response.output).slice(0, 600)}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {error && (
            <p role="alert" style={{ color: 'var(--error)', fontSize: 13, margin: '8px 0 0' }}>
              {error}
            </p>
          )}
          {editing && (
            <p className="modal-helper" style={{ marginTop: 12 }}>
              Request, auth or mapping changes require another test.
            </p>
          )}
        </div>
        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={cancel} disabled={saving || testing}>
            Cancel
          </button>
          {editing && (
            <button
              className="secondary-button"
              type="button"
              disabled={saving || testing}
              onClick={() => {
                setTab('test');
                runTest();
              }}
            >
              {testing ? 'Đang test…' : 'Test'}
            </button>
          )}
          <button className="primary-button" type="button" onClick={save} disabled={saving || testing}>
            {saving ? 'Đang lưu…' : editing ? 'Save changes' : 'Create endpoint'}
          </button>
        </div>
      </aside>
    </>
  );
}
