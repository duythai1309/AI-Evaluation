import { useEffect, useRef, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';

// Modal "Testing endpoint" — tự chạy test khi mở, hiện Healthy/Unhealthy + status + message.
export default function TestEndpointModal({ connector, onClose, onDone }) {
  const [result, setResult] = useState(null); // response của POST .../test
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
      .testConnector(connector.id)
      .then((r) => {
        setResult(r);
        if (r.healthy) {
          toast.success(`Test endpoint "${connector.name}" hoàn tất — Healthy`);
        } else {
          toast.error(`Test endpoint "${connector.name}" hoàn tất — Unhealthy`);
        }
        onDone?.();
      })
      .catch((e) => {
        setError(e.message);
        toast.error(`Không test được endpoint: ${e.message}`);
      });
  }, [connector.id, connector.name, onDone]);

  const healthy = result?.healthy ?? false;
  const statusText =
    result?.response?.status_code != null
      ? `${result.response.status_code} ${result.response.status_code === 200 ? 'OK' : ''}`.trim()
      : '—';

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal" role="dialog" style={{ maxWidth: 520 }}>
        <div className="modal-header">
          <h2>Testing endpoint</h2>
          <p>Calling the endpoint with a minimal readiness payload.</p>
        </div>
        <div className="modal-body">
          {!result && !error && (
            <p className="muted" style={{ margin: 0, fontSize: 13.5 }}>
              ⏳ Đang gọi <code className="mono">{connector.endpoint}</code>…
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
                <span className="test-result-label">Status:</span>
                <strong className="mono">{statusText}</strong>
                {result.latency_ms != null && (
                  <span className="muted mono" style={{ fontSize: 12 }}>
                    · {(result.latency_ms / 1000).toFixed(1)} s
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
