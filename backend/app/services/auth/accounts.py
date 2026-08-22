"""Đăng ký tài khoản và xác thực email."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from ...core.config import AUTH_ALLOWED_EMAIL_DOMAINS
from ...core.security import hash_password, new_opaque_token, sha256
from ...repositories import auth as authModel, user as userModel
from ...schemas.auth import RegisterIn
from .. import email as emailService

logger = logging.getLogger("eval_platform.auth")

VERIFY_TTL_HOURS = 24


def _assert_domain_allowed(addr: str) -> None:
    """Chặn email ngoài whitelist. Danh sách rỗng = chặn tất cả (fail-closed)."""
    domain = addr.rsplit("@", 1)[-1].lower()
    if domain not in AUTH_ALLOWED_EMAIL_DOMAINS:
        raise HTTPException(
            status_code=422,
            detail="Email không thuộc domain được phép đăng ký. Liên hệ quản trị viên.",
        )


def _issue_verify_token(user: dict[str, Any]) -> None:
    raw, hashed = new_opaque_token()
    authModel.create_token(
        user["id"],
        "verify_email",
        hashed,
        datetime.now(timezone.utc) + timedelta(hours=VERIFY_TTL_HOURS),
    )
    subject, body = emailService.verify_email_message(
        user["name"], emailService.build_link("/verify-email", raw)
    )
    emailService.send(user["email"], subject, body)


def register(payload: RegisterIn) -> dict[str, str]:
    addr = str(payload.email).strip().lower()
    _assert_domain_allowed(addr)
    user = userModel.create(addr, payload.name, hash_password(payload.password))
    if user is None:
        raise HTTPException(status_code=409, detail="Email này đã được đăng ký.")
    _issue_verify_token(user)
    logger.info("Đăng ký tài khoản mới email=%s", addr)
    return {"message": "Đã gửi email xác thực. Kiểm tra hộp thư để kích hoạt tài khoản."}


def verify_email(token: str) -> dict[str, Any]:
    """Trả dòng user đã xác thực. Token chỉ dùng được một lần."""
    user_id = authModel.consume_token(sha256(token), "verify_email")
    if user_id is None:
        raise HTTPException(
            status_code=400, detail="Link xác thực không hợp lệ hoặc đã hết hạn."
        )
    userModel.mark_verified(user_id)
    user = userModel.find_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Tài khoản không còn tồn tại.")
    return user


def resend_verification(addr: str) -> None:
    """Luôn im lặng thành công — không tiết lộ email có tồn tại hay không."""
    user = userModel.find_by_email(addr)
    if user and user["email_verified_at"] is None:
        _issue_verify_token(user)
