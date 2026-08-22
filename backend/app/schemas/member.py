"""Schema Member — payload cho bảng members (PostgreSQL)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class MemberInvite(BaseModel):
    name: str
    email: str
    role: str = "Viewer"


class MemberUpdate(BaseModel):
    """Payload sửa thành viên (modal "Sửa" trang Members) — chỉ gửi field muốn đổi."""

    name: Optional[str] = Field(default=None, min_length=1)
    role: Optional[Literal["Owner", "Admin", "Editor", "Viewer"]] = None
