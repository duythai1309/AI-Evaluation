import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { PenIcon, PlusIcon, TrashIcon, ChevronDownIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { HEURISTIC_OPERATIONS } from '../components/heuristicOperations.js';
import { useAssistant } from '../features/assistant/AssistantProvider.jsx';

// Trang chi tiết evaluation set — xem version, sửa (Lưu là vX.Y), xóa.
export default function EvaluationSetDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { slug } = useProject();
  const assistant = useAssistant();
  const BASE = `/projects/${slug}`;

  const [version, setVersion] = useState(null); // null = bản mới nhất
  const q = useApi(() => api.evaluationSetDetail(id, version), [id, version]);
  const libraryQ = useApi(api.evaluators); // cho dropdown "+ Thêm metric"
  const d = q.data;

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null); // {name, description, evaluators}
  const [addOpen, setAddOpen] = useState(false); // dropdown Thêm metric
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const addRef = useRef(null);

  // Click ra ngoài đóng dropdown Thêm metric
  useEffect(() => {
    if (!addOpen) return;
    const close = (e) => {
      if (!addRef.current?.contains(e.target)) setAddOpen(false);
    };
    document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, [addOpen]);

  const evaluators = d?.content?.evaluators ?? [];

  useEffect(() => {
    const applyAssistantResult = (event) => {
      const result = event.detail || {};
      if (result.evaluation_set_id !== id) return;
      if (result.operation === 'delete_evaluation_set') {
        toast.success(`Đã xóa evaluation set "${result.name || id}"`);
        navigate(`${BASE}/setup/evaluators`);
        return;
      }
      if (result.operation === 'update_evaluation_set') {
        setEditing(false);
        setVersion(null);
        q.reload();
      }
    };
    window.addEventListener('assistant:evaluation-set-result', applyAssistantResult);
    return () => window.removeEventListener(
      'assistant:evaluation-set-result', applyAssistantResult
    );
  }, [BASE, id, navigate, q.reload]);

  // Route chỉ cho Assistant biết ID. Trạng thái này cho biết chính xác snapshot
  // người dùng đang nhìn (có thể là version cũ) và form có đang edit hay không.
  useEffect(() => {
    if (!assistant?.setPageUiState) return undefined;
    assistant.setPageUiState({
      evaluation_set: {
        displayed_version: version ?? d?.current_version ?? null,
        current_version: d?.current_version ?? null,
        editing,
      },
    });
    return () => assistant.setPageUiState({});
  }, [
    assistant?.setPageUiState,
    d?.current_version,
    editing,
    version,
  ]);
  const heuristicOverrides = d?.content?.heuristic_overrides ?? {};

  // Ứng viên cho "+ Thêm metric": CHỈ evaluator đã khai báo trong library, trừ cái đã có trong set
  const candidates = useMemo(() => {
    const declared = (libraryQ.data ?? []).map((ev) => ev.name);
    const inSet = new Set(draft?.evaluators ?? []);
    return [...new Set(declared)].filter((n) => !inSet.has(n));
  }, [libraryQ.data, draft]);

  // Evaluator nào là kind=heuristic — để biết ai trong danh sách metric cần hiện
  // form chọn operation/reference (luật đi kèm SNAPSHOT của set này).
  const heuristicKind = useMemo(
    () => new Set((libraryQ.data ?? []).filter((ev) => ev.kind === 'heuristic').map((ev) => ev.name)),
    [libraryQ.data]
  );

  function startEdit() {
    setDraft({
      name: d.name,
      description: d.content?.description ?? d.description ?? '',
      evaluators: [...evaluators],
      heuristicOverrides: { ...heuristicOverrides },
    });
    setError(null);
    setEditing(true);
  }

  const setHeuristicField = (name_, field, value) =>
    setDraft((p) => ({
      ...p,
      heuristicOverrides: { ...p.heuristicOverrides, [name_]: { ...p.heuristicOverrides[name_], [field]: value } },
    }));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.updateEvaluationSet(id, {
        name: draft.name,
        description: draft.description.trim() || null,
        evaluators: draft.evaluators,
        heuristic_overrides: Object.fromEntries(
          draft.evaluators.filter((n) => heuristicKind.has(n)).map((n) => [n, draft.heuristicOverrides[n] || {}])
        ),
      });
      setEditing(false);
      setVersion(null);
      q.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function removeSet() {
    if (!(await confirmDialog(`Xóa evaluation set "${d?.name}" và toàn bộ versions?`))) return;
    try {
      await api.deleteEvaluationSet(id);
      toast.success(`Đã xóa evaluation set "${d?.name}"`);
      navigate(`${BASE}/setup/evaluators`);
    } catch (err) {
      toast.error(`Không xóa được evaluation set: ${err.message}`);
    }
  }

  if (q.error) {
    return (
      <div className="page-shell ds-page-shell">
        <p role="alert" style={{ color: '#b91c1c' }}>{q.error.message}</p>
        <Link className="secondary-button" to={`${BASE}/setup/evaluators`}>
          ← Quay lại Evaluation Set
        </Link>
      </div>
    );
  }

  return (
    <div className="page-shell ds-page-shell evaluator-detail">
      <div>
        <Link className="eval-back-link" to={`${BASE}/setup/evaluators`}>
          ← SETUP / EVALUATION SET
        </Link>
        <h1 style={{ margin: '6px 0 0', fontSize: 24 }}>
          {d?.name ?? (q.loading ? 'Đang tải…' : id)}
        </h1>
      </div>

      <section className="workspace-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            {editing ? (
              <input
                aria-label="Tên evaluation suite"
                className="ds-input"
                style={{ fontSize: 17, fontWeight: 650, minWidth: 320 }}
                value={draft.name}
                onChange={(e) => setDraft((p) => ({ ...p, name: e.target.value }))}
              />
            ) : (
              <h2>{d?.name ?? '…'}</h2>
            )}
            {!editing && (
              <div className="inline-tags" style={{ marginTop: 6 }}>
                {(d?.tags ?? []).map((t) => (
                  <span className="chip" key={t}>{t}</span>
                ))}
                <span className="chip">Thư viện</span>
              </div>
            )}
          </div>
          <div className="member-panel-actions" style={{ gap: 8 }}>
            {editing ? (
              <>
                <button className="secondary-button" disabled={busy} type="button" onClick={() => setEditing(false)}>
                  ✕ Hủy
                </button>
                <button className="primary-button" disabled={busy || !draft.name.trim()} type="button" onClick={save}>
                  💾 {busy ? 'Đang lưu…' : `Lưu là ${d?.next_version ?? ''}`}
                </button>
              </>
            ) : (
              <>
                <select
                  aria-label="Chọn version"
                  className="ds-select"
                  style={{ width: 'auto', minWidth: 140 }}
                  value={version ?? d?.current_version ?? ''}
                  onChange={(e) => setVersion(e.target.value === d?.current_version ? null : e.target.value)}
                >
                  {(d?.versions ?? []).map((v) => (
                    <option key={v.version} value={v.version}>
                      {v.version}
                      {v.version === d?.current_version ? ' (current)' : ''}
                    </option>
                  ))}
                </select>
                <button className="secondary-button" disabled={!d} type="button" onClick={startEdit}>
                  <PenIcon /> Sửa
                </button>
                <button
                  className="secondary-button"
                  style={{ color: '#b91c1c', borderColor: '#fecaca' }}
                  type="button"
                  onClick={removeSet}
                >
                  <TrashIcon /> Xóa
                </button>
              </>
            )}
          </div>
        </div>

        <div style={{ padding: '14px 20px 20px', display: 'grid', gap: 18 }}>
          <div>
            <p className="rubric-section-label">Mô tả</p>
            {editing ? (
              <textarea
                aria-label="Mô tả"
                className="ds-input"
                rows={3}
                style={{ marginTop: 8 }}
                value={draft.description}
                onChange={(e) => setDraft((p) => ({ ...p, description: e.target.value }))}
              />
            ) : (
              <p style={{ margin: '8px 0 0', fontSize: 14 }}>
                {(d?.content?.description ?? d?.description) || <span className="muted">Chưa có mô tả.</span>}
              </p>
            )}
          </div>

          {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}

          <div>
            <p className="rubric-section-label">
              Metrics ({(editing ? draft.evaluators : evaluators).length})
            </p>
            <div style={{ display: 'grid', gap: 8, marginTop: 8 }}>
              {(editing ? draft.evaluators : evaluators).map((name, i) => (
                <div className="metric-row" key={name}>
                  <span className="metric-index mono">{String(i + 1).padStart(2, '0')}</span>
                  <span className="metric-name">{name}</span>
                  {editing && (
                    <button
                      aria-label={`Xóa metric ${name}`}
                      className="link-button danger"
                      type="button"
                      onClick={() =>
                        setDraft((p) => ({ ...p, evaluators: p.evaluators.filter((x) => x !== name) }))
                      }
                    >
                      <TrashIcon size={13} />
                    </button>
                  )}
                </div>
              ))}
              {(editing ? draft.evaluators : evaluators).length === 0 && (
                <p className="muted" style={{ margin: 0 }}>Chưa có metric nào trong bộ.</p>
              )}
            </div>
            {editing && (
              <div className="tag-filter-wrap" ref={addRef} style={{ marginTop: 10 }}>
                <button
                  aria-expanded={addOpen}
                  className="link-button"
                  style={{ color: 'var(--primary, #e7000b)', fontWeight: 600 }}
                  type="button"
                  onClick={() => setAddOpen((v) => !v)}
                >
                  <PlusIcon size={14} /> Thêm metric <ChevronDownIcon />
                </button>
                {addOpen && (
                  <div className="tag-filter-pop" style={{ left: 0, right: 'auto', maxHeight: 260, overflowY: 'auto' }}>
                    {candidates.map((n) => (
                      <button
                        className="metric-add-option"
                        key={n}
                        type="button"
                        onClick={() => {
                          setDraft((p) => ({ ...p, evaluators: [...p.evaluators, n] }));
                          setAddOpen(false);
                        }}
                      >
                        {n}
                      </button>
                    ))}
                    {candidates.length === 0 && <p className="muted">Đã thêm hết evaluator.</p>}
                  </div>
                )}
              </div>
            )}
          </div>

          {(editing ? draft.evaluators : evaluators).filter((n) => heuristicKind.has(n)).length > 0 && (
            <div>
              <p className="rubric-section-label">Luật heuristic</p>
              <p className="muted" style={{ margin: '4px 0 0', fontSize: 12.5 }}>
                Đi kèm snapshot của set — mọi run/phiên dùng set này tự áp dụng đúng luật.
              </p>
              <div style={{ display: 'grid', gap: 8, marginTop: 8 }}>
                {(editing ? draft.evaluators : evaluators)
                  .filter((n) => heuristicKind.has(n))
                  .map((evName) => {
                    const ov = editing ? draft.heuristicOverrides[evName] || {} : heuristicOverrides[evName] || {};
                    const opDef = HEURISTIC_OPERATIONS.find((o) => o.value === ov.operation);
                    if (!editing) {
                      return (
                        <div className="metric-row" key={evName}>
                          <span className="metric-name mono">{evName}</span>
                          <span className="muted">
                            {opDef ? opDef.value : 'chưa cấu hình'}
                            {ov.reference ? ` · "${ov.reference}"` : ''}
                          </span>
                        </div>
                      );
                    }
                    return (
                      <div className="map-need" key={evName}>
                        <div className="map-row">
                          <span className="map-label mono">{evName}</span>
                          <span className="map-arrow">→</span>
                          <select
                            className="ds-select"
                            value={ov.operation || ''}
                            onChange={(e) => setHeuristicField(evName, 'operation', e.target.value)}
                          >
                            <option value="">— chưa chọn —</option>
                            {HEURISTIC_OPERATIONS.map((o) => (
                              <option key={o.value} value={o.value}>{o.label}</option>
                            ))}
                          </select>
                        </div>
                        <textarea
                          className="ds-input mono"
                          placeholder={opDef?.ref ?? 'Reference'}
                          rows={2}
                          style={{ marginTop: 6, fontSize: 12.5 }}
                          value={ov.reference || ''}
                          onChange={(e) => setHeuristicField(evName, 'reference', e.target.value)}
                        />
                        {opDef?.similarity && (
                          <label
                            className="field-stack"
                            style={{ marginTop: 6, display: 'flex', alignItems: 'center', gap: 6 }}
                          >
                            <span className="field-label" style={{ margin: 0 }}>Ngưỡng đạt</span>
                            <input
                              className="ds-input"
                              max={100}
                              min={0}
                              style={{ width: 76 }}
                              type="number"
                              value={Math.round((ov.threshold ?? 0.8) * 100)}
                              onChange={(e) =>
                                setHeuristicField(evName, 'threshold', Number(e.target.value) / 100)
                              }
                            />
                            <span>%</span>
                          </label>
                        )}
                      </div>
                    );
                  })}
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
