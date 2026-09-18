import PageHeader from '../components/PageHeader.jsx';
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { api } from '../utils/api.js';
import BrandMark from '../components/BrandMark.jsx';

// Nhận ?token= từ link trong email, xác thực rồi vào thẳng app.
export default function VerifyEmail() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { setSession } = useAuth();
  const [error, setError] = useState(null);
  // StrictMode ở dev chạy effect hai lượt, mà token chỉ dùng được một lần —
  // không chặn thì lượt thứ hai sẽ báo lỗi giả "link đã hết hạn".
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;
    started.current = true;

    const token = params.get('token');
    if (!token) {
      setError('Link xác thực không hợp lệ — thiếu token.');
      return;
    }
    api
      .verifyEmail(token)
      .then((data) => {
        setSession(data);
        navigate('/projects', { replace: true });
      })
      .catch((err) => setError(err.message));
  }, [params, navigate, setSession]);

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <BrandMark />
          <p className="brand-name">Eval Platform</p>
        </div>
        <PageHeader title="Xác thực email" />
        {error ? (
          <>
            <p className="login-error" role="alert">
              {error}
            </p>
            <p className="login-alt">
              <Link to="/login">Quay lại đăng nhập</Link>
            </p>
          </>
        ) : (
          <p className="login-subtitle">Đang xác thực…</p>
        )}
      </div>
    </div>
  );
}
