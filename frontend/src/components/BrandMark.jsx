// Logo dùng chung (sidebar, trang auth): ô đen bo góc + icon khối lập phương.
// Cùng hình với public/favicon.svg — đổi một nơi thì đổi cả hai.
export default function BrandMark({ size = 16 }) {
  return (
    <div className="brand-mark" aria-hidden="true">
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" />
        <path d="M12 12 20 7.5" />
        <path d="M12 12v9" />
        <path d="M12 12 4 7.5" />
      </svg>
    </div>
  );
}
