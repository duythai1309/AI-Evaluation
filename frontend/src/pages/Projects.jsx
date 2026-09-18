import { Link } from 'react-router-dom';
import PageHeader from '../components/PageHeader.jsx';
import { tableBody } from '../components/DataState.jsx';
import { PlusIcon, ArrowRightIcon } from '../components/Icons.jsx';
import { api } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';

export default function Projects() {
  const q = useApi(api.projects);
  // Sau khi lọc theo membership, user mới sẽ không thấy project nào.
  const isEmpty = !q.loading && !q.error && (q.data ?? []).length === 0;

  return (
    <div className="page-shell p4-page projects-page-card">
      <PageHeader
        breadcrumbs={[{ label: "Workspace" }]}
        title="Projects"
        subtitle="Chọn workspace để tiếp tục thiết lập model, dataset, run và production evaluation."
        actions={
          <Link className="primary-button" to="/projects/new">
            <PlusIcon />
            Add project
          </Link>
        }
      />
      <section className="workspace-panel" aria-labelledby="project-list-title">
        <div className="panel-toolbar">
          <div>
            <h2 id="project-list-title">Project list</h2>
            <p>Các project bạn được phép truy cập trong V-Portal Eval Console.</p>
          </div>
        </div>
        {isEmpty ? (
          <div className="projects-empty empty-intro">
            <h2>Chưa có project nào</h2>
            <p>
              Bạn chưa là thành viên của project nào. Tạo project mới để bắt đầu, hoặc nhờ
              quản trị viên mời bạn vào một project sẵn có.
            </p>
            <Link className="primary-button" to="/projects/new">
              <PlusIcon />
              Tạo project
            </Link>
          </div>
        ) : (
        <div className="table-shell">
          <table>
            <thead>
              <tr>
                <th scope="col">Project</th>
                <th scope="col">Trạng thái</th>
                <th scope="col">Vai trò</th>
                <th aria-label="Mở" scope="col" />
              </tr>
            </thead>
            <tbody>
              {tableBody(q, 4, (projects) =>
                projects.map((p) => (
                  <tr key={p.slug}>
                    <td>
                      <Link className="link-button" to={`/projects/${p.slug}`}>
                        {p.name}
                      </Link>
                    </td>
                    <td>
                      <span className={`status-badge ${p.active ? 'status-badge-active' : ''}`}>
                        {p.active ? 'Đang hoạt động' : 'Tạm dừng'}
                      </span>
                    </td>
                    <td>{p.role}</td>
                    <td>
                      <Link aria-label={`Mở ${p.name}`} className="icon-button" to={`/projects/${p.slug}`}>
                        <ArrowRightIcon />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        )}
      </section>
    </div>
  );
}
