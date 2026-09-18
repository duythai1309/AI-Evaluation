// Trạng thái loading / lỗi / rỗng dùng chung khi fetch API — layout ở .ds-state (index.css).
export function LoadingRow({ colSpan }) {
  return (
    <tr>
      <td colSpan={colSpan}>
        <div className="ds-state">
          <span className="ds-state-spinner" aria-hidden="true" />
          <span className="ds-state-title">Đang tải dữ liệu…</span>
        </div>
      </td>
    </tr>
  );
}

export function ErrorRow({ colSpan, error }) {
  return (
    <tr>
      <td colSpan={colSpan}>
        <div className="ds-state" role="alert">
          <svg className="ds-state-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" x2="12" y1="8" y2="12" />
            <line x1="12" x2="12.01" y1="16" y2="16" />
          </svg>
          <span className="ds-state-title">Không lấy được dữ liệu từ backend</span>
          <span className="ds-state-sub">Kiểm tra backend đang chạy tại cổng 8000.{error?.message ? ` (${error.message})` : ''}</span>
        </div>
      </td>
    </tr>
  );
}

export function EmptyRow({ colSpan, label = 'Chưa có dữ liệu.' }) {
  return (
    <tr>
      <td colSpan={colSpan}>
        <div className="ds-state empty-intro">
          <svg className="ds-state-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
          </svg>
          <span className="ds-state-title empty-intro-title">{label}</span>
        </div>
      </td>
    </tr>
  );
}

// Render body bảng theo trạng thái fetch — dùng: {tableBody(q, cols, rows => ...)}
export function tableBody({ data, loading, error }, colSpan, renderRows, emptyLabel) {
  if (loading) return <LoadingRow colSpan={colSpan} />;
  if (error) return <ErrorRow colSpan={colSpan} error={error} />;
  if (!data || (Array.isArray(data) && data.length === 0)) return <EmptyRow colSpan={colSpan} label={emptyLabel} />;
  return renderRows(data);
}
