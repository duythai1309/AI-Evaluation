import PageHeader from '../components/PageHeader.jsx';
import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import { api } from '../utils/api.js';
import BrandMark from '../components/BrandMark.jsx';

// Trang đăng nhập. Sau khi đăng nhập quay lại đúng trang người dùng định vào
// (ProtectedRoute nhét đường dẫn đó vào location.state.from).
export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState(null);
  const [unverified, setUnverified] = useState(false);
  const [resent, setResent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setUnverified(false);
    try {
      await login({ email, password, remember });
      navigate(location.state?.from?.pathname || '/projects', { replace: true });
    } catch (err) {
      setError(err.message);
      setUnverified(err.code === 'email_not_verified');
    } finally {
      setBusy(false);
    }
  }

  async function resend() {
    await api.resendVerification(email);
    setResent(true);
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <BrandMark />
          <p className="brand-name">Eval Platform</p>
        </div>
        <PageHeader title="Đăng nhập" description={<> Đăng nhập để truy cập workspace đánh giá AI của bạn. </>} />

        <form className="login-form" onSubmit={submit}>
          <div className="field-card">
            <label htmlFor="login-email">Email</label>
            <input
              autoComplete="email"
              autoFocus
              className="ds-input"
              id="login-email"
              placeholder="ban@congty.com"
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>

          <div className="field-card">
            <label htmlFor="login-password">Mật khẩu</label>
            <input
              autoComplete="current-password"
              className="ds-input"
              id="login-password"
              placeholder="••••••••"
              required
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <div className="login-form-row">
            <label className="login-remember">
              <input
                checked={remember}
                type="checkbox"
                onChange={(e) => setRemember(e.target.checked)}
              />
              Ghi nhớ đăng nhập
            </label>
            <Link className="login-forgot" to="/forgot-password">
              Quên mật khẩu?
            </Link>
          </div>

          {error && (
            <p className="login-error" role="alert">
              {error}
              {unverified && !resent && (
                <button className="login-forgot" type="button" onClick={resend}>
                  Gửi lại email xác thực
                </button>
              )}
              {resent && <span> Đã gửi lại. Kiểm tra hộp thư.</span>}
            </p>
          )}

          <button className="primary-button login-submit" disabled={busy} type="submit">
            {busy ? 'Đang đăng nhập…' : 'Đăng nhập'}
          </button>
        </form>

        <p className="login-alt">
          Chưa có tài khoản? <Link to="/register">Đăng ký</Link>
        </p>
      </div>
    </div>
  );
}
