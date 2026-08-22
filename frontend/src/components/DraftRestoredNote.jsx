// Báo cho người dùng biết form đang hiện lại nội dung nhập dở lần trước, kèm
// đường thoát để về form trắng — nếu không họ sẽ tưởng dữ liệu cũ là lỗi.
export default function DraftRestoredNote({ show, onDiscard }) {
  if (!show) return null;
  return (
    <p
      role="status"
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        flexWrap: 'wrap',
        margin: '0 0 12px',
        padding: '8px 12px',
        borderRadius: 8,
        background: 'var(--muted, #f5f5f5)',
        color: 'var(--muted-foreground, #737373)',
        fontSize: 13,
      }}
    >
      <span>Đã khôi phục nội dung bạn nhập dở lần trước.</span>
      <button
        type="button"
        onClick={onDiscard}
        style={{
          padding: 0,
          border: 'none',
          background: 'none',
          color: 'var(--primary, #e7000b)',
          font: 'inherit',
          fontWeight: 600,
          cursor: 'pointer',
          textDecoration: 'underline',
        }}
      >
        Xoá và nhập lại
      </button>
    </p>
  );
}
