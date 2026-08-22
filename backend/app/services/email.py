"""
Gửi email cho luồng auth — provider chọn bằng biến EMAIL_PROVIDER.

    console — in link ra log (mặc định khi dev, không cần cấu hình gì)
    smtp    — gửi qua SMTP
    resend  — gửi qua API Resend

Gửi lỗi KHÔNG làm hỏng request đang chạy: chỉ log ERROR, người dùng bấm
"gửi lại" được, còn admin thấy lỗi trong log.
"""
from __future__ import annotations

import logging
import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

from ..core.config import APP_PUBLIC_URL, EMAIL_FROM, EMAIL_PROVIDER

logger = logging.getLogger("eval_platform.email")


def build_link(path: str, token: str) -> str:
    """Dựng link tuyệt đối tới trang frontend kèm token."""
    return f"{APP_PUBLIC_URL}{path}?token={quote(token, safe='')}"


def verify_email_message(name: str, link: str) -> tuple[str, str]:
    subject = "Xác thực email — Eval Platform"
    body = (
        f"Chào {name},\n\n"
        "Bấm vào link dưới đây để xác thực email và kích hoạt tài khoản Eval Platform:\n\n"
        f"{link}\n\n"
        "Link có hiệu lực trong 24 giờ. Nếu bạn không đăng ký tài khoản, bỏ qua email này.\n"
    )
    return subject, body


def reset_password_message(name: str, link: str) -> tuple[str, str]:
    subject = "Đặt lại mật khẩu — Eval Platform"
    body = (
        f"Chào {name},\n\n"
        "Bấm vào link dưới đây để đặt mật khẩu mới:\n\n"
        f"{link}\n\n"
        "Link có hiệu lực trong 1 giờ và chỉ dùng được một lần. "
        "Nếu bạn không yêu cầu đổi mật khẩu, bỏ qua email này — mật khẩu hiện tại vẫn an toàn.\n"
    )
    return subject, body


def _build_mime(to: str, subject: str, body: str) -> str:
    """Dựng mail text/plain UTF-8. EmailMessage tự mã hoá header tiếng Việt."""
    msg = EmailMessage()
    msg["From"] = EMAIL_FROM
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body, charset="utf-8")
    return msg.as_string()


def _send_smtp(to: str, subject: str, body: str) -> None:
    host = os.environ.get("SMTP_HOST")
    if not host:
        raise RuntimeError("EMAIL_PROVIDER=smtp nhưng thiếu SMTP_HOST")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASSWORD")
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.starttls()
        if user and password:
            server.login(user, password)
        server.sendmail(EMAIL_FROM, [to], _build_mime(to, subject, body))


def _send_resend(to: str, subject: str, body: str) -> None:
    import httpx

    key = os.environ.get("RESEND_API_KEY")
    if not key:
        raise RuntimeError("EMAIL_PROVIDER=resend nhưng thiếu RESEND_API_KEY")
    res = httpx.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {key}"},
        json={"from": EMAIL_FROM, "to": [to], "subject": subject, "text": body},
        timeout=15,
    )
    res.raise_for_status()


def send(to: str, subject: str, body: str) -> None:
    """Gửi mail theo provider đang cấu hình. Nuốt mọi lỗi, chỉ log.

    smtplib chặn luồng, nhưng các endpoint gọi hàm này đều khai báo bằng `def`
    (không phải `async def`) nên FastAPI đã chạy chúng trong threadpool —
    không chặn event loop.
    """
    try:
        if EMAIL_PROVIDER == "console":
            logger.warning(
                "[email:console] to=%s from=%s subject=%s\n%s", to, EMAIL_FROM, subject, body
            )
        elif EMAIL_PROVIDER == "smtp":
            _send_smtp(to, subject, body)
        elif EMAIL_PROVIDER == "resend":
            _send_resend(to, subject, body)
        else:
            raise RuntimeError(f"EMAIL_PROVIDER không hợp lệ: '{EMAIL_PROVIDER}'")
    except Exception:
        logger.exception("Gửi email thất bại to=%s subject=%s", to, subject)
