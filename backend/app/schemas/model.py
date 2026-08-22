"""Schema LLM Model — payload cho bảng models, trang Setup · LLM Models."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class ModelCreate(BaseModel):
    name: str
    code: str
    provider: str = "OpenAI"
    model_id: str
    # BẮT BUỘC với OpenAI-compatible (endpoint tự dựng, không có mặc định).
    # Các provider khác tuỳ chọn — OpenRouter tự trỏ https://openrouter.ai/api/v1.
    base_url: Optional[str] = None
    api_key: Optional[str] = None       # key riêng của model (không trả raw qua API)
    # Tham số nâng cao (None = dùng default của provider)
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    top_p: Optional[float] = Field(default=None, ge=0, le=1)
    top_k: Optional[int] = Field(default=None, gt=0)
    reasoning_effort: Optional[Literal["minimal", "low", "medium", "high"]] = None
    stop_sequences: Optional[list[str]] = None
    enabled: bool = False


class ModelUpdate(BaseModel):
    """Payload PATCH model — chỉ field gửi lên mới bị thay đổi (PATCH semantics).

    provider và code KHÔNG sửa được (tạo model mới nếu cần đổi).
    api_key: bỏ qua = giữ key cũ, chuỗi mới = thay key, "" = xoá key.
    Tham số nâng cao: gửi null = xoá (quay về default provider).
    """

    name: Optional[str] = None
    model_id: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0, le=2)
    max_tokens: Optional[int] = Field(default=None, gt=0)
    top_p: Optional[float] = Field(default=None, ge=0, le=1)
    top_k: Optional[int] = Field(default=None, gt=0)
    reasoning_effort: Optional[Literal["minimal", "low", "medium", "high"]] = None
    stop_sequences: Optional[list[str]] = None
    enabled: Optional[bool] = None
