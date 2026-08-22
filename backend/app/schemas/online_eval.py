"""Schema Online Eval — payload cho online_sources, online_sessions, langfuse configs."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SourcePayload(BaseModel):
    """Drawer "Kết nối nguồn" — tạo/sửa nguồn dữ liệu."""

    name: str
    kind: str = "langfuse"
    environment: str = "production"
    host: Optional[str] = None
    public_key: Optional[str] = None
    secret_key: Optional[str] = None    # bỏ trống khi sửa = giữ secret cũ
    sync_schedule: str = "daily-0130"
    auto_pause: bool = True
    enabled: Optional[bool] = None


class SessionPayload(BaseModel):
    """Drawer "Tạo phiên online" — Lưu nháp (draft) hoặc Lưu & kích hoạt (active)."""

    name: str
    source_id: Optional[str] = None
    dataset_code: Optional[str] = None
    connector_id: Optional[str] = None
    langfuse_config_id: Optional[str] = None
    eval_set: Optional[str] = None
    judge_model: str = "gpt-4o"
    threshold: float = Field(default=0.75, ge=0, le=1)
    sample_strategy: str = "newest"
    sample_limit: int = Field(default=100, gt=0)
    time_from: Optional[datetime] = None
    time_to: Optional[datetime] = None
    target_pass_rate: int = Field(default=75, ge=0, le=100)
    alert_on_low: bool = True
    status: str = "draft"               # draft | active | paused


class LangfuseConfigPayload(BaseModel):
    name: str
    host: str = "https://cloud.langfuse.com"
    public_key: str
    secret_key: str
    environment: str = "production"
