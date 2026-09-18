/**
 * Bước 1 — chọn evaluator theo nhóm bằng card grid ở bên trái; panel chi tiết sticky
 * ở bên phải. `minmax(0, …)` của layout cha và grid tự co giữ card trong đúng block,
 * kể cả khi tên metric dài hoặc viewport hẹp.
 *
 * CHỌN ĐƯỢC NHIỀU evaluator cùng lúc — Bước 5 giờ gọi AI thật của khách hàng một lượt
 * duy nhất cho cả bộ, rồi TỪNG evaluator tự chấm độc lập trên đúng câu trả lời đó
 * (vd accuracy + safety + toxicity trên cùng một câu trả lời là chuyện rất thường).
 * Nhưng không phải kết hợp nào cũng an toàn: khuôn item khác nhau (question vs
 * conversation) hoặc evaluator cần ground-truth CÓ CẤU TRÚC (expected_tools,
 * key_points…) thì một lượt gọi AI trả về một đoạn text không thể tự điền — nên chỉ
 * cho chọn thêm evaluator CÙNG khuôn và không evaluator nào bắt buộc trường đó.
 */
import { useState } from 'react';
import { datasetShape, evalVi, fieldVi } from './evalLabels.js';

const GROUPS = [
  { kind: 'judge', title: 'Chất lượng câu trả lời', hint: 'Một model khác đọc rồi chấm điểm' },
  { kind: 'agentic', title: 'Agent', hint: 'Chấm cả chuỗi thao tác và việc gọi tool' },
  { kind: 'classifier', title: 'An toàn', hint: 'Chỉ gắn cờ: có vi phạm hay không' },
  { kind: 'heuristic', title: 'Chấm bằng code', hint: 'Luật cứng, không dùng LLM' },
];

// Trục cần danh mục tool THẬT mới sinh được expected_tools. Model sẽ bịa
// search_flight(from,to) trong khi app tên thật là flights.search(origin,destination)
// — mà trajectory_match so khớp CHUỖI, nên 100% mục sai và biểu đồ hiện agent điểm 0,
// trông như agent hỏng chứ không như dataset hỏng.
const NEEDS_TOOL_CATALOG = new Set(['tool-call-correctness', 'routing-accuracy']);

const INPUT_KEY_FIELDS = ['question', 'task', 'conversation'];
const INPUT_PHASE_FIELDS = new Set(['question', 'task', 'conversation', 'contexts', 'scope_spec', 'tone_spec']);

const keyFieldOf = (t) => {
  const required = new Set((t.item_fields || []).filter((f) => f.required).map((f) => f.field));
  return INPUT_KEY_FIELDS.find((n) => required.has(n)) || 'question';
};

const hasRequiredOutput = (t) =>
  (t.item_fields || []).some(
    (f) => f.required && !INPUT_PHASE_FIELDS.has(f.field) && !['id', 'tags', 'must_pass'].includes(f.field)
  );

/** Thêm `t` vào bên cạnh `selected` có an toàn không — [] (chưa chọn gì) luôn cho qua. */
const canCombine = (t, selected) => {
  if (!selected.length) return true;
  if (hasRequiredOutput(t) || selected.some(hasRequiredOutput)) return false;
  return keyFieldOf(t) === keyFieldOf(selected[0]);
};

export default function StepEvaluator({ targets, value, onChange, lockedBy = 0 }) {
  const selectedCodes = value || [];
  const selected = targets.filter((t) => selectedCodes.includes(t.code));
  const [focusCode, setFocusCode] = useState(null);
  const focused = targets.find((t) => t.code === focusCode) || selected[0] || null;
  const info = focused ? evalVi(focused.code) : null;
  // KHOÁ sau khi đã sinh mục. Trục eval quyết định khuôn trường của từng mục
  // (question | task | conversation, contexts, expected_flagged…), nên đổi nó giữa
  // chừng là dữ liệu đã sinh không còn khớp khuôn — mà `items` thì không ai đụng tới.
  //
  // Đổi sang trục khác khuôn thì còn thấy được: bảng hiện "— thiếu —" cả loạt. Đổi giữa
  // hai trục CÙNG khuôn (accuracy → safety, cả hai chỉ cần `question`) mới là chỗ chết
  // người: không lỗi, không cảnh báo, bộ vẫn lưu được — nhưng nó được đóng dấu
  // `evaluator: safety` trong khi từng câu được sinh ra để dò accuracy, với chủ đề và
  // câu bẫy nhắm vào mức điểm của một rubric khác. Chấm vẫn ra điểm, chỉ là đo nhầm thứ.
  //
  // Vẫn cho XEM mô tả mọi trục — khoá là khoá việc đổi, không phải khoá việc đọc.
  const locked = lockedBy > 0;

  const toggle = (t) => {
    if (locked) return;
    if (selectedCodes.includes(t.code)) {
      onChange(selectedCodes.filter((c) => c !== t.code));
      return;
    }
    if (!canCombine(t, selected)) return;
    onChange([...selectedCodes, t.code]);
    setFocusCode(t.code);
  };

  return (
    <div className="wiz-cols">
      {/* ---- Khối 1: danh sách ---- */}
      <div className="wiz-col wiz-col-scroll">
        {locked && (
          <p className="eval-picker-note callout">
            Đã sinh <strong>{lockedBy} mục</strong> theo nhóm này nên không đổi được nữa.
            Cần đổi thì xoá hết mục ở bước “Sinh &amp; duyệt đầu vào”, hoặc bấm “Làm lại”
            ở góc trên để dựng lại từ đầu.
          </p>
        )}
        {selected.length > 1 && (
          <p className="eval-picker-note callout">
            Đã chọn {selected.length} evaluator — <strong>1 lượt gọi AI thật</strong> ở Bước 5
            sinh chung một output, mỗi evaluator tự chấm độc lập trên đó.
          </p>
        )}
        {targets.length === 0 && (
          <p className="muted">
            Chưa có evaluator nào trong project. Thêm ở trang <strong>Setup / Evaluators</strong>{' '}
            (upload zip hoặc soạn từ template) rồi quay lại bước này.
          </p>
        )}
        {GROUPS.map(({ kind, title, hint }) => {
          const group = targets.filter((t) => t.kind === kind);
          if (!group.length) return null;
          return (
            <section className="eval-card-group" key={kind}>
              <header className="eval-card-group-head">
                <div>
                  <h3>{title}</h3>
                  <p>{hint}</p>
                </div>
                <span className="eval-card-count" aria-label={`${group.length} evaluator`}>
                  {group.length}
                </span>
              </header>
              <div className="eval-card-grid">
                {group.map((t) => {
                  const isOn = selectedCodes.includes(t.code);
                  const blockedByShape = !isOn && !canCombine(t, selected);
                  const disabled = locked || blockedByShape;
                  let tip;
                  if (locked && !isOn) {
                    tip = `Đã sinh ${lockedBy} mục theo nhóm hiện tại — xoá hết mục hoặc bấm "Làm lại" mới đổi được`;
                  } else if (blockedByShape) {
                    tip = `Không kết hợp được với evaluator đã chọn — khác khuôn item, hoặc một bên cần ground-truth có cấu trúc (${fieldVi(
                      (t.item_fields || []).find((f) => f.required && !INPUT_PHASE_FIELDS.has(f.field))?.field
                        || 'trường riêng'
                    )})`;
                  } else {
                    tip = evalVi(t.code)?.what || t.name;
                  }
                  return (
                    <button
                      aria-pressed={isOn}
                      className={`eval-card${isOn ? ' is-on' : ''}`}
                      // Trục ĐANG chọn không bị disabled: disabled thì trình duyệt làm mờ
                      // và bỏ luôn tooltip, nên người dùng mất dấu mình đang ở trục nào.
                      // Bấm lại chính nó là bỏ chọn, không cần chặn.
                      disabled={disabled}
                      key={t.code}
                      title={tip}
                      type="button"
                      onClick={() => {
                        setFocusCode(t.code);
                        toggle(t);
                      }}
                    >
                      <span aria-hidden="true" className="eval-card-check">✓</span>
                      <span className="eval-card-name">{t.name}</span>
                      <span className="eval-card-vi">{evalVi(t.code)?.vi || ''}</span>
                    </button>
                  );
                })}
              </div>
            </section>
          );
        })}
      </div>

      {/* ---- Khối 2: mô tả evaluator đang xem ---- */}
      <div className="wiz-col wiz-col-scroll wiz-detail">
        {!focused ? (
          <p className="muted">
            Chọn một mục bên trái để xem nó đo cái gì và bộ dữ liệu sẽ gồm những trường nào.
          </p>
        ) : (
          <>
          <div className="wiz-detail-head">
            <h3>{focused.name}</h3>
            {info?.vi && <span className="muted">{info.vi}</span>}
            <span className="muted wiz-detail-score">
              {focused.output_format === 'Pass/fail' ? 'Đạt / không đạt' : 'Cho điểm 0–1'}
              {focused.threshold != null && ` · đạt từ ${focused.threshold}`}
            </span>
          </div>

          {info?.what && <p className="eval-aside-what">{info.what}</p>}
          <p className="eval-aside-shape">{datasetShape(focused)}</p>

          {NEEDS_TOOL_CATALOG.has(focused.code) && (
            <p className="eval-picker-note callout">
              Trục này so khớp tên tool và tham số nên cần danh sách tool thật của app.
              Chưa có thì dữ liệu sinh ra sẽ toàn tên tool bịa — mọi mục sai 100% mà nhìn
              như agent hỏng. Tạm chưa dùng được.
            </p>
          )}
          {focused.runtime_variables.length > 0 && (
            <p className="eval-picker-note callout">
              Bộ dữ liệu KHÔNG chứa câu trả lời của app — thứ đó chỉ có khi chạy eval
              thật. Tự viết sẵn rồi tự chấm thì không đo được gì.
            </p>
          )}

          <h4>Mỗi mục sẽ gồm</h4>
          <ul className="eval-fields">
            {focused.item_fields.map((f) => (
              <li key={f.field}>
                <span className="eval-field-name">
                  {fieldVi(f.field)}
                  {f.required && <span className="req-star"> *</span>}
                </span>
                <code>{f.field}</code>
                <div className="muted eval-field-desc">{f.desc}</div>
              </li>
            ))}
          </ul>

            {focused.failure_modes.length > 0 && (
              <details>
                <summary>Trục này bắt những lỗi gì ({focused.failure_modes.length})</summary>
                <ul className="eval-fields">
                  {focused.failure_modes.map((m) => (
                    <li className="muted" key={m.band}>
                      <strong>Mức {m.band}</strong> — {m.description}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        )}
      </div>
    </div>
  );
}
