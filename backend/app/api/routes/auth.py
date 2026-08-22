"""Routes nhóm Auth — đăng ký, xác thực email, phiên đăng nhập.

Router này include RIÊNG trong main.py và KHÔNG gắn dependency phân quyền:
các endpoint ở đây phải vào được khi chưa đăng nhập.
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from ...core.config import AUTH_COOKIE_NAME
from ...schemas.auth import EmailIn, LoginIn, RegisterIn, ResetPasswordIn, TokenIn
from ...services.auth import accounts, passwords, rate_limit, sessions
from ..deps import CurrentUser

router = APIRouter()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _guard(bucket: str, key: str, limit: int, window: int) -> None:
    if not rate_limit.hit(bucket, key, limit, window):
        raise HTTPException(
            status_code=429, detail="Thử quá nhiều lần. Đợi một lát rồi thử lại."
        )


@router.post("/api/auth/register", status_code=201, tags=["Auth"])
def register(payload: RegisterIn, request: Request):
    _guard("register", _client_ip(request), 10, 3600)
    return accounts.register(payload)


@router.post("/api/auth/verify-email", tags=["Auth"])
def verify_email(payload: TokenIn, request: Request, response: Response):
    """Xác thực xong đăng nhập luôn — không bắt người dùng gõ lại mật khẩu."""
    user = accounts.verify_email(payload.token)
    data, raw = sessions.start_session(
        user, request.headers.get("user-agent"), _client_ip(request)
    )
    sessions.set_refresh_cookie(response, raw, remember=False)
    return data


@router.post("/api/auth/resend-verification", status_code=202, tags=["Auth"])
def resend_verification(payload: EmailIn, request: Request):
    _guard("resend", f"{payload.email}|{_client_ip(request)}", 5, 3600)
    accounts.resend_verification(str(payload.email))
    return {"message": "Nếu email tồn tại và chưa xác thực, link mới đã được gửi."}


@router.post("/api/auth/login", tags=["Auth"])
def login(payload: LoginIn, request: Request, response: Response):
    _guard("login", f"{payload.email}|{_client_ip(request)}", 10, 900)
    data, raw = sessions.login(
        payload, request.headers.get("user-agent"), _client_ip(request)
    )
    sessions.set_refresh_cookie(response, raw, payload.remember)
    return data


@router.post("/api/auth/refresh", tags=["Auth"])
def refresh(request: Request, response: Response):
    """Luôn set cookie remember=True: lúc này không còn biết lựa chọn ban đầu.

    Hệ quả có ý thức: phiên "không ghi nhớ" được nâng thành cookie dài hạn sau
    lần refresh đầu. Chấp nhận thay vì thêm cookie thứ hai chỉ để nhớ lựa chọn.
    """
    data, raw = sessions.refresh(
        request.cookies.get(AUTH_COOKIE_NAME),
        request.headers.get("user-agent"),
        _client_ip(request),
    )
    sessions.set_refresh_cookie(response, raw, remember=True)
    return data


@router.post("/api/auth/logout", tags=["Auth"])
def logout(request: Request, response: Response):
    sessions.logout(request.cookies.get(AUTH_COOKIE_NAME))
    sessions.clear_refresh_cookie(response)
    return {"message": "Đã đăng xuất."}


@router.post("/api/auth/forgot-password", status_code=202, tags=["Auth"])
def forgot_password(payload: EmailIn, request: Request):
    """Luôn 202 dù email có tồn tại hay không — không để dò tài khoản."""
    _guard("forgot", f"{payload.email}|{_client_ip(request)}", 5, 3600)
    passwords.forgot(str(payload.email))
    return {"message": "Nếu email tồn tại, link đặt lại mật khẩu đã được gửi."}


@router.post("/api/auth/reset-password", tags=["Auth"])
def reset_password(payload: ResetPasswordIn, response: Response):
    passwords.reset(payload.token, payload.password)
    sessions.clear_refresh_cookie(response)
    return {"message": "Đã đổi mật khẩu. Đăng nhập lại bằng mật khẩu mới."}


@router.get("/api/auth/me", tags=["Auth"])
def me(user: dict = CurrentUser):
    """Endpoint auth duy nhất cần access token (router này không gắn require_access)."""
    return sessions.me(user)
