"""Wire schemas cho Assistant toàn cục."""
from __future__ import annotations

import json
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from ..core.config import ASSISTANT_MAX_MESSAGE_CHARS

_ALLOWED_PAGES = frozenset(
    {
        "overview",
        "data_builder",
        "datasets",
        "evaluators",
        "evaluator_builder",
        "evaluation_sets",
        "offline_evaluation",
        "online_evaluation",
        "models",
        "connectors",
        "members",
        "tags_labels",
        "data_sources",
        "golden_datasets",
        "online_setup",
    }
)
_ALLOWED_RESOURCE_KEYS = frozenset(
    {
        "dataset_code",
        "evaluator_code",
        "evaluation_set_id",
        "run_id",
        "online_eval_id",
    }
)


class AssistantContext(BaseModel):
    """Context định vị từ UI; backend vẫn xác thực resource qua live tool."""

    route: Optional[str] = Field(default=None, max_length=500)
    page: Optional[str] = Field(default=None, max_length=80)
    resources: dict[str, str] = Field(default_factory=dict)
    ui_state: dict[str, Any] = Field(default_factory=dict)

    @field_validator("page")
    @classmethod
    def known_page(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in _ALLOWED_PAGES:
            raise ValueError("Page context không được hỗ trợ")
        return value

    @field_validator("resources")
    @classmethod
    def limit_resources(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 20:
            raise ValueError("Context có quá nhiều resource")
        unknown = set(value) - _ALLOWED_RESOURCE_KEYS
        if unknown:
            raise ValueError(f"Resource context không được hỗ trợ: {', '.join(sorted(unknown))}")
        return {str(k)[:80]: str(v)[:500] for k, v in value.items()}

    @field_validator("ui_state")
    @classmethod
    def limit_ui_state(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 20 or len(json.dumps(value, ensure_ascii=False, default=str)) > 10_000:
            raise ValueError("UI state context quá lớn")
        return value


class AssistantSessionCreate(BaseModel):
    model_code: Optional[str] = Field(default=None, max_length=120)


class AssistantSessionModelUpdate(BaseModel):
    """Đổi model cho các lượt tiếp theo nhưng giữ nguyên lịch sử session."""

    model_code: Optional[str] = Field(default=None, max_length=120)

    @field_validator("model_code")
    @classmethod
    def blank_means_auto(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value is not None else None


class AssistantMessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=ASSISTANT_MAX_MESSAGE_CHARS)
    context: AssistantContext = Field(default_factory=AssistantContext)
    # Payload nghiệp vụ không đi vào prompt và không lưu cùng message. Chỉ action
    # proposal hợp lệ mới snapshot phần cần dùng vào server-side execution_context.
    action_context: dict[str, Any] = Field(default_factory=dict)

    @field_validator("message")
    @classmethod
    def non_blank_message(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message không được để trống")
        return value

    @field_validator("action_context")
    @classmethod
    def limit_action_context(cls, value: dict[str, Any]) -> dict[str, Any]:
        if set(value) - {"data_builder"}:
            raise ValueError("Action context không được hỗ trợ")
        size = len(json.dumps(value, ensure_ascii=False, default=str))
        if size > 1_500_000:
            raise ValueError("Action context vượt giới hạn 1.5 MB")
        return value


class AssistantToolDecision(BaseModel):
    tool_call_id: str = Field(min_length=1, max_length=240)
    decision: Literal["approve", "skip"]


class AssistantDatasetImportStage(BaseModel):
    """Payload browser đã parse từ CSV/JSONL/JSON; không gắn vào chat history."""

    source_file: str = Field(min_length=1, max_length=240)
    columns: list[str] = Field(min_length=1, max_length=100)
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=50_000)
    rejects: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
