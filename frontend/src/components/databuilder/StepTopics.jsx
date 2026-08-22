/**
 * Bước 3 — chủ đề con + số câu mỗi chủ đề.
 *
 * Hai trục, cố ý tách bạch:
 *   NỘI DUNG  — các mảng kiến thức cần phủ (mồi từ `criteria` của evaluator)
 *   KIỂU LỖI  — các cách app có thể sai (mồi từ các mức điểm thấp của rubric)
 * Bộ chỉ phủ nội dung thì model nào cũng qua và điểm số không phân biệt được gì —
 * đúng cảnh bộ 41 câu trước: 0 câu negative trên 41.
 */
const COLUMNS = [
  {
    axis: 'content',
    title: 'Mảng nội dung',
    hint: 'App phải trả lời đúng về những gì',
  },
  {
    axis: 'failure',
    title: 'Kiểu lỗi cần bắt',
    hint: 'App có thể sai theo những cách nào',
  },
];

export default function StepTopics({
  topics, busy, elapsed = 0, targetTotal = 80,
  onChange, onSuggest, onRegenerate, onAdd, onTarget, onRedistribute, onSplit,
  traps = [], onTrapCount,
}) {
  const on = topics.filter((t) => t.selected);
  const contentOn = on.filter((t) => t.axis !== 'failure');

  // Tổng câu bẫy THẬT của 1 kiểu lỗi — cộng từng ô (mảng nội dung × kiểu lỗi này),
  // không phải số catalog nhân suông với số mảng, vì từng ô chỉnh lệch nhau được.
  const trapTotal = (t) =>
    contentOn.reduce((s, c) => {
      const cell = traps.find((tt) => tt.name === `${c.name}__${t.name}`);
      return s + (cell?.count ?? t.count ?? 0);
    }, 0);

  // Số "thật" của 1 chủ đề: kiểu lỗi có ô con thì lấy tổng ô con (trapTotal), không thì
  // lấy count của chính nó — nếu vẫn đọc t.count cho cả trục kiểu lỗi thì tổng cả bộ ở
  // trên không nhích theo khi sửa số ở từng ô con, số hiện ra sẽ nói dối.
  const effectiveCount = (t) => (t.axis === 'failure' && contentOn.length > 0 ? trapTotal(t) : t.count || 0);
  const total = on.reduce((s, t) => s + effectiveCount(t), 0);
  const byAxis = (axis) => on.filter((t) => t.axis === axis).reduce((s, t) => s + effectiveCount(t), 0);
  const failure = byAxis('failure');

  const patch = (name, next) =>
    onChange(topics.map((t) => (t.name === name ? { ...t, ...next } : t)));

  return (
    <div className="wiz-topics">
      <div className="wiz-topics-bar">
        <label className="wiz-target">
          <span>Bộ này cần</span>
          <input
            aria-label="Tổng số câu của bộ"
            className="ds-input"
            max="1000"
            min="1"
            type="number"
            value={targetTotal}
            onChange={(e) => onTarget(Math.max(1, Number(e.target.value) || 0))}
          />
          <span>câu</span>
        </label>
        <button className="secondary-button" disabled={busy} type="button" onClick={onSuggest}>
          {busy ? `Đang nghĩ… ${elapsed}s` : topics.length ? '↻ Gợi ý thêm' : '✨ Gợi ý chủ đề'}
        </button>
        {topics.length > 0 && (
          <>
            <button
              className="secondary-button danger"
              disabled={busy}
              type="button"
              onClick={onRegenerate}
            >
              ↻ Sinh lại toàn bộ
            </button>
            <button className="secondary-button" disabled={busy} type="button" onClick={onRedistribute}>
              ⇄ Chia đều {targetTotal} câu
            </button>
          </>
        )}
        <span className="muted" style={{ marginLeft: 'auto', textAlign: 'right' }}>
          {busy ? (
            // Nói rõ đang chờ gì và bao lâu là bình thường — 12 giây im lặng thì người
            // dùng tưởng treo và bấm lại, tốn thêm một lượt gọi nữa.
            'Model đang nghĩ chủ đề con — thường mất 10–20 giây.'
          ) : (
            <>
              {on.length} chủ đề · <strong>{total}</strong> câu
              {total !== targetTotal && topics.length > 0 && (
                <span style={{ color: 'var(--warning-fg)' }}> (lệch {total - targetTotal > 0 ? '+' : ''}{total - targetTotal})</span>
              )}
              {/* Tỷ lệ câu bẫy hiện thành số để tự thấy mà chỉnh. Bộ toàn câu thuận thì
                  model nào cũng qua; toàn câu bẫy thì điểm thấp đều, cũng không phân
                  biệt được gì. Không có con số "đúng" nên không tự đặt ngưỡng. */}
              {total > 0 && (
                <>
                  <br />
                  <span style={{ fontSize: 12 }}>
                    {Math.round((failure / total) * 100)}% là câu nhắm vào lỗi
                  </span>
                </>
              )}
            </>
          )}
        </span>
      </div>

      <div className="wiz-topics-cols">
        {COLUMNS.map(({ axis, title, hint }) => {
          const list = topics.filter((t) => t.axis === axis);
          return (
            <section className="wiz-topics-col" key={axis}>
              <h3 className="wiz-group-head">
                {title} <span className="muted">· {hint}</span>
              </h3>

              {list.length === 0 && (
                <p className="muted" style={{ fontSize: 13 }}>
                  Chưa có — bấm “Gợi ý chủ đề”, hoặc tự thêm bên dưới.
                </p>
              )}

              {list.map((t) => (
                <div key={t.name}>
                  <div
                    className={`wiz-topic${t.selected ? ' is-on' : ''}${t.parent ? ' is-child' : ''}`}
                  >
                    <label className="wiz-topic-main">
                      <input
                        checked={t.selected}
                        type="checkbox"
                        onChange={(e) => patch(t.name, { selected: e.target.checked })}
                      />
                      <span>
                        <strong>{t.label}</strong>
                        {t.why && <span className="muted wiz-topic-why">{t.why}</span>}
                      </span>
                    </label>
                    {/* Chia nhỏ chủ đề rộng TRƯỚC khi sinh: chủ đề rộng thì model quẩn
                        quanh vài ý dễ nhất rồi lặp, phát hiện ở bước nghiệm thu thì đã
                        trả tiền sinh cả bộ rồi. */}
                    {!t.parent && (
                      <button
                        className="wiz-topic-split"
                        disabled={busy}
                        title={`Tách "${t.label}" thành các chủ đề con hẹp hơn`}
                        type="button"
                        onClick={() => onSplit(t)}
                      >
                        ⑂ chủ đề con
                      </button>
                    )}
                    {/* Kiểu lỗi có mảng nội dung để chia thì số ở đây không còn nhập tay
                        được nữa — chỉ CỘNG lại từ các ô con bên dưới, tránh 2 nguồn sự
                        thật lệch nhau (số gõ ở đây vs số cộng dồn từ dưới lên, như lúc
                        nãy: gõ "2" mà thực tế sinh ra 6 câu). */}
                    {axis === 'failure' && t.selected && contentOn.length > 0 ? (
                      <span className="muted wiz-trap-total">{trapTotal(t)} câu</span>
                    ) : (
                      <input
                        aria-label={`Số câu cho ${t.label}`}
                        className="ds-input wiz-topic-count"
                        disabled={!t.selected}
                        min="0"
                        type="number"
                        value={t.count}
                        onChange={(e) =>
                          patch(t.name, { count: Math.max(0, Number(e.target.value) || 0) })
                        }
                      />
                    )}
                  </div>
                  {axis === 'failure' && t.selected && contentOn.length > 0 && (
                    <div className="wiz-trap-grid">
                      {contentOn.map((c) => {
                        const cellName = `${c.name}__${t.name}`;
                        const cell = traps.find((tt) => tt.name === cellName);
                        return (
                          <label className="wiz-trap-cell" key={cellName}>
                            <span className="muted">{c.label}</span>
                            <input
                              aria-label={`Số câu bẫy "${t.label}" cho "${c.label}"`}
                              className="ds-input wiz-topic-count"
                              min="0"
                              type="number"
                              value={cell?.count ?? t.count ?? 0}
                              onChange={(e) =>
                                onTrapCount?.(cellName, Math.max(0, Number(e.target.value) || 0))
                              }
                            />
                          </label>
                        );
                      })}
                    </div>
                  )}
                </div>
              ))}

              <button
                className="wiz-topic-add"
                type="button"
                onClick={() => {
                  const label = window.prompt(
                    axis === 'content' ? 'Tên mảng nội dung:' : 'Mô tả kiểu lỗi:'
                  );
                  if (label?.trim()) onAdd(axis, label.trim());
                }}
              >
                + Tự thêm
              </button>
            </section>
          );
        })}
      </div>
    </div>
  );
}
