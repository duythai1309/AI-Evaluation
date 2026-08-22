import { useEffect, useMemo, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useApi } from '../hooks/useApi.js';
import { fmtNumber } from '../utils/format.js';
import { guessColumn, mappingProblem, missingNeeds as computeMissingNeeds } from './runMapping.js';
import { useAssistant } from '../features/assistant/AssistantProvider.jsx';

const STEP_LABELS = ['Dataset', 'Evaluators', 'Cấu hình', 'Preview'];

// Đặt tên kiểu Windows: giữ tên gốc nếu còn trống, nếu đã có thì lấy hậu tố nhỏ nhất
// chưa dùng. So sánh không phân biệt hoa thường và bỏ khoảng trắng thừa ở hai đầu.
export const availableRunName = (preferred, runs = []) => {
  const base = preferred.trim();
  if (!base) return '';
  const used = new Set(runs.map((r) => String(r.name || '').trim().toLocaleLowerCase()));
  if (!used.has(base.toLocaleLowerCase())) return base;
  let n = 1;
  while (used.has(`${base} (${n})`.toLocaleLowerCase())) n += 1;
  return `${base} (${n})`;
};

// Drawer "New evaluator run" — 4 bước: Dataset → Evaluators/mapping → Cấu hình → Preview
// `initialDatasetCode`: mở drawer từ nút "Run Eval" của MỘT dataset cụ thể — chọn sẵn
// đúng dataset đó thay vì bắt người dùng dò lại trong danh sách. Bỏ trống (mở từ nút
// "New run") thì giữ hành vi cũ: lấy dataset đầu tiên.
export default function NewRunDrawer({ open, onClose, onStarted, runs = [], initialDatasetCode = '' }) {
  const datasetsQ = useApi(api.datasets);
  const setsQ = useApi(api.evaluationSets);
  const [step, setStep] = useState(1);
  const [datasetCode, setDatasetCode] = useState('');
  const [evalSetId, setEvalSetId] = useState('');
  const [mapping, setMapping] = useState({ input: '', output: '', expected: '', extra: {} });
  const [name, setName] = useState('');
  const [sampleLimit, setSampleLimit] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const assistant = useAssistant();

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const datasets = useMemo(
    () => (datasetsQ.data ?? []).filter((d) => (d.rows || 0) > 0),
    [datasetsQ.data]
  );
  const dataset = datasets.find((d) => d.code === datasetCode) ?? null;
  const evalSet = (setsQ.data ?? []).find((s) => s.id === evalSetId) ?? null;
  const columns = dataset?.columns ?? [];

  // Drawer là state cục bộ trong component — route/page context không tự thấy
  // được đang mở drawer hay đang ở bước nào. Báo cho Evalain đúng tiến trình đang
  // dang dở, không thì nó chỉ biết "đang ở Offline Evaluation" chung chung và gợi
  // ý sai (vd bảo "bấm New run" trong khi drawer New run đã đang mở sẵn).
  useEffect(() => {
    if (!assistant?.setPageUiState) return undefined;
    if (!open) {
      assistant.setPageUiState({});
      return undefined;
    }
    assistant.setPageUiState({
      new_run_wizard: {
        open: true,
        step,
        step_label: STEP_LABELS[step - 1] || null,
        dataset_code: datasetCode || null,
        dataset_name: dataset?.name || null,
        evaluation_set_id: evalSetId || null,
        evaluation_set_name: evalSet?.name || null,
        run_name: name || null,
        sample_limit: sampleLimit ? Number(sampleLimit) : null,
      },
    });
    return () => assistant.setPageUiState({});
  }, [
    assistant?.setPageUiState, open, step, datasetCode, dataset?.name,
    evalSetId, evalSet?.name, name, sampleLimit,
  ]);

  // Engine chuyển 3 trường (input/output/expected) qua ô mapping chính, và field
  // evaluator-specific BẮT BUỘC khác (contexts, expected_flagged...) qua
  // mapping.extra (field không bắt buộc như key_points không nằm trong `needs`).
  // Field bắt buộc mà KHÔNG có nguồn nào (cột trùng tên, ô mapping, hay
  // mapping.extra) thì judge chấm mà không có căn cứ — không có lỗi nào nổ ra,
  // chỉ là điểm 0..1 trông bình thường. Phải chặn ở đây.
  const [needs, setNeeds] = useState([]);
  useEffect(() => {
    if (!evalSetId) {
      setNeeds([]);
      return;
    }
    let alive = true;
    api
      .evalSetInputRequirements(evalSetId)
      .then((r) => alive && setNeeds(r.requirements || []))
      .catch(() => alive && setNeeds([]));
    return () => {
      alive = false;
    };
  }, [evalSetId]);

  const missingNeeds = useMemo(
    () => computeMissingNeeds(needs, columns, mapping),
    [needs, columns, mapping]
  );
  // Field bắt buộc phải lấy từ một cột riêng — vừa để auto-guess, vừa để render dòng map.
  const columnNeeds = useMemo(() => needs.filter((n) => n.source === 'column'), [needs]);
  // `needs` chỉ có field nguồn "expected" khi set đang chọn chứa evaluator khai
  // `reference` trong input_variables (answer-correctness, context-recall...) —
  // set nào không đọc đáp án chuẩn thì không nên ép người dùng phải map nó.
  const needsExpected = useMemo(() => needs.some((n) => n.source === 'expected'), [needs]);

  // Chọn dataset đầu tiên + auto-guess mapping khi mở
  useEffect(() => {
    if (!open) return;
    setStep(1);
    setError(null);
    setBusy(false);
    // Đặt lại theo dataset được chỉ định MỖI LẦN mở: mở từ dataset A rồi đóng, sau đó
    // mở từ dataset B mà không đặt lại thì drawer vẫn đứng ở A.
    if (initialDatasetCode) setDatasetCode(initialDatasetCode);
  }, [open, initialDatasetCode]);
  useEffect(() => {
    if (!datasetCode && datasets.length) setDatasetCode(datasets[0].code);
  }, [datasets, datasetCode]);
  useEffect(() => {
    if (!dataset) return;
    setMapping({
      input: guessColumn(columns, ['question', 'input', 'prompt', 'message']),
      output: guessColumn(columns, [
        'response', 'output', 'actual_output', 'model_output', 'generated_output',
        'answer_current', 'reply', 'prediction',
      ]),
      expected: guessColumn(columns, [
        'expected', 'expected_output', 'reference', 'reference_answer',
        'answer_reference', 'summary_ref', 'ground', 'ground_truth',
      ]),
      extra: {},
    });
    setName(availableRunName(`Eval — ${dataset.name}`, runs));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [datasetCode, dataset?.code, open]);

  // Auto-guess cột trùng tên cho field evaluator-specific — chỉ điền khi user CHƯA
  // tự chọn, tránh ghi đè lựa chọn đã có khi needs hoặc columns đổi (vd đổi evaluation
  // set, hoặc đổi dataset). Effect này khai báo SAU effect reset extra ở trên: khi đổi
  // dataset, cả hai effect chạy cùng commit theo đúng thứ tự khai báo — reset trước
  // (xoá extra cũ) rồi effect này chạy sau, dùng setMapping dạng functional nên đọc
  // được state đã reset để auto-guess theo cột của dataset mới, không bị ghi đè lại.
  useEffect(() => {
    if (!columnNeeds.length) return;
    setMapping((p) => {
      const extra = { ...p.extra };
      let changed = false;
      for (const n of columnNeeds) {
        if (extra[n.field] === undefined && columns.includes(n.field)) {
          extra[n.field] = n.field;
          changed = true;
        }
      }
      return changed ? { ...p, extra } : p;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [columnNeeds, columns]);

  if (!open) return null;

  const rowsToRun = sampleLimit ? Math.min(Number(sampleLimit), dataset?.rows ?? 0) : dataset?.rows ?? 0;
  const mappingError = mappingProblem(mapping, { requireExpected: needsExpected });
  const canNext =
    step === 1 ? Boolean(dataset) :
    step === 2 ? !mappingError && missingNeeds.length === 0 :
    step === 3 ? Boolean(name.trim()) : true;

  async function startRun() {
    setBusy(true);
    setError(null);
    try {
      const run = await api.startRun({
        name: name.trim(),
        dataset_code: datasetCode,
        evaluation_set_id: evalSetId || null,
        mapping,
        sample_limit: sampleLimit ? Number(sampleLimit) : null,
      });
      toast.success(`Đã bắt đầu run "${run.name}"`);
      onStarted(run);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  const setExtraMapping = (field, value) =>
    setMapping((p) => ({ ...p, extra: { ...p.extra, [field]: value } }));

  const mapRow = (label, key, candidates) => (
    <div className="map-row" key={key}>
      <span className="map-label">{label}</span>
      <span className="map-arrow">→</span>
      <select
        className="ds-select"
        value={mapping[key]}
        onChange={(e) => setMapping((p) => ({ ...p, [key]: e.target.value }))}
      >
        <option value="">— không dùng —</option>
        {columns.map((c) => (
          <option key={c} value={c}>{c}</option>
        ))}
      </select>
    </div>
  );

  return (
    <div className="drawer-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <aside aria-modal="true" className="run-drawer" role="dialog">
        <div className="run-drawer-head">
          <div>
            <h2>
              New evaluator run <span className="chip mono">EVALUATOR-ONLY</span>
            </h2>
            <p className="muted">Chấm điểm column có sẵn bằng evaluators · không sinh output</p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>
        <div className="run-drawer-steps mono">
          <span>BƯỚC {step}/4</span>
          <div className="run-step-bars">
            {STEP_LABELS.map((label, i) => (
              <span className={`run-step-bar ${i < step ? 'is-done' : ''}`} key={label} />
            ))}
          </div>
          <span>{STEP_LABELS[step - 1]}</span>
        </div>

        <div className="run-drawer-body">
          {step === 1 && (
            <>
              <div className="run-step-intro">
                <strong>Chọn dataset cần eval</strong>
                <p className="muted">
                  Chọn dataset đã có output cần chấm và một published version để giữ kết quả run có thể tái lập.
                </p>
              </div>
              <div className="map-grid">
                <label className="field-stack">
                  <span className="field-label">Dataset</span>
                  <select className="ds-select" value={datasetCode} onChange={(e) => setDatasetCode(e.target.value)}>
                    {datasets.map((d) => (
                      <option key={d.code} value={d.code}>
                        {d.name} · {fmtNumber(d.rows)} rows
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field-stack">
                  <span className="field-label">Version</span>
                  <input
                    readOnly
                    className="ds-input mono"
                    value={dataset ? `${dataset.status === 'draft' ? 'Draft' : dataset.version} · ${dataset.status === 'draft' ? 'chưa publish' : 'Published'}` : ''}
                  />
                </label>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              <div className="run-step-intro">
                <strong>Cấu hình evaluators</strong>
                <p className="muted">
                  Run dùng 2 evaluator: Golden-match (per-row) so khớp đáp án chuẩn, và LLM-judge (generic)
                  chấm qua connector chat đang Healthy. Chọn thêm evaluation set để gắn nhãn run.
                </p>
              </div>
              <label className="field-stack">
                <span className="field-label">Evaluation set (từ library)</span>
                <select className="ds-select" value={evalSetId} onChange={(e) => setEvalSetId(e.target.value)}>
                  <option value="">— Golden-match · LLM-judge (mặc định) —</option>
                  {(setsQ.data ?? []).map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} · {s.evaluator_count} evaluator
                    </option>
                  ))}
                </select>
              </label>
              <p className="rubric-section-label" style={{ marginTop: 4 }}>Xác nhận mapping</p>
              <p className="muted" style={{ margin: 0, fontSize: 12.5 }}>
                Map từng field bắt buộc của evaluator với column tương ứng trong dataset.
              </p>
              {mapRow('Input / Prompt', 'input')}
              {mapRow('Output cần chấm', 'output')}
              {/* Ẩn hẳn dòng map Expected khi set đang chọn không có evaluator nào đọc
                  đáp án chuẩn — bắt map một cột không ai dùng chỉ gây khó hiểu. */}
              {needsExpected && mapRow('Expected / Golden', 'expected')}
              {columnNeeds.length > 0 && (
                <>
                  <p className="rubric-section-label" style={{ marginTop: 4 }}>
                    Field riêng của evaluator
                  </p>
                  {columnNeeds.map((n) => (
                    <div className="map-need" key={n.field}>
                      <div className="map-row">
                        <span className="map-label mono">{n.field}</span>
                        <span className="map-arrow">→</span>
                        <select
                          className="ds-select"
                          value={mapping.extra[n.field] || ''}
                          onChange={(e) => setExtraMapping(n.field, e.target.value)}
                        >
                          <option value="">— không dùng —</option>
                          {columns.map((c) => (
                            <option key={c} value={c}>{c}</option>
                          ))}
                        </select>
                      </div>
                      {n.desc && <p className="field-hint">{n.desc}</p>}
                    </div>
                  ))}
                </>
              )}

              {mappingError && (
                <p role="alert" style={{ color: 'var(--danger-fg)', fontSize: 13, margin: 0 }}>
                  {mappingError}
                </p>
              )}

              {missingNeeds.length > 0 && (
                <div className="run-missing-needs">
                  <strong>Dataset chưa đủ đầu vào cho set này</strong>
                  <ul>
                    {missingNeeds.map((n) => (
                      <li key={n.field}>
                        <code>{n.field}</code>{' '}
                        {n.source === 'column'
                          ? 'chưa chọn cột nào ở trên'
                          : `chưa map ô "${n.source}"`}
                        {' — '}
                        {n.evaluators.join(', ')} cần nó. {n.desc}
                      </li>
                    ))}
                  </ul>
                  <p className="muted">
                    Chạy tiếp thì judge vẫn ra điểm, nhưng chấm mà không có căn cứ và
                    không có gì báo sai. Chọn cột tương ứng ở trên, lấy dataset từ Golden
                    Dataset → “Xuất sang Datasets” để có sẵn các cột này, hoặc bỏ
                    evaluator đó khỏi set.
                  </p>
                </div>
              )}
            </>
          )}

          {step === 3 && (
            <>
              <div className="run-step-intro">
                <strong>Đặt tên & giới hạn mẫu</strong>
                <p className="muted">Tên giúp phân biệt run trong lịch sử; giới hạn mẫu để chạy thử nhanh trên tập nhỏ.</p>
              </div>
              <label className="field-stack">
                <span className="field-label">Tên run · required</span>
                <input
                  className="ds-input mono"
                  value={name}
                  onBlur={() => setName((current) => availableRunName(current, runs))}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <label className="field-stack">
                <span className="field-label">Giới hạn mẫu · optional</span>
                <input
                  className="ds-input mono"
                  min={1}
                  placeholder="vd. 10"
                  type="number"
                  value={sampleLimit}
                  onChange={(e) => setSampleLimit(e.target.value)}
                />
                <span className="field-hint">
                  {fmtNumber(dataset?.rows)} row. Nhập số để chạy thử trên mẫu nhỏ, ví dụ 10.
                </span>
              </label>
            </>
          )}

          {step === 4 && (
            <>
              <div className="run-step-intro">
                <strong>Xem lại & chạy</strong>
                <p className="muted">Rà soát toàn bộ cấu hình đã freeze. Bấm Chạy run để tạo experiment rồi chuyển sang run detail.</p>
              </div>
              {[
                ['01 Dataset', `${dataset?.name} · ${dataset?.status === 'draft' ? 'Draft' : `${dataset?.version} · Published`}`],
                ['02 Evaluators', evalSet ? `${evalSet.name} (${evalSet.evaluator_count} evaluator)` : 'Golden-match per-row · LLM-judge generic'],
                ['03 Mapping', `Input = ${mapping.input || '—'} · Output = ${mapping.output} · Expected = ${mapping.expected || '—'}`],
                ['04 Tên run', name],
                ['05 Giới hạn mẫu', sampleLimit ? `${sampleLimit} row` : `Toàn bộ ${fmtNumber(dataset?.rows)} row`],
              ].map(([label, value]) => (
                <div className="review-row" key={label}>
                  <span className="mono muted">{label}</span>
                  <span>{value}</span>
                </div>
              ))}
              <p className="muted mono" style={{ fontSize: 12, margin: '6px 0 0' }}>
                {fmtNumber(rowsToRun)} rows × 2 evaluator · no generation
              </p>
            </>
          )}

          {error && <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>}
        </div>

        <div className="run-drawer-foot">
          {step > 1 ? (
            <button className="secondary-button" disabled={busy} type="button" onClick={() => setStep((s) => s - 1)}>
              ← Quay lại
            </button>
          ) : (
            <button className="secondary-button" type="button" onClick={onClose}>Huỷ</button>
          )}
          {step < 4 ? (
            <button
              className="primary-button"
              disabled={!canNext}
              type="button"
              onClick={() => {
                if (step === 3) setName((current) => availableRunName(current, runs));
                setStep((s) => s + 1);
              }}
            >
              {step === 3 ? 'Xem lại & chạy →' : 'Tiếp tục →'}
            </button>
          ) : (
            <button className="primary-button" disabled={busy} type="button" onClick={startRun}>
              {busy ? 'Đang tạo…' : 'Chạy run ▶'}
            </button>
          )}
        </div>
      </aside>
    </div>
  );
}
