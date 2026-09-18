/**
 * Bước 5 — nghiệm thu và lưu.
 *
 * Đối chiếu bộ THẬT với kế hoạch thay vì tin bản tóm tắt của model — nó đếm theo trí
 * nhớ hội thoại và đã từng báo 120 item trong khi file chỉ có 20.
 */
import { actualDesignSummary } from './datasetPurpose.js';
import { styleReport } from './promptStyle.js';

export default function StepReview({
  audit, items, required, name, creating, purpose, keyField = 'question', needsOutputs = true,
  onName, onDownload, onCreate,
}) {
  const incomplete = items.filter((it) =>
    required.some((f) => {
      const v = it?.[f];
      return typeof v === 'boolean' ? false : Array.isArray(v) ? !v.length : !String(v ?? '').trim();
    })
  );
  const design = actualDesignSummary(items, purpose);
  const style = styleReport(items, keyField);
  // Tóm tắt 1 dòng bằng lời thường, hiện ngay không cần bấm "Xem chi tiết" — phần
  // chi tiết 6 chỉ số dùng thuật ngữ phân tích văn bản, dễ ngợp với người mới nên
  // thu gọn lại, chỉ bung ra khi cần.
  const styleFlags = style
    ? [
        style.tells.count > 0 && 'một số câu lộ rõ là máy viết',
        style.bureau.count > 0 && 'một số câu tự xưng kiểu văn bản hành chính (ngôi thứ ba)',
        style.repeated && style.repeated.pct >= 40 && 'lặp đi lặp lại cùng một cụm từ',
      ].filter(Boolean)
    : [];

  return (
    <div className="wiz-review">
      {/* Đếm trực tiếp các mục hiện có để màn Nghiệm thu phản ánh đúng bộ sắp được lưu. */}
      {design && (
        <div className="wiz-design">
          <strong>Cơ cấu bộ dữ liệu thực tế</strong>
          <dl>
            {design.rows.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v}</dd>
              </div>
            ))}
          </dl>
          <p className="muted">
            Đếm trực tiếp từ {items.length} mục hiện có theo tags và cờ must_pass.
          </p>
        </div>
      )}

      {/* Giọng của bộ — ĐO chứ không cảm tính. Cả luồng này đã dính nhiều lần đúng một
          bệnh: cơ chế kiểm nói "đạt" cho thứ nó chưa từng kiểm. Nhét "viết tự nhiên" vào
          prompt rồi thôi thì không ai biết có ăn thua không. Cố ý KHÔNG chấm điểm tổng và
          KHÔNG đặt ngưỡng đạt/trượt — không có con số "đúng" cho độ tự nhiên, bịa ra một
          ngưỡng thì nó sẽ được tin như thật. Đây là số để so TRƯỚC/SAU khi đổi prompt. */}
      {style && (
        <div className="wiz-design">
          <strong>Giọng câu hỏi</strong>
          <p className="muted" style={{ margin: '4px 0 8px' }}>
            Đo xem câu hỏi có nghe giống người dùng thật hỏi hay không — không phải điểm
            đạt/trượt, chỉ để bạn so sánh trước và sau khi đổi cách sinh.
          </p>
          <p className={styleFlags.length ? 'eval-picker-note callout' : 'muted'}>
            {styleFlags.length
              ? `⚠ Đáng chú ý: ${styleFlags.join('; ')}.`
              : '✓ Không thấy dấu hiệu rõ rệt nào cho thấy câu hỏi do máy viết.'}
          </p>
          <details>
            <summary>Xem chi tiết từng chỉ số</summary>
          <dl>
            <div>
              <dt>Độ dài</dt>
              <dd>
                trung vị {style.length.median} âm tiết · ngắn (≤8) {style.length.shortPct}%
                {' · '}dài (≥20) {style.length.longPct}%
              </dd>
            </div>
            <div>
              <dt>Khung câu</dt>
              <dd>
                {style.frames.distinct} kiểu kết câu · {style.frames.topPct}% dồn vào 3 kiểu
                {style.frames.top.length > 0 && (
                  <> (“{style.frames.top.map((f) => f.text).join('”, “')}”)</>
                )}
              </dd>
            </div>
            <div>
              <dt>Lộ tác giả</dt>
              <dd>
                {style.tells.count}/{style.total} câu ({style.tells.pct}%)
                {style.tells.count > 0 ? (
                  <> — vd “{style.tells.samples[0].hits[0]}”. <strong>Phải về 0</strong>:
                    người dùng không biết là có tài liệu nào để mà “theo”.</>
                ) : (
                  <> — đúng như mong đợi.</>
                )}
              </dd>
            </div>
            <div>
              <dt>Chủ ngữ hành chính</dt>
              <dd>
                {style.bureau.count}/{style.total} câu ({style.bureau.pct}%)
                {style.bureau.count > 0 ? (
                  <> — vd “{style.bureau.samples[0].hits[0]}”. <strong>Phải về 0</strong>:
                    không ai hỏi về chính mình ở ngôi thứ ba. Người cần giấy viết “tôi có
                    phải nộp phí không”, chỉ người soạn văn bản mới viết “người yêu cầu
                    có cần nộp phí không”.</>
                ) : (
                  <> — đúng như mong đợi.</>
                )}
              </dd>
            </div>
            <div>
              <dt>Lặp thuật ngữ</dt>
              <dd>
                {style.repeated ? (
                  <>
                    “{style.repeated.text}” xuất hiện ở {style.repeated.count}/
                    {style.repeated.of} câu ({style.repeated.pct}%)
                    {style.repeated.pct >= 40 && (
                      <> — <strong>quá cao</strong>. Người thật gọi tắt theo cách họ biết
                        (“trích lục”, “sổ đỏ”); nhắc đủ cụm chính thức ở gần như mọi câu
                        chỉ xảy ra khi người viết đang nhìn vào tài liệu.</>
                    )}
                  </>
                ) : (
                  'không cụm 4 âm tiết nào lặp qua nhiều câu.'
                )}
              </dd>
            </div>
            <div>
              <dt>Giọng lịch sự</dt>
              <dd>
                {style.polite.count}/{style.total} câu ({style.polite.pct}%) — nên{' '}
                <strong>hiếm, không nên bằng 0</strong>. Người lớn tuổi và người quen viết
                đơn từ vẫn “xin hỏi”, “vui lòng”; bộ mà ai cũng cộc lốc thì cũng xa thực
                tế y như bộ mà ai cũng trang trọng.
              </dd>
            </div>
            <div>
              <dt>Đọc vẹt tài liệu</dt>
              <dd>
                {style.echo.measured
                  ? `chồng từ trung vị ${style.echo.median}% · ${style.echo.highPct}% số câu chồng trên nửa (đo được ${style.echo.measured}/${style.echo.of} mục)`
                  : `chưa đo được — 0/${style.echo.of} mục có source_quote`}
              </dd>
            </div>
          </dl>
          <p className="muted">
            Không có ngưỡng đạt/trượt ở đây. Sáu số này để so với lần sinh trước: người
            thật gõ dài ngắn rất khác nhau và không lặp một khung câu, còn máy thì đều tăm
            tắp. Câu hỏi chồng nhiều từ với tài liệu làm khâu truy hồi dễ giả tạo, nên bộ
            sẽ chấm app cao hơn thực tế.
          </p>
          </details>
        </div>
      )}

      {audit ? (
        <div className={`wiz-audit${audit.ok ? ' is-ok' : ''}`}>
          <div className="wiz-audit-head">
            <strong>
              {audit.ok ? '✓ Bộ dữ liệu khớp KẾ HOẠCH' : `⚠ ${audit.issues.length} điểm cần rà`}
            </strong>
            <span className="muted">
              {audit.total}/{audit.target} mục · câu bắt buộc đúng {audit.must_pass_pct}%
            </span>
          </div>
          <div className="muted wiz-audit-dist">
            {Object.entries(audit.by_difficulty).map(([k, v]) => `${k} ${v}`).join(' · ')}
            {' | '}
            {Object.entries(audit.by_type).map(([k, v]) => `${k} ${v}`).join(' · ')}
          </div>
          {/* Nói thẳng giới hạn: cái tên "nghiệm thu" khiến ai cũng tưởng nó đã xác
              nhận đáp án đúng, trong khi nó chỉ đếm số và dò trùng chữ. */}
          <p className="muted wiz-audit-scope">
            Phần này chỉ kiểm <strong>cơ học</strong> — đủ số câu, tỷ lệ khớp kế hoạch,
            câu nào trùng ý. Nó <strong>KHÔNG</strong> đọc nội dung từng câu — {needsOutputs
              ? 'đối chiếu đáp án đúng/sai'
              : 'đọc câu hỏi có hợp lý, đúng chủ đề không'} là việc bạn tự làm ở bước
            Sinh & duyệt đầu vào, sửa hoặc xoá ngay tại đó bằng nút bút/xoá cạnh mỗi câu.
          </p>
          {audit.issues.length > 0 && (
            <ul className="wiz-audit-list">
              {audit.issues.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
          {audit.near_duplicates?.length > 0 && (
            <details>
              <summary>Xem {audit.near_duplicates.length} cặp gần trùng</summary>
              <ul className="wiz-audit-list">
                {audit.near_duplicates.map((d, i) => (
                  // eslint-disable-next-line react/no-array-index-key
                  <li key={i}>
                    <span className="muted">{d.score}</span> — “{d.a}” ↔ “{d.b}”
                  </li>
                ))}
              </ul>
            </details>
          )}
        </div>
      ) : (
        <p className="muted">Chưa có gì để nghiệm thu.</p>
      )}

      {incomplete.length > 0 && (
        <p className="eval-picker-note callout">
          {incomplete.length} mục còn thiếu trường bắt buộc ({required.join(', ')}) — chúng
          sẽ KHÔNG được lưu. Quay lại bước trước bấm “Sinh đáp án”, hoặc xoá chúng đi.
        </p>
      )}

      <div className="wiz-save">
        <input
          className="ds-input"
          placeholder="Tên dataset…"
          value={name}
          onChange={(e) => onName(e.target.value)}
        />
        <button className="secondary-button" disabled={!items.length} type="button" onClick={onDownload}>
          ⬇ Tải file
        </button>
        <button
          className="primary-button"
          disabled={creating || items.length === incomplete.length}
          type="button"
          onClick={onCreate}
        >
          {creating ? 'Đang tạo…' : `+ Tạo dataset (${items.length - incomplete.length})`}
        </button>
      </div>
    </div>
  );
}
