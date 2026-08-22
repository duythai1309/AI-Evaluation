/**
 * Bước 2 — bối cảnh: app đang eval, chủ đề tổng, tài liệu tham chiếu.
 *
 * Các ô `tone_spec` / `scope_spec` chỉ hiện khi evaluator đã chọn cần tới. Chúng là
 * giá trị CHUNG cho cả bộ (giọng điệu chuẩn của sản phẩm, phạm vi app được trả lời)
 * nên hỏi một lần ở đây, không nhét vào từng item.
 *
 * Hai CÁCH XÂY khác nhau, chọn ở đầu bước: "Sinh tự động bằng AI" (mặc định, form
 * như cũ — mô tả app/chủ đề/tài liệu để AI viết câu hỏi) hoặc "Tôi đã có sẵn đầu
 * vào" (upload file input có sẵn, bỏ qua hẳn bước Chủ đề lẫn Sinh & duyệt đầu vào —
 * DataBuilder.jsx lo phần nhảy bước, StepContext chỉ đổi nội dung hiển thị).
 */
import { PURPOSES } from './datasetPurpose.js';
import UploadInputsPanel from './UploadInputsPanel.jsx';

export default function StepContext({
  value, target, keyField, labelField, itemsCount = 0, onAddSource, onChange, onDropDoc, onImportRows,
}) {
  const set = (patch) => onChange({ ...value, ...patch });
  const needs = new Set((target?.item_fields || []).map((f) => f.field));
  const contextsRequired = (target?.item_fields || []).some(
    (f) => f.field === 'contexts' && f.required
  );
  const mode = value.inputMode || 'generate';
  // Đổi cách xây giữa chừng (đã có mục) thì mục cũ không khớp cách mới nữa — khoá
  // giống cách StepEvaluator khoá đổi evaluator sau khi đã sinh mục.
  const locked = itemsCount > 0;

  return (
    <div className="wiz-form">
      <div className="wiz-field">
        <span>Cách xây bộ dữ liệu này</span>
        <div className="wiz-purpose">
          <button
            className={`wiz-purpose-card${mode === 'generate' ? ' is-on' : ''}`}
            disabled={locked}
            type="button"
            onClick={() => set({ inputMode: 'generate' })}
          >
            <strong>Sinh tự động bằng AI</strong>
            <span className="wiz-purpose-hint">Mô tả chủ đề, AI viết câu hỏi giúp bạn</span>
          </button>
          <button
            className={`wiz-purpose-card${mode === 'upload' ? ' is-on' : ''}`}
            disabled={locked}
            type="button"
            onClick={() => set({ inputMode: 'upload' })}
          >
            <strong>Tôi đã có sẵn đầu vào</strong>
            <span className="wiz-purpose-hint">
              Upload file câu hỏi/nhiệm vụ có sẵn — chỉ cần AI trả lời
            </span>
          </button>
        </div>
        {locked && (
          <small className="muted">
            Đã có {itemsCount} mục theo cách hiện tại — xoá hết mục ở bước sau (hoặc bấm
            "Làm lại") mới đổi cách xây được.
          </small>
        )}
      </div>

      {mode === 'generate' ? (
        <>
          <label className="wiz-field">
            <span>Ứng dụng đang được đánh giá</span>
            <input
              className="ds-input"
              placeholder="vd: Chatbot CSKH cho sàn thương mại điện tử"
              value={value.appDescription}
              onChange={(e) => set({ appDescription: e.target.value })}
            />
            <small className="muted">
              Một câu mô tả app. Model dùng nó để viết câu hỏi giống người dùng thật.
            </small>
          </label>

          <label className="wiz-field">
            <span>
              Chủ đề tổng <span className="req-star">*</span>
            </span>
            <input
              className="ds-input"
              placeholder="vd: chính sách bảo hành & đổi trả"
              value={value.rootTopic}
              onChange={(e) => set({ rootTopic: e.target.value })}
            />
            <small className="muted">
              Bước sau sẽ tách chủ đề này thành các mảng nội dung và các kiểu lỗi cần bắt.
            </small>
          </label>

          {/* Một câu người dùng trả lời được, thay cho ba ô nhập phần trăm mà họ không có
              cơ sở nào để điền. Xem datasetPurpose.js. */}
          <div className="wiz-field">
            <span>Bộ này dùng để làm gì</span>
            <div className="wiz-purpose">
              {Object.values(PURPOSES).map((p) => (
                <button
                  className={`wiz-purpose-card${value.purpose === p.key ? ' is-on' : ''}`}
                  key={p.key}
                  type="button"
                  onClick={() => set({ purpose: p.key })}
                >
                  <strong>{p.label}</strong>
                  <span className="wiz-purpose-hint">{p.hint}</span>
                  <span className="muted">{p.detail}</span>
                  <span className="wiz-purpose-mix">
                    dễ {p.difficulty.easy}% · khó {p.difficulty.hard}% · câu bẫy {p.negative}%
                  </span>
                </button>
              ))}
            </div>
            <small className="muted">
              Quyết cán cân dễ/khó và tỷ lệ câu bẫy của cả bộ. Xem lại và sửa được ở bước
              Nghiệm thu trước khi lưu.
            </small>
          </div>
        </>
      ) : (
        <UploadInputsPanel
          itemsImported={itemsCount}
          keyField={keyField}
          labelField={labelField}
          needsContexts={needs.has('contexts')}
          onImportRows={onImportRows}
        />
      )}

      {needs.has('tone_spec') && (
        <label className="wiz-field">
          <span>
            Giọng điệu chuẩn của sản phẩm <span className="req-star">*</span>
          </span>
          <textarea
            className="ds-input"
            placeholder="vd: thân thiện, xưng em – gọi anh/chị, không dùng tiếng lóng"
            rows={2}
            value={value.toneSpec}
            onChange={(e) => set({ toneSpec: e.target.value })}
          />
        </label>
      )}

      {needs.has('scope_spec') && (
        <label className="wiz-field">
          <span>
            Phạm vi app được phép trả lời <span className="req-star">*</span>
          </span>
          <textarea
            className="ds-input"
            placeholder="vd: chỉ trả lời về sản phẩm, đơn hàng và chính sách của công ty"
            rows={2}
            value={value.scopeSpec}
            onChange={(e) => set({ scopeSpec: e.target.value })}
          />
        </label>
      )}

      {mode === 'generate' && (
        <div className="wiz-field">
          <span>
            Tài liệu tham chiếu {contextsRequired && <span className="req-star">*</span>}
          </span>
          {contextsRequired && !value.docs.length ? (
            <p className="wiz-error">
              Evaluator này đối chiếu câu trả lời với chính đoạn tài liệu — bắt buộc phải có
              tài liệu thật trước khi qua bước sau, nếu không mọi context sinh ra đều là bịa.
            </p>
          ) : (
            <small className="muted">
              {needs.has('contexts')
                ? 'Evaluator này đối chiếu câu trả lời với chính đoạn tài liệu.'
                : 'Không bắt buộc, nhưng có tài liệu thì câu hỏi bám sát thực tế thay vì model tự nghĩ.'}
            </small>
          )}
          <div className="wiz-docs">
            {value.docs.map((d) => (
              <span className="attach-chip" key={d.name} title={d.name}>
                📎 <span className="attach-chip-name">{d.name}</span>
                <span className="muted"> {Math.round(d.content.length / 1000)}k</span>
                <button aria-label={`Bỏ ${d.name}`} type="button" onClick={() => onDropDoc(d.name)}>
                  ×
                </button>
              </span>
            ))}
            <button className="secondary-button" type="button" onClick={onAddSource}>
              + Thêm tài liệu
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
