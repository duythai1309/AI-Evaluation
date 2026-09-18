import { useEffect, useMemo, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';
import { useApi } from '../hooks/useApi.js';
import { StatusPill, ScoreCell } from './StatusPill.jsx';

// Prompt mặc định — khớp default của backend (schemas.LLMScoreRunRequest.prompt)
const DEFAULT_PROMPT =
  'You are an LLM evaluator. Please score from 0.0 to 1.0 how likely the user ' +
  'is to be satisfied with this answer, from 0.0 being not satisfied at all to ' +
  '1.0 being completely satisfied.';

// Items mẫu để user sửa ngay — đúng shape LLMScoreRunItem {input, output, contexts?}
const SAMPLE_ITEMS = [
  {
    input: 'Thủ đô của Việt Nam là gì?',
    output: 'Thủ đô của Việt Nam là Hà Nội.',
  },
  {
    input: 'Tính 15% của 240.',
    output: '15% của 240 = 240 × 0.15 = 36.',
  },
];

// Modal "New run" — POST /offline-evals/llm-score (LLM-as-a-Judge), hiện kết quả từng item.
export default function NewRunModal({ open, onClose, onDone }) {
  const models = useApi(api.models);
  const [name, setName] = useState('');
  const [modelCode, setModelCode] = useState('');
  const [prompt, setPrompt] = useState(DEFAULT_PROMPT);
  const [itemsText, setItemsText] = useState(JSON.stringify(SAMPLE_ITEMS, null, 2));
  const [running, setRunning] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null); // {run, model, results}

  // Reset form mỗi lần mở + đóng bằng phím Escape (không đóng khi đang chạy)
  useEffect(() => {
    if (!open) return;
    setName('');
    setModelCode('');
    setPrompt(DEFAULT_PROMPT);
    setItemsText(JSON.stringify(SAMPLE_ITEMS, null, 2));
    setError(null);
    setResult(null);
    const onKey = (e) => e.key === 'Escape' && !running && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const enabledModels = useMemo(
    () => (models.data || []).filter((m) => m.enabled),
    [models.data],
  );
  const selectedModel = enabledModels.find((m) => m.code === modelCode);

  if (!open) return null;

  async function run() {
    // Validate items JSON phía client (backend vẫn validate lại)
    let items;
    try {
      items = JSON.parse(itemsText);
    } catch (err) {
      setError(`Items không phải JSON hợp lệ: ${err.message}`);
      return;
    }
    if (!Array.isArray(items) || items.length === 0) {
      setError('Items phải là JSON list, ít nhất 1 phần tử {input, output}.');
      return;
    }
    if (!prompt.trim()) {
      setError('Prompt giám khảo không được để trống.');
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const payload = {
        items,
        prompt: prompt.trim(),
        name: name.trim() || null,
      };
      if (modelCode) payload.model_code = modelCode;
      const res = await api.runLlmScore(payload);
      setResult(res);
      toast.success('Chấm điểm LLM-as-a-Judge hoàn tất');
      onDone?.(); // reload danh sách runs ở trang Offline Eval
    } catch (err) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  }

  const avg = result?.run?.avg_score;

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => e.target === e.currentTarget && !running && onClose()}
    >
      <section
        aria-labelledby="new-run-title"
        aria-modal="true"
        className="prototype-modal runs-modal"
        role="dialog"
        style={{ maxWidth: 720 }}
      >
        <div className="modal-header">
          <h2 id="new-run-title">New run — LLM-as-a-Judge</h2>
          <p>
            Chấm các cặp input/output bằng CustomLLMScoreEvaluator. API key lấy từ model trong DB
            (trang LLM Models).
          </p>
        </div>

        {!result ? (
          <div className="modal-body">
            <label className="modal-field">
              Run name <span className="muted">(tuỳ chọn — hiển thị ở danh sách run)</span>
              <input placeholder="vd: Smoke test judge" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="modal-field">
              Model giám khảo
              <select value={modelCode} onChange={(e) => setModelCode(e.target.value)}>
                <option value="">Mặc định backend (openai/gpt-3.5-turbo-0125)</option>
                {enabledModels.map((m) => (
                  <option key={m.code} value={m.code}>
                    {m.name} — {m.provider}/{m.model_id}
                    {m.has_api_key ? '' : ' (chưa có key riêng)'}
                  </option>
                ))}
              </select>
              {models.error && (
                <span className="muted">Không tải được danh sách models: {models.error.message}</span>
              )}
              {selectedModel && !selectedModel.has_api_key && (
                <span className="muted">
                  Model này chưa có key riêng — backend sẽ dùng key của model cùng provider đang bật.
                </span>
              )}
            </label>
            <label className="modal-field">
              Prompt giám khảo
              <textarea
                rows={5}
                style={{ resize: 'vertical', fontFamily: 'inherit' }}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
              />
            </label>
            <label className="modal-field">
              Items <span className="muted">(JSON list các {'{'}input, output, contexts?{'}'})</span>
              <textarea
                rows={9}
                spellCheck={false}
                style={{ resize: 'vertical', fontFamily: 'var(--font-mono, monospace)', fontSize: 12 }}
                value={itemsText}
                onChange={(e) => setItemsText(e.target.value)}
              />
            </label>
            {error && (
              <p className="form-alert" role="alert" style={{ margin: 0 }}>
                {error}
              </p>
            )}
          </div>
        ) : (
          <div className="modal-body">
            <p style={{ margin: 0 }}>
              Run <strong>{result.run?.name}</strong> ({result.run?.id}) — model{' '}
              <code>{result.model}</code> — avg score: <ScoreCell score={avg} />
            </p>
            <div className="tbl-wrap">
              <div className="tbl-scroll" style={{ maxHeight: 320 }}>
                <table className="tbl">
                  <thead>
                    <tr>
                      <th scope="col">#</th>
                      <th scope="col">Status</th>
                      <th className="right" scope="col">Score</th>
                      <th scope="col">Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.results.map((r) => (
                      <tr key={r.index}>
                        <td className="mono">{r.index}</td>
                        <td>
                          {/* llm_score trả processed | skipped | error */}
                          <StatusPill
                            status={
                              r.status === 'processed' ? 'done' : r.status === 'error' ? 'failed' : r.status
                            }
                          />
                        </td>
                        <td className="right">
                          <ScoreCell score={r.score} />
                        </td>
                        <td className="muted" style={{ maxWidth: 380, whiteSpace: 'pre-wrap' }}>
                          {r.details || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        <div className="modal-footer">
          {!result ? (
            <>
              <button className="secondary-button" type="button" onClick={onClose} disabled={running}>
                Huỷ
              </button>
              <button className="primary-button" type="button" onClick={run} disabled={running}>
                {running ? 'Đang chấm điểm…' : 'Chạy'}
              </button>
            </>
          ) : (
            <>
              <button className="secondary-button" type="button" onClick={() => setResult(null)}>
                Chạy lại
              </button>
              <button className="primary-button" type="button" onClick={onClose}>
                Đóng
              </button>
            </>
          )}
        </div>
      </section>
    </div>
  );
}
