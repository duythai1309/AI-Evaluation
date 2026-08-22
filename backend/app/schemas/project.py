"""Schema Project — payload cho bảng projects + overview (PostgreSQL)."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    """Payload tạo project (form "Create project").

    slug tự sinh từ name (slugify + hậu tố -2, -3... nếu trùng).
    """

    name: str
    owner_team: str = "Legal Ops"
    description: Optional[str] = Field(default=None, max_length=500)
