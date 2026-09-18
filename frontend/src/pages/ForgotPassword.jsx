import PageHeader from '../components/PageHeader.jsx';
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../utils/api.js';
import BrandMark from '../components/BrandMark.jsx';

// Backend luôn trả 202 dù email có tồn tại hay không, nên màn xác nhận ở đây
// cũng phải nói chung chung — không xác nhận gián tiếp là email có thật.
export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.forgotPassword(email);
      setSent(true);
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
        <PageHeader title="Quên mật khẩu" />

        {sent ? (
          <p className="login-subtitle">
            Nếu <strong>{email}</strong> là tài khoản hợp lệ, chúng tôi đã gửi link đặt lại
            mật khẩu. Link có hiệu lực trong 1 giờ.
          </p>
        ) : (
          <>
            <p className="login-subtitle">
              Nhập email của bạn, chúng tôi sẽ gửi link đặt lại mật khẩu.
            </p>
            <form className="login-form" onSubmit={submit}>
              <div className="field-card">
                <label htmlFor="forgot-email">Email</label>
                <input
                  autoComplete="email"
                  autoFocus
                  className="ds-input"
                  id="forgot-email"
                  placeholder="ban@congty.com"
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
              <button className="primary-button login-submit" disabled={busy} type="submit">
                {busy ? 'Đang gửi…' : 'Gửi link đặt lại'}
              </button>
            </form>
          </>
        )}

        <p className="login-alt">
          <Link to="/login">Quay lại đăng nhập</Link>
        </p>
      </div>
    </div>
  );
}
