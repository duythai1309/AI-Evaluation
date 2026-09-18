import { useEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { useProject } from '../context/ProjectContext.jsx';
import { useAssistant } from '../features/assistant/AssistantProvider.jsx';

// Lucide icons (inline, matching the original markup)
const Icon = ({ paths, extra }) => (
  <svg
    xmlns="http://www.w3.org/2000/svg"
    width="16"
    height="16"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {paths}
    {extra}
  </svg>
);

const icons = {
  users: (
    <>
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </>
  ),
  tags: (
    <>
      <path d="m15 5 6.3 6.3a2.4 2.4 0 0 1 0 3.4L17 19" />
      <path d="M9.586 5.586A2 2 0 0 0 8.172 5H3a1 1 0 0 0-1 1v5.172a2 2 0 0 0 .586 1.414L8.29 18.29a2.426 2.426 0 0 0 3.42 0l3.58-3.58a2.426 2.426 0 0 0 0-3.42z" />
      <circle cx="6.5" cy="9.5" r=".5" fill="currentColor" />
    </>
  ),
  brain: (
    <>
      <path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z" />
      <path d="M9 13a4.5 4.5 0 0 0 3-4" />
      <path d="M6.003 5.125A3 3 0 0 0 6.401 6.5" />
      <path d="M3.477 10.896a4 4 0 0 1 .585-.396" />
      <path d="M6 18a4 4 0 0 1-1.967-.516" />
      <path d="M12 13h4" />
      <path d="M12 18h6a2 2 0 0 1 2 2v1" />
      <path d="M12 8h8" />
      <path d="M16 8V5a2 2 0 0 1 2-2" />
      <circle cx="16" cy="13" r=".5" />
      <circle cx="18" cy="3" r=".5" />
      <circle cx="20" cy="21" r=".5" />
      <circle cx="20" cy="8" r=".5" />
    </>
  ),
  bot: (
    <>
      <path d="M12 8V4H8" />
      <rect width="16" height="12" x="4" y="8" rx="2" />
      <path d="M2 14h2" />
      <path d="M20 14h2" />
      <path d="M15 13v2" />
      <path d="M9 13v2" />
    </>
  ),
  flask: (
    <>
      <path d="M14 2v6a2 2 0 0 0 .245.96l5.51 10.08A2 2 0 0 1 18 22H6a2 2 0 0 1-1.755-2.96l5.51-10.08A2 2 0 0 0 10 8V2" />
      <path d="M6.453 15h11.094" />
      <path d="M8.5 2h7" />
    </>
  ),
  clipboardCheck: (
    <>
      <rect width="8" height="4" x="8" y="2" rx="1" ry="1" />
      <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
      <path d="m9 14 2 2 4-4" />
    </>
  ),
  database: (
    <>
      <ellipse cx="12" cy="5" rx="9" ry="3" />
      <path d="M3 5V19A9 3 0 0 0 21 19V5" />
      <path d="M3 12A9 3 0 0 0 21 12" />
    </>
  ),
  chart: (
    <>
      <path d="M12 16v5" />
      <path d="M16 14v7" />
      <path d="M20 10v11" />
      <path d="m22 3-8.646 8.646a.5.5 0 0 1-.708 0L9.354 8.354a.5.5 0 0 0-.707 0L2 15" />
      <path d="M4 18v3" />
      <path d="M8 14v7" />
    </>
  ),
  sliders: (
    <>
      <line x1="21" x2="14" y1="4" y2="4" />
      <line x1="10" x2="3" y1="4" y2="4" />
      <line x1="21" x2="12" y1="12" y2="12" />
      <line x1="8" x2="3" y1="12" y2="12" />
      <line x1="21" x2="16" y1="20" y2="20" />
      <line x1="12" x2="3" y1="20" y2="20" />
      <line x1="14" x2="14" y1="2" y2="6" />
      <line x1="8" x2="8" y1="10" y2="14" />
      <line x1="16" x2="16" y1="18" y2="22" />
    </>
  ),
  activity: <path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2" />,
  sparkles: (
    <>
      <path d="m12 3-1.6 4.4L6 9l4.4 1.6L12 15l1.6-4.4L18 9l-4.4-1.6Z" />
      <path d="m19 15-.8 2.2L16 18l2.2.8L19 21l.8-2.2L22 18l-2.2-.8Z" />
      <path d="m5 2-.6 1.4L3 4l1.4.6L5 6l.6-1.4L7 4l-1.4-.6Z" />
    </>
  ),
};

// Chip người dùng ghim đáy sidebar — hiển thị người ĐANG ĐĂNG NHẬP
// (avatar chữ cái đầu, tên · vai trò trong project); bấm mở menu: email,
// Members, đổi dự án, đăng xuất.
function SidebarUser({ slug, fallbackRole, onNavigate }) {
  const { user, logout } = useAuth();
  const [menu, setMenu] = useState(false);
  const wrapRef = useRef(null);

  // Đổi project thì đóng menu đang mở
  useEffect(() => {
    setMenu(false);
  }, [slug]);

  // Popup: đóng khi bấm ra ngoài hoặc nhấn Esc
  useEffect(() => {
    if (!menu) return undefined;
    const onDown = (e) => {
      if (!wrapRef.current?.contains(e.target)) setMenu(false);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') setMenu(false);
    };
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [menu]);

  const name = user?.name || 'Người dùng';
  const close = () => {
    setMenu(false);
    onNavigate?.();
  };

  return (
    <div className="sidebar-user-wrap" ref={wrapRef}>
      {menu && (
        <div className="sidebar-user-menu" role="menu">
          <p className="sidebar-user-email" title={user?.email}>
            {user?.email}
          </p>
          <NavLink role="menuitem" to={`/projects/${slug}/members`} onClick={close}>
            Thành viên project
          </NavLink>
          <NavLink role="menuitem" to={`/projects?current=${slug}`} onClick={close}>
            Chuyển dự án
          </NavLink>
          <button className="sidebar-logout" role="menuitem" type="button" onClick={logout}>
            Đăng xuất
          </button>
        </div>
      )}
      <button
        aria-expanded={menu}
        aria-haspopup="menu"
        className="sidebar-user"
        type="button"
        onClick={() => setMenu((v) => !v)}
      >
        <span aria-hidden="true" className="sidebar-user-avatar">
          {name.trim().charAt(0).toUpperCase()}
        </span>
        <span className="sidebar-user-line">
          <span className="sidebar-user-name">{name}</span>
          <span className="sidebar-user-plan">· {fallbackRole ?? 'Thành viên'}</span>
        </span>
        <svg
          aria-hidden="true"
          className={`sidebar-user-caret${menu ? ' is-open' : ''}`}
          fill="none"
          height="15"
          stroke="currentColor"
          strokeLinecap="round"
          strokeLinejoin="round"
          strokeWidth="2"
          viewBox="0 0 24 24"
          width="15"
          xmlns="http://www.w3.org/2000/svg"
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>
    </div>
  );
}

// Link theo project đang mở — base = /projects/:slug
const sections = (base) => [
  {
    title: 'Workspace',
    items: [
      { label: 'Members', to: `${base}/members`, icon: 'users' },
      { label: 'Tags & Labels', to: `${base}/settings/tags-labels`, icon: 'tags' },
    ],
  },
  {
    title: 'Setup',
    items: [
      { label: 'LLM Models', to: `${base}/setup/models`, icon: 'brain' },
      { label: 'Connectors', to: `${base}/setup/agents`, icon: 'bot' },
      { label: 'Evaluators', to: `${base}/setup/metrics`, icon: 'flask' },
      { label: 'Evaluation Set', to: `${base}/setup/evaluators`, icon: 'clipboardCheck' },
    ],
  },
  {
    title: 'Runs',
    items: [
      { label: 'Datasets', to: `${base}/runs/datasets`, icon: 'database' },
      { label: 'Golden Dataset', to: `${base}/runs/golden`, icon: 'clipboardCheck' },
      { label: 'Offline Eval', to: `${base}/runs`, icon: 'chart', end: true },
    ],
  },
  {
    title: 'Production',
    items: [
      { label: 'Online Eval Setup', to: `${base}/production/setup`, icon: 'sliders' },
      { label: 'Online Eval', to: `${base}/production/evals`, icon: 'activity' },
    ],
  },
  {
    title: 'Data',
    items: [
      { label: 'Evaluators Builder', to: `${base}/data/builder`, icon: 'flask' },
      { label: 'Data Builder', to: `${base}/data/data-builder`, icon: 'database' },
      { label: 'Eval Evalain', to: `${base}/data/evalain`, icon: 'bot' },
      { label: 'Data Source', to: `${base}/data/sources`, icon: 'bot' },
    ],
  },
];

const COLLAPSE_KEY = 'eval-platform:sidebar-collapsed';

export default function Sidebar() {
  const [open, setOpen] = useState(false);
  // Lười khởi tạo để đọc localStorage đúng một lần, tránh nháy từ mở sang thu
  // ở lần render đầu.
  const [collapsed, setCollapsed] = useState(() => {
    try {
      const saved = localStorage.getItem(COLLAPSE_KEY);
      // Chưa có lựa chọn lưu từ trước -> MẶC ĐỊNH mở rộng. Thu gọn/mở rộng
      // CHỈ qua nút toggle — không tự nở ra khi trỏ chuột vào.
      return saved === null ? false : saved === '1';
    } catch {
      return false; // Safari chặn storage ở chế độ riêng tư
    }
  });
  const { slug, project } = useProject();
  const assistant = useAssistant();
  const SECTIONS = sections(`/projects/${slug}`);

  const toggleCollapsed = () => {
    setCollapsed((v) => {
      const next = !v;
      try {
        localStorage.setItem(COLLAPSE_KEY, next ? '1' : '0');
      } catch {
        /* không lưu được thì vẫn đổi trong phiên này */
      }
      return next;
    });
  };

  return (
    <aside
      className="portal-sidebar"
      aria-label="Điều hướng Eval Platform"
      data-collapsed={collapsed ? 'true' : 'false'}
    >
      <div className="sidebar-drawer" data-sidebar-drawer={open ? 'open' : 'closed'}>
        <div className="sidebar-drawer-bar">
          <button
            aria-controls="sidebar-drawer-panel"
            aria-expanded={open}
            aria-label="Mở menu"
            className="sidebar-drawer-toggle"
            type="button"
            onClick={() => setOpen(true)}
          >
            <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <line x1="4" x2="20" y1="12" y2="12" />
              <line x1="4" x2="20" y1="6" y2="6" />
              <line x1="4" x2="20" y1="18" y2="18" />
            </svg>
            <span>Menu</span>
          </button>
        </div>
        <div className="sidebar-drawer-panel" id="sidebar-drawer-panel">
          <button aria-label="Đóng sidebar" className="sidebar-drawer-close" type="button" onClick={() => setOpen(false)}>
            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M18 6 6 18" />
              <path d="m6 6 12 12" />
            </svg>
            <span className="sr-only">Đóng sidebar</span>
          </button>

          {/* Brand kiểu Kiln: logo nhỏ + wordmark font-light, không viền dưới */}
          <div className="sidebar-brand">
            <div className="brand-mark" aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="m12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Z" />
                <path d="M12 12 20 7.5" />
                <path d="M12 12v9" />
                <path d="M12 12 4 7.5" />
              </svg>
            </div>
            <div>
              <p className="brand-name">eval platform</p>
            </div>
            <button
              aria-label={collapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar'}
              aria-pressed={collapsed}
              className="sidebar-collapse-toggle"
              title={collapsed ? 'Mở rộng sidebar' : 'Thu gọn sidebar'}
              type="button"
              onClick={toggleCollapsed}
            >
              <svg
                aria-hidden="true"
                fill="none"
                height="16"
                stroke="currentColor"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                viewBox="0 0 24 24"
                width="16"
                xmlns="http://www.w3.org/2000/svg"
              >
                <rect width="18" height="18" x="3" y="3" rx="2" />
                <path d="M9 3v18" />
                {/* Mũi tên đổi chiều theo trạng thái để nút tự nói nó sẽ làm gì */}
                {collapsed ? <path d="m14 9 3 3-3 3" /> : <path d="m17 9-3 3 3 3" />}
              </svg>
            </button>
          </div>

          <NavLink
            to={`/projects?current=${slug}`}
            className="sidebar-project sidebar-project-active"
            aria-label="Mở danh sách dự án"
            title="Chuyển dự án"
          >
            {/* Kiểu "task selector" của Kiln: 2 dòng tên project / vai trò, mũi tên ⇕ bên phải (CSS) */}
            <p className="sidebar-project-label">Project</p>
            <p className="sidebar-project-name">{project?.name ?? '…'}</p>
            <span className="sidebar-role">{project?.role ?? 'Thành viên'}</span>
            {/* Chỉ hiện khi sidebar thu gọn — CSS lo phần ẩn/hiện */}
            <span aria-hidden="true" className="sidebar-project-initial">
              {(project?.name ?? '?').trim().charAt(0).toUpperCase()}
            </span>
          </NavLink>

          {assistant?.enabled && (
            <div className="assistant-sidebar-entry">
              <button
                type="button"
                className={`nav-item assistant-sidebar-button${
                  assistant.open && assistant.available ? ' nav-item-active' : ''
                }`}
                aria-expanded={assistant.available && assistant.open}
                aria-controls="eval-platform-assistant-panel"
                aria-label={!assistant.available ? 'AI Evalain không khả dụng trên màn Eval Evalain' : undefined}
                disabled={!assistant.available}
                title={
                  !assistant.available
                    ? 'AI Evalain không được phép truy cập màn Eval Evalain'
                    : collapsed ? 'AI Evalain' : undefined
                }
                onClick={() => {
                  if (!assistant.available) return;
                  assistant.setOpen(!assistant.open);
                  setOpen(false);
                }}
              >
                <Icon paths={icons.sparkles} />
                <span>AI Evalain</span>
              </button>
            </div>
          )}

          <nav className="sidebar-nav" aria-label="Nhóm điều hướng">
            {SECTIONS.map((section) => (
              <section className="nav-section" key={section.title}>
                <h2 className="nav-section-title">{section.title}</h2>
                <div className="nav-items">
                  {section.items.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      end={item.end}
                      className={({ isActive }) => 'nav-item' + (isActive ? ' nav-item-active' : '')}
                      // Lúc thu gọn chỉ còn icon, tooltip là thứ duy nhất cho biết
                      // mục nào là mục nào.
                      title={collapsed ? item.label : undefined}
                      onClick={() => setOpen(false)}
                    >
                      <Icon paths={icons[item.icon]} />
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
                </div>
              </section>
            ))}
          </nav>

          <SidebarUser
            fallbackRole={project?.role}
            slug={slug}
            onNavigate={() => setOpen(false)}
          />
        </div>
      </div>
    </aside>
  );
}
