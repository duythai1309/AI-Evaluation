import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { PenIcon, PlusIcon } from '../components/Icons.jsx';
import { TagChip } from './Evaluators.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { toast } from '../components/Toaster.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { HEURISTIC_OPERATIONS } from '../components/heuristicOperations.js';

const fmtPct = (v) => (v == null ? '—' : `${Math.round(Number(v) * 100)}%`);

// Bảng score bands của 1 criterion (nếu có)
function ScoreBandTable({ bands }) {
  if (!Array.isArray(bands) || bands.length === 0) return null;
  return (
    <table className="score-band-table">
      <thead>
        <tr>
          <th>Score</th>
          <th>Label</th>
          <th>Description</th>
        </tr>
      </thead>
      <tbody>
        {bands.map((b, i) => (
          // eslint-disable-next-line react/no-array-index-key
          <tr key={i}>
            <td className="mono score-num">{Number(b.score).toFixed(2)}</td>
            <td>
              <strong>{b.label}</strong>
            </td>
            <td className="muted">{b.description}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// Dữ liệu reference do người dùng tải lên nên không có gì bảo đảm kiểu. Bọc mọi
// ô lại: một file lệch shape chỉ được phép hiện xấu, không được làm trắng trang.
const asText = (v) => (v == null || v === '' ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v));

// Điểm về cùng 2 chữ số thập phân. reference.json ghi lẫn "1", "0.5", "0.75"
// nên để nguyên thì cột Score so le, khó dò theo chiều dọc.
const num = (v) => (v !== '' && v != null && Number.isFinite(Number(v)) ? Number(v).toFixed(2) : asText(v));

// Nhãn kết luận cho các khoá boolean thường gặp: [khi true, khi false]
const BOOL_TEXT = {
  pass: ['Pass', 'Fail'],
  passed: ['Pass', 'Fail'],
  matched: ['Khớp', 'Không khớp'],
  flagged: ['Bị gắn cờ', 'Không gắn cờ'],
};

// `expected` trong reference.json có hai dạng: chuỗi (evaluator chấm text) hoặc
// object verdict (evaluator agentic/detector — {choice,pass,score,reason},
// {flagged,entities}, {matched,missing_tools}…). Trước đây object được render
// thẳng vào JSX nên React throw "Objects are not valid as a React child" và cả
// trang trắng — 8/23 evaluator không mở được.
//
// Không chỉ chặn crash: các evaluator đó để trống hai cột Score và Reasoning
// trong khi chính object mang sẵn score/reason, nên tách object ra đúng cột.
// Khoá nào không xếp được thì gói vào <details> để không mất thông tin.
function readExpected(ex) {
  const raw = ex.expected;
  if (raw == null || typeof raw !== 'object') {
    return { label: asText(raw) || '—', score: num(ex.score) || '—', note: asText(ex.reasoning), rest: null };
  }

  const rest = { ...raw };
  const pop = (k) => {
    if (!(k in rest)) return undefined;
    const v = rest[k];
    delete rest[k];
    return v;
  };

  const parts = [];
  const choice = pop('choice');
  if (choice != null) parts.push(`Hạng ${choice}`);
  for (const [key, [yes, no]] of Object.entries(BOOL_TEXT)) {
    const v = pop(key);
    if (v != null) parts.push(v ? yes : no);
  }

  const score = pop('score');
  const scoreMin = pop('score_min');
  // Pop cả ba rồi mới chọn, để khoá không dùng cũng không đọng lại trong <details>
  const reason = pop('reason');
  const detail = pop('detail');
  const labelText = pop('label');

  // Mảng/object rỗng không có gì để xem — giữ lại thì mỗi hàng mọc một ô
  // "chi tiết" bấm vào chẳng ra gì (vd. pii-clean chỉ có entities: []).
  const meaningful = Object.fromEntries(
    Object.entries(rest).filter(([, v]) => {
      if (v == null || v === '') return false;
      if (Array.isArray(v)) return v.length > 0;
      if (typeof v === 'object') return Object.keys(v).length > 0;
      return true;
    })
  );

  return {
    label: parts.join(' · ') || '—',
    score: score != null ? num(score) : scoreMin != null ? `≥ ${num(scoreMin)}` : num(ex.score) || '—',
    note: asText(reason ?? detail ?? labelText) || asText(ex.reasoning),
    rest: Object.keys(meaningful).length ? meaningful : null,
  };
}

export default function EvaluatorDetail() {
  const { code } = useParams();
  const navigate = useNavigate();
  const { slug } = useProject();
  const BASE = `/projects/${slug}`;

  const [version, setVersion] = useState(null); // null = bản mới nhất
  const q = useApi(() => api.evaluatorDetail(code, version), [code, version]);
  const d = q.data;

  useEffect(() => {
    const apply = (event) => {
      const result = event.detail;
      if (result?.operation === 'delete_evaluator' && result.evaluator_code === code) {
        navigate(`${BASE}/setup/metrics`);
      } else if (result?.evaluator_code === code) {
        setVersion(null);
        q.reload();
      }
    };
    window.addEventListener('assistant:evaluator-result', apply);
    return () => window.removeEventListener('assistant:evaluator-result', apply);
  }, [BASE, code, navigate, q.reload]);

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(null); // {md, rubricsText, note}
  const [addingTag, setAddingTag] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // Nhãn lấy từ danh mục Tags & Labels (kind evaluator), bỏ nhãn đã gắn
  const tagsQ = useApi(api.tags);
  const availableTags = useMemo(
    () =>
      (tagsQ.data ?? [])
        .filter((t) => t.kind === 'evaluator' && !(d?.tags || []).includes(t.name))
        .map((t) => t.name)
        .sort(),
    [tagsQ.data, d]
  );

  const rubrics = d?.content?.rubrics ?? null;
  const examples = d?.content?.reference?.examples ?? [];
  const criteria = useMemo(() => (Array.isArray(rubrics?.criteria) ? rubrics.criteria : []), [rubrics]);
  // Đáp án chuẩn (văn bản) chỉ evaluator so-đáp-án (answer-correctness, context-recall...)
  // mới có — cột này thừa/luôn trống với evaluator khác nên chỉ hiện khi ít nhất 1 ví
  // dụ thật sự mang field `reference`.
  const hasReference = examples.some((ex) => ex.reference);

  const isHeuristic = rubrics?.kind === 'heuristic';

  function startEdit() {
    setDraft({
      md: d.content.skill_md,
      outputFormat: rubrics?.outputFormat ?? 'Scoring',
      passThreshold: rubrics?.passThreshold != null ? Math.round(rubrics.passThreshold * 100) : 75,
      errorLocalization: Boolean(rubrics?.errorLocalization),
      criteriaText: JSON.stringify(criteria, null, 2),
      // Luật kiểm của heuristic — không liên quan criteria (đó là mô tả cho AI,
      // đây là hàm code). "<equals | contains | ...>" mẫu gốc chưa cấu hình thì
      // coi như chưa chọn, không đẩy placeholder vào dropdown.
      operation: HEURISTIC_OPERATIONS.some((o) => o.value === rubrics?.operation) ? rubrics.operation : 'contains',
      heuristicReference: typeof rubrics?.reference === 'string' && !rubrics.reference.startsWith('<')
        ? rubrics.reference
        : '',
      heuristicThreshold: rubrics?.threshold != null ? Math.round(rubrics.threshold * 100) : 80,
      caseSensitive: rubrics?.case_sensitive !== false,
      note: '',
    });
    setError(null);
    setEditing(true);
  }

  async function saveVersion() {
    let criteriaJson;
    try {
      criteriaJson = draft.criteriaText.trim() ? JSON.parse(draft.criteriaText) : [];
    } catch (e) {
      setError(`SCORE CRITERIA không phải JSON hợp lệ: ${e.message}`);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const opDef = HEURISTIC_OPERATIONS.find((o) => o.value === draft.operation);
      await api.saveEvaluatorVersion(code, {
        skill_md: draft.md,
        rubrics: {
          ...rubrics,
          outputFormat: draft.outputFormat,
          passThreshold: draft.passThreshold / 100,
          errorLocalization: draft.errorLocalization,
          criteria: criteriaJson,
          ...(isHeuristic && {
            operation: draft.operation,
            reference: draft.heuristicReference,
            case_sensitive: draft.caseSensitive,
            ...(opDef?.similarity && { threshold: draft.heuristicThreshold / 100 }),
          }),
        },
        reference: d.content.reference,
        note: draft.note.trim() || null,
      });
      setEditing(false);
      setVersion(null); // quay về bản mới nhất
      q.reload();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function patchTags(tags) {
    try {
      await api.updateEvaluator(code, { tags });
      toast.success('Đã cập nhật nhãn của evaluator');
      q.reload();
    } catch (err) {
      toast.error(`Không cập nhật được nhãn: ${err.message}`);
    }
  }

  if (q.error) {
    return (
      <div className="page-shell ds-page-shell">
        <p role="alert" style={{ color: '#b91c1c' }}>{q.error.message}</p>
        <Link className="secondary-button" to={`${BASE}/setup/metrics`}>
          ← Quay lại Evaluators
        </Link>
      </div>
    );
  }

  return (
    <div className="page-shell ds-page-shell evaluator-detail">
      <div className="eval-detail-head">
        <div>
          <Link className="eval-back-link" to={`${BASE}/setup/metrics`}>
            ← SETUP / EVALUATORS
          </Link>
          <h1>{d?.name ?? (q.loading ? 'Đang tải…' : code)}</h1>
          {d?.description && <p className="muted" style={{ margin: '4px 0 0' }}>{d.description}</p>}
        </div>
        {d && (
          <div className="eval-head-meta">
            <span className={`status-toggle ${d.status === 'active' ? 'is-active' : ''}`}>
              {d.status === 'active' ? 'Active' : 'Draft'}
            </span>
            <span className="muted" style={{ fontSize: 13 }}>Tags</span>
            {(d.tags || []).map((t) => (
              <span className="tag-removable" key={t}>
                <TagChip tag={t} />
                <button
                  aria-label={`Remove label ${t}`}
                  type="button"
                  onClick={() => patchTags(d.tags.filter((x) => x !== t))}
                >
                  ×
                </button>
              </span>
            ))}
            {addingTag ? (
              <select
                autoFocus
                className="ds-input"
                style={{ height: 26, fontSize: 12 }}
                value=""
                onBlur={() => setAddingTag(false)}
                onChange={(e) => {
                  const t = e.target.value;
                  if (t) patchTags([...(d.tags || []), t]);
                  setAddingTag(false);
                }}
              >
                <option disabled value="">
                  {availableTags.length ? 'Chọn nhãn…' : 'Chưa có nhãn (tạo ở Tags & Labels)'}
                </option>
                {availableTags.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            ) : (
              <button aria-label="Add label" className="icon-button" style={{ width: 26, height: 26 }} type="button" onClick={() => setAddingTag(true)}>
                <PlusIcon size={13} />
              </button>
            )}
          </div>
        )}
      </div>

      {/* ---------- Prompt (Skill Definition) ---------- */}
      <section aria-labelledby="eval-prompt-title" className="workspace-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="eval-prompt-title">Prompt</h2>
            <p>SKILL definition - system instructions and scoring rules for the LLM judge.</p>
          </div>
          <div className="member-panel-actions" style={{ gap: 8 }}>
            {editing ? (
              <>
                <button className="secondary-button" disabled={busy} type="button" onClick={() => setEditing(false)}>
                  ✕ Cancel
                </button>
                <button className="primary-button" disabled={busy} type="button" onClick={saveVersion}>
                  ✓ {busy ? 'Đang lưu…' : `Save as ${d?.next_version ?? ''}`}
                </button>
              </>
            ) : (
              <>
                <select
                  aria-label="Select version"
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
                <button aria-label="Edit" className="icon-button" title="Edit" type="button" onClick={startEdit} disabled={!d}>
                  <PenIcon />
                </button>
              </>
            )}
          </div>
        </div>
        {d?.content?.note && !editing && <p className="version-note">{d.content.note}</p>}
        {editing && (
          <div style={{ padding: '10px 20px 0' }}>
            <input
              className="ds-input"
              placeholder="Ghi chú version (hiện ở dòng note phía trên prompt)"
              value={draft.note}
              onChange={(e) => setDraft((p) => ({ ...p, note: e.target.value }))}
            />
          </div>
        )}
        <div style={{ padding: '14px 20px 20px' }}>
          {editing ? (
            <textarea
              aria-label="Skill markdown"
              className="ds-input mono"
              rows={22}
              style={{ fontSize: 13, lineHeight: 1.6 }}
              value={draft.md}
              onChange={(e) => setDraft((p) => ({ ...p, md: e.target.value }))}
            />
          ) : (
            <pre className="skill-md-view">{d?.content?.skill_md ?? '…'}</pre>
          )}
        </div>
      </section>

      {/* ---------- Rubrics ---------- */}
      <section aria-labelledby="eval-rubrics-title" className="workspace-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="eval-rubrics-title">Rubrics</h2>
            <p>Output type, pass threshold and score criteria.</p>
          </div>
        </div>
        {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: '8px 20px 0' }}>{error}</p>}
        <div style={{ padding: '14px 20px 20px', display: 'grid', gap: 16 }}>
          <div className="rubric-tiles">
            <div className="rubric-tile">
              <p className="rubric-tile-label">Output type</p>
              {editing ? (
                <select
                  className="ds-select"
                  value={draft.outputFormat}
                  onChange={(e) => setDraft((p) => ({ ...p, outputFormat: e.target.value }))}
                >
                  <option>Scoring</option>
                  <option>Pass/fail</option>
                </select>
              ) : (
                <p className="rubric-tile-value">{rubrics?.outputFormat ?? '—'}</p>
              )}
            </div>
            <div className="rubric-tile">
              <p className="rubric-tile-label">Pass threshold</p>
              {editing ? (
                <p className="rubric-tile-value" style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                  <input
                    className="ds-input"
                    max={100}
                    min={0}
                    style={{ width: 76 }}
                    type="number"
                    value={draft.passThreshold}
                    onChange={(e) => setDraft((p) => ({ ...p, passThreshold: Number(e.target.value) }))}
                  />
                  %
                </p>
              ) : (
                <p className="rubric-tile-value">{fmtPct(rubrics?.passThreshold)}</p>
              )}
            </div>
            <div className="rubric-tile">
              <p className="rubric-tile-label">Error localization</p>
              {editing ? (
                <div className="seg-toggle">
                  {[true, false].map((v) => (
                    <button
                      className={draft.errorLocalization === v ? 'is-active' : ''}
                      key={String(v)}
                      type="button"
                      onClick={() => setDraft((p) => ({ ...p, errorLocalization: v }))}
                    >
                      {v ? 'On' : 'Off'}
                    </button>
                  ))}
                </div>
              ) : (
                <p className="rubric-tile-value">{rubrics?.errorLocalization ? 'On' : 'Off'}</p>
              )}
            </div>
          </div>

          {isHeuristic && (
            <>
              <p className="rubric-section-label">Luật kiểm (heuristic)</p>
              <div className="rubric-tiles">
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Operation</p>
                  {editing ? (
                    <select
                      className="ds-select"
                      value={draft.operation}
                      onChange={(e) => setDraft((p) => ({ ...p, operation: e.target.value }))}
                    >
                      {HEURISTIC_OPERATIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <p className="rubric-tile-value mono">
                      {HEURISTIC_OPERATIONS.find((o) => o.value === rubrics?.operation)?.value ??
                        (rubrics?.operation ? 'Chưa cấu hình' : '—')}
                    </p>
                  )}
                </div>
                {editing && HEURISTIC_OPERATIONS.find((o) => o.value === draft.operation)?.similarity && (
                  <div className="rubric-tile">
                    <p className="rubric-tile-label">Ngưỡng đạt (giống bao nhiêu % thì Pass)</p>
                    <p className="rubric-tile-value" style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                      <input
                        className="ds-input"
                        max={100}
                        min={0}
                        style={{ width: 76 }}
                        type="number"
                        value={draft.heuristicThreshold}
                        onChange={(e) => setDraft((p) => ({ ...p, heuristicThreshold: Number(e.target.value) }))}
                      />
                      %
                    </p>
                  </div>
                )}
                <div className="rubric-tile">
                  <p className="rubric-tile-label">Phân biệt hoa/thường</p>
                  {editing ? (
                    <div className="seg-toggle">
                      {[true, false].map((v) => (
                        <button
                          className={draft.caseSensitive === v ? 'is-active' : ''}
                          key={String(v)}
                          type="button"
                          onClick={() => setDraft((p) => ({ ...p, caseSensitive: v }))}
                        >
                          {v ? 'Có' : 'Không'}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <p className="rubric-tile-value">{rubrics?.case_sensitive === false ? 'Không' : 'Có'}</p>
                  )}
                </div>
              </div>
              <div>
                <p className="rubric-tile-label">
                  {HEURISTIC_OPERATIONS.find((o) => o.value === draft?.operation)?.ref ?? 'Reference'}
                </p>
                {editing ? (
                  <textarea
                    className="ds-input mono"
                    rows={3}
                    style={{ fontSize: 13 }}
                    value={draft.heuristicReference}
                    onChange={(e) => setDraft((p) => ({ ...p, heuristicReference: e.target.value }))}
                  />
                ) : (
                  <p className="rubric-tile-value mono" style={{ whiteSpace: 'pre-wrap' }}>
                    {typeof rubrics?.reference === 'string' && !rubrics.reference.startsWith('<')
                      ? rubrics.reference
                      : 'Chưa cấu hình'}
                  </p>
                )}
              </div>
            </>
          )}

          <p className="rubric-section-label">Score criteria</p>
          {editing ? (
            <textarea
              aria-label="Score criteria JSON"
              className="ds-input mono"
              rows={14}
              style={{ fontSize: 12.5, lineHeight: 1.55 }}
              value={draft.criteriaText}
              onChange={(e) => setDraft((p) => ({ ...p, criteriaText: e.target.value }))}
            />
          ) : criteria.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>Chưa có criteria nào trong rubrics.</p>
          ) : (
            criteria.map((c, i) => (
              // eslint-disable-next-line react/no-array-index-key
              <article className="criterion-card" key={c.id ?? i}>
                {c.id && <span className="chip mono">{c.id}</span>}
                {(c.question || c.name) && <p className="criterion-question">{c.question || c.name}</p>}
                {(c.intent || c.description) && (
                  <p className="muted criterion-intent">{c.intent || c.description}</p>
                )}
                <ScoreBandTable bands={c.scoreBands} />
              </article>
            ))
          )}
        </div>
      </section>

      {/* ---------- Reference examples ---------- */}
      <section aria-labelledby="eval-ref-title" className="workspace-panel">
        <div className="panel-toolbar ds-panel-toolbar">
          <div>
            <h2 id="eval-ref-title">
              Reference examples <span className="chip">OPTIONAL</span>
            </h2>
            <p>Few-shot examples used to calibrate and guide the LLM judge.</p>
          </div>
        </div>
        <div style={{ padding: '14px 20px 20px' }}>
          {examples.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              Evaluator này chưa có reference examples — thêm [name].reference.json khi upload để calibrate judge.
            </p>
          ) : (
            <div className="table-shell ds-table-frame">
              <table className="ds-data-table ref-table">
                {/* table-layout:fixed KHÔNG đọc width trên td — chỉ colgroup mới
                    chia được cột. Thiếu colgroup thì 5 cột chia đều 208px: Score
                    ("1.00") thừa chỗ, còn Input tràn 305px và Reasoning tràn tới
                    1995px, vẽ đè sang ô bên cạnh rồi chạy khỏi mép bảng. */}
                <colgroup>
                  <col style={{ width: 140 }} />
                  <col style={{ width: 210 }} />
                  <col style={{ width: 210 }} />
                  {hasReference && <col style={{ width: 210 }} />}
                  <col style={{ width: 120 }} />
                  <col style={{ width: 72 }} />
                  <col />
                </colgroup>
                <thead>
                  <tr>
                    <th>ID</th>
                    <th>Input</th>
                    {/* Câu trả lời THẬT đang được ví dụ chấm — thiếu cột này thì không
                        thấy được vì sao input + response đó lại ra đúng hạng ở cột
                        Expected, chỉ đọc được qua diễn giải ở Reasoning. */}
                    <th>Output</th>
                    {/* Chỉ evaluator so-đáp-án (answer-correctness, context-recall) mới
                        có văn bản đáp án chuẩn thật — khác Expected bên cạnh, thứ chỉ
                        mang hạng điểm (A/B/C…) chứ không phải nội dung đúng là gì. */}
                    {hasReference && <th>Đáp án chuẩn</th>}
                    <th>Expected</th>
                    <th>Score</th>
                    <th>Reasoning</th>
                  </tr>
                </thead>
                <tbody>
                  {examples.map((ex, i) => {
                    const e = readExpected(ex);
                    return (
                      // eslint-disable-next-line react/no-array-index-key
                      <tr key={ex.id ?? i}>
                        <td className="mono">{asText(ex.id) || `ex${i + 1}`}</td>
                        <td>
                          {asText(ex.input) || '—'}
                          {/* Field riêng của evaluator (context, key_points, tone_spec,
                              scope_spec, expected_tools…) — tên khác nhau tuỳ evaluator
                              nên gói chung vào đây thay vì thêm cột cứng cho từng cái,
                              không thì bộ mới lại tiếp tục bị bỏ sót. */}
                          {ex.extra && (
                            <details style={{ marginTop: 4 }}>
                              <summary className="muted" style={{ cursor: 'pointer', fontSize: 12 }}>
                                ngữ cảnh khác
                              </summary>
                              <pre
                                className="mono"
                                style={{ margin: '4px 0 0', fontSize: 11.5, whiteSpace: 'pre-wrap' }}
                              >
                                {JSON.stringify(ex.extra, null, 2)}
                              </pre>
                            </details>
                          )}
                        </td>
                        <td>{asText(ex.output) || '—'}</td>
                        {hasReference && <td>{asText(ex.reference) || '—'}</td>}
                        <td>
                          {e.label}
                          {e.rest && (
                            <details style={{ marginTop: 4 }}>
                              <summary className="muted" style={{ cursor: 'pointer', fontSize: 12 }}>
                                chi tiết
                              </summary>
                              <pre
                                className="mono"
                                style={{ margin: '4px 0 0', fontSize: 11.5, whiteSpace: 'pre-wrap' }}
                              >
                                {JSON.stringify(e.rest, null, 2)}
                              </pre>
                            </details>
                          )}
                        </td>
                        <td className="mono">{e.score}</td>
                        <td className="muted">{e.note || '—'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>

      {d?.source === 'internal' && (
        <div>
          <button
            className="secondary-button"
            style={{ color: '#b91c1c' }}
            type="button"
            onClick={async () => {
              if (!(await confirmDialog(`Xóa evaluator "${d.name}" và toàn bộ versions?`))) return;
              try {
                await api.deleteEvaluator(code);
                toast.success(`Đã xóa evaluator "${d.name}"`);
                navigate(`${BASE}/setup/metrics`);
              } catch (err) {
                toast.error(`Không xóa được evaluator: ${err.message}`);
              }
            }}
          >
            Xóa evaluator
          </button>
        </div>
      )}
    </div>
  );
}
