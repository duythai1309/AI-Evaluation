"""Schema Connector — payload cho bảng connectors, trang Setup · Connectors."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ConnectorCreate(BaseModel):
    """Payload tạo connector (form "New endpoint")."""

    name: str
    endpoint_url: str
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "POST"
    type: str = "http"
    status: str = "connected"
    # Template body gửi tới endpoint — hỗ trợ {{input}}, {{threadId}}, {{messages}}
    body_template: Optional[str] = None
    auth_type: Literal["none", "bearer", "api_key", "basic"] = "none"
    auth_config: dict[str, Any] = Field(default_factory=dict)
    # Alias cũ từ frontend: {"type": "bearer", "token": "..."} — ưu tiên nếu có type
    auth: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    # JSONPath lấy câu trả lời text từ response, vd $.choices[0].message.content
    output_path: Optional[str] = None


class ConnectorUpdate(BaseModel):
    """Payload sửa connector (drawer "Edit endpoint") — chỉ gửi field muốn đổi."""

    name: Optional[str] = None
    endpoint_url: Optional[str] = None
    method: Optional[Literal["GET", "POST", "PUT", "PATCH", "DELETE"]] = None
    body_template: Optional[str] = None
    auth_type: Optional[Literal["none", "bearer", "api_key", "basic"]] = None
    auth_config: Optional[dict[str, Any]] = None
    headers: Optional[dict[str, str]] = None
    output_path: Optional[str] = None


class ConnectorTestRequest(BaseModel):
    """Payload test call một connector."""

    input: str = "Xin chào, bạn là ai?"
    thread_id: str = "test-thread"
    messages: list[dict[str, Any]] = Field(default_factory=list)
    timeout_seconds: float = 30
