import { createContext, useCallback, useContext } from 'react';
import { matchPath, useLocation } from 'react-router-dom';
import { api, DEFAULT_PROJECT_SLUG, setProjectSlug } from '../utils/api.js';
import { useApi } from '../hooks/useApi.js';

// Thông tin project hiện tại (fetch 1 lần, dùng chung cho Sidebar + pages).
const ProjectContext = createContext({
  slug: null,
  project: null,
  stats: null,
  role: null,
  loading: true,
  reload: () => {},
});

// null ở /projects và /projects/new — hai trang này không thuộc project nào.
// Gọi overview ở đó sẽ nhận 404 vì user không phải member của slug mặc định.
function slugFromPath(pathname) {
  const m =
    matchPath('/projects/:slug/*', pathname) ?? matchPath('/projects/:slug', pathname);
  const slug = m?.params?.slug;
  return slug && slug !== 'new' ? slug : null;
}

export function ProjectProvider({ children }) {
  const { pathname } = useLocation();
  const slug = slugFromPath(pathname);
  // Set trước khi children render để mọi api.xxx() trỏ đúng project
  setProjectSlug(slug ?? DEFAULT_PROJECT_SLUG);

  const fetcher = useCallback(
    () => (slug ? api.overview() : Promise.resolve(null)),
    [slug]
  );
  const { data, loading, reload } = useApi(fetcher, [slug]);

  const value = {
    slug,
    project: data?.project ?? null,
    stats: data?.stats ?? null,
    // Vai trò của user đăng nhập trong project này — dùng để ẩn/disable nút ghi
    role: data?.project?.role ?? null,
    loading,
    reload,
  };
  return (
    <ProjectContext.Provider value={value}>
      {/* key=slug: đổi project thì remount toàn bộ pages -> useApi refetch */}
      <div key={slug ?? 'none'} style={{ display: 'contents' }}>
        {children}
      </div>
    </ProjectContext.Provider>
  );
}

export const useProject = () => useContext(ProjectContext);
