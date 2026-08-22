// Bản sao bảng luật của backend (backend/app/api/permissions.py) dùng cho lớp
// hiển thị: ẩn hoặc disable nút ngoài quyền. Backend mới là chỗ chặn thật —
// file này chỉ để người dùng không bấm vào thứ chắc chắn sẽ nhận 403.
export const ROLE_RANK = { Viewer: 1, Editor: 2, Admin: 3, Owner: 4 };

export const ADMIN_SECTIONS = new Set([
  'members',
  'tags',
  'models',
  'connectors',
  'langfuse-configs',
  'online-sources',
]);

export function canWrite(role, section) {
  const rank = ROLE_RANK[role] || 0;
  return rank >= (ADMIN_SECTIONS.has(section) ? ROLE_RANK.Admin : ROLE_RANK.Editor);
}
