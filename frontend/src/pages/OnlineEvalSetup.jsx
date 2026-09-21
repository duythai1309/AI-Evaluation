import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { PlusIcon, ActivityIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { fmtRelative } from '../utils/format.js';
import { EmptyRow, ErrorRow, LoadingRow } from '../components/DataState.jsx';

const SCHEDULE_LABEL = {
  'daily-0130': 'Hằng ngày · 01:30',
  hourly: 'Mỗi giờ',
  manual: 'Thủ công',
};
const STRATEGY_LABEL = { newest: 'Mới nhất', random: 'Ngẫu nhiên', 'failed-first': 'Case lỗi trước' };

const drawerEsc = (onClose) => {
  const onKey = (e) => e.key === 'Escape' && onClose();
  document.addEventListener('keydown', onKey);
  return () => document.removeEventListener('keydown', onKey);
};

// ---------------------------------------------------------------------------
// Drawer "Tạo phiên online"
// ---------------------------------------------------------------------------
// Lỗi có địa chỉ: `field` cho biết ô nào cần sửa, để drawer tô đỏ đúng ô đó và
// đặt thông báo ngay dưới nó thay vì chỉ một dòng đỏ ở đáy form.
function fieldError(field, message) {
  const err = new Error(message);
  err.field = field;
  return err;
}

// Thông báo từ backend nhắc thẳng tên biến môi trường (LANGFUSE_PUBLIC_KEY…), nên
// dò ngược ra ô tương ứng được. Không khớp thì trả null và chỉ hiện dòng đỏ chung.
const FIELD_LABELS = {
  langfuse_name: 'Tên nguồn',
  langfuse_host: 'LANGFUSE_BASE_URL',
  langfuse_public_key: 'LANGFUSE_PUBLIC_KEY',
  langfuse_secret_key: 'LANGFUSE_SECRET_KEY',
};

const FIELD_BY_KEYWORD = [
  ['LANGFUSE_PUBLIC_KEY', 'langfuse_public_key'],
  ['LANGFUSE_SECRET_KEY', 'langfuse_secret_key'],
  ['LANGFUSE_BASE_URL', 'langfuse_host'],
  ['host Langfuse', 'langfuse_host'],
  ['Public key', 'langfuse_public_key'],
  ['Tên nguồn', 'langfuse_name'],
];
function fieldFromMessage(message) {
  const text = String(message || '');
  return FIELD_BY_KEYWORD.find(([keyword]) => text.includes(keyword))?.[1] ?? null;
}

// Backend chỉ nhận domain trần — có path là 422. Kiểm tại client để người dùng
// sửa ngay tại ô thay vì đi một vòng mạng mới biết.
function isDomainOnlyUrl(raw) {
  const value = String(raw || '').trim();
  if (!value) return false;
  try {
    const url = new URL(value.startsWith('http') ? value : `https://${value}`);
    return Boolean(url.hostname) && url.pathname.replace(/\/$/, '') === '';
  } catch {
    return false;
  }
}

// Gắn tên bước vào lỗi: cùng một câu "Không lấy được logs từ Langfuse" nhưng biết
// nó xảy ra ở bước sync hay bước lưu phiên thì mới biết dữ liệu đã vào tới đâu.
async function step(label, run) {
  try {
    return await run();
  } catch (e) {
    const err = new Error(`${label}: ${e.message}`);
    err.field = e.field ?? null;
    err.status = e.status;
    err.code = e.code;
    throw err;
  }
}

function SessionDrawer({ connectors, evalSets, langfuseSources, models, session, onClose, onSaved }) {
  const enabledModels = models.filter((m) => m.enabled);
  const initialSourceType = session?.connector_id ? 'connector' : session?.langfuse_config_id ? 'langfuse' : 'connector';
  const [form, setForm] = useState({
    name: session?.name ?? '',
    source_type: initialSourceType,
    connector_id: session?.connector_id ?? connectors[0]?.id ?? '',
    langfuse_config_id: session?.langfuse_config_id ?? '',
    langfuse_name: 'GreenFood Langfuse',
    langfuse_host: 'https://us.cloud.langfuse.com',
    langfuse_public_key: '',
    langfuse_secret_key: '',
    update_langfuse_config: false,
    time_from: '',
    time_to: '',
    sample_strategy: session?.sample_strategy ?? 'newest',
    sample_limit: session?.sample_limit ?? 100,
    eval_set: session?.eval_set ?? evalSets[0]?.name ?? '',
    judge_model: session?.judge_model ?? enabledModels[0]?.code ?? models[0]?.code ?? '',
    threshold: session?.threshold ?? 0.75,
    target_pass_rate: session?.target_pass_rate ?? 75,
    alert_on_low: session?.alert_on_low ?? true,
    status: session?.status ?? 'draft',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [errorField, setErrorField] = useState(null); // ô đang sai, để tô đỏ + chú thích
  useEffect(() => drawerEsc(onClose), [onClose]);
  useEffect(() => {
    setForm((p) => ({
      ...p,
      connector_id: p.connector_id || connectors[0]?.id || '',
    }));
  }, [connectors]);
  useEffect(() => {
    const cfg = langfuseSources.find((s) => s.id === form.langfuse_config_id);
    if (!cfg || form.update_langfuse_config) return;
    setForm((p) => ({
      ...p,
      langfuse_name: cfg.name || p.langfuse_name,
      langfuse_host: cfg.host || p.langfuse_host,
      langfuse_public_key: '',
      langfuse_secret_key: '',
    }));
  }, [langfuseSources, form.langfuse_config_id, form.update_langfuse_config]);
  useEffect(() => {
    if (!models.length) return;
    const fallback = models.find((m) => m.enabled)?.code ?? models[0].code;
    const valid = models.some((m) => m.code === form.judge_model);
    if (!form.judge_model || !valid) {
      setForm((p) => ({ ...p, judge_model: fallback }));
    }
  }, [models, form.judge_model]);

  const set = (k) => (e) => setForm((p) => ({ ...p, [k]: e.target.value }));

  async function save(status) {
    setBusy(true);
    setError(null);
    setErrorField(null);
    try {
      let langfuseConfigId = form.langfuse_config_id;
      if (form.source_type === 'langfuse') {
        const editingKeys = !langfuseConfigId || form.update_langfuse_config;
        if (editingKeys && !form.langfuse_host.trim()) {
          throw fieldError('langfuse_host', 'LANGFUSE_BASE_URL là bắt buộc');
        }
        // Chặn ngay ở client thay vì để backend trả 422 sau một vòng mạng: host
        // gõ thiếu/thừa là lỗi hay gặp nhất và người dùng sửa được ngay tại ô.
        if (editingKeys && !isDomainOnlyUrl(form.langfuse_host)) {
          throw fieldError(
            'langfuse_host',
            'LANGFUSE_BASE_URL chỉ nhập domain, ví dụ https://cloud.langfuse.com hoặc https://us.cloud.langfuse.com'
          );
        }
        if (editingKeys && !form.langfuse_public_key.trim()) {
          throw fieldError('langfuse_public_key', 'LANGFUSE_PUBLIC_KEY là bắt buộc');
        }
        if (!form.langfuse_secret_key.trim() && !langfuseConfigId) {
          throw fieldError(
            'langfuse_secret_key',
            'LANGFUSE_SECRET_KEY là bắt buộc khi tạo cấu hình Langfuse mới'
          );
        }
      }
      if (form.source_type === 'langfuse' && !langfuseConfigId) {
        const cfg = await step('Lưu cấu hình Langfuse', () => api.createLangfuseConfig({
          name: form.langfuse_name,
          host: form.langfuse_host,
          public_key: form.langfuse_public_key,
          secret_key: form.langfuse_secret_key,
          environment: 'production',
        }));
        langfuseConfigId = cfg.id;
      } else if (form.source_type === 'langfuse' && langfuseConfigId && form.update_langfuse_config) {
        await step('Cập nhật cấu hình Langfuse', () => api.updateLangfuseConfig(langfuseConfigId, {
          name: form.langfuse_name,
          host: form.langfuse_host,
          public_key: form.langfuse_public_key,
          secret_key: form.langfuse_secret_key,
          environment: 'production',
        }));
      }
      if (form.source_type === 'langfuse' && langfuseConfigId) {
        // Bước hay hỏng nhất: đây là lần đầu key và host được dùng thật. Gắn nhãn
        // bước vào lỗi để người dùng biết phiên CHƯA được lưu vì kẹt ở khâu sync,
        // chứ không phải form nhập sai chỗ nào khác.
        await step('Đồng bộ log từ Langfuse', () =>
          api.syncLangfuseLogs(langfuseConfigId, Number(form.sample_limit) || 100)
        );
      }
      const payload = {
        ...form,
        source_id: null,
        connector_id: form.source_type === 'connector' ? form.connector_id : null,
        dataset_code: null,
        langfuse_config_id: form.source_type === 'langfuse' ? langfuseConfigId : null,
        sample_limit: Number(form.sample_limit) || 100,
        threshold: Number(form.threshold) || 0.75,
        target_pass_rate: Number(form.target_pass_rate) || 75,
        time_from: form.time_from || null,
        time_to: form.time_to || null,
        status,
      };
      await step('Lưu phiên', () => (session?.id
        ? api.updateOnlineSession(session.id, payload)
        : api.createOnlineSession(payload)));
      onSaved();
    } catch (e) {
      setError(e.message);
      // e.field có sẵn khi lỗi do validate ở client; lỗi từ backend thì dò theo
      // tên biến môi trường mà thông báo nhắc tới.
      setErrorField(e.field || fieldFromMessage(e.message));
      setBusy(false);
    }
  }

  return (
    <div className="drawer-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      {/* Form 2 cột nhiều trường nhất trong app (URL + 2 key Langfuse, judge model,
          khoảng thời gian). Ở 500px mỗi cột chỉ còn ~224px nên URL và tên model
          luôn bị cắt; 640px cho mỗi cột ~290px là đủ đọc. */}
      <aside aria-modal="true" className="run-drawer" role="dialog" style={{ width: 'min(640px, 96vw)' }}>
        <div className="run-drawer-head">
          <div>
            <p className="eval-back-link" style={{ margin: 0 }}>PHIÊN ĐÁNH GIÁ ONLINE</p>
            <h2 style={{ marginTop: 4 }}>{session?.id ? 'Sửa phiên online' : 'Tạo phiên online'}</h2>
            <p className="muted">Gắn nguồn, chọn cách lấy mẫu và bộ đánh giá.</p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>
        <div className="run-drawer-body">
          <label className="field-stack">
            <span className="field-label">Tên phiên</span>
            <input className="ds-input" placeholder="vd: GreenFood Assistant - Online eval" value={form.name} onChange={set('name')} />
          </label>

          <p className="rubric-section-label">📊 Nguồn & lấy mẫu</p>
          <label className="field-stack">
            <span className="field-label">Loại nguồn</span>
            <select className="ds-select" value={form.source_type} onChange={set('source_type')}>
              <option value="connector">Connector</option>
              <option value="langfuse">Langfuse</option>
            </select>
          </label>
          {form.source_type === 'connector' ? (
            <div>
              <label className="field-stack">
                <span className="field-label">Connector</span>
                <select className="ds-select" value={form.connector_id} onChange={set('connector_id')}>
                  {connectors.length === 0 && <option value="">Chưa có connector</option>}
                  {connectors.map((c) => <option key={c.id} value={c.id}>{c.name} · connector</option>)}
                </select>
              </label>
            </div>
          ) : (
            <div style={{ display: 'grid', gap: 12 }}>
              <label className="field-stack">
                <span className="field-label">Langfuse đã lưu</span>
                <select
                  className="ds-select"
                  value={form.langfuse_config_id}
                  onChange={(e) => setForm((p) => ({
                    ...p,
                    langfuse_config_id: e.target.value,
                    update_langfuse_config: false,
                    langfuse_public_key: '',
                    langfuse_secret_key: '',
                  }))}
                >
                  <option value="">Tạo cấu hình mới</option>
                  {langfuseSources.map((s) => <option key={s.id} value={s.id}>{s.name} · {s.host}</option>)}
                </select>
              </label>
              {form.langfuse_config_id && (
                <label className="setup-toggle-row" style={{ margin: 0 }}>
                  <div>
                    <strong>Cập nhật cấu hình Langfuse</strong>
                    <p className="muted" style={{ margin: '2px 0 0', fontSize: 12.5 }}>
                      Bật để sửa LANGFUSE_BASE_URL / LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY cho nguồn đã lưu.
                    </p>
                  </div>
                  <button
                    aria-pressed={form.update_langfuse_config}
                    className={`switch ${form.update_langfuse_config ? 'is-on' : ''}`}
                    type="button"
                    onClick={() => setForm((p) => ({ ...p, update_langfuse_config: !p.update_langfuse_config }))}
                  >
                    <span />
                  </button>
                </label>
              )}
              {(!form.langfuse_config_id || form.update_langfuse_config) && (
                <>
                  <div className="map-grid">
                    <label className="field-stack">
                      <span className="field-label">Tên nguồn</span>
                      <input className="ds-input" aria-invalid={errorField === 'langfuse_name'} value={form.langfuse_name} onChange={set('langfuse_name')} />
                    </label>
                    <label className="field-stack">
                      <span className="field-label">LANGFUSE_BASE_URL</span>
                      <input className="ds-input mono" aria-invalid={errorField === 'langfuse_host'} value={form.langfuse_host} onChange={set('langfuse_host')} />
                      {errorField === 'langfuse_host' && <span className="field-error">{error}</span>}
                    </label>
                  </div>
                  <div className="map-grid">
                    <label className="field-stack">
                      <span className="field-label">LANGFUSE_PUBLIC_KEY</span>
                      <input className="ds-input mono" aria-invalid={errorField === 'langfuse_public_key'} value={form.langfuse_public_key} onChange={set('langfuse_public_key')} />
                      {errorField === 'langfuse_public_key' && <span className="field-error">{error}</span>}
                    </label>
                    <label className="field-stack">
                      <span className="field-label">LANGFUSE_SECRET_KEY</span>
                      <input
                        className="ds-input mono"
                        aria-invalid={errorField === 'langfuse_secret_key'}
                        placeholder={form.langfuse_config_id ? 'Để trống = giữ secret key cũ' : ''}
                        type="password"
                        value={form.langfuse_secret_key}
                        onChange={set('langfuse_secret_key')}
                      />
                      {errorField === 'langfuse_secret_key' && <span className="field-error">{error}</span>}
                    </label>
                  </div>
                  <span className="field-hint">Khi lưu phiên, hệ thống sẽ lưu key và gọi API sync logs Langfuse.</span>
                </>
              )}
              {form.langfuse_config_id && !form.update_langfuse_config && (
                <div className="agent-variable-card" style={{ display: 'grid', gap: 6 }}>
                  <div><strong>Cấu hình Langfuse đã lưu</strong></div>
                  <div className="muted">Hệ thống sẽ dùng base URL và key trong DB để sync logs.</div>
                </div>
              )}
            </div>
          )}
          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Từ</span>
              <input className="ds-input" type="datetime-local" value={form.time_from} onChange={set('time_from')} />
            </label>
            <label className="field-stack">
              <span className="field-label">Đến</span>
              <input className="ds-input" type="datetime-local" value={form.time_to} onChange={set('time_to')} />
            </label>
          </div>
          <p className="field-hint" style={{ margin: 0 }}>Để trống = lấy toàn bộ log nguồn đang có.</p>
          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Chiến lược mẫu</span>
              <select className="ds-select" value={form.sample_strategy} onChange={set('sample_strategy')}>
                <option value="newest">Mới nhất</option>
                <option value="random">Ngẫu nhiên</option>
                <option value="failed-first">Case lỗi trước</option>
              </select>
            </label>
            <label className="field-stack">
              <span className="field-label">Giới hạn mẫu</span>
              <input className="ds-input" min={1} type="number" value={form.sample_limit} onChange={set('sample_limit')} />
            </label>
          </div>
          <p className="field-hint" style={{ margin: 0 }}>
            Chấm {form.sample_limit || 100} trace mới nhất mỗi lần đồng bộ.
          </p>

          <p className="rubric-section-label">🎯 Đối tượng đánh giá</p>
          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Bộ đánh giá</span>
              <select className="ds-select" value={form.eval_set} onChange={set('eval_set')}>
                {evalSets.length === 0 && <option value="">Golden-match · LLM-judge</option>}
                {evalSets.map((s) => (
                  <option key={s.id} value={s.name}>{s.name}</option>
                ))}
              </select>
            </label>
            <label className="field-stack">
              <span className="field-label">Mô hình judge</span>
              <select className="ds-select" value={form.judge_model} onChange={set('judge_model')}>
                {enabledModels.length === 0 && <option value="">Chưa có model đang bật</option>}
                {enabledModels.map((m) => (
                  <option key={m.code} value={m.code}>
                    {m.name} · {m.provider}/{m.model_id}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Ngưỡng đạt</span>
              <input className="ds-input" max={1} min={0} step={0.05} type="number" value={form.threshold} onChange={set('threshold')} />
            </label>
            <label className="field-stack">
              <span className="field-label">Mục tiêu pass rate</span>
              <input className="ds-input" max={100} min={0} type="number" value={form.target_pass_rate} onChange={set('target_pass_rate')} />
            </label>
          </div>
          <div className="setup-toggle-row">
            <div>
              <strong>Cảnh báo khi pass rate dưới mục tiêu</strong>
              <p className="muted" style={{ margin: '2px 0 0', fontSize: 12.5 }}>Gửi thông báo cho thành viên dự án.</p>
            </div>
            <button
              aria-pressed={form.alert_on_low}
              className={`switch ${form.alert_on_low ? 'is-on' : ''}`}
              type="button"
              onClick={() => setForm((p) => ({ ...p, alert_on_low: !p.alert_on_low }))}
            >
              <span />
            </button>
          </div>
          {/* Dòng tổng luôn hiện để không mất thông tin khi lỗi không quy được về
              ô nào (vd lỗi mạng), kèm chỉ dẫn tới ô đang tô đỏ khi có. */}
          {error && (
            <p className="form-error-summary" role="alert">
              {error}
              {errorField && FIELD_LABELS[errorField] && (
                <span> — sửa ở ô <strong>{FIELD_LABELS[errorField]}</strong> phía trên.</span>
              )}
            </p>
          )}
        </div>
        <div className="run-drawer-foot">
          <button className="secondary-button" type="button" onClick={onClose}>Huỷ</button>
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="secondary-button" disabled={busy || !form.name.trim()} type="button" onClick={() => save(session?.status ?? 'draft')}>
              {session?.id ? 'Lưu thay đổi' : 'Lưu nháp'}
            </button>
            <button className="primary-button" disabled={busy || !form.name.trim()} type="button" onClick={() => save(session?.status ?? 'active')}>
              ▷ {busy ? 'Đang lưu…' : session?.id ? 'Lưu & giữ trạng thái' : 'Lưu & kích hoạt'}
            </button>
          </div>
        </div>
      </aside>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Drawer "Kết nối nguồn"
// ---------------------------------------------------------------------------
function SourceDrawer({ onClose, onSaved }) {
  const [form, setForm] = useState({
    name: '',
    environment: 'production',
    host: 'https://cloud.langfuse.com',
    public_key: '',
    secret_key: '',
    sync_schedule: 'daily-0130',
    auto_pause: true,
  });
  const [testResult, setTestResult] = useState(null); // {ok, message}
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => drawerEsc(onClose), [onClose]);

  const set = (k) => (e) => setForm((p) => ({ ...p, [k]: e.target.value }));

  async function testConnection() {
    // Chưa lưu nguồn — test tạm bằng cách lưu draft? Đơn giản: tạo nguồn rồi test khi lưu.
    // Ở drawer, test host trực tiếp qua backend sau khi lưu; trước khi lưu chỉ ping HEAD từ note.
    setTestResult({ ok: null, message: 'Đang kiểm tra…' });
    try {
      const saved = await api.createOnlineSource({ ...form, enabled: true });
      const t = await api.testOnlineSource(saved.id);
      setTestResult(t);
      setForm((p) => ({ ...p, _savedId: saved.id }));
    } catch (e) {
      setTestResult({ ok: false, message: e.message });
    }
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      if (!form._savedId) await api.createOnlineSource(form);
      onSaved();
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <div className="drawer-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <aside aria-modal="true" className="run-drawer" role="dialog" style={{ width: 'min(500px, 96vw)' }}>
        <div className="run-drawer-head">
          <div>
            <p className="eval-back-link" style={{ margin: 0 }}>NGUỒN DỮ LIỆU</p>
            <h2 style={{ marginTop: 4 }}>Kết nối nguồn</h2>
            <p className="muted">Trace và observation sẽ được lấy từ kết nối này.</p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>
        <div className="run-drawer-body">
          <p className="rubric-section-label">Loại nguồn</p>
          <div className="source-kind-grid">
            <div className="source-kind-card is-active">
              <span className="source-kind-check">✓</span>
              <strong>🔌 Langfuse</strong>
              <p className="muted">Trace stream từ Langfuse Cloud hoặc self-host.</p>
            </div>
            <div className="source-kind-card is-disabled">
              <span className="chip">Sắp có</span>
              <strong>OpenTelemetry</strong>
              <p className="muted">Nhận trace qua OTLP / HTTP endpoint.</p>
            </div>
            <div className="source-kind-card is-disabled">
              <span className="chip">Sắp có</span>
              <strong>Nguồn tuỳ chỉnh</strong>
              <p className="muted">Kết nối hệ thống nội bộ qua webhook/API.</p>
            </div>
          </div>
          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Tên nguồn</span>
              <input className="ds-input" placeholder="vd: greenfood-prod" value={form.name} onChange={set('name')} />
            </label>
            <label className="field-stack">
              <span className="field-label">Môi trường</span>
              <select className="ds-select" value={form.environment} onChange={set('environment')}>
                <option>production</option>
                <option>staging</option>
                <option>development</option>
              </select>
            </label>
          </div>
          <label className="field-stack">
            <span className="field-label">Host</span>
            <input className="ds-input mono" value={form.host} onChange={set('host')} />
          </label>
          <div className="map-grid">
            <label className="field-stack">
              <span className="field-label">Public key</span>
              <input className="ds-input mono" placeholder="pk-lf-••••" value={form.public_key} onChange={set('public_key')} />
            </label>
            <label className="field-stack">
              <span className="field-label">Secret key</span>
              <input className="ds-input mono" placeholder="sk-lf-••••" type="password" value={form.secret_key} onChange={set('secret_key')} />
              <span className="field-hint">Portal không hiển thị lại secret sau khi lưu.</span>
            </label>
          </div>

          <p className="rubric-section-label">🗓 Lịch kéo log</p>
          <label className="field-stack">
            <span className="field-label">Tần suất kéo log từ nguồn</span>
            <select className="ds-select" value={form.sync_schedule} onChange={set('sync_schedule')}>
              <option value="daily-0130">Hằng ngày · 01:30</option>
              <option value="hourly">Mỗi giờ</option>
              <option value="manual">Thủ công</option>
            </select>
            <span className="field-hint">Phiên đánh giá dùng nguồn này sẽ chấm theo nhịp kéo log ở đây.</span>
          </label>
          <div className="setup-toggle-row">
            <div>
              <strong>Tự tạm dừng khi mất kết nối nguồn</strong>
              <p className="muted" style={{ margin: '2px 0 0', fontSize: 12.5 }}>Tránh kéo và chấm trên dữ liệu thiếu.</p>
            </div>
            <button
              aria-pressed={form.auto_pause}
              className={`switch ${form.auto_pause ? 'is-on' : ''}`}
              type="button"
              onClick={() => setForm((p) => ({ ...p, auto_pause: !p.auto_pause }))}
            >
              <span />
            </button>
          </div>
          <button className="secondary-button" disabled={!form.name.trim()} style={{ justifySelf: 'start' }} type="button" onClick={testConnection}>
            🔌 Test kết nối
          </button>
          <div className={`test-note ${testResult?.ok ? 'is-ok' : ''}`}>
            {testResult
              ? `${testResult.ok ? '✓' : testResult.ok === null ? '⏳' : '✕'} ${testResult.message}`
              : 'Chưa kiểm tra - bấm Test kết nối để xác minh trước khi lưu.'}
          </div>
          {error && <p className="form-alert" role="alert" style={{ margin: 0 }}>{error}</p>}
        </div>
        <div className="run-drawer-foot">
          <button className="secondary-button" type="button" onClick={onClose}>Huỷ</button>
          <button className="primary-button" disabled={busy || !form.name.trim()} type="button" onClick={save}>
            ✓ {busy ? 'Đang lưu…' : 'Lưu nguồn'}
          </button>
        </div>
      </aside>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Trang chính
// ---------------------------------------------------------------------------
export default function OnlineEvalSetup() {
  const q = useApi(api.onlineSetup);
  const setsQ = useApi(api.evaluationSets);
  const modelsQ = useApi(api.models);
  const connectorsQ = useApi(api.connectors);
  const { slug } = useProject();
  const [drawer, setDrawer] = useState(null); // 'session' | 'source' | null
  const [editingSession, setEditingSession] = useState(null);
  const [busy, setBusy] = useState(null);

  const sessions = q.data?.sessions ?? [];
  const sources = q.data?.sources ?? [];

  async function act(fn, id, success) {
    setBusy(id);
    try {
      const result = await fn();
      if (success) toast.success(success);
      q.reload();
      return result;
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(null);
    }
  }

  const statusPill = (s) =>
    s.status === 'active' ? (
      <span className="status-toggle is-active">Đang chạy</span>
    ) : s.status === 'paused' ? (
      <span className="status-toggle">Tạm dừng</span>
    ) : (
      <span className="status-toggle">Nháp</span>
    );

  return (
    <div className="page-shell ds-page-shell runs-page">
      <PageHeader
        breadcrumbs={[{ label: 'Production' }, { label: 'Online Eval Setup' }]}
        title="Online Eval Setup"
        subtitle="Quản lý nguồn dữ liệu và các phiên đánh giá online: tạo, sửa, bật/tắt, chạy hoặc xoá."
        actions={
          <button
            className="primary-button"
            type="button"
            onClick={() => {
              setEditingSession(null);
              setDrawer('session');
            }}
          >
            <PlusIcon /> Tạo phiên online
          </button>
        }
      />

      {/* ---------- Phiên đánh giá online ---------- */}
      <section className="workspace-panel ds-workbench-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2>Phiên đánh giá online</h2>
            <p>Cấu hình chấm liên tục trên traffic thật. Lưu lại để chạy theo lịch và sửa bất cứ lúc nào.</p>
          </div>
        </div>
        <div className="table-shell ds-table-frame">
          {/* min-width 950 = 790px của 5 cột chốt px + ~200px tối thiểu cho cột
              Phiên. Bản trước để 1190 nên bảng rộng hơn vùng nội dung và luôn phải
              kéo ngang; xếp chồng Judge / Cách lấy mẫu thành hai dòng và đổi cột
              Tác vụ sang link chữ đã trả lại 240px. */}
          <table className="ds-data-table" style={{ minWidth: 950 }}>
            {/* table-layout:fixed KHÔNG đọc width đặt trên <th> — width:160 ở cột
                Tác vụ trước đây bị bỏ qua hoàn toàn, 6 cột chia đều nên tên phiên
                dài (do người dùng đặt) tràn ra và vẽ ĐÈ lên cột Nguồn, còn chuỗi
                Judge đè sang Cách lấy mẫu. colgroup là chỗ duy nhất cấp được bề
                rộng thật. Cột Phiên để co giãn vì đó là cột duy nhất có nội dung
                không giới hạn; năm cột còn lại chốt px theo nội dung thật. */}
            <colgroup>
              <col />
              <col style={{ width: 200 }} />
              <col style={{ width: 150 }} />
              <col style={{ width: 130 }} />
              <col style={{ width: 120 }} />
              <col style={{ width: 190 }} />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">Phiên</th>
                <th scope="col">Nguồn</th>
                <th scope="col">Judge</th>
                <th scope="col">Cách lấy mẫu</th>
                <th scope="col">Kết quả gần nhất</th>
                <th scope="col">Tác vụ</th>
              </tr>
            </thead>
            <tbody>
              {q.loading ? (
                <LoadingRow colSpan={6} />
              ) : q.error ? (
                <ErrorRow colSpan={6} error={q.error} />
              ) : sessions.length === 0 ? (
                <EmptyRow colSpan={6} label="Chưa có phiên nào — bấm Tạo phiên online." />
              ) : sessions.map((s) => (
                <tr key={s.id}>
                  {/* Cùng khuôn ô "Name / Code" của bảng LLM Models: <strong> ở
                      trên, dòng phụ mono nhỏ mờ ở dưới. min-width:0 bắt buộc cho cả
                      grid lẫn hàng flex — thiếu nó thì item lấy min-content làm bề
                      rộng tối thiểu và tên dài lại đẩy toang cột thay vì bị cắt. */}
                  <td className="cell-clip" title={s.name}>
                    <div style={{ display: 'grid', gap: 4, minWidth: 0 }}>
                      <strong className="cell-clip" style={{ display: 'block' }}>{s.name}</strong>
                      <div style={{ display: 'flex', gap: 8, alignItems: 'center', minWidth: 0 }}>
                        {statusPill(s)}
                        <span className="mono-cell cell-clip" style={{ fontSize: 12, fontWeight: 300, opacity: 0.8 }}>
                          chạy gần nhất: {s.last_run_at ? fmtRelative(s.last_run_at) : '—'}
                        </span>
                      </div>
                    </div>
                  </td>
                  <td className="mono-cell cell-clip" title={s.source_name || undefined}>{s.source_name || '—'}</td>
                  {/* Xếp chồng giá trị chính + dòng phụ nhỏ, đúng khuôn ô "Name / Code"
                      của bảng LLM Models. Viết một dòng "primary-judge · ngưỡng 0.75"
                      thì cột phải rộng 260px, mà 6 cột như thế là bảng vượt bề ngang
                      màn hình và phải kéo ngang mới đọc hết. */}
                  <td className="cell-clip" title={`${s.judge_model} · ngưỡng ${Number(s.threshold).toFixed(2)}`}>
                    <div className="mono-cell cell-clip">{s.judge_model}</div>
                    <div className="mono-cell cell-clip" style={{ fontSize: 12, fontWeight: 300, opacity: 0.8 }}>
                      ngưỡng {Number(s.threshold).toFixed(2)}
                    </div>
                  </td>
                  <td className="cell-clip">
                    <div className="cell-clip">{STRATEGY_LABEL[s.sample_strategy] || s.sample_strategy}</div>
                    <div className="mono-cell cell-clip" style={{ fontSize: 12, fontWeight: 300, opacity: 0.8 }}>
                      {s.sample_limit} mẫu
                    </div>
                  </td>
                  <td>
                    {/* Bỏ ba mã màu inline: .status-toggle.is-error đã là pill đỏ
                        chuẩn, dùng chung với Unhealthy ở Connectors và fail ở bảng
                        Logs — cùng một ý nghĩa thì phải cùng một diện mạo. */}
                    {s.last_result ? (
                      <span className="status-toggle is-error">{s.last_result}</span>
                    ) : '—'}
                  </td>
                  <td>
                    {/* Bốn link chữ như cột Actions của LLM Models, thay cho nút bọc
                        khung + menu ⋯. Hai lý do:
                        1) `.btn.icon.ghost` của nút ⋯ CHỈ được định nghĩa bên trong
                           `.dataset-module`, mà trang này không nằm trong đó — nút
                           rơi về style mặc định của trình duyệt, thành ô vuông xám
                           lệch hẳn khỏi nút cạnh nó.
                        2) Nút bọc khung + ⋯ ngốn ~190px; bốn link chữ vừa 150px,
                           đủ để cả bảng thôi phải kéo ngang.
                        Không hành động nào bị mất: menu cũ có Sửa / Tạm dừng-Kích
                        hoạt / Xoá, giờ nằm thẳng trên hàng, đỡ một cú bấm. */}
                    <div className="member-actions" style={{ gap: 8, justifyContent: 'flex-start' }}>
                      <button
                        aria-label={`Chạy phiên ${s.name}`}
                        className="link-button"
                        disabled={busy === s.id}
                        style={{ fontWeight: 600 }}
                        type="button"
                        onClick={() => act(() => api.runOnlineSession(s.id), s.id, `Đã chạy phiên "${s.name}"`)}
                      >
                        {busy === s.id ? 'Đang chạy…' : 'Chạy'}
                      </button>
                      <button
                        aria-label={`Sửa phiên ${s.name}`}
                        className="link-button"
                        style={{ color: 'var(--foreground-secondary)' }}
                        type="button"
                        onClick={() => {
                          setEditingSession(s);
                          setDrawer('session');
                        }}
                      >
                        Sửa
                      </button>
                      <button
                        aria-label={`${s.status === 'active' ? 'Tạm dừng' : 'Kích hoạt'} phiên ${s.name}`}
                        className="link-button"
                        disabled={busy === s.id}
                        style={{ color: 'var(--foreground-secondary)' }}
                        type="button"
                        onClick={() => act(
                          () => api.updateOnlineSession(s.id, { status: s.status === 'active' ? 'paused' : 'active' }),
                          s.id,
                          `Đã ${s.status === 'active' ? 'tạm dừng' : 'kích hoạt'} phiên "${s.name}"`
                        )}
                      >
                        {s.status === 'active' ? 'Dừng' : 'Bật'}
                      </button>
                      {/* Vạch ngăn tách hành động phá huỷ khỏi các hành động an toàn. */}
                      <span
                        aria-hidden="true"
                        style={{ width: 1, height: 12, background: 'var(--border)', margin: '0 2px' }}
                      />
                      <button
                        aria-label={`Xoá phiên ${s.name}`}
                        className="link-button danger"
                        disabled={busy === s.id}
                        type="button"
                        onClick={async () => (await confirmDialog(`Xoá phiên "${s.name}"?`)) && act(() => api.deleteOnlineSession(s.id), s.id, `Đã xoá phiên "${s.name}"`)}
                      >
                        Xoá
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {drawer === 'session' && (
        <SessionDrawer
          connectors={connectorsQ.data ?? []}
          evalSets={setsQ.data ?? []}
          langfuseSources={q.data?.langfuse_sources ?? []}
          models={modelsQ.data ?? []}
          session={editingSession}
          onClose={() => {
            setDrawer(null);
            setEditingSession(null);
          }}
          onSaved={() => {
            setDrawer(null);
            setEditingSession(null);
            q.reload();
          }}
        />
      )}
      {drawer === 'source' && (
        <SourceDrawer
          onClose={() => setDrawer(null)}
          onSaved={() => {
            setDrawer(null);
            q.reload();
          }}
        />
      )}
    </div>
  );
}
