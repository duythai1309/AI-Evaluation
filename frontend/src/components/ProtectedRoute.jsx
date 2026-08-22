import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { ProjectProvider } from '../context/ProjectContext.jsx';
import { AssistantProvider } from '../features/assistant/AssistantProvider.jsx';
import AssistantPanel from '../features/assistant/AssistantPanel.jsx';
import '../features/assistant/assistant.css';

// Layout route cho vùng đã đăng nhập. ProjectProvider nằm TRONG đây để trang
// /login không gọi api.overview() rồi nhận 401.
export default function ProtectedRoute() {
  const { status } = useAuth();
  const location = useLocation();

  if (status === 'loading') {
    return <div className="auth-boot">Đang tải phiên đăng nhập…</div>;
  }
  if (status === 'anon') {
    return <Navigate replace state={{ from: location }} to="/login" />;
  }
  return (
    <ProjectProvider>
      <AssistantProvider>
        <Outlet />
        <AssistantPanel />
      </AssistantProvider>
    </ProjectProvider>
  );
}
