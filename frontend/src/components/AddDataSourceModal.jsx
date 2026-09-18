import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { SearchIcon } from './Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';
import { useProject } from '../context/ProjectContext.jsx';

const fmtBytes = (b) =>
  b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(1)} KB` : `${(b / 1048576).toFixed(1)} MB`;

// Modal chọn data source cho Evaluators Builder — search + chọn nhiều file đã upload ở
// mục Data Source. Kiểu popup giống trang External MCP.
export default function AddDataSourceModal({ onClose, onConfirm, initial = [] }) {
  const q = useApi(api.dataSourceFiles);
  const fmtQ = useApi(api.dataSourceFormats);
  const { slug } = useProject();
  const [search, setSearch] = useState('');
  const [picked, setPicked] = useState(() => new Set(initial));
  const inputRef = useRef(null);

  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    inputRef.current?.focus();
    return () => document.removeEventListener('keydown', onKey);
  }, [onClose]);

  const files = useMemo(() => {
    const all = q.data ?? [];
    if (!search) return all;
    const s = search.toLowerCase();
    return all.filter((f) => f.name.toLowerCase().includes(s) || f.type.includes(s));
  }, [q.data, search]);

  // Gom nhóm theo định nghĩa của backend. Bản cũ hardcode đúng hai nhóm md/json và lọc
  // bỏ phần còn lại — thêm .pdf/.txt vào là chúng biến mất khỏi modal này trong im lặng.
  // Nhóm "Khác" giữ lại mọi đuôi backend nhận mà FE chưa xếp nhóm được.
  const groups = useMemo(() => {
    const defs = fmtQ.data?.groups ?? [];
    const out = defs
      .map((g) => ({
        ...g,
        items: files.filter((f) => g.exts.includes(`.${f.type}`)),
      }))
      .filter((g) => g.items.length);
    const grouped = new Set(out.flatMap((g) => g.items.map((f) => f.name)));
    const rest = files.filter((f) => !grouped.has(f.name));
    if (rest.length) out.push({ key: 'other', label: 'Khác', desc: '', items: rest });
    return out;
  }, [files, fmtQ.data]);

  const toggle = (name) =>
    setPicked((prev) => {
      const next = new Set(prev);
      next.has(name) ? next.delete(name) : next.add(name);
      return next;
    });

  return (
    <div className="modal-backdrop" role="presentation" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <section aria-modal="true" className="prototype-modal mcp-modal data-source-modal" role="dialog">
        <div className="modal-header">
          <div>
            <h2>Add data source</h2>
            <p className="muted">
              Chọn data source đã upload để đính kèm làm ngữ cảnh cho Evaluators Builder — có thể chọn nhiều file.
            </p>
          </div>
          <button aria-label="Đóng" className="icon-button" type="button" onClick={onClose}>✕</button>
        </div>

        <div className="modal-body">
          <label className="search-field catalog-search" style={{ width: '100%' }}>
            <div>
              <SearchIcon />
              <input
                aria-label="Tìm data source"
                placeholder="Tìm theo tên file hoặc loại (pdf, docx, csv…)…"
                ref={inputRef}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </label>

          <div className="mcp-scroll">
            {q.loading && <p className="muted">Đang tải…</p>}
            {!q.loading && files.length === 0 && (
              <p className="muted empty-intro">
                {(q.data ?? []).length === 0 ? (
                  <>Chưa có data source nào — upload ở <Link to={`/projects/${slug}/data/sources`}>Data Source</Link>.</>
                ) : (
                  'Không tìm thấy file khớp bộ lọc.'
                )}
              </p>
            )}
            {groups.map((g) => (
              <div className="mcp-group settings-list" key={g.key}>
                <div className="mcp-group-head">
                  <span className="mcp-group-title">
                    {g.label} <span className="chip">{g.items.length}</span>
                  </span>
                  <span className="muted" style={{ fontSize: 12.5 }}>{g.desc}</span>
                </div>
                {g.items.map((f) => {
                  const on = picked.has(f.name);
                  return (
                    <button
                      className={`mcp-card settings-row ${on ? 'is-picked' : ''}`}
                      key={f.name}
                      type="button"
                      onClick={() => toggle(f.name)}
                    >
                      <span className="mcp-card-check">{on ? '✓' : ''}</span>
                      <span className="mcp-card-body">
                        <span className="mcp-card-title settings-row-title">
                          {f.type === 'md' ? '📄' : '🧾'} {f.name}
                          <span className="chip">{f.type}</span>
                        </span>
                        <span className="muted" style={{ fontSize: 12.5 }}>
                          {fmtBytes(f.size)} · dùng làm ngữ cảnh cho AI khi build evaluator.
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </div>

        <div className="modal-footer">
          <span className="muted" style={{ marginRight: 'auto', fontSize: 13 }}>
            {picked.size} file đã chọn
          </span>
          <button className="secondary-button" type="button" onClick={onClose}>Huỷ</button>
          <button
            className="primary-button"
            disabled={picked.size === 0}
            type="button"
            onClick={() => onConfirm([...picked])}
          >
            Đính kèm {picked.size > 0 ? `(${picked.size})` : ''}
          </button>
        </div>
      </section>
    </div>
  );
}
