/**
 * Eval Evalain — trang RIÊNG để đánh giá chính AI Assistant của platform (Evalain),
 * KHÁC Data Builder ở chỗ không sinh dữ liệu tổng hợp: dữ liệu là hội thoại THẬT đã
 * có sẵn, nên bỏ hẳn các bước bối cảnh/chủ đề/sinh đầu vào — chỉ còn chọn evaluator
 * rồi nhập & duyệt & lưu.
 *
 * Dự kiến sau này chỉ tài khoản dev mới thấy trang này (chưa làm ở đây — chặn quyền
 * để sau, khi có cơ chế role riêng cho việc đó).
 */
import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import StepEvaluator from '../components/databuilder/StepEvaluator.jsx';
import StepTable from '../components/databuilder/StepTable.jsx';
import ImportAssistantSessionModal from '../components/databuilder/ImportAssistantSessionModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { toast } from '../components/Toaster.jsx';
import { api } from '../utils/api.js';
import { useProject } from '../context/ProjectContext.jsx';

const EMPTY = { evaluators: [], items: [], dsName: '' };

// Nhãn ground-truth do người soạn test case tự chốt — cùng danh sách với DataBuilder.jsx
// (xem giải thích ở `wizard/fields.py::_input_fields`).
const LABEL_FIELD_NAMES = new Set(['expected_flagged', 'success_criteria', 'expected_tools', 'key_points']);
const INPUT_NAMES = new Set([
  'question', 'task', 'conversation', 'contexts', 'scope_spec', 'tone_spec',
  'expected_flagged', 'success_criteria', 'expected_tools', 'key_points',
]);

const STEPS = [
  { key: 'evaluator', label: 'Loại eval' },
  { key: 'import', label: 'Nhập & duyệt & lưu' },
];

export default function EvalainEval() {
  const navigate = useNavigate();
  const { slug } = useProject();
  const storeKey = `evalain-eval:${slug}`;
  const [state, setState] = useState(() => {
    try {
      return { ...EMPTY, ...JSON.parse(localStorage.getItem(storeKey) || '{}') };
    } catch {
      return { ...EMPTY };
    }
  });
  const [step, setStep] = useState(0);
  const [targets, setTargets] = useState([]);
  const [importModal, setImportModal] = useState(false);
  const [savedIds, setSavedIds] = useState(new Set());
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.dataBuilderTargets().then(setTargets).catch(() => {});
  }, []);

  useEffect(() => {
    localStorage.setItem(storeKey, JSON.stringify(state));
  }, [state, storeKey]);

  const set = (patch) => setState((s) => ({ ...s, ...patch }));

  // Khuôn item lấy từ evaluator ĐẦU TIÊN — cùng quy tắc StepEvaluator.jsx dùng để
  // chỉ cho chọn nhóm cùng keyField (xem canCombine ở đó).
  const target = targets.find((t) => t.code === state.evaluators[0]) || null;
  const fields = target?.item_fields || [];
  const required = fields.filter((f) => f.required).map((f) => f.field);
  const keyField = useMemo(() => {
    for (const n of ['question', 'task', 'conversation']) if (required.includes(n)) return n;
    return 'question';
  }, [required.join(',')]);
  const outputFields = fields.filter(
    (f) => !INPUT_NAMES.has(f.field) && !['id', 'tags', 'must_pass'].includes(f.field)
  );
  const labelField = fields.find((f) => LABEL_FIELD_NAMES.has(f.field)) || null;
  const missingRequired = state.items.filter((it) =>
    outputFields.some((f) => f.required && !hasValue(it?.[f.field]))
  ).length;

  function importItems(items) {
    const base = state.items.length;
    const added = items.map((item, i) => ({
      id: `g${String(base + i + 1).padStart(3, '0')}`,
      tags: { topic: '', difficulty: '', type: '' },
      must_pass: false,
      ...item,
    }));
    set({ items: [...state.items, ...added] });
    toast.success(`Đã thêm ${added.length} mục từ phiên Evalain`);
  }

  async function clearAll() {
    const ok = await confirmDialog({
      title: 'Xoá tất cả mục đã nhập?',
      message: `Xoá cả ${state.items.length} mục đang có — dùng khi đổi evaluator và cần nhập lại từ đầu.`,
      confirmLabel: 'Xoá tất cả',
    });
    if (!ok) return;
    set({ items: [] });
  }

  async function createDataset() {
    const ready = state.items.filter((it) => required.every((f) => hasValue(it?.[f])));
    if (!ready.length) return;
    setCreating(true);
    setError(null);
    const name = state.dsName.trim() || `Eval Evalain — ${target?.name || ''}`.trim();
    try {
      const rows = ready.map((it, i) => {
        const { id, tags, ...rest } = it;
        return {
          id: id || `g${String(i + 1).padStart(3, '0')}`,
          ...rest,
          topic: tags?.topic || '',
          difficulty: tags?.difficulty || '',
          type: tags?.type || '',
        };
      });
      const columns = [...new Set(rows.flatMap((r) => Object.keys(r)))];
      const res = await api.importDataset({
        name,
        tags: ['evalain'],
        columns,
        rows,
        source_file: 'eval-evalain',
      });
      setSavedIds(new Set(ready.map((it, i) => it.id || `g${String(i + 1).padStart(3, '0')}`)));
      toast.success(`Đã tạo Draft dataset "${res.name}" — ${rows.length} mục`);
      navigate(`/projects/${slug}/runs/datasets/${res.code}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  async function reset() {
    const ok = await confirmDialog({
      title: 'Làm lại từ đầu?',
      message: `Xoá toàn bộ tiến trình hiện tại${state.items.length ? `, gồm ${state.items.length} mục đã nhập` : ''}.`,
      confirmLabel: 'Làm lại',
    });
    if (!ok) return;
    setState({ ...EMPTY });
    setStep(0);
    setSavedIds(new Set());
  }

  const blocked = [
    !state.evaluators.length && 'Chọn ít nhất một evaluator',
    null,
  ][step];

  return (
    <div className="page-shell p4-page wiz-page">
      <PageHeader
        breadcrumbs={[{ label: "Data" }]}
        title="Eval Evalain"
        subtitle="Đánh giá chính AI Assistant của platform bằng dữ liệu hội thoại THẬT"
        description="— không sinh dữ liệu tổng hợp, chỉ nhập lại các phiên đã chat."
      />

      <div className="wiz-steps">
        {STEPS.map((s, i) => (
          <button
            className={`wiz-step${i === step ? ' is-on' : ''}${i < step ? ' is-done' : ''}`}
            disabled={i > step}
            key={s.key}
            type="button"
            onClick={() => setStep(i)}
          >
            <span className="wiz-step-no">{i < step ? '✓' : i + 1}</span>
            {s.label}
          </button>
        ))}
        <div className="wiz-steps-right">
          <button className="secondary-button" type="button" onClick={reset}>
            Làm lại
          </button>
        </div>
      </div>

      {error && (
        <div className="wiz-notes">
          <p role="alert" className="wiz-error">{error}</p>
        </div>
      )}

      <section className="workspace-panel wiz-panel">
        {step === 0 && (
          <StepEvaluator
            lockedBy={state.items.length}
            targets={targets}
            value={state.evaluators}
            onChange={(codes) => set({ evaluators: codes })}
          />
        )}
        {step === 1 && (
          <div style={{ display: 'grid', gap: 16 }}>
            <StepTable
              items={state.items}
              keyField={keyField}
              labelField={labelField}
              outputFields={outputFields}
              phase="evalain"
              savedIds={savedIds}
              topics={[]}
              onClearAll={clearAll}
              onOpenAssistantImport={() => setImportModal(true)}
              onPatch={(id, patch) =>
                set({ items: state.items.map((it) => (it.id === id ? { ...it, ...patch } : it)) })
              }
              onRemove={(id) => set({ items: state.items.filter((it) => it.id !== id) })}
            />
            <div className="wiz-topics-bar" style={{ borderTop: '1px solid var(--border, #e5e7eb)', paddingTop: 16 }}>
              <label className="field-stack" style={{ flex: 1, maxWidth: 420 }}>
                <span className="field-label">Tên dataset</span>
                <input
                  className="ds-input"
                  placeholder={`Eval Evalain — ${target?.name || ''}`}
                  value={state.dsName}
                  onChange={(e) => set({ dsName: e.target.value })}
                />
              </label>
              <button
                className="primary-button"
                disabled={!state.items.length || !!missingRequired || creating}
                title={
                  missingRequired
                    ? `${missingRequired} mục còn thiếu ${outputFields
                        .filter((f) => f.required)
                        .map((f) => f.field)
                        .join('/')} — tự sửa tay trong bảng trên trước khi lưu`
                    : ''
                }
                type="button"
                onClick={createDataset}
              >
                {creating ? 'Đang lưu…' : `✓ Lưu dataset (${state.items.length} mục)`}
              </button>
            </div>
          </div>
        )}
      </section>

      <div className="wiz-nav">
        <button
          className="secondary-button"
          disabled={step === 0}
          type="button"
          onClick={() => setStep((s) => s - 1)}
        >
          ← Quay lại
        </button>
        {step < STEPS.length - 1 && (
          <button
            className="primary-button"
            disabled={!!blocked}
            title={blocked || ''}
            type="button"
            onClick={() => setStep((s) => s + 1)}
          >
            {blocked || `Tiếp: ${STEPS[step + 1].label}`} →
          </button>
        )}
      </div>

      {importModal && (
        <ImportAssistantSessionModal
          evaluators={state.evaluators}
          onClose={() => setImportModal(false)}
          onImport={importItems}
        />
      )}
    </div>
  );
}

const hasValue = (v) =>
  typeof v === 'boolean' || (Array.isArray(v) ? v.length > 0 : !!(v && String(v).trim()));
