"""
Bảng luật phân quyền — hàm THUẦN, không chạm DB, không phụ thuộc FastAPI.

Tách riêng để test được toàn bộ ma trận (method, path) -> role tối thiểu mà
không cần Postgres hay TestClient.
"""
from __future__ import annotations

from typing import Optional

ROLE_RANK = {"Viewer": 1, "Editor": 2, "Admin": 3, "Owner": 4}

READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Ghi vào các nhóm này là việc quản trị workspace, không phải nghiệp vụ đánh giá.
ADMIN_SECTIONS = frozenset(
    {"members", "tags", "models", "connectors", "langfuse-configs", "online-sources"}
)

_PROJECT_PREFIX = "/api/projects/"


def required_role(method: str, path: str) -> str:
    """Role tối thiểu để gọi (method, path).

    Chỉ dùng cho path có slug project. Path không có slug trả 'Editor' nhưng
    caller (deps.require_access) không đi vào nhánh đó.

    Hiện không có endpoint nào yêu cầu riêng mức Owner — repo chưa có route xoá
    project. Owner vẫn ở rank 4 nên làm được mọi thứ Admin làm được.
    """
    if method.upper() in READ_METHODS:
        return "Viewer"
    if _PROJECT_PREFIX in path:
        tail = path.split(_PROJECT_PREFIX, 1)[1]
        segments = [s for s in tail.split("/")[1:] if s]  # [0] là slug, bỏ đi
        # Tạo/xoá phiên và gửi message chỉ ghi dữ liệu hội thoại của chính user.
        # Quyền đối với dữ liệu nghiệp vụ được kiểm lại riêng ở từng Assistant
        # tool; vì vậy Viewer vẫn được dùng chat và các tool read-only.
        if segments and segments[0] == "assistant":
            return "Viewer"
        if segments and segments[0] in ADMIN_SECTIONS:
            return "Admin"
    return "Editor"


def role_allows(role: Optional[str], required: str) -> bool:
    """So bậc role. Role rỗng hoặc lạ luôn bị từ chối."""
    return ROLE_RANK.get(role or "", 0) >= ROLE_RANK[required]
