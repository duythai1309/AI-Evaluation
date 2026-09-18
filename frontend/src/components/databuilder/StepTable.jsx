/**
 * Bảng dữ liệu dùng CHUNG cho bước Sinh đầu vào và bước Sinh đáp án.
 *
 * Theo đúng luồng Kiln: một bảng duy nhất xuyên suốt, cột Đầu vào | Đáp án | Trạng
 * thái, các dòng gom theo chủ đề. Cột đáp án hiện ngay từ bước 2 với ô "Chưa sinh" —
 * người dùng thấy trước là còn một bước nữa, thay vì tưởng xong rồi.
 *
 * Bản trước tôi đổi cột theo pha (bước 4 hiện cột đầu vào, bước 5 hiện cột đáp án).
 * Cách đó giấu mất chuyện đáp án còn thiếu ở đúng lúc người dùng đang quyết xoá câu nào.
 */
import { useState } from 'react';
import { PenIcon } from '../Icons.jsx';
import { fieldVi } from './evalLabels.js';
// Cùng phép chuẩn hoá `slugKey` ở DataBuilder và `_slug_key` ở backend dùng để so nhãn
// chủ đề. Dùng chung một hàm thay vì chép lại — ba bản chuẩn hoá song song thì sớm muộn
// cũng lệch nhau, mà lệch ở đây thì hỏng câm chứ không báo lỗi.
import { normalize } from './verifyQuote.js';
import { labelKind, labelText, parseLabelLines } from './labelValue.js';

const text = (it, field) => {
  const v = it?.[field];
  if (Array.isArray(v)) {
    return v
      .map((x) => (typeof x === 'object' && x ? x.content || x.text || JSON.stringify(x) : x))
      .join(' · ');
  }
  if (typeof v === 'boolean') return v ? 'true' : 'false';
  return v == null ? '' : String(v);
};

const has = (v) => (Array.isArray(v) ? v.length > 0 : typeof v === 'boolean' ? true : !!String(v ?? '').trim());

/** Trạng thái từng dòng — vòng đời giống cột Status của Kiln.
 *
 * `needsOutputs=false` (evaluator không có trường ground-truth bắt buộc, bước Sinh
 * đáp án bị ẩn hẳn) thì KHÔNG được nói "chưa có đáp án" — không có bước nào để đi
 * sinh nó cả, badge đó chỉ còn là dấu vết gây hoang mang.
 */
function rowState(item, outputFields, savedIds, needsOutputs) {
  if (savedIds?.has(item.id)) return { key: 'saved', label: 'Đã lưu' };
  if (!needsOutputs) return { key: 'unsaved', label: 'Chưa lưu' };
  const missing = outputFields.filter((f) => !has(item?.[f.field]));
  if (missing.length === outputFields.length && outputFields.length) {
    return { key: 'none', label: 'Chưa có đáp án' };
  }
  if (missing.some((f) => f.required)) return { key: 'partial', label: 'Thiếu đáp án' };
  return { key: 'unsaved', label: 'Chưa lưu' };
}

export default function StepTable({
  items, outputFields = [], keyField, labelField = null, topics = [], savedIds,
  phase = 'inputs', busy, elapsed = 0, progress, missingOutputs, needsOutputs = true,
  connectors = [], connectorId, onConnector,
  onGenerateInputs, onGenerateOutputs, onRegenerateOutputs, onRemove, onPatch, onCancel, onClearAll,
  onOpenAssistantImport,
}) {
  const isInputs = phase === 'inputs';
  const isOutputs = phase === 'outputs';
  const outCol = outputFields[0]?.field;
  const labelKindVal = labelField ? labelKind(labelField.type) : null;

  // Dòng nào đang mở đầy đủ. Mặc định THU HẾT về một dòng có ba chấm: câu hỏi và đáp án
  // dài vài trăm ký tự, để xuống dòng tự do thì mỗi hàng cao cả gang tay và 80 mục thành
  // một cuộn dài vô tận — không lướt nổi để mà duyệt. Bấm vào hàng thì nở ra.
  const [open, setOpen] = useState(() => new Set());
  // Sửa NGAY tại đây thay vì có riêng một bước Duyệt: bước đó chỉ nói "câu này khả
  // nghi", còn sửa thật thì vẫn phải quay lại đây mà xoá viết lại — dồn về một chỗ.
  //
  // MỘT bút sửa cho CẢ Input lẫn Đáp án chuẩn (nếu ô đó là field kiểu text tự do) —
  // hai ô cùng bật textarea một lúc, `draft` vì vậy là object nhiều field chứ không
  // còn 1 chuỗi. Chỉ đóng khi tiêu điểm rời khỏi CẢ HÀNG (xem onBlur ở <tr>), không
  // đóng ngay khi rời 1 ô — không thì Tab từ Input sang Đáp án chuẩn sẽ tự thoát sửa
  // giữa chừng, mất nội dung ô thứ hai chưa kịp gõ.
  const editableLabel = labelField && labelKindVal === 'text' ? labelField.field : null;
  const [editingId, setEditingId] = useState(null);
  const [draft, setDraft] = useState({});
  const startEdit = (it) => {
    const next = { [keyField]: text(it, keyField) };
    if (editableLabel) next[editableLabel] = labelText(it?.[editableLabel], 'text');
    setDraft(next);
    setEditingId(it.id);
    setOpen((prev) => new Set(prev).add(it.id));
  };
  const commitEdit = () => {
    if (editingId != null) onPatch?.(editingId, draft);
    setEditingId(null);
  };
  const toggle = (id) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  // Gom theo chủ đề, giữ đúng thứ tự chủ đề đã chọn ở bước trước; câu nào model gắn
  // nhãn lệch thì rơi vào nhóm cuối chứ không biến mất khỏi bảng.
  //
  // Khoá so khớp phải CHUẨN HOÁ CẢ HAI PHÍA. Bản trước đặt khoá nhóm bằng `label` có dấu
  // ("Trình tự thực hiện") rồi so với `tags.topic`, vốn mang `name` dạng slug không dấu
  // ("trinh tu thuc hien") do `_canonize_tags` nắn về đúng giá trị trong spec. Hai chuỗi
  // đó không bao giờ bằng nhau, `toLowerCase()` cũng không gỡ được dấu — nên 100% mục
  // rơi vào nhóm "Chưa khớp chủ đề nào" và cả bảng thành một đống không phân loại. Hỏng
  // câm: không lỗi, không cảnh báo, chỉ là cái nhóm mà người dùng cần thì không bao giờ hiện.
  // Chủ đề nội dung với Ô BẪY (tích chéo nội dung × kiểu lỗi, có `parentTopic`) KHÔNG
  // tách block riêng nữa — câu bẫy nằm chung một bảng với chủ đề nội dung của nó, chỉ
  // phân biệt bằng chip "câu bẫy" ở cột Ghi chú (đỡ một hàng tiêu đề không ai đọc, số
  // câu bẫy giờ chỉnh ở bước Chủ đề chứ không phải ở đây).
  const contentTopics = topics.filter((t) => t.selected && t.axis !== 'failure');
  const trapByKey = new Map(
    topics
      .filter((t) => t.selected && t.axis === 'failure' && t.parentTopic)
      .map((t) => [normalize(t.name || t.label), t])
  );
  const groups = new Map(
    contentTopics.map((t) => [normalize(t.name || t.label), { topic: t, list: [] }])
  );
  const other = [];
  items.forEach((it) => {
    const key = normalize(it?.tags?.topic);
    const trap = trapByKey.get(key);
    // Gắn nhãn câu bẫy TRƯỚC khi biết có tìm được group cha hay không — bản trước
    // chỉ gắn `__trap` bên trong nhánh "tìm thấy group", nên câu bẫy có chủ đề cha
    // đã bị đổi tên/xoá/tách lại rơi vào "Chưa khớp chủ đề nào" một cách CÂM: mất
    // luôn cả chip "câu bẫy", trông như câu nội dung bình thường dù nó là câu bẫy.
    const tagged = trap ? { ...it, __trap: trap.label || trap.name } : it;
    // Câu bẫy gắn vào group của CHỦ ĐỀ CHA, không phải group của riêng nó — đây là
    // điểm khác duy nhất so với gom nhóm phẳng trước đây.
    const g = groups.get(trap ? normalize(trap.parentTopic) : key);
    if (g) g.list.push(tagged);
    else other.push(tagged);
  });
  if (other.length) groups.set('__other__', { topic: { label: 'Chưa khớp chủ đề nào' }, list: other });

  const shown = [...groups.values()].filter((g) => g.list.length);
  let seq = 0;

  return (
    <div className="wiz-generate">
      <div className="wiz-topics-bar">
        {isInputs && (
          <button className="primary-button" disabled={busy} type="button" onClick={onGenerateInputs}>
            {busy
              ? `Đang sinh… ${elapsed}s`
              : items.length
                ? '＋ Sinh thêm đầu vào'
                : '▸ Sinh đầu vào'}
          </button>
        )}
        {/* phase khác 'inputs'/'outputs' (vd trang chỉ NHẬP dữ liệu thật, không sinh
            bằng LLM/connector) bỏ qua cả 2 nhánh trên — chỉ còn nút nhập + đếm mục. */}
        {isOutputs && (
          <>
            <label className="wiz-target">
              <span>AI của khách hàng</span>
              <select
                aria-label="Chọn AI của khách hàng để sinh output"
                className="ds-select"
                disabled={busy || !connectors.length}
                style={{ width: 220 }}
                value={connectorId || ''}
                onChange={(e) => onConnector?.(e.target.value)}
              >
                {!connectors.length && <option value="">— chưa có connector —</option>}
                {connectors.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} · {c.status === 'connected' ? 'Healthy' : 'chưa rõ trạng thái'}
                  </option>
                ))}
              </select>
            </label>
            <button
              className={missingOutputs ? 'primary-button' : 'secondary-button'}
              disabled={busy || !items.length || !connectorId || !missingOutputs}
              type="button"
              onClick={onGenerateOutputs}
            >
              {busy
                ? `Đang gọi AI của khách hàng… ${elapsed}s`
                : `▸ Sinh output (${missingOutputs} mục chờ)`}
            </button>
            {/* Nút riêng, LUÔN bấm được (miễn có mục + connector) — khác nút trên chỉ
                chạy mục CHƯA có output, cái này GHI ĐÈ output của mọi mục, kể cả mục
                đã sinh/đã duyệt. Dùng khi app khách hàng đổi câu trả lời sau lúc build. */}
            {onRegenerateOutputs && (
              <button
                className="secondary-button"
                disabled={busy || !items.length || !connectorId}
                title="Gọi lại AI cho TOÀN BỘ mục, kể cả mục đã có output — ghi đè output cũ"
                type="button"
                onClick={onRegenerateOutputs}
              >
                ↻ Sinh lại toàn bộ output
              </button>
            )}
          </>
        )}
        {/* Riêng evaluator agentic: lấy trajectory từ 1 phiên Evalain THẬT đã chat
            xong, thay vì gọi connector sống — thêm hẳn 1 mục mới (task + output +
            expected_tools). Hiện ở CẢ HAI pha (không chỉ pha outputs) — bước Sinh
            & duyệt đầu vào (pha inputs) đang chặn "Tiếp" khi chưa có mục nào
            (missingRequired), nên nếu chỉ đặt ở pha outputs thì người dùng bị kẹt:
            phải bịa 1 mục bằng LLM trước mới đi tiếp được để thấy nút nhập dữ liệu
            thật — ngược hẳn mục đích. */}
        {onOpenAssistantImport && (
          <button
            className="secondary-button"
            disabled={busy}
            title="Lấy 1 cuộc hội thoại thật đã có với Evalain làm 1 mục dataset"
            type="button"
            onClick={onOpenAssistantImport}
          >
            ＋ Nhập từ phiên Evalain
          </button>
        )}
        {busy && (
          <button className="secondary-button" type="button" onClick={onCancel}>
            Huỷ
          </button>
        )}
        {/* Lối thoát khi cả lô bị gắn sai chủ đề (model lệch nhãn từ một phiên cũ, hoặc
            đổi kế hoạch chủ đề giữa chừng) — sửa tay từng dòng không xong vì dữ liệu SAI
            chứ không phải hiển thị sai. Xoá sạch rồi sinh lại là cách duy nhất chắc chắn
            khớp lại đúng kế hoạch hiện tại. */}
        {isInputs && !busy && !!items.length && onClearAll && (
          <button className="secondary-button" type="button" onClick={onClearAll}>
            Xoá tất cả
          </button>
        )}
        <span className="muted" style={{ marginLeft: 'auto' }}>
          {isInputs && progress ? (
            <>
              <strong>{progress.have}</strong>/{progress.target} mục
              {progress.dropped > 0 && ` · bỏ ${progress.dropped} trùng`}
            </>
          ) : topics.length ? (
            `${items.length} mục · ${shown.length} chủ đề`
          ) : (
            `${items.length} mục`
          )}
        </span>
      </div>

      {isInputs && progress && (
        <div className="wiz-bar">
          <div
            style={{
              width: `${Math.min(100, (progress.have / Math.max(1, progress.target)) * 100)}%`,
              background: progress.have >= progress.target ? 'var(--success)' : 'var(--primary)',
            }}
          />
        </div>
      )}

      {items.length === 0 ? (
        <p className="muted wiz-empty empty-intro">
          {isInputs
            ? 'Chưa có mục nào. Bấm “Sinh đầu vào” — hệ thống chia chỉ tiêu theo chủ đề đã chọn rồi sinh từng lô, dừng giữa chừng và chạy tiếp sau được.'
            : 'Chưa có đầu vào nào — quay lại bước trước để sinh đã.'}
        </p>
      ) : (
        <>
          {/* `wiz-hint` chứ KHÔNG phải `wiz-empty`: wiz-empty là style màn trống
              (padding 46px, căn giữa), dùng cho một dòng gợi ý thì thành 92px khoảng
              trắng giữa thanh nút và bảng. */}
          {isInputs && (
            <p className="muted wiz-hint">
              Đọc lại và <strong>xoá câu không ưng ngay ở đây</strong>.{' '}
              {needsOutputs
                ? 'Bước sau mới viết đáp án, nên xoá bây giờ là không tốn gì.'
                : 'Xoá bây giờ là không tốn gì.'}
            </p>
          )}
          <div className="wiz-table-wrap">
            <table className="wiz-table kiln-table">
              <thead>
                <tr>
                  <th style={{ width: 40 }}>#</th>
                  {/* "Input"/"Output" chứ không phải tên trường kỹ thuật (fieldVi) — cột
                      output giờ là câu trả lời THẬT lấy từ connector, không còn là "đáp án
                      chuẩn" do model bịa, gọi vậy dễ gây hiểu nhầm là bộ đã có sẵn ground
                      truth chuẩn xác. */}
                  <th>Input</th>
                  {/* Nhãn ground-truth (expected_flagged/success_criteria/expected_tools) —
                      người soạn test case tự chốt TRƯỚC khi gọi connector, không phải thứ
                      suy ra từ câu trả lời của app nên đứng cạnh Input, không nằm ở Output. */}
                  {labelField && (
                    <th style={{ width: 280 }}>{fieldVi(labelField.field)}</th>
                  )}
                  {/* Pha "inputs" gần như luôn có cột Output trống trơn ("Chưa sinh") vì
                      bước Sinh đáp án hiện bị ẩn với đa số evaluator — dùng chỗ đó ghi chú
                      dòng nào là câu bẫy thay vì để trống một cột vô dụng.

                      Bề rộng KHÁC NHAU theo pha, không còn 530px cố định cho cả hai. Pha
                      inputs cột này chỉ chứa đúng 1 chip ngắn mà 530px đã ngốn nửa bảng:
                      cột Input — thứ người dùng phải đọc để duyệt — chỉ còn ~135px khi
                      bảng có thêm cột nhãn ground-truth. Pha outputs/evalain thì bỏ hẳn
                      width để Input và Output chia đều phần còn lại (table-layout: fixed
                      chia đều cho các cột không khai width). */}
                  <th style={isInputs ? { width: 210 } : undefined}>
                    {isInputs ? 'Ghi chú' : 'Output'}
                  </th>
                  {/* 124px chứ không phải 100: chip "Chưa có đáp án" là white-space:nowrap,
                      100px không chứa nổi nên nó tràn đè sang cột nút sửa/xoá. */}
                  <th style={{ width: 124 }}>Trạng thái</th>
                  <th style={{ width: 80 }} />
                </tr>
              </thead>
              {shown.map(({ topic, list }) => (
                <tbody key={topic.name || topic.label}>
                  {/* Không có chủ đề nào để gom (trang chỉ NHẬP dữ liệu thật, không có
                      khái niệm chủ đề) — bỏ hẳn hàng tiêu đề nhóm, tránh nhãn giả
                      "Chưa khớp chủ đề nào" vô nghĩa với ngữ cảnh này. */}
                  {topics.length > 0 && (
                    <tr className="kiln-group">
                      <td colSpan={labelField ? 6 : 5}>{topic.label || topic.name}</td>
                    </tr>
                  )}
                  {list.map((it) => {
                    seq += 1;
                    const st = rowState(it, outputFields, savedIds, needsOutputs);
                    const isOpen = open.has(it.id);
                    const isEditing = editingId === it.id;
                    const cls = `kiln-cell${isOpen ? ' is-open' : ''}`;
                    const outText = outCol && has(it?.[outCol]) ? text(it, outCol) : '';
                    return (
                      <tr
                        className={`kiln-row${isOpen ? ' is-open' : ''}`}
                        key={it.id || seq}
                        onClick={() => !isEditing && toggle(it.id)}
                        // Blur BUBBLE của React (không phải blur gốc DOM) tới được <tr> —
                        // dùng đúng chỗ này để biết tiêu điểm đã rời khỏi CẢ hàng (2 ô sửa)
                        // hay chỉ đang nhảy từ ô Input sang ô Đáp án chuẩn (Tab) — chỉ chốt
                        // lưu ở trường hợp đầu.
                        onBlur={(e) => {
                          if (isEditing && !e.currentTarget.contains(e.relatedTarget)) commitEdit();
                        }}
                      >
                        <td className="muted">
                          <button
                            aria-expanded={isOpen}
                            aria-label={isOpen ? 'Thu gọn mục này' : 'Xem đầy đủ mục này'}
                            className="kiln-caret"
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              toggle(it.id);
                            }}
                          >
                            {isOpen ? '▾' : '▸'}
                          </button>
                          {seq}
                        </td>
                        <td>
                          {isEditing ? (
                            <textarea
                              autoFocus
                              className="ds-input kiln-cell-edit"
                              rows={3}
                              value={draft[keyField] ?? ''}
                              onChange={(e) => setDraft((d) => ({ ...d, [keyField]: e.target.value }))}
                              onClick={(e) => e.stopPropagation()}
                              onKeyDown={(e) => {
                                if (e.key === 'Escape') { e.preventDefault(); setEditingId(null); }
                              }}
                            />
                          ) : (
                            <div className={cls}>
                              {text(it, keyField) || <span className="wiz-missing">— thiếu —</span>}
                            </div>
                          )}
                        </td>
                        {labelField && (
                          <td onClick={(e) => e.stopPropagation()}>
                            {labelKindVal === 'boolean' ? (
                              <select
                                className="ds-select"
                                value={labelText(it?.[labelField.field], 'boolean')}
                                onChange={(e) =>
                                  onPatch?.(it.id, { [labelField.field]: e.target.value === 'true' })
                                }
                              >
                                <option value="">— chưa chọn —</option>
                                <option value="true">true</option>
                                <option value="false">false</option>
                              </select>
                            ) : labelKindVal === 'text' ? (
                              // Chuỗi tự do (vd reference_answer) — giống hệt ô Input: mặc định
                              // CHỈ ĐỌC (clamp 2 dòng + dải mờ), bấm bút mới hiện textarea sửa.
                              // KHÔNG qua parseLabelLines: hàm đó băm theo dòng cho field kiểu
                              // list, chuỗi dài nhiều dòng sẽ bị vỡ thành mảng sai kiểu.
                              isEditing ? (
                                <textarea
                                  className="ds-input kiln-cell-edit"
                                  rows={3}
                                  value={draft[editableLabel] ?? ''}
                                  onChange={(e) =>
                                    setDraft((d) => ({ ...d, [editableLabel]: e.target.value }))
                                  }
                                  onKeyDown={(e) => {
                                    if (e.key === 'Escape') { e.preventDefault(); setEditingId(null); }
                                  }}
                                />
                              ) : (
                                <div className={cls}>
                                  {labelText(it?.[labelField.field], 'text') || (
                                    <span className="wiz-missing">— thiếu —</span>
                                  )}
                                </div>
                              )
                            ) : (
                              // Nhãn ground-truth hay là JSON dài (expected_tools) — 2 dòng
                              // trong cột hẹp thì chỉ thấy được chữ đầu. Bấm nở hàng thì nở
                              // luôn ô này, dùng đúng cái affordance đã có cho Input/Output.
                              <textarea
                                className="ds-input kiln-cell-edit"
                                defaultValue={labelText(it?.[labelField.field], labelKindVal)}
                                placeholder="Mỗi dòng 1 mục…"
                                rows={isOpen ? 6 : 2}
                                onBlur={(e) =>
                                  onPatch?.(it.id, { [labelField.field]: parseLabelLines(e.target.value) })
                                }
                              />
                            )}
                          </td>
                        )}
                        <td>
                          {isInputs ? (
                            // `.chip` cắt bằng ba chấm khi cột hẹp — `title` để rê chuột
                            // vẫn đọc được tên kiểu lỗi đầy đủ.
                            it.__trap && (
                              <span className="chip" title={`câu bẫy · ${it.__trap}`}>
                                câu bẫy · {it.__trap}
                              </span>
                            )
                          ) : (
                            <div className={outText ? cls : `${cls} wiz-missing`}>
                              {outText || 'Chưa sinh'}
                            </div>
                          )}
                        </td>
                        <td>
                          <span className={`kiln-status is-${st.key}`}>{st.label}</span>
                        </td>
                        <td className="kiln-row-actions">
                          <button
                            aria-label="Sửa mục này"
                            className="icon-button"
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              startEdit(it);
                            }}
                          >
                            <PenIcon size={13} />
                          </button>
                          <button
                            aria-label="Xoá mục này"
                            className="icon-button"
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();  // không để bấm xoá lại thành mở hàng
                              onRemove(it.id);
                            }}
                          >
                            ×
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              ))}
            </table>
          </div>
        </>
      )}
    </div>
  );
}
