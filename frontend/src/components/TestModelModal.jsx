import { useEffect, useRef, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';

// Modal "Testing model" — tự chạy test khi mở, hiện Healthy/Unhealthy + latency + output.
// Cùng khung với TestEndpointModal (Connectors).
export default function TestModelModal({ model, onClose, onDone }) {
  const [result, setResult] = useState(null); // response của POST .../models/{code}/test
  const [error, setError] = useState(null);
  const ran = useRef(false);

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  useEffect(() => {
    if (ran.current) return; // StrictMode gọi effect 2 lần — chỉ test 1 lần
    ran.current = true;
    api
      .testModel(model.code)
      .then((r) => {
        setResult(r);
        if (r.healthy) {
          toast.success(`Test model "${model.name}" hoàn tất — Healthy`);
        } else {
          toast.error(`Test model "${model.name}" hoàn tất — Unhealthy`);
        }
        onDone?.();
      })
      .catch((e) => {
        setError(e.message);
        toast.error(`Không test được model: ${e.message}`);
      });
  }, [model.code, model.name, onDone]);

  const healthy = result?.healthy ?? false;

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 520 }}>
        <div className="modal-header">
          <h2>Testing model</h2>
          <p>Calling the model with a minimal ping prompt.</p>
        </div>
        <div className="modal-body">
          {!result && !error && (
            <p className="muted" style={{ margin: 0, fontSize: 13.5 }}>
              ⏳ Đang gọi <code className="mono">{model.provider}/{model.model_id}</code>…
            </p>
          )}
          {error && (
            <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>{error}</p>
          )}
          {result && (
            <div className="test-result-box">
              <span className={`status-toggle ${healthy ? 'is-active' : 'is-error'}`}>
                {healthy ? 'Healthy' : 'Unhealthy'}
              </span>
              <div className="test-result-row">
                <span className="test-result-label">Model:</span>
                <strong className="mono">{model.provider}/{model.model_id}</strong>
                {result.latency_s != null && (
                  <span className="muted mono" style={{ fontSize: 12 }}>
                    · {result.latency_s.toFixed(1)} s
                  </span>
                )}
              </div>
              <div className="test-result-row">
                <span className="test-result-label">Message:</span>
                <p className="test-result-message mono">{result.message}</p>
              </div>
              {healthy && result.output && (
                <div className="test-result-row">
                  <span className="test-result-label">Output:</span>
                  <p className="test-result-message">{result.output}</p>
                </div>
              )}
            </div>
          )}
        </div>
        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose}>
            Close
          </button>
        </div>
      </section>
    </div>
  );
}
