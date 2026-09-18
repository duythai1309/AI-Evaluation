import PageHeader from '../components/PageHeader.jsx';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext.jsx';
import BrandMark from '../components/BrandMark.jsx';

// Đăng ký chỉ nhận email thuộc domain trong AUTH_ALLOWED_EMAIL_DOMAINS.
// Đăng ký xong CHƯA đăng nhập được — phải bấm link xác thực trong email.
export default function Register() {
  const { register } = useAuth();
  const [form, setForm] = useState({ name: '', email: '', password: '' });
  const [error, setError] = useState(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(form);
      setDone(true);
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

        {done ? (
          <>
            <PageHeader title="Kiểm tra hộp thư" description={<>
              Đã gửi link xác thực tới <strong>{form.email}</strong>. Bấm vào link trong
              email để kích hoạt tài khoản, sau đó đăng nhập.
             </>} />
            <p className="login-alt">
              <Link to="/login">Quay lại đăng nhập</Link>
            </p>
          </>
        ) : (
          <>
            <PageHeader title="Đăng ký" description={<>
              Dùng email công ty của bạn để tạo tài khoản Eval Platform.
             </>} />

            <form className="login-form" onSubmit={submit}>
              <div className="field-card">
                <label htmlFor="reg-name">Họ tên</label>
                <input
                  autoComplete="name"
                  autoFocus
                  className="ds-input"
                  id="reg-name"
                  placeholder="Nguyễn Văn A"
                  required
                  value={form.name}
                  onChange={set('name')}
                />
              </div>

              <div className="field-card">
                <label htmlFor="reg-email">Email</label>
                <input
                  autoComplete="email"
                  className="ds-input"
                  id="reg-email"
                  placeholder="ban@congty.com"
                  required
                  type="email"
                  value={form.email}
                  onChange={set('email')}
                />
              </div>

              <div className="field-card">
                <label htmlFor="reg-password">Mật khẩu</label>
                <input
                  autoComplete="new-password"
                  className="ds-input"
                  id="reg-password"
                  minLength={10}
                  placeholder="Tối thiểu 10 ký tự"
                  required
                  type="password"
                  value={form.password}
                  onChange={set('password')}
                />
              </div>

              {error && (
                <p className="login-error" role="alert">
                  {error}
                </p>
              )}

              <button className="primary-button login-submit" disabled={busy} type="submit">
                {busy ? 'Đang tạo tài khoản…' : 'Đăng ký'}
              </button>
            </form>

            <p className="login-alt">
              Đã có tài khoản? <Link to="/login">Đăng nhập</Link>
            </p>
          </>
        )}
      </div>
    </div>
  );
}
