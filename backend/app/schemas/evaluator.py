"""Schema Evaluator — payload cho bảng evaluators + evaluator_versions.

Nội dung evaluator được versioned: "Save as vX.Y" tạo dòng mới trong
evaluator_versions, bản mới nhất (created_at) là current.
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class EvaluatorCreate(BaseModel):
    """Payload tạo evaluator từ tab "Soạn từ template" (nguồn internal, trạng thái draft)."""

    name: str = Field(max_length=80)
    description: Optional[str] = Field(default=None, max_length=200)
    skill_md: str                       # [name].md — bắt buộc
    rubrics: Any                        # dict hoặc chuỗi JSON — bắt buộc
    reference: Optional[Any] = None     # dict hoặc chuỗi JSON — optional


class EvaluatorUpdate(BaseModel):
    """PATCH evaluator — đổi status (Active/Draft), tags, name, description."""

    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[Literal["active", "draft"]] = None
    tags: Optional[list[str]] = None


class EvaluatorVersionCreate(BaseModel):
    """Payload "Save as vX.Y" — snapshot mới của skill md + rubrics (+ reference)."""

    skill_md: str
    rubrics: Any
    reference: Optional[Any] = None
    note: Optional[str] = None          # ghi chú thay đổi của version
