import { useState } from 'react';

// Card "Quick brief" — bộ câu hỏi AI trả về kèm lựa chọn bấm được (block ```questions```).
// Dùng chung cho các trang builder chat (Evaluators Builder, Data Builder).
export default function QuickBrief({ brief, done, disabled, onSubmit }) {
  const [answers, setAnswers] = useState({}); // id -> string | string[]
  const questions = Array.isArray(brief?.questions) ? brief.questions : [];

  const pick = (q, opt) =>
    setAnswers((prev) => {
      if (q.multi) {
        const cur = new Set(Array.isArray(prev[q.id]) ? prev[q.id] : []);
        if (cur.has(opt)) cur.delete(opt);
        else cur.add(opt);
        return { ...prev, [q.id]: [...cur] };
      }
      return { ...prev, [q.id]: prev[q.id] === opt ? undefined : opt };
    });

  const valueOf = (q) => {
    const v = answers[q.id];
    return Array.isArray(v) ? v.join(', ') : (v ?? '').trim();
  };
  const hasAnswer = questions.some((q) => valueOf(q));

  function submit() {
    const lines = questions
      .map((q) => (valueOf(q) ? `- ${q.label}: ${valueOf(q)}` : null))
      .filter(Boolean);
    onSubmit(`Trả lời ${brief.title || 'Quick brief'}:\n${lines.join('\n')}`);
  }

  return (
    <div className={`callout brief-card${done ? ' is-done' : ''}`}>
      <div>
        <p className="brief-title">? {brief.title || 'Quick brief'}</p>
        {brief.intro && <p className="brief-intro">{brief.intro}</p>}
      </div>
      {questions.map((q) => (
        <div className="brief-q" key={q.id || q.label}>
          <span className="brief-q-label">{q.label}</span>
          {q.type === 'text' ? (
            <input
              className="ds-input brief-input"
              disabled={done}
              placeholder={q.placeholder || ''}
              type="text"
              value={answers[q.id] ?? ''}
              onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
            />
          ) : (
            <div className="brief-chips">
              {(q.options || []).map((opt) => {
                const picked = q.multi
                  ? Array.isArray(answers[q.id]) && answers[q.id].includes(opt)
                  : answers[q.id] === opt;
                return (
                  <button
                    className={`brief-chip${picked ? ' is-picked' : ''}`}
                    disabled={done}
                    key={opt}
                    type="button"
                    onClick={() => pick(q, opt)}
                  >
                    {opt}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      ))}
      {!done && (
        <div className="brief-actions">
          <span className="muted" style={{ fontSize: 12, marginRight: 'auto', alignSelf: 'center' }}>
            Bỏ qua câu không áp dụng — gửi phần đã chọn.
          </span>
          <button
            className="primary-button"
            disabled={!hasAnswer || disabled}
            type="button"
            onClick={submit}
          >
            ↗ Gửi lựa chọn
          </button>
        </div>
      )}
    </div>
  );
}
