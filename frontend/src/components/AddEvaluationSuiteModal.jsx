import { useEffect, useMemo, useState } from 'react';
import { SearchIcon } from './Icons.jsx';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useApi } from '../hooks/useApi.js';
import { useFormDraft } from '../hooks/useFormDraft.js';
import DraftRestoredNote from './DraftRestoredNote.jsx';
import { HEURISTIC_OPERATIONS } from './heuristicOperations.js';

// Modal "Thêm evaluation suite" — wizard 2 bước:
//   1. Chọn evaluators — CHỈ từ library đã khai báo (trang Setup / Evaluators),
//      không có catalog hệ thống dựng sẵn
//   2. Thông tin evaluation suite (tên + mô tả)
export default function AddEvaluationSuiteModal({ onClose, onSaved }) {
  const [step, setStep] = useState(1);
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState([]); // tên các evaluator đã chọn
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [heuristicOverrides, setHeuristicOverrides] = useState({});
  const libraryQ = useApi(api.evaluators); // để ghép nhóm "ĐÃ UPLOAD"

  // Evaluator nào là kind=heuristic — tên → true, để biết ai trong `selected` cần
  // hiện form chọn operation/reference (luật này đi kèm SNAPSHOT của set, không
  // sửa lại config gốc của evaluator).
  const heuristicKind = useMemo(
    () => new Set((libraryQ.data ?? []).filter((ev) => ev.kind === 'heuristic').map((ev) => ev.name)),
    [libraryQ.data]
  );
  const selectedHeuristics = selected.filter((n) => heuristicKind.has(n));
  const setHeuristicField = (name_, field, value) =>
    setHeuristicOverrides((p) => ({ ...p, [name_]: { ...p[name_], [field]: value } }));

  // Đóng modal không mất lựa chọn: mở lại vẫn đúng bước, đúng evaluator đã tick.
  const dirty =
    selected.length > 0 ||
    Boolean(name.trim() || description.trim()) ||
    Object.keys(heuristicOverrides).length > 0;
  const draft = useFormDraft({
    name: 'evaluation-set:new',
    dirty,
    value: { step, selected, name, description, heuristicOverrides },
    onRestore: (d) => {
      setStep(d.step ?? 1);
      setSelected(Array.isArray(d.selected) ? d.selected : []);
      setName(d.name ?? '');
      setDescription(d.description ?? '');
      setHeuristicOverrides(d.heuristicOverrides ?? {});
    },
  });

  function discardDraft() {
    draft.clear();
    setStep(1);
    setSelected([]);
    setName('');
    setDescription('');
    setHeuristicOverrides({});
  }

  function cancel() {
    draft.clear();
    onClose();
  }

  // Esc để đóng (useFormDraft giữ lại nội dung)
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Chỉ evaluator đã khai báo trong library — không kèm catalog dựng sẵn nào
  const groups = useMemo(() => {
    const declared = (libraryQ.data ?? []).map((ev) => ({
      name: ev.name,
      desc: ev.description || 'Evaluator đã khai báo trong library.',
      threshold: null,
    }));
    const all = declared.length ? [{ category: 'Evaluator đã khai báo', items: declared }] : [];
    if (!search) return all;
    const s = search.toLowerCase();
    return all
      .map((g) => ({
        ...g,
        items: g.items.filter(
          (i) => i.name.toLowerCase().includes(s) || i.desc.toLowerCase().includes(s)
        ),
      }))
      .filter((g) => g.items.length);
  }, [libraryQ.data, search]);

  const total = useMemo(() => groups.reduce((sum, g) => sum + g.items.length, 0), [groups]);

  const toggle = (n) =>
    setSelected((prev) => (prev.includes(n) ? prev.filter((x) => x !== n) : [...prev, n]));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await api.createEvaluationSet({
        name: name.trim(),
        description: description.trim() || null,
        evaluators: selected,
        heuristic_overrides: Object.fromEntries(
          selectedHeuristics.map((n) => [n, heuristicOverrides[n] || {}])
        ),
      });
      toast.success(`Đã tạo evaluation suite "${name.trim()}"`);
      draft.clear();
      onSaved(s);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal setup-modal modal-wide" role="dialog">
        <div className="modal-header" style={{ display: 'flex', justifyContent: 'space-between' }}>
          <h2>Thêm evaluation suite</h2>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="wizard-steps">
          <span className={`wizard-dot ${step === 1 ? 'is-active' : 'is-done'}`}>{step > 1 ? '✓' : '1'}</span>
          <span className={`wizard-dot ${step === 2 ? 'is-active' : ''}`}>2</span>
          <span className="wizard-label">{step === 1 ? 'Chọn evaluators' : 'Thông tin evaluation suite'}</span>
        </div>

        {step === 1 && (
          <>
            <div className="modal-body" style={{ display: 'grid', gap: 12 }}>
              <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <label className="search-field catalog-search" style={{ flex: 1 }}>
                  <div>
                    <SearchIcon />
                    <input
                      aria-label="Search evaluators"
                      placeholder="Search evaluators..."
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                    />
                  </div>
                </label>
                <span className="muted" style={{ fontSize: 13, whiteSpace: 'nowrap' }}>
                  {total} evaluators
                </span>
              </div>
              <div className="catalog-scroll">
                {groups.map((g) => (
                  <div key={g.category}>
                    <p className="rubric-section-label">{g.category}</p>
                    {g.items.map((item) => (
                      <label className="catalog-item" key={item.name}>
                        <input
                          checked={selected.includes(item.name)}
                          type="checkbox"
                          onChange={() => toggle(item.name)}
                        />
                        <span className="catalog-item-copy">
                          <span className="catalog-item-name">
                            {item.name}
                            {item.advanced && <span className="chip">Nâng cao</span>}
                          </span>
                          <span className="muted">{item.desc}</span>
                        </span>
                        {item.threshold && <span className="catalog-item-threshold mono">{item.threshold}</span>}
                      </label>
                    ))}
                  </div>
                ))}
                {total === 0 && (
                  <p className="muted">
                    {search
                      ? 'Không tìm thấy evaluator nào khớp từ khóa.'
                      : 'Chưa có evaluator nào được khai báo — tạo hoặc upload ở trang Setup / Evaluators trước.'}
                  </p>
                )}
              </div>
            </div>
            <div className="modal-footer">
              <button className="secondary-button" type="button" onClick={cancel}>
                Hủy
              </button>
              <button
                className="primary-button"
                disabled={selected.length === 0}
                type="button"
                onClick={() => setStep(2)}
              >
                Tiếp theo ›
              </button>
            </div>
          </>
        )}

        {step === 2 && (
          <form onSubmit={submit}>
            <div className="modal-body" style={{ display: 'grid', gap: 12 }}>
              <DraftRestoredNote show={draft.restored} onDiscard={discardDraft} />
              <label className="field-stack">
                <span className="field-label">Tên evaluation suite</span>
                <input
                  autoFocus
                  className="ds-input"
                  placeholder="VD: Legal grounding, RAG quality check"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label className="field-stack">
                <span className="field-label">Mô tả</span>
                <textarea
                  className="ds-input"
                  placeholder="Evaluation suite này dùng để làm gì? Khi nào nên chọn nó?"
                  rows={4}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
              <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                {selected.length} evaluator đã chọn: {selected.join(', ')}
              </p>

              {selectedHeuristics.length > 0 && (
                <>
                  <p className="rubric-section-label" style={{ marginTop: 4 }}>
                    Luật heuristic — đi kèm evaluation suite này
                  </p>
                  <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                    Mọi run/phiên dùng suite này tự áp dụng đúng luật, không cần cấu hình lại.
                  </p>
                  {selectedHeuristics.map((evName) => {
                    const ov = heuristicOverrides[evName] || {};
                    const opDef = HEURISTIC_OPERATIONS.find((o) => o.value === ov.operation);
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
                </>
              )}

              {error && <p role="alert" style={{ color: 'var(--error)', fontSize: 13, margin: 0 }}>{error}</p>}
            </div>
            <div className="modal-footer">
              <button className="secondary-button" type="button" onClick={() => setStep(1)}>
                ‹ Quay lại
              </button>
              <button className="primary-button" disabled={!name.trim() || busy} type="submit">
                ✓ {busy ? 'Đang tạo…' : 'Tạo evaluation suite'}
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}
