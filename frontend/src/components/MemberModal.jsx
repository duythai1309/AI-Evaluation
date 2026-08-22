import { useEffect, useState } from 'react';
import { api } from '../utils/api.js';
import { toast } from './Toaster.jsx';

const ROLES = [
  { value: 'Admin', label: 'Quản trị viên' },
  { value: 'Editor', label: 'Biên tập' },
  { value: 'Viewer', label: 'Thành viên' },
];

// Modal "Thêm thành viên" / "Sửa thành viên" — member=null nghĩa là thêm mới.
export default function MemberModal({ open, member, onClose, onDone }) {
  const editing = Boolean(member);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('Viewer');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  // Reset form mỗi lần mở + đóng bằng phím Escape
  useEffect(() => {
    if (!open) return;
    setName(member?.name ?? '');
    setEmail(member?.email ?? '');
    setRole(member?.role ?? 'Viewer');
    setError(null);
    const onKey = (e) => e.key === 'Escape' && onClose();
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, member]);

  if (!open) return null;

  const isOwner = member?.role === 'Owner';

  async function save() {
    if (!name.trim()) {
      setError('Tên thành viên không được để trống.');
      return;
    }
    if (!editing && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Email không hợp lệ.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        await api.updateMember(member.id, { name: name.trim(), role });
        toast.success(`Đã cập nhật thành viên "${name.trim()}"`);
      } else {
        await api.inviteMember({ name: name.trim(), email: email.trim(), role });
        toast.success(`Đã thêm thành viên "${name.trim()}"`);
      }
      onDone?.();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onClick={(e) => e.target === e.currentTarget && !saving && onClose()}
    >
      <section
        aria-labelledby="member-modal-title"
        aria-modal="true"
        className="prototype-modal"
        role="dialog"
        style={{ maxWidth: 480 }}
      >
        <div className="modal-header">
          <h2 id="member-modal-title">{editing ? 'Sửa thành viên' : 'Thêm thành viên'}</h2>
          <p>
            {editing
              ? 'Đổi tên hiển thị hoặc vai trò của thành viên trong project.'
              : 'Thành viên mới nhận vai trò đã chọn và ở trạng thái Đã mời cho tới khi kích hoạt.'}
          </p>
        </div>

        <div className="modal-body">
          <label className="modal-field">
            Tên thành viên
            <input
              autoFocus
              placeholder="vd: Lan Phạm"
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && save()}
            />
          </label>
          <label className="modal-field">
            Email
            <input
              disabled={editing}
              placeholder="vd: lan.pham@gmail.com"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && save()}
            />
          </label>
          <label className="modal-field">
            Vai trò
            {isOwner ? (
              <select disabled value="Owner">
                <option value="Owner">Chủ sở hữu</option>
              </select>
            ) : (
              <select value={role} onChange={(e) => setRole(e.target.value)}>
                {ROLES.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            )}
          </label>
          {isOwner && (
            <p style={{ fontSize: 13, color: 'var(--muted-foreground)', margin: 0 }}>
              Vai trò Chủ sở hữu chỉ đổi được khi chuyển quyền cho thành viên khác.
            </p>
          )}
          {error && (
            <p role="alert" style={{ color: '#b91c1c', fontSize: 13, margin: 0 }}>
              {error}
            </p>
          )}
        </div>

        <div className="modal-footer">
          <button className="secondary-button" type="button" onClick={onClose} disabled={saving}>
            Huỷ
          </button>
          <button className="primary-button" type="button" onClick={save} disabled={saving}>
            {saving ? 'Đang lưu…' : editing ? 'Lưu thay đổi' : 'Thêm thành viên'}
          </button>
        </div>
      </section>
    </div>
  );
}
