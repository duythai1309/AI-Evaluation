import { useEffect } from 'react';
import { fmtScore } from '../utils/format.js';
import { parseTranscript } from './traceTranscript.js';

const PASS = 0.75;
const ROLE_LABEL = { user: 'User', assistant: 'Assistant', system: 'System', tool: 'Tool' };

// `verdict` là kết luận đã tính theo thang của báo cáo (Đạt/Không đạt/Ưu tiên).
// Không truyền thì giữ nguyên nhãn thô từ engine — trang Online Eval dùng đường đó.
export default function OfflineTraceDetail({ row, onClose, showGolden = true, verdict = null, verdictLabel = null }) {
  useEffect(() => {
    const handleKey = (event) => event.key === 'Escape' && onClose();
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [onClose]);

  const inputParsed = parseTranscript(row.input);
  const criteria = Object.entries(row.criteria_scores ?? {});
  const judgeError = row.judge == null && /^judge (lỗi|không|trả)/i.test(String(row.reason ?? ''));
  const errored = row.verdict === 'error' || row.score == null;
  const criterionReason = (key) => row.criteria_reasons?.[key] || (criteria.length === 1 ? row.reason : null);

  return (
    <div className="modal-backdrop" role="presentation" onClick={(event) => event.target === event.currentTarget && onClose()}>
      <section aria-modal="true" aria-labelledby="offline-trace-title" className="prototype-modal offline-trace-modal trace-studio" role="dialog">
        <header className="modal-header offline-trace-header">
          <div>
            <p className="trace-detail-kicker">{showGolden ? 'OFFLINE' : 'ONLINE'} EVAL · TRACE STUDIO</p>
            <h2 id="offline-trace-title">Trace #{row.index + 1}</h2>
            <p className="trace-detail-id">{row.row_id || `row-${row.index + 1}`}</p>
          </div>
          <span
            className={`status-toggle ${
              errored ? '' : (verdict ?? row.verdict) === 'pass' ? 'is-active' : 'is-error'
            }`}
          >
            {verdictLabel ?? (errored ? 'lỗi' : row.verdict)}
          </span>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>×</button>
        </header>

        <div className="modal-body trace-detail-body">
          <div className={`trace-score-strip ${showGolden ? '' : 'without-golden'}`}>
            {showGolden && <Score label="Golden" value={row.golden} note="token-F1" />}
            <Score label="Judge" value={row.judge} fallback={judgeError ? '⚠' : '—'} note="LLM-as-judge" />
            <Score label="Overall score" value={row.score} note={`pass threshold ${PASS}`} />
          </div>
          {judgeError && <p className="trace-judge-warning">Judge không chấm được trace này — điểm tổng hiện có không phản ánh đầy đủ chất lượng nội dung.</p>}

          <div className="trace-detail-grid">
            <section className="trace-detail-pane">
              <p className="trace-section-title">Hội thoại</p>
              <div className="trace-transcript">
                <Transcript parsed={inputParsed} empty="Không có input" />
                <Message role="Assistant" tone="assistant" value={row.output} empty="Không có output" />
                {row.expected && <Message role="Expected" tone="expected" value={row.expected} />}
                {/* Nguyên văn để cuối: nó là thứ để đối chiếu khi nghi ngờ, không
                    phải thứ đọc trước — chen vào giữa là đứt mạch hội thoại. */}
                {inputParsed.kind === 'chat' && (
                  <details className="trace-collapse">
                    <summary>Xem nguyên văn JSON <span>{inputParsed.raw.length} ký tự</span></summary>
                    <pre>{inputParsed.raw}</pre>
                  </details>
                )}
              </div>
            </section>

            <section className="trace-detail-pane">
              <p className="trace-section-title">Đánh giá theo tiêu chí <span>{criteria.length}</span></p>
              <div className="trace-criteria-list">
                {criteria.map(([key, value]) => {
                  const passed = Number(value) >= PASS;
                  return (
                    <article className={`trace-criterion ${passed ? 'is-pass' : 'is-fail'}`} key={key} style={{ '--criterion-score': `${Math.max(0, Math.min(100, Number(value) * 100))}%` }}>
                      <div className="trace-criterion-head">
                        <div><strong>{key}</strong><code>{key}</code></div>
                        <span>{fmtScore(value)}</span>
                      </div>
                      {criterionReason(key) && <div className="trace-criterion-reason"><b>Reasoning</b>{criterionReason(key)}</div>}
                    </article>
                  );
                })}
                {criteria.length === 0 && row.reason && <article className="trace-criterion is-neutral"><div className="trace-criterion-reason"><b>Reasoning tổng hợp</b>{row.reason}</div></article>}
                {criteria.length === 0 && !row.reason && <p className="muted">Run không trả về reasoning cho trace này.</p>}
              </div>
            </section>
          </div>
        </div>
      </section>
    </div>
  );
}

function Score({ label, value, fallback = '—', note }) {
  const pct = value == null ? 0 : Math.max(0, Math.min(100, Number(value) * 100));
  return <div className="trace-score-card"><span>{label}</span><strong style={{ '--score-angle': `${pct * 3.6}deg` }}>{value != null ? fmtScore(value) : fallback}</strong><small>{note}</small></div>;
}

function Message({ role, tone, value, empty }) {
  return <article className={`trace-message trace-message-${tone}`}><span><i>{role.slice(0, 1)}</i>{role}</span><div>{value || <i>{empty}</i>}</div></article>;
}

/**
 * Input của trace: trace offline là câu hỏi text thuần (hiện y như cũ), còn trace
 * Langfuse là JSON lồng nhiều tầng — bóc ra thành các lượt chat. Phần không phải
 * hội thoại (system prompt, context phiên) thu gọn lại chứ KHÔNG xoá, và luôn có
 * lối xem nguyên văn để đối chiếu khi nghi ngờ.
 */
function Transcript({ parsed, empty }) {
  if (parsed.kind === 'text') {
    return <Message role="User" tone="user" value={parsed.text} empty={empty} />;
  }

  return (
    <>
      {parsed.systemPrompt && (
        <details className="trace-collapse">
          <summary>System Prompt <span>{parsed.systemPrompt.length} ký tự</span></summary>
          <pre>{parsed.systemPrompt}</pre>
        </details>
      )}
      {parsed.context.length > 0 && (
        <div className="trace-context-chips">
          {parsed.context.map(([key, val]) => (
            <span key={key}><b>{key}</b>{val}</span>
          ))}
        </div>
      )}
      {parsed.turns.map((turn, i) => {
        const label = ROLE_LABEL[turn.role] || turn.role;
        const tone = turn.role === 'assistant' ? 'assistant' : 'user';
        // eslint-disable-next-line react/no-array-index-key
        return <Message key={`${turn.role}-${i}`} role={label} tone={tone} value={turn.text} />;
      })}
    </>
  );
}
