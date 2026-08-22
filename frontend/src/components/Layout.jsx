import { useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import Sidebar from './Sidebar.jsx';

export default function Layout({ children }) {
  const location = useLocation();

  // Scroll to top on route change, mirroring the original app behaviour.
  useEffect(() => {
    const main = document.querySelector('.portal-main');
    if (main) main.scrollTop = 0;
    window.scrollTo(0, 0);
  }, [location.pathname]);

  return (
    <div className="portal-shell">
      <Sidebar />
      <main className="portal-main">{children}</main>
    </div>
  );
}
