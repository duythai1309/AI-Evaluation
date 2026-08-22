"""Tool registry đóng: model chỉ gọi được các hàm khai báo tại đây."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from fastapi import HTTPException
from pydantic import BaseModel, ValidationError


@dataclass(frozen=True)
class ToolContext:
    project_slug: str
    user_id: str
    role: str
    app_context: dict[str, Any] | None = None
    action_context: dict[str, Any] | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[ToolContext, BaseModel], dict[str, Any]]
    label: str
    permission: str = "read"
    requires_approval: bool = False
    minimum_role: str = "Viewer"
    proposal_builder: Callable[[ToolContext, BaseModel], dict[str, Any]] | None = None
    execution_context_builder: Callable[[ToolContext, BaseModel], dict[str, Any]] | None = None

    def openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_model.model_json_schema(),
            },
        }


_REGISTRY: dict[str, ToolSpec] = {}
_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "auth_config",
}
_SENSITIVE_KEY_SUFFIXES = ("_api_key", "_password", "_secret", "_token")
_SENSITIVE_TEXT_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{12,}"),
    re.compile(r"(?i)([?&](?:api[_-]?key|token|access_token)=)[^&#\s]+"),
)
_MAX_TOOL_OUTPUT_CHARS = 60_000
_MAX_ACTION_OUTPUT_CHARS = 1_500_000


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in _REGISTRY:
        raise RuntimeError(f"Assistant tool bị đăng ký trùng: {spec.name}")
    _REGISTRY[spec.name] = spec
    return spec


def get_tool(name: str) -> ToolSpec | None:
    return _REGISTRY.get(name)


def tool_schemas() -> list[dict[str, Any]]:
    # Import tại đây để registration hoàn tất nhưng tránh vòng import khi module load.
    from . import read_tools  # noqa: F401
    from . import online_eval_tools  # noqa: F401
    from . import action_tools  # noqa: F401
    from . import data_builder_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    from ...core.config import ASSISTANT_ACTIONS_ENABLED

    return [
        spec.openai_schema()
        for spec in _REGISTRY.values()
        if spec.permission == "read" or ASSISTANT_ACTIONS_ENABLED
    ]


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return str(value)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): (
                "[credential hidden]"
                if (
                    str(key).lower() in _SENSITIVE_KEYS
                    or str(key).lower().endswith(_SENSITIVE_KEY_SUFFIXES)
                )
                else _redact(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, str):
        for pattern in _SENSITIVE_TEXT_PATTERNS:
            if pattern.groups:
                value = pattern.sub(r"\1[credential hidden]", value)
            else:
                value = pattern.sub("[credential hidden]", value)
        return value
    return value


def _safe_result(
    result: dict[str, Any], max_chars: int = _MAX_TOOL_OUTPUT_CHARS
) -> dict[str, Any]:
    safe = _redact(
        json.loads(json.dumps(result, ensure_ascii=False, default=_json_default))
    )
    serialized = json.dumps(safe, ensure_ascii=False)
    if len(serialized) > max_chars:
        return {
            "truncated": True,
            "message": "Tool output vượt giới hạn; chỉ trả preview.",
            "preview": serialized[:max_chars],
        }
    return safe


def _validated_args(spec: ToolSpec, raw_arguments: str | dict[str, Any]) -> BaseModel:
    payload = (
        raw_arguments
        if isinstance(raw_arguments, dict)
        else json.loads(raw_arguments or "{}")
    )
    if not isinstance(payload, dict):
        raise ValueError("arguments phải là JSON object")
    return spec.input_model.model_validate(payload)


def execute_tool(context: ToolContext, name: str, raw_arguments: str) -> dict[str, Any]:
    from . import read_tools  # noqa: F401
    from . import online_eval_tools  # noqa: F401
    from . import action_tools  # noqa: F401
    from . import data_builder_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    spec = _REGISTRY.get(name)
    if spec is None:
        return {"ok": False, "error": f"Tool '{name}' không được hỗ trợ"}
    if spec.permission != "read":
        return {"ok": False, "error": "Tool cần approval và chưa được bật"}
    try:
        args = _validated_args(spec, raw_arguments)
        result = spec.handler(context, args)
        return {"ok": True, "data": _safe_result(result)}
    except (ValidationError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"Arguments không hợp lệ: {str(exc)[:300]}"}
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, dict):
            detail = detail.get("message") or "Không thể đọc resource"
        return {"ok": False, "error": str(detail)[:300]}
    except Exception as exc:
        # Không đưa stack trace hoặc raw DB/provider error cho model.
        return {
            "ok": False,
            "error": f"Không thể thực thi {spec.name} ({type(exc).__name__})",
        }


def propose_tool(
    context: ToolContext, name: str, raw_arguments: str
) -> dict[str, Any]:
    """Validate action arguments và dựng card; không chạy handler có side effect."""
    from . import action_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    spec = _REGISTRY.get(name)
    if spec is None:
        return {"ok": False, "error": f"Tool '{name}' không được hỗ trợ"}
    if not spec.requires_approval or spec.permission == "read":
        return {"ok": False, "error": "Tool này không phải action cần approval"}
    if spec.proposal_builder is None:
        return {"ok": False, "error": "Tool chưa có mô tả approval"}
    try:
        args = _validated_args(spec, raw_arguments)
        proposal = _safe_result(spec.proposal_builder(context, args))
        execution_context = (
            spec.execution_context_builder(context, args)
            if spec.execution_context_builder is not None
            else {}
        )
        return {
            "ok": True,
            "arguments": args.model_dump(mode="json"),
            "proposal": proposal,
            "minimum_role": spec.minimum_role,
            "execution_context": execution_context,
        }
    except (ValidationError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"Arguments không hợp lệ: {str(exc)[:300]}"}
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, dict):
            detail = detail.get("message") or "Không thể chuẩn bị hành động"
        return {"ok": False, "error": str(detail)[:300]}
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Không thể chuẩn bị {spec.name} ({type(exc).__name__})",
        }


def execute_approved_tool(
    context: ToolContext, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    """Chỉ endpoint decision gọi hàm này với arguments đã lưu phía server."""
    from . import action_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401
    from ..permissions import require_tool_role

    spec = _REGISTRY.get(name)
    if spec is None or not spec.requires_approval or spec.permission == "read":
        return {"ok": False, "error": "Action tool không hợp lệ"}
    try:
        require_tool_role(context.role, spec.minimum_role)
        args = _validated_args(spec, arguments)
        data = _safe_result(
            spec.handler(context, args), max_chars=_MAX_ACTION_OUTPUT_CHARS
        )
        if data.get("truncated"):
            return {
                "ok": False,
                "error": "Kết quả action vượt giới hạn 1.5 MB nên không được áp dụng",
            }
        return {"ok": True, "data": data}
    except HTTPException as exc:
        detail = exc.detail
        if isinstance(detail, dict):
            detail = detail.get("message") or "Không thể chạy hành động"
        return {"ok": False, "error": str(detail)[:300], "status_code": exc.status_code}
    except (ValidationError, ValueError, json.JSONDecodeError) as exc:
        return {"ok": False, "error": f"Arguments đã lưu không hợp lệ: {str(exc)[:300]}"}
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Không thể thực thi {spec.name} ({type(exc).__name__})",
        }


def tool_requires_approval(name: str) -> bool:
    from . import action_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    spec = _REGISTRY.get(name)
    return bool(spec and spec.requires_approval)


def tool_minimum_role(name: str) -> str | None:
    from . import action_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    spec = _REGISTRY.get(name)
    return spec.minimum_role if spec else None


def tool_label(name: str) -> str:
    from . import read_tools  # noqa: F401
    from . import online_eval_tools  # noqa: F401
    from . import action_tools  # noqa: F401
    from . import data_builder_tools  # noqa: F401
    from . import data_builder_action_tools  # noqa: F401
    from . import evaluation_set_tools  # noqa: F401
    from . import offline_eval_tools  # noqa: F401
    from . import evaluator_tools  # noqa: F401
    from . import dataset_action_tools  # noqa: F401
    from . import setup_tools  # noqa: F401
    from . import dataset_import_tools  # noqa: F401

    spec = _REGISTRY.get(name)
    return spec.label if spec else name
