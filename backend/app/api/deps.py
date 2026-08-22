"""
Dependency xác thực + phân quyền.

`require_access` gắn MỘT LẦN ở vòng lặp include_router trong main.py, nên mọi
route hiện có và mọi route thêm sau này đều được bảo vệ mặc định (fail-closed).
Cách này chạy được vì toàn bộ route khai báo path đầy đủ và đặt tên path param
thống nhất là `slug`.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request

from ..core.config import APP_ENV
from ..core.security import decode_access_token
from ..repositories import member as memberModel, user as userModel
from .permissions import required_role, role_allows

logger = logging.getLogger("eval_platform.auth")

# Route công khai nằm trong router CÓ gắn dependency -> miễn trừ theo path.
# /api/evaluator-templates.zip: nút "Download templates" dùng thẻ <a href download>
# thô (không qua fetch()), nên không gắn được Bearer token — nội dung chỉ là 3 file
# template tĩnh, giống nhau cho mọi user/project, không có dữ liệu nhạy cảm.
PUBLIC_PATHS = frozenset(
    {"/api/health", "/api/health/mongo", "/api/evaluator-templates.zip"}
)


def _bearer(request: Request) -> Optional[str]:
    header = request.headers.get("authorization") or ""
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def current_user(request: Request) -> dict[str, Any]:
    """User đang đăng nhập. 401 khi thiếu / sai / hết hạn access token.

    401 là tín hiệu để frontend gọi /auth/refresh rồi thử lại — tuyệt đối không
    dùng 403 ở đây, nếu không client sẽ không bao giờ tự làm mới phiên.
    """
    token = _bearer(request)
    if token is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập.")
    user_id = decode_access_token(token)
    if user_id is None:
        raise HTTPException(
            status_code=401,
            detail={"message": "Phiên đã hết hạn.", "code": "token_expired"},
        )
    user = userModel.find_by_id(user_id)
    if user is None or user["status"] != "active":
        raise HTTPException(status_code=401, detail="Tài khoản không còn hiệu lực.")
    request.state.user = user
    return user


CurrentUser = Depends(current_user)


def require_access(request: Request) -> None:
    """Ba tầng: đã đăng nhập -> là thành viên project -> đủ role."""
    if request.url.path in PUBLIC_PATHS:
        return

    user = current_user(request)

    if request.url.path.startswith("/api/admin/"):
        if APP_ENV == "prod":
            raise HTTPException(
                status_code=403, detail="Endpoint quản trị bị chặn trên production."
            )
        if not user.get("is_superuser"):
            raise HTTPException(status_code=403, detail="Cần quyền superuser.")
        return

    slug = request.path_params.get("slug")
    if not slug:
        return  # ví dụ GET/POST /api/projects — chỉ cần đăng nhập

    role = memberModel.find_role(slug, user["id"])
    if role is None:
        # 404 chứ không 403: không tiết lộ project này có tồn tại hay không
        raise HTTPException(status_code=404, detail=f"Project '{slug}' không tồn tại")

    needed = required_role(request.method, request.url.path)
    if not role_allows(role, needed):
        logger.info(
            "Từ chối quyền user=%s project=%s role=%s cần=%s %s %s",
            user["id"],
            slug,
            role,
            needed,
            request.method,
            request.url.path,
        )
        raise HTTPException(
            status_code=403,
            detail={
                "message": f"Vai trò {role} không đủ quyền cho thao tác này (cần {needed}).",
                "code": "forbidden_role",
            },
        )
    request.state.role = role
