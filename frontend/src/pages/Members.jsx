import { useMemo, useState } from 'react';
import PageHeader from '../components/PageHeader.jsx';
import MemberModal from '../components/MemberModal.jsx';
import { confirmDialog } from '../components/ConfirmDialog.jsx';
import { tableBody } from '../components/DataState.jsx';
import { SearchIcon, PenIcon, TrashIcon, UserPlusIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { canWrite } from '../utils/permissions.js';
import { useApi } from '../hooks/useApi.js';
import { useAction } from '../hooks/useAction.js';
import { useProject } from '../context/ProjectContext.jsx';
import { initials } from '../utils/format.js';

const ROLE_CLASS = { owner: 'member-role-owner', admin: 'member-role-admin' };
const ROLE_LABEL = { Owner: 'Chủ sở hữu', Admin: 'Quản trị viên', Editor: 'Biên tập', Viewer: 'Thành viên' };

export default function Members() {
  const q = useApi(api.members);
  // Backend chặn thật bằng 403; đây chỉ để không mời người dùng bấm nút chắc chắn hỏng.
  const { role: myRole } = useProject();
  const canManage = canWrite(myRole, 'members');
  const denyHint = 'Cần vai trò Quản trị viên trở lên để quản lý thành viên';
  const [search, setSearch] = useState('');
  const [role, setRole] = useState('all');
  const [status, setStatus] = useState('all');
  const [modal, setModal] = useState(null); // null | {member: null} (thêm) | {member} (sửa)
  const { run, pending: deleting } = useAction();

  async function remove(member) {
    if (!(await confirmDialog(`Xóa "${member.name}" khỏi project?`))) return;
    run(member.id, () => api.deleteMember(member.id), {
      success: `Đã xóa thành viên "${member.name}"`,
      error: 'Không xóa được thành viên',
      then: q.reload,
    });
  }

  const filtered = useMemo(() => {
    if (!q.data) return null;
    return q.data.filter((m) => {
      const text = `${m.name} ${m.email}`.toLowerCase();
      if (search && !text.includes(search.toLowerCase())) return false;
      if (role !== 'all' && m.role.toLowerCase() !== role) return false;
      if (status !== 'all' && m.status !== status) return false;
      return true;
    });
  }, [q.data, search, role, status]);

  const hasFilter = search || role !== 'all' || status !== 'all';

  return (
    <div className="page-shell ds-page-shell setup-page members-page-shell">
      <PageHeader
        breadcrumbs={[{ label: 'Workspace' }]}
        title="Thành viên project"
        subtitle="Danh sách thành viên của project, kèm đổi vai trò và xóa khỏi project."
        actions={
          <button
            className="primary-button"
            disabled={!canManage}
            title={canManage ? undefined : denyHint}
            type="button"
            onClick={() => setModal({ member: null })}
          >
            <UserPlusIcon />
            Thêm thành viên
          </button>
        }
      />
      <section className="workspace-panel ds-workbench-panel members-panel members-ds-panel" aria-label="Danh sách thành viên">
        <div className="ds-panel-toolbar ds-panel-toolbar-filters members-ds-toolbar" aria-label="Bộ lọc thành viên" role="group">
          <label className="members-ds-field members-ds-search">
            <span>Tìm thành viên</span>
            <div className="members-ds-control">
              <SearchIcon />
              <input
                aria-label="Tìm theo tên hoặc email"
                placeholder="Tên hoặc email"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
          </label>
          <label className="members-ds-field">
            <span>Vai trò</span>
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="all">Tất cả</option>
              <option value="owner">Chủ sở hữu</option>
              <option value="admin">Quản trị viên</option>
              <option value="editor">Biên tập</option>
              <option value="viewer">Thành viên</option>
            </select>
          </label>
          <label className="members-ds-field">
            <span>Trạng thái</span>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="all">Tất cả</option>
              <option value="active">Đang hoạt động</option>
              <option value="invited">Đã mời</option>
            </select>
          </label>
          <button
            className="secondary-button members-reset-button"
            disabled={!hasFilter}
            type="button"
            onClick={() => {
              setSearch('');
              setRole('all');
              setStatus('all');
            }}
          >
            Xóa bộ lọc
          </button>
        </div>
        <div className="table-shell ds-table-frame">
          <table className="members-table ds-data-table">
            <thead>
              <tr>
                <th scope="col">Tên</th>
                <th scope="col">Email</th>
                <th scope="col">Vai trò</th>
                <th scope="col">Trạng thái</th>
                <th scope="col">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {tableBody({ ...q, data: filtered }, 5, (members) =>
                members.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <div className="member-identity">
                        <span aria-hidden="true" className="member-avatar">
                          {initials(m.name)}
                        </span>
                        <span className="member-name-stack">
                          <strong>{m.name}</strong>
                        </span>
                      </div>
                    </td>
                    <td className="mono-cell">{m.email}</td>
                    <td>
                      <span className={`member-role ${ROLE_CLASS[m.role.toLowerCase()] || 'member-role-member'}`}>
                        {ROLE_LABEL[m.role] || m.role}
                      </span>
                    </td>
                    <td>
                      <span
                        className={`member-role member-status ${
                          m.status === 'active' ? 'member-status-active' : 'member-status-invited'
                        }`}
                      >
                        {m.status === 'active' ? 'Đang hoạt động' : 'Đã mời'}
                      </span>
                    </td>
                    <td>
                      <div className="member-actions">
                        <button
                          aria-label={`Sửa ${m.name}`}
                          className="ghost-button btn-sm member-icon-action"
                          disabled={!canManage}
                          title={canManage ? `Sửa ${m.name}` : denyHint}
                          type="button"
                          onClick={() => setModal({ member: m })}
                        >
                          <PenIcon />
                          <span className="sr-only">Sửa</span>
                        </button>
                        <button
                          aria-label={`Xóa ${m.name}`}
                          className="ghost-button btn-sm member-icon-action member-icon-action-danger"
                          disabled={
                            !canManage || m.role.toLowerCase() === 'owner' || deleting === m.id
                          }
                          title={
                            !canManage
                              ? denyHint
                              : m.role.toLowerCase() === 'owner'
                                ? 'Chưa thể xóa thành viên này trước khi chuyển quyền chủ sở hữu.'
                                : `Xóa ${m.name}`
                          }
                          type="button"
                          onClick={() => remove(m)}
                        >
                          <TrashIcon />
                          <span className="sr-only">Xóa</span>
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
      <MemberModal
        open={Boolean(modal)}
        member={modal?.member ?? null}
        onClose={() => setModal(null)}
        onDone={q.reload}
      />
    </div>
  );
}
