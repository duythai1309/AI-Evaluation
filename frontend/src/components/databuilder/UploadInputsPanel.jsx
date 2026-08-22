/**
 * Chế độ "Tôi đã có sẵn đầu vào" của bước Bối cảnh — người dùng upload file input đã
 * có sẵn (CSV/JSONL/JSON) thay vì để AI sinh. Chỉ map ĐÚNG 2 cột: cột nào là input
 * chính (question/task/conversation) và cột nào là nhãn ground-truth nếu evaluator
 * cần (expected_flagged/success_criteria/expected_tools/key_points) — nhãn có thể để
 * trống, sửa tay sau ở bảng Sinh đáp án (đã hỗ trợ sẵn).
 *
 * KHÔNG map được `contexts` — trường list tài liệu nguyên văn cần cho faithfulness/
 * context-recall/context-relevance — bảng sau cũng không có ô sửa tay cho nó, nên
 * evaluator cần trường này phải dùng "Sinh tự động bằng AI" thay vì chế độ này.
 */
import { useRef, useState } from 'react';
import { fieldVi } from './evalLabels.js';
import { labelKind, parseBooleanCell, parseLabelLines } from './labelValue.js';
import { parseTabularFile } from '../../utils/parseTabularFile.js';

const fmtBytes = (b) => (b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`);

export default function UploadInputsPanel({ keyField, labelField, needsContexts, itemsImported, onImportRows }) {
  const [file, setFile] = useState(null); // {name, size, parsed:{columns, rows, rejects, lines}}
  const [keyColumn, setKeyColumn] = useState('');
  const [labelColumn, setLabelColumn] = useState('');
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState(null);
  const inputRef = useRef(null);

  const labelKindVal = labelField ? labelKind(labelField.type) : null;

  async function pickFile(f) {
    setError(null);
    try {
      const text = await f.text();
      const parsed = parseTabularFile(f.name, text);
      setFile({ name: f.name, size: f.size, parsed });
      // Đoán cột trùng tên field trước — CSV export từ chính hệ thống khác hay đặt
      // đúng tên field kỹ thuật; không có thì tạm lấy cột đầu, người dùng tự đổi.
      const guessKey = parsed.columns.find((c) => c.toLowerCase() === keyField) || parsed.columns[0] || '';
      setKeyColumn(guessKey);
      const guessLabel = labelField
        ? parsed.columns.find((c) => c.toLowerCase() === labelField.field) || ''
        : '';
      setLabelColumn(guessLabel);
    } catch (e) {
      setError(e.message);
    }
  }

  function importRows() {
    if (!file || !keyColumn) return;
    const items = [];
    let skipped = 0;
    file.parsed.rows.forEach((row) => {
      const raw = row[keyColumn];
      let value = raw;
      // File JSON/JSONL giữ nguyên kiểu gốc (cột đã là mảng nếu cell đúng là mảng) —
      // chỉ CSV mới luôn ra chuỗi, cần tự parse. Parse chuỗi không ra mảng thì bỏ dòng,
      // vì `conversation` mà không phải mảng lượt hội thoại thì item vô nghĩa.
      if (keyField === 'conversation' && typeof raw === 'string') {
        try {
          value = JSON.parse(raw);
        } catch {
          skipped += 1;
          return;
        }
      }
      if (keyField === 'conversation' && !Array.isArray(value)) {
        skipped += 1;
        return;
      }
      if (value == null || (typeof value === 'string' && !value.trim())) {
        skipped += 1;
        return;
      }
      const item = { [keyField]: value };
      if (labelField && labelColumn && row[labelColumn] !== undefined && row[labelColumn] !== '') {
        const cell = row[labelColumn];
        // File JSON/JSONL có thể đã mang đúng mảng/boolean sẵn (không phải chuỗi) —
        // chỉ CSV mới cần tự suy kiểu từ chữ trong ô.
        if (labelKindVal === 'boolean') {
          item[labelField.field] = typeof cell === 'boolean' ? cell : parseBooleanCell(cell);
        } else if (labelKindVal === 'list') {
          item[labelField.field] = Array.isArray(cell) ? cell : parseLabelLines(String(cell));
        } else {
          item[labelField.field] = cell;
        }
      }
      items.push(item);
    });
    onImportRows(items);
    setFile(null);
    setKeyColumn('');
    setLabelColumn('');
    if (inputRef.current) inputRef.current.value = '';
    if (skipped) setError(`Đã nhập ${items.length} dòng — bỏ qua ${skipped} dòng rỗng hoặc không đọc được.`);
  }

  return (
    <div className="wiz-field">
      <span>File input có sẵn</span>
      <small className="muted">
        Mỗi dòng trong file thành 1 mục — cột bạn chọn dưới đây trở thành{' '}
        <code>{keyField}</code>. Các trường khác (nếu có) sửa tay được ở bảng bước sau.
      </small>

      {needsContexts && (
        <p className="wiz-error">
          Evaluator đang chọn cần <code>contexts</code> (đoạn tài liệu) cho từng dòng —
          chế độ này chưa hỗ trợ map trường đó. Dùng "Sinh tự động bằng AI" nếu cần trường
          này, hoặc bỏ qua nếu bạn sẽ tự bổ sung sau khi lưu dataset.
        </p>
      )}

      {error && <p role="alert" className="wiz-error">{error}</p>}

      {!file ? (
        <div
          className={`upload-dropzone ${dragOver ? 'is-over' : ''}`}
          onDragLeave={() => setDragOver(false)}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const f = e.dataTransfer.files?.[0];
            if (f) pickFile(f);
          }}
        >
          <span style={{ fontSize: 24 }}>⬆</span>
          <p className="upload-drop-title">Kéo thả file vào đây</p>
          <p className="muted" style={{ margin: 0, fontSize: 13 }}>
            hoặc <button className="link-inline" type="button" onClick={() => inputRef.current?.click()}>chọn từ máy</button>{' '}
            · CSV, JSONL, JSON
          </p>
          <input
            accept=".csv,.jsonl,.json"
            hidden
            ref={inputRef}
            type="file"
            onChange={(e) => e.target.files?.[0] && pickFile(e.target.files[0])}
          />
        </div>
      ) : (
        <div className="wiz-docs" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 10 }}>
          <span className="attach-chip" title={file.name}>
            📎 <span className="attach-chip-name">{file.name}</span>
            <span className="muted"> {fmtBytes(file.size)} · {file.parsed.rows.length} dòng</span>
            <button aria-label="Bỏ file" type="button" onClick={() => setFile(null)}>×</button>
          </span>
          {file.parsed.rejects.length > 0 && (
            <p className="muted" style={{ margin: 0, fontSize: 13 }}>
              ⚠ {file.parsed.rejects.length} dòng lỗi định dạng, đã bỏ qua.
            </p>
          )}

          <label className="wiz-field" style={{ gap: 4 }}>
            <span>Cột nào là {fieldVi(keyField)}</span>
            <select className="ds-select" value={keyColumn} onChange={(e) => setKeyColumn(e.target.value)}>
              {file.parsed.columns.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </label>

          {labelField && (
            <label className="wiz-field" style={{ gap: 4 }}>
              <span>Cột nào là {fieldVi(labelField.field)} (tuỳ chọn)</span>
              <select className="ds-select" value={labelColumn} onChange={(e) => setLabelColumn(e.target.value)}>
                <option value="">— để trống, tự điền sau —</option>
                {file.parsed.columns.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </label>
          )}

          <button className="primary-button" disabled={!keyColumn} type="button" onClick={importRows}>
            + Nhập {file.parsed.rows.length} dòng
          </button>
        </div>
      )}

      {itemsImported > 0 && (
        <p className="muted">Đã nhập tổng cộng <strong>{itemsImported} mục</strong>.</p>
      )}
    </div>
  );
}
