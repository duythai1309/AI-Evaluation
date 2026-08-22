"""Schema Tag — payload cho bảng tags (PostgreSQL), trang Tags & Labels."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class TagCreate(BaseModel):
    """Payload tạo nhãn (modal "Nhãn mới" trang Tags & Labels)."""

    name: str = Field(min_length=1, max_length=60)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    kind: Literal["dataset", "run", "evaluator"] = "dataset"
    description: Optional[str] = Field(default=None, max_length=256)


class TagUpdate(BaseModel):
    """Payload sửa nhãn (modal "Sửa nhãn") — chỉ gửi field muốn đổi."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    kind: Optional[Literal["dataset", "run", "evaluator"]] = None
    description: Optional[str] = Field(default=None, max_length=256)
