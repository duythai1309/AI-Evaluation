import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useFormDraft } from '../hooks/useFormDraft.js';
import DraftRestoredNote from './DraftRestoredNote.jsx';

// Provider khớp backend (modelModel.PROVIDER_PREFIX)
const PROVIDERS = ['OpenAI', 'Anthropic', 'Google', 'OpenRouter', 'OpenAI-compatible', 'Azure'];
// Khớp modelModel.PROVIDERS_NEED_BASE_URL — endpoint tự dựng thì không có mặc định
const NEED_BASE_URL = ['OpenAI-compatible'];
const REASONING_EFFORTS = ['minimal', 'low', 'medium', 'high'];

const toStr = (v) => (v == null ? '' : String(v));

const initialForm = {
  provider: 'OpenAI',
  code: '',
  name: '',
  model_id: '',
  base_url: '',
  api_key: '',
  temperature: '',
  max_tokens: '',
  top_p: '',
  top_k: '',
  reasoning_effort: '',
  stop_sequences: '',
  enabled: true,
};

// Map model từ API -> form (drawer "Edit model")
function formFromModel(m) {
  return {
    provider: m.provider,
    code: m.code,
    name: m.name,
    model_id: m.model_id,
    base_url: toStr(m.base_url),
    api_key: '',
    temperature: toStr(m.temperature),
    max_tokens: toStr(m.max_tokens),
    top_p: toStr(m.top_p),
    top_k: toStr(m.top_k),
    reasoning_effort: toStr(m.reasoning_effort),
    stop_sequences: Array.isArray(m.stop_sequences) ? m.stop_sequences.join(', ') : '',
    enabled: Boolean(m.enabled),
  };
}

// Drawer "New model" / "Edit model" — model=null nghĩa là tạo mới.
// Cùng khung với AddEndpointDrawer (Connectors): tabs Config / Auth / Params / Test (chỉ khi edit).
export default function ModelDrawer({ open, model = null, onClose, onSaved }) {
  const editing = Boolean(model);
  const [form, setForm] = useState(initialForm);
  const [changeKey, setChangeKey] = useState(true); // đang nhập key mới? (edit mặc định giữ key cũ)
  const [tab, setTab] = useState('config');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  // {provider: [model_id]} cho dropdown Model ID. null = đang tải,
  // {} = tải hỏng (rơi về ô nhập tay để drawer vẫn dùng được).
  const [catalog, setCatalog] = useState(null);
  // Catalog có thể thiếu model mới ra mắt sau lần cập nhật gần nhất — cho phép
  // gõ tay ngay cả với provider có sẵn danh sách, không chỉ Azure/OpenAI-compatible.
  const [manualModelId, setManualModelId] = useState(false);

  useEffect(() => {
    if (!open) return;
    api.modelCatalog().then(setCatalog).catch(() => setCatalog({}));
    setForm(model ? formFromModel(model) : initialForm);
    setChangeKey(model ? !model.has_api_key : true);
    setTab('config');
    setError(null);
    setTestResult(null);
    setManualModelId(false);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // onClose cố tình không nằm trong deps — identity đổi mỗi render cha sẽ reset form đang nhập
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, model]);

  // Đóng drawer không mất chữ đã gõ. api_key CỐ TÌNH không vào draft: key nằm
  // trong localStorage là đúng thứ dự án tránh vì XSS đọc được.
  const baseForm = model ? formFromModel(model) : initialForm;
  const dirty = JSON.stringify(form) !== JSON.stringify(baseForm);
  // eslint-disable-next-line no-unused-vars
  const { api_key: _draftKeyOmitted, ...draftableForm } = form;
  const draft = useFormDraft({
    name: `model:${model?.code ?? 'new'}`,
    open,
    dirty,
    value: draftableForm,
    onRestore: (d) => setForm((f) => ({ ...f, ...d, api_key: f.api_key })),
  });

  function discardDraft() {
    draft.clear();
    setForm(model ? formFromModel(model) : initialForm);
  }

  function cancel() {
    draft.clear();
    onClose();
  }

  if (!open) return null;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const num = (value) => (value === '' ? null : Number(value));

  // Đổi provider thì model_id cũ chắc chắn không còn hợp lệ → xoá luôn, và quay
  // lại dropdown mặc định (nếu provider mới có catalog) thay vì kẹt ở chế độ nhập tay.
  const setProvider = (e) => {
    setForm((f) => ({ ...f, provider: e.target.value, model_id: '' }));
    setManualModelId(false);
  };

  // Model ID chọn được cho provider hiện tại. Provider không có catalog (Azure —
  // model_id là tên deployment tự đặt) trả rỗng → render ô nhập tay.
  // Row cũ lưu model_id ngoài catalog vẫn phải giữ được, nên chèn lên đầu.
  const catalogIds = catalog?.[form.provider] ?? [];
  const modelIds =
    catalogIds.length && form.model_id && !catalogIds.includes(form.model_id)
      ? [form.model_id, ...catalogIds]
      : catalogIds;

  // OpenRouter trả ~365 id dạng "hãng/model" — phẳng hết thì không tìm nổi,
  // gom theo hãng thành optgroup. Provider khác id không có "/" nên để phẳng.
  const modelGroups = modelIds.some((id) => id.includes('/'))
    ? [
        ...modelIds
          .reduce((map, id) => {
            const vendor = id.includes('/') ? id.slice(0, id.indexOf('/')) : 'khác';
            return map.set(vendor, [...(map.get(vendor) ?? []), id]);
          }, new Map())
          .entries(),
      ]
    : null;

  function validate() {
    if (!form.name.trim() || !form.model_id.trim() || (!editing && !form.code.trim())) {
      setError('Cần điền đủ Code, Name và Model ID.');
      return false;
    }
    if (NEED_BASE_URL.includes(form.provider) && !form.base_url.trim()) {
      setError(`Base URL là bắt buộc khi Provider = ${form.provider}.`);
      return false;
    }
    return true;
  }

  function payloadFromForm() {
    const payload = {
      name: form.name.trim(),
      model_id: form.model_id.trim(),
      base_url: form.base_url.trim() || null,
      temperature: num(form.temperature),
      max_tokens: num(form.max_tokens),
      top_p: num(form.top_p),
      top_k: num(form.top_k),
      reasoning_effort: form.reasoning_effort || null,
      stop_sequences: form.stop_sequences
        ? form.stop_sequences.split(',').map((s) => s.trim()).filter(Boolean)
        : null,
      enabled: form.enabled,
    };
    if (editing) {
      // PATCH semantics: api_key bỏ qua = giữ key cũ
      if (changeKey && form.api_key) payload.api_key = form.api_key;
    } else {
      payload.provider = form.provider;
      payload.code = form.code.trim();
      payload.api_key = form.api_key || null;
    }
    return payload;
  }

  async function save() {
    if (!validate()) return;
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        await api.updateModel(model.code, payloadFromForm());
        toast.success(`Đã cập nhật model "${form.name.trim()}"`);
      } else {
        await api.createModel(payloadFromForm());
        toast.success(`Đã thêm model "${form.name.trim()}"`);
      }
      draft.clear();
      onSaved();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  // Test tab: lưu cấu hình hiện tại rồi test call — kết quả hiện ngay trong drawer
  async function runTest() {
    if (!editing || !validate()) return;
    setTesting(true);
    setTestResult(null);
    setError(null);
    try {
      await api.updateModel(model.code, payloadFromForm());
      const r = await api.testModel(model.code);
      setTestResult(r);
      if (r.healthy) toast.success(`Test model "${form.name}" hoàn tất — Healthy`);
      else toast.error(`Test model "${form.name}" hoàn tất — Unhealthy`);
      onSaved(); // reload danh sách để cập nhật cột Last test
    } catch (err) {
      setError(err.message);
      toast.error(`Không test được model: ${err.message}`);
    } finally {
      setTesting(false);
    }
  }

  const tabs = [
    ['config', 'Config'],
    ['params', 'Params'],
    ...(editing ? [['test', 'Test']] : []),
  ];

  return (
    <>
      <button type="button" className="drawer-scrim is-open" aria-label="Đóng" onClick={onClose} />
      <aside aria-labelledby="model-drawer-title" aria-modal="true" className="drawer-panel agent-drawer-panel setup-drawer is-open" role="dialog">
        <div className="drawer-head">
          <h2 id="model-drawer-title">{editing ? 'Edit model' : 'New model'}</h2>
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
            Model Name
            <input placeholder="vd: Primary judge" value={form.name} onChange={set('name')} />
          </label>
          <div className="agent-request-row">
            <label className="modal-field">
              Provider
              <select aria-label="Provider" disabled={editing} value={form.provider} onChange={setProvider}>
                {PROVIDERS.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            <label className="modal-field">
              Model ID
              {catalog === null ? (
                <input disabled placeholder="Đang tải danh sách model…" value={form.model_id} readOnly />
              ) : modelIds.length && !manualModelId ? (
                <select
                  aria-label="Model ID"
                  value={form.model_id}
                  onChange={(e) => {
                    if (e.target.value === '__manual__') {
                      setManualModelId(true);
                      setForm((f) => ({ ...f, model_id: '' }));
                      return;
                    }
                    set('model_id')(e);
                  }}
                >
                  <option value="">— chọn model —</option>
                  {/* Catalog có thể thiếu model mới ra mắt sau lần cập nhật gần nhất. */}
                  <option value="__manual__">Khác (nhập tay)…</option>
                  {modelGroups
                    ? modelGroups.map(([vendor, ids]) => (
                        <optgroup key={vendor} label={vendor}>
                          {ids.map((id) => (
                            <option key={id} value={id}>
                              {id}
                            </option>
                          ))}
                        </optgroup>
                      ))
                    : modelIds.map((id) => (
                        <option key={id} value={id}>
                          {id}
                        </option>
                      ))}
                </select>
              ) : (
                <div style={{ display: 'flex', gap: 8 }}>
                  <input
                    placeholder={
                      form.provider === 'Azure'
                        ? 'tên deployment trên Azure portal'
                        : form.provider === 'OpenAI-compatible'
                          ? 'tên model trên máy chủ của bạn'
                          : 'vd: gpt-4o, claude-3-5-sonnet'
                    }
                    value={form.model_id}
                    onChange={set('model_id')}
                    style={{ flex: 1 }}
                  />
                  {modelIds.length > 0 && (
                    <button
                      className="secondary-button"
                      type="button"
                      onClick={() => {
                        setManualModelId(false);
                        setForm((f) => ({ ...f, model_id: '' }));
                      }}
                    >
                      Chọn từ danh sách
                    </button>
                  )}
                </div>
              )}
            </label>
          </div>

          <div className="agent-tabs" role="tablist" aria-label="Model configuration tabs">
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

          {tab === 'config' && (
            <div className="agent-tab-panel">
              <label className="modal-field">
                Code <span className="muted">(slug duy nhất trong project, không đổi sau khi tạo)</span>
                <input placeholder="vd: primary-judge" disabled={editing} value={form.code} onChange={set('code')} />
              </label>
              <label className="modal-field">
                Base URL{' '}
                <span className="muted">
                  {NEED_BASE_URL.includes(form.provider)
                    ? '(bắt buộc — endpoint máy chủ của bạn)'
                    : '(tuỳ chọn — chỉ điền khi đi qua proxy/self-host)'}
                </span>
                <input
                  placeholder={
                    NEED_BASE_URL.includes(form.provider)
                      ? 'vd: http://localhost:8000/v1, https://vllm.noibo.vn/v1'
                      : form.provider === 'OpenRouter'
                        ? 'mặc định https://openrouter.ai/api/v1'
                        : 'mặc định endpoint của provider'
                  }
                  value={form.base_url}
                  onChange={set('base_url')}
                />
              </label>
              <label className="modal-field">
                API key
                <div style={{ display: 'flex', gap: 8 }}>
                  {changeKey ? (
                    <input
                      placeholder={editing && model.has_api_key ? 'Dán API key mới' : 'Dán API key'}
                      type="password"
                      value={form.api_key}
                      onChange={set('api_key')}
                      autoComplete="new-password"
                      style={{ flex: 1 }}
                    />
                  ) : (
                    <>
                      <input placeholder="••••• đã cấu hình" disabled style={{ flex: 1 }} />
                      <button className="secondary-button" type="button" onClick={() => setChangeKey(true)}>
                        Thay key
                      </button>
                    </>
                  )}
                </div>
              </label>
              <p className="modal-helper">
                Saved keys are masked after creation. Paste a new key only when rotating credentials.
              </p>
              <label className="modal-field" style={{ display: 'flex', flexDirection: 'row', alignItems: 'center', gap: 8 }}>
                <input
                  style={{ width: 'auto', margin: 0 }}
                  type="checkbox"
                  checked={form.enabled}
                  onChange={(e) => setForm((f) => ({ ...f, enabled: e.target.checked }))}
                />
                Bật model
              </label>
              <p className="modal-helper">Provider và Code không thay đổi được sau khi tạo.</p>
            </div>
          )}

          {tab === 'params' && (
            <div className="agent-tab-panel">
              <div>
                <h3>Tham số nâng cao</h3>
                <p className="modal-helper">Tuỳ chọn — để trống dùng default provider.</p>
              </div>
              <label className="modal-field">
                Temperature
                <input placeholder="mặc định provider" inputMode="decimal" value={form.temperature} onChange={set('temperature')} />
              </label>
              <label className="modal-field">
                Max tokens
                <input placeholder="mặc định provider" inputMode="numeric" value={form.max_tokens} onChange={set('max_tokens')} />
              </label>
              <label className="modal-field">
                Top-p
                <input placeholder="mặc định provider" inputMode="decimal" value={form.top_p} onChange={set('top_p')} />
              </label>
              <label className="modal-field">
                Top-k
                <input placeholder="mặc định provider" inputMode="numeric" value={form.top_k} onChange={set('top_k')} />
              </label>
              <label className="modal-field">
                Reasoning effort
                <select value={form.reasoning_effort} onChange={set('reasoning_effort')}>
                  <option value="">mặc định provider</option>
                  {REASONING_EFFORTS.map((r) => (
                    <option key={r} value={r}>
                      {r}
                    </option>
                  ))}
                </select>
              </label>
              <label className="modal-field">
                Stop sequences <span className="muted">(phân cách bằng dấu phẩy)</span>
                <input placeholder="mặc định provider" value={form.stop_sequences} onChange={set('stop_sequences')} />
              </label>
            </div>
          )}

          {tab === 'test' && editing && (
            <div className="agent-tab-panel">
              <div>
                <h3>Request Preview</h3>
                <p className="modal-helper">Lưu cấu hình hiện tại rồi gọi model thật với 1 prompt ngắn.</p>
              </div>
              <div className="agent-variable-card" style={{ fontFamily: 'var(--font-mono, monospace)', fontSize: 12.5 }}>
                <p>
                  <strong>Model</strong> {form.provider}/{form.model_id || '—'}
                </p>
                {form.base_url.trim() && <p style={{ margin: '6px 0 0' }}>Base URL: {form.base_url.trim()}</p>}
                <p style={{ margin: '6px 0 2px' }}>Messages:</p>
                <p style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{'[{ "role": "user", "content": "ping — reply with \'pong\'" }]'}</p>
              </div>
              <button className="secondary-button" type="button" disabled={testing} onClick={runTest}>
                {testing ? 'Đang gửi…' : 'Send Request'}
              </button>
              {testResult && (
                <div className="agent-variable-card">
                  <strong>
                    {testResult.healthy ? '🟢 Healthy' : '🔴 Unhealthy'}
                    {testResult.latency_s != null && ` · ${testResult.latency_s} s`}
                  </strong>
                  <p>{testResult.message}</p>
                  {testResult.output && (
                    <p style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                      {String(testResult.output).slice(0, 600)}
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
              Model, key or param changes require another test.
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
            {saving ? 'Đang lưu…' : editing ? 'Save changes' : 'Create model'}
          </button>
        </div>
      </aside>
    </>
  );
}
