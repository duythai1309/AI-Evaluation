"""Schema Evaluation Set — payload cho bảng evaluation_sets + evaluation_set_versions.

Versioned giống evaluator: mỗi lần "Lưu là vX.Y" tạo snapshot mới, bản mới nhất
(created_at) là current.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class EvaluationSetCreate(BaseModel):
    """Payload wizard "Tạo evaluation suite" — step 1 chọn evaluators, step 2 tên/mô tả."""

    name: str
    description: Optional[str] = None
    evaluators: list[str] = []          # tên metric/evaluator đã chọn ở step 1
    # Luật operation/reference/case_sensitive/threshold cho evaluator kind=heuristic
    # trong set — mọi run/phiên dùng set này tự áp dụng, không cấu hình lại mỗi lần.
    # Key = tên evaluator, value = {operation?, reference?, case_sensitive?, threshold?}.
    heuristic_overrides: dict[str, dict] = Field(default_factory=dict)


class EvaluationSetUpdate(BaseModel):
    """Payload "Lưu là vX.Y" ở trang detail — snapshot mới (version tự bump)."""

    name: str
    description: Optional[str] = None
    evaluators: list[str] = []
    heuristic_overrides: dict[str, dict] = Field(default_factory=dict)
