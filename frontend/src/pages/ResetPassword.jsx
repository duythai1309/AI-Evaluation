import PageHeader from '../components/PageHeader.jsx';
import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../utils/api.js';
import BrandMark from '../components/BrandMark.jsx';

// Nhận ?token= từ link trong email. Đổi mật khẩu xong backend thu hồi mọi phiên
// nên phải đăng nhập lại — kể cả phiên của kẻ đã chiếm tài khoản.
export default function ResetPassword() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get('token') || '';
  const [password, setPassword] = useState('');
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.resetPassword({ token, password });
      navigate('/login', { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <BrandMark />
          <p className="brand-name">Eval Platform</p>
        </div>
        <PageHeader title="Đặt mật khẩu mới" />

        {token ? (
          <>
            <p className="login-subtitle">
              Sau khi đổi, mọi phiên đăng nhập hiện có sẽ bị đăng xuất.
            </p>
            <form className="login-form" onSubmit={submit}>
              <div className="field-card">
                <label htmlFor="reset-password">Mật khẩu mới</label>
                <input
                  autoComplete="new-password"
                  autoFocus
                  className="ds-input"
                  id="reset-password"
                  minLength={10}
                  placeholder="Tối thiểu 10 ký tự"
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              {error && (
                <p className="login-error" role="alert">
                  {error}
                </p>
              )}
              <button className="primary-button login-submit" disabled={busy} type="submit">
                {busy ? 'Đang đổi…' : 'Đổi mật khẩu'}
              </button>
            </form>
          </>
        ) : (
          <p className="login-error" role="alert">
            Link không hợp lệ — thiếu token. Yêu cầu link mới ở trang Quên mật khẩu.
          </p>
        )}

        <p className="login-alt">
          <Link to="/forgot-password">Yêu cầu link mới</Link> ·{' '}
          <Link to="/login">Đăng nhập</Link>
        </p>
      </div>
    </div>
  );
}
