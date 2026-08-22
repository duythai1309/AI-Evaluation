"""Quên mật khẩu và đặt lại mật khẩu."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from ...core.security import hash_password, new_opaque_token, sha256
from ...repositories import auth as authModel, user as userModel
from .. import email as emailService

logger = logging.getLogger("eval_platform.auth")

RESET_TTL_HOURS = 1


def forgot(addr: str) -> None:
    """Gửi link đặt lại mật khẩu. Luôn im lặng thành công — không để dò tài khoản."""
    user = userModel.find_by_email(addr)
    if user is None or user["status"] != "active":
        return
    raw, hashed = new_opaque_token()
    authModel.create_token(
        user["id"],
        "reset_password",
        hashed,
        datetime.now(timezone.utc) + timedelta(hours=RESET_TTL_HOURS),
    )
    subject, body = emailService.reset_password_message(
        user["name"], emailService.build_link("/reset-password", raw)
    )
    emailService.send(user["email"], subject, body)
    logger.info("Đã gửi link đặt lại mật khẩu user_id=%s", user["id"])


def reset(token: str, new_password: str) -> None:
    """Đặt mật khẩu mới rồi thu hồi TẤT CẢ phiên — kể cả phiên của kẻ tấn công."""
    user_id = authModel.consume_token(sha256(token), "reset_password")
    if user_id is None:
        raise HTTPException(
            status_code=400, detail="Link đặt lại mật khẩu không hợp lệ hoặc đã hết hạn."
        )
    userModel.set_password(user_id, hash_password(new_password))
    authModel.revoke_all_sessions(user_id)
    logger.info("Đã đổi mật khẩu và thu hồi mọi phiên user_id=%s", user_id)
