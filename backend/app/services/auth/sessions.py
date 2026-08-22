"""Phiên đăng nhập: login, refresh có xoay token, logout, me."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException, Response

from ...core.config import (
    AUTH_ACCESS_TTL_MIN,
    AUTH_COOKIE_NAME,
    AUTH_COOKIE_SAMESITE,
    AUTH_COOKIE_SECURE,
    AUTH_REFRESH_TTL_DAYS,
)
from ...core.security import encode_access_token, new_opaque_token, sha256, verify_password
from ...repositories import auth as authModel, project as projectModel, user as userModel
from ...schemas.auth import LoginIn

logger = logging.getLogger("eval_platform.auth")

# Sai email và sai mật khẩu phải trả CÙNG một thông báo — không để dò tài khoản.
_BAD_CREDENTIALS = "Email hoặc mật khẩu không đúng."

# Cookie chỉ gửi kèm cho các endpoint auth, không đính vào mọi request /api/*
COOKIE_PATH = "/api/auth"


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    """Lọc bỏ password_hash và các cột nội bộ trước khi trả ra API."""
    return {
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "is_superuser": bool(user.get("is_superuser")),
    }


def _issue_session(
    user_id: str,
    user_agent: Optional[str],
    ip: Optional[str],
    rotated_from: Optional[str] = None,
) -> str:
    raw, hashed = new_opaque_token()
    authModel.create_session(
        user_id,
        hashed,
        datetime.now(timezone.utc) + timedelta(days=AUTH_REFRESH_TTL_DAYS),
        rotated_from=rotated_from,
        user_agent=(user_agent or "")[:300] or None,
        ip=ip,
    )
    return raw


def set_refresh_cookie(response: Response, raw: str, remember: bool) -> None:
    """remember=False -> session cookie, đóng trình duyệt là mất."""
    response.set_cookie(
        AUTH_COOKIE_NAME,
        raw,
        httponly=True,
        secure=AUTH_COOKIE_SECURE,
        samesite=AUTH_COOKIE_SAMESITE,
        path=COOKIE_PATH,
        max_age=AUTH_REFRESH_TTL_DAYS * 24 * 3600 if remember else None,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        AUTH_COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        secure=AUTH_COOKIE_SECURE,
        samesite=AUTH_COOKIE_SAMESITE,
    )


def session_payload(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "access_token": encode_access_token(user["id"]),
        "expires_in": AUTH_ACCESS_TTL_MIN * 60,
        "user": public_user(user),
    }


def start_session(
    user: dict[str, Any], user_agent: Optional[str], ip: Optional[str]
) -> tuple[dict[str, Any], str]:
    """Mở phiên cho user đã xác định danh tính (dùng sau khi xác thực email)."""
    raw = _issue_session(user["id"], user_agent, ip)
    userModel.touch_login(user["id"])
    return session_payload(user), raw


def login(
    payload: LoginIn, user_agent: Optional[str], ip: Optional[str]
) -> tuple[dict[str, Any], str]:
    """Trả (payload phiên, refresh token thô)."""
    user = userModel.find_by_email(str(payload.email))
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail=_BAD_CREDENTIALS)
    if user["status"] != "active":
        raise HTTPException(status_code=403, detail="Tài khoản đã bị vô hiệu hoá.")
    if user["email_verified_at"] is None:
        # Lộ ra rằng email này tồn tại — đánh đổi có ý thức để hiện nút "gửi lại"
        raise HTTPException(
            status_code=403,
            detail={
                "message": "Email chưa được xác thực. Kiểm tra hộp thư hoặc gửi lại link.",
                "code": "email_not_verified",
            },
        )
    return start_session(user, user_agent, ip)


def refresh(
    raw_token: Optional[str], user_agent: Optional[str], ip: Optional[str]
) -> tuple[dict[str, Any], str]:
    """Xoay refresh token. Token đã thu hồi mà bị dùng lại -> huỷ toàn bộ phiên."""
    if not raw_token:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập.")
    session = authModel.find_session(sha256(raw_token))
    if session is None:
        raise HTTPException(status_code=401, detail="Phiên không hợp lệ.")
    if session["revoked_at"] is not None:
        logger.warning(
            "Refresh token đã thu hồi bị dùng lại user_id=%s session=%s — huỷ toàn bộ phiên",
            session["user_id"],
            session["id"],
        )
        authModel.revoke_all_sessions(session["user_id"])
        raise HTTPException(status_code=401, detail="Phiên không hợp lệ.")
    if session["expires_at"] <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Phiên đã hết hạn.")

    user = userModel.find_by_id(session["user_id"])
    if user is None or user["status"] != "active":
        raise HTTPException(status_code=401, detail="Phiên không hợp lệ.")

    authModel.revoke_session(session["id"])
    raw = _issue_session(user["id"], user_agent, ip, rotated_from=session["id"])
    return session_payload(user), raw


def logout(raw_token: Optional[str]) -> None:
    if not raw_token:
        return
    session = authModel.find_session(sha256(raw_token))
    if session is not None:
        authModel.revoke_session(session["id"])


def me(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "user": public_user(user),
        "projects": projectModel.find_all_for_user(user["id"]),
    }
