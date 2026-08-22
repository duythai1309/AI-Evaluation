"""Evalain tools cho Setup · LLM Models và Connectors.

Credential không có trong schema tool: API key/auth config luôn phải nhập ở màn
Setup. Nhờ vậy arguments được lưu cho approval vẫn không thể làm lộ secret.
"""
from __future__ import annotations

import ipaddress
import re
from typing import Any, Literal
from urllib.parse import urlsplit, urlunsplit

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from ...core.config import APP_ENV, ASSISTANT_ACTIONS_ENABLED
from ...repositories import connector as connector_repo
from ...repositories import model as model_repo
from ...repositories.online_eval import sessions as online_session_repo
from ...schemas.connector import ConnectorCreate, ConnectorTestRequest, ConnectorUpdate
from ...schemas.model import ModelCreate, ModelUpdate
from ...services import connectors as connector_service
from ...services import models as model_service
from .registry import ToolContext, ToolSpec, register


class EmptyInput(BaseModel):
    pass


class ModelRefInput(BaseModel):
    model_code: str = Field(min_length=1, max_length=160)


class CreateModelInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=1, max_length=160, pattern=r"^[a-z0-9][a-z0-9-]*$")
    # Trước là `str` tự do — create_model() (services/models.py) KHÔNG hề kiểm
    # provider có khớp PROVIDER_PREFIX hay không (chỉ kiểm base_url bắt buộc khi
    # provider == "OpenAI-compatible"), nên provider sai chính tả/hoa-thường từng
    # được lưu thẳng vào DB, chỉ vỡ sau khi thật sự gọi model đó. Giữ đồng bộ thủ
    # công với PROVIDER_PREFIX (repositories/model/catalog.py).
    provider: Literal["OpenAI", "OpenRouter", "OpenAI-compatible", "Anthropic", "Google", "Azure"]
    model_id: str = Field(min_length=1, max_length=200)
    base_url: str | None = Field(
        default=None, max_length=500,
        description="Bắt buộc khi provider = 'OpenAI-compatible' (endpoint tự dựng, không có mặc định).",
    )
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0, le=100_000)
    top_p: float | None = Field(default=None, ge=0, le=1)
    top_k: int | None = Field(default=None, gt=0, le=10_000)
    reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = None
    stop_sequences: list[str] | None = Field(default=None, max_length=20)

    @field_validator("base_url")
    @classmethod
    def public_base_url(cls, value: str | None) -> str | None:
        return _validate_base_url(value) if value is not None else value


class UpdateModelInput(ModelRefInput):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    model_id: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, gt=0, le=100_000)
    top_p: float | None = Field(default=None, ge=0, le=1)
    top_k: int | None = Field(default=None, gt=0, le=10_000)
    reasoning_effort: Literal["minimal", "low", "medium", "high"] | None = None
    stop_sequences: list[str] | None = Field(default=None, max_length=20)
    enabled: bool | None = None

    @field_validator("base_url")
    @classmethod
    def public_base_url(cls, value: str | None) -> str | None:
        return _validate_base_url(value) if value is not None else value


class ConnectorRefInput(BaseModel):
    connector_id: str = Field(min_length=1, max_length=160)


class ConnectorConfigInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    endpoint_url: str = Field(min_length=1, max_length=500)
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "POST"
    body_template: str | None = Field(
        default=None, max_length=20_000,
        description="Chỉ được dùng các biến {{input}}, {{threadId}}, {{messages}} — biến khác bị từ chối.",
    )
    output_path: str | None = Field(default=None, max_length=500)

    @field_validator("endpoint_url")
    @classmethod
    def public_endpoint(cls, value: str) -> str:
        return _validate_endpoint(value)

    @field_validator("body_template")
    @classmethod
    def template_variables(cls, value: str | None) -> str | None:
        if value is not None:
            _validate_template(value)
        return value


class CreateConnectorInput(ConnectorConfigInput):
    pass


class UpdateConnectorInput(ConnectorRefInput):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    endpoint_url: str | None = Field(default=None, min_length=1, max_length=500)
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] | None = None
    body_template: str | None = Field(
        default=None, max_length=20_000,
        description="Chỉ được dùng các biến {{input}}, {{threadId}}, {{messages}} — biến khác bị từ chối.",
    )
    output_path: str | None = Field(default=None, max_length=500)

    @field_validator("endpoint_url")
    @classmethod
    def public_endpoint(cls, value: str | None) -> str | None:
        return _validate_endpoint(value) if value is not None else value

    @field_validator("body_template")
    @classmethod
    def template_variables(cls, value: str | None) -> str | None:
        if value is not None:
            _validate_template(value)
        return value


class TestConnectorInput(ConnectorRefInput):
    input: str = Field(default="Xin chào, đây là test từ Evalain.", min_length=1, max_length=2_000)
    timeout_seconds: float = Field(default=30, ge=1, le=60)


_TEMPLATE_VARIABLES = {"input", "threadId", "messages"}
_VARIABLE_PATTERN = re.compile(r"\{\{\s*([^{}\s]+)\s*\}\}")


def _enabled() -> None:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")


def _validate_endpoint(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Endpoint phải là URL http(s) hợp lệ")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Endpoint không được chứa credential, query string hoặc fragment")
    host = parsed.hostname.casefold()
    try:
        is_private = ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        is_private = host in {"localhost", "localhost.localdomain"}
    if APP_ENV == "prod" and is_private:
        raise ValueError("Endpoint private/localhost không được phép ở production")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/", "", ""))


def _validate_base_url(value: str) -> str:
    clean = _validate_endpoint(value)
    parsed = urlsplit(clean)
    if parsed.scheme != "https" and APP_ENV == "prod":
        raise ValueError("Base URL phải dùng HTTPS ở production")
    return clean


def _validate_template(template: str) -> None:
    unknown = sorted({m.group(1) for m in _VARIABLE_PATTERN.finditer(template)} - _TEMPLATE_VARIABLES)
    if unknown:
        raise ValueError("Body template chỉ hỗ trợ: {{input}}, {{threadId}}, {{messages}}")


def _route(context: ToolContext, section: str) -> str:
    return f"/projects/{context.project_slug}/setup/{section}"


def _public_model(row: dict[str, Any]) -> dict[str, Any]:
    return {key: row.get(key) for key in (
        "code", "name", "provider", "model_id", "base_url", "has_api_key",
        "temperature", "max_tokens", "top_p", "top_k", "reasoning_effort",
        "stop_sequences", "enabled", "last_test", "last_test_at",
    )}


def _connector_summary(row: dict[str, Any], *, detail: bool = False) -> dict[str, Any]:
    endpoint = str(row.get("endpoint") or "")
    parsed = urlsplit(endpoint)
    result = {
        "id": row.get("id"), "name": row.get("name"), "type": row.get("type"),
        "method": row.get("method"), "status": row.get("status"),
        "last_test": row.get("last_test"), "last_test_at": row.get("last_test_at"),
        "auth_type": row.get("auth_type"), "has_auth": row.get("auth_type") not in (None, "", "none"),
        "endpoint": _endpoint_label(endpoint),
    }
    if detail:
        template = str(row.get("body_template") or "")
        result.update({
            "template_variables": sorted({m.group(1) for m in _VARIABLE_PATTERN.finditer(template)}),
            "has_body_template": bool(template),
            "output_path": row.get("output_path"),
            "header_names": sorted((row.get("headers") or {}).keys()),
        })
    return result


def _model(context: ToolContext, code: str) -> dict[str, Any]:
    row = model_repo.find_public(context.project_slug, code.strip())
    if row is None:
        raise HTTPException(status_code=404, detail=f"Model '{code}' không tồn tại")
    return row


def _connector(context: ToolContext, connector_id: str) -> dict[str, Any]:
    row = connector_repo.find_one(context.project_slug, connector_id.strip())
    if row is None:
        raise HTTPException(status_code=404, detail=f"Connector '{connector_id}' không tồn tại")
    return row


def _model_dependencies(context: ToolContext, code: str) -> list[dict[str, Any]]:
    return [
        {"id": item.get("id"), "name": item.get("name"), "status": item.get("status")}
        for item in online_session_repo.find_sessions(context.project_slug)
        if str(item.get("judge_model") or "").casefold() == code.casefold()
    ]


def _connector_dependencies(context: ToolContext, connector_id: str) -> list[dict[str, Any]]:
    return [
        {"id": item.get("id"), "name": item.get("name"), "status": item.get("status")}
        for item in online_session_repo.find_sessions(context.project_slug)
        if str(item.get("connector_id") or "") == connector_id
    ]


def list_model_catalog(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    return {"providers": model_service.model_catalog(), "route": _route(context, "models")}


def list_llm_models(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    items = [_public_model(row) for row in model_service.models(context.project_slug)]
    return {"count": len(items), "items": items, "route": _route(context, "models")}


def get_llm_model(context: ToolContext, args: ModelRefInput) -> dict[str, Any]:
    return {**_public_model(_model(context, args.model_code)), "route": _route(context, "models")}


def create_model_proposal(_context: ToolContext, args: CreateModelInput) -> dict[str, Any]:
    return {
        "title": f"Tạo model '{args.name}'",
        "description": f"Provider {args.provider}, model ID {args.model_id}.",
        "impact": "Model được tạo ở trạng thái disabled và chưa có API key. Nhập key ở Setup trước khi test/bật.",
        "confirm_label": "Tạo model",
        "resource": {"type": "model", "id": args.code},
    }


def create_model_action(context: ToolContext, args: CreateModelInput) -> dict[str, Any]:
    _enabled()
    payload = ModelCreate(**args.model_dump(), api_key=None, enabled=False)
    created = model_service.create_model(context.project_slug, payload)
    return {"operation": "create_model", "model_code": created["code"], "name": created["name"], "route": _route(context, "models")}


def update_model_proposal(context: ToolContext, args: UpdateModelInput) -> dict[str, Any]:
    model = _model(context, args.model_code)
    changes = args.model_dump(exclude={"model_code"}, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Chưa có cấu hình model nào cần thay đổi")
    return {"title": f"Sửa model '{model['name']}'", "description": "Cập nhật: " + ", ".join(changes), "impact": "API key hiện tại không bị thay đổi.", "confirm_label": "Lưu model", "resource": {"type": "model", "id": model["code"]}}


def update_model_action(context: ToolContext, args: UpdateModelInput) -> dict[str, Any]:
    _enabled()
    model = _model(context, args.model_code)
    changes = args.model_dump(exclude={"model_code"}, exclude_none=True)
    updated = model_service.update_model(context.project_slug, model["code"], ModelUpdate(**changes))
    return {"operation": "update_model", "model_code": model["code"], "name": updated.get("name"), "route": _route(context, "models")}


def test_model_proposal(context: ToolContext, args: ModelRefInput) -> dict[str, Any]:
    model = _model(context, args.model_code)
    return {"title": f"Test model '{model['name']}'", "description": "Gửi một prompt readiness ngắn tới provider.", "impact": "Có thể dùng quota/API credits và cập nhật Last test.", "confirm_label": "Test model", "resource": {"type": "model", "id": model["code"]}}


def test_model_action(context: ToolContext, args: ModelRefInput) -> dict[str, Any]:
    _enabled()
    model = _model(context, args.model_code)
    result = model_service.test_model(context.project_slug, model["code"])
    return {"operation": "test_model", "model_code": model["code"], "healthy": result.get("healthy"), "message": result.get("message"), "latency_s": result.get("latency_s"), "last_test": result.get("last_test"), "route": _route(context, "models")}


def delete_model_proposal(context: ToolContext, args: ModelRefInput) -> dict[str, Any]:
    model = _model(context, args.model_code)
    dependencies = _model_dependencies(context, model["code"])
    if dependencies:
        raise HTTPException(status_code=409, detail="Không thể xóa: model đang được Online Eval Session dùng: " + ", ".join(str(item["name"]) for item in dependencies))
    return {"title": f"Xóa vĩnh viễn model '{model['name']}'", "description": "Xóa cấu hình model và credential riêng (nếu có).", "impact": "Không thể hoàn tác.", "confirm_label": "Xóa model", "resource": {"type": "model", "id": model["code"]}}


def delete_model_action(context: ToolContext, args: ModelRefInput) -> dict[str, Any]:
    _enabled()
    model = _model(context, args.model_code)
    if _model_dependencies(context, model["code"]):
        raise HTTPException(status_code=409, detail="Model vừa được Online Eval Session sử dụng nên không thể xóa")
    model_service.delete_model(context.project_slug, model["code"])
    return {"operation": "delete_model", "model_code": model["code"], "name": model["name"], "route": _route(context, "models")}


def list_connectors(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    items = [_connector_summary(row) for row in connector_service.connectors(context.project_slug)]
    return {"count": len(items), "items": items, "route": _route(context, "connectors")}


def get_connector(context: ToolContext, args: ConnectorRefInput) -> dict[str, Any]:
    return {**_connector_summary(_connector(context, args.connector_id), detail=True), "route": _route(context, "connectors")}


def validate_connector_config(context: ToolContext, args: ConnectorRefInput) -> dict[str, Any]:
    connector = _connector(context, args.connector_id)
    problems: list[str] = []
    try:
        _validate_endpoint(str(connector.get("endpoint") or ""))
    except ValueError as exc:
        problems.append(str(exc))
    template = str(connector.get("body_template") or "")
    try:
        _validate_template(template)
    except ValueError as exc:
        problems.append(str(exc))
    if connector.get("method") not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        problems.append("HTTP method không được hỗ trợ")
    return {"connector_id": connector["id"], "ready": not problems, "problems": problems, "summary": _connector_summary(connector, detail=True), "route": _route(context, "connectors")}


def create_connector_proposal(_context: ToolContext, args: CreateConnectorInput) -> dict[str, Any]:
    return {"title": f"Tạo connector '{args.name}'", "description": f"{args.method} {_endpoint_label(args.endpoint_url)}", "impact": "Connector chưa được coi là Healthy cho tới khi test thành công. Credential phải nhập ở Setup.", "confirm_label": "Tạo connector", "resource": {"type": "connector", "id": "new"}}


def _endpoint_label(endpoint: str) -> str:
    parsed = urlsplit(endpoint)
    # Không dùng parsed.netloc: với connector legacy, netloc có thể chứa userinfo.
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    try:
        port = parsed.port
    except ValueError:
        port = None
    netloc = f"{host}:{port}" if port else host
    return urlunsplit((parsed.scheme, netloc, parsed.path or "/", "", ""))


def create_connector_action(context: ToolContext, args: CreateConnectorInput) -> dict[str, Any]:
    _enabled()
    payload = ConnectorCreate(**args.model_dump(), auth_type="none", auth_config={}, headers={}, status="error")
    created = connector_service.create_connector(context.project_slug, payload)
    return {"operation": "create_connector", "connector_id": created["id"], "name": created["name"], "route": _route(context, "connectors")}


def update_connector_proposal(context: ToolContext, args: UpdateConnectorInput) -> dict[str, Any]:
    connector = _connector(context, args.connector_id)
    changes = args.model_dump(exclude={"connector_id"}, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Chưa có cấu hình connector nào cần thay đổi")
    return {"title": f"Sửa connector '{connector['name']}'", "description": "Cập nhật: " + ", ".join(changes), "impact": "Credential hiện tại giữ nguyên; hãy test lại trước khi dùng Data Builder/Online Eval.", "confirm_label": "Lưu connector", "resource": {"type": "connector", "id": connector["id"]}}


def update_connector_action(context: ToolContext, args: UpdateConnectorInput) -> dict[str, Any]:
    _enabled()
    connector = _connector(context, args.connector_id)
    changes = args.model_dump(exclude={"connector_id"}, exclude_none=True)
    updated = connector_service.update_connector(context.project_slug, connector["id"], ConnectorUpdate(**changes))
    return {"operation": "update_connector", "connector_id": connector["id"], "name": updated.get("name"), "route": _route(context, "connectors")}


def test_connector_proposal(context: ToolContext, args: TestConnectorInput) -> dict[str, Any]:
    connector = _connector(context, args.connector_id)
    return {"title": f"Test connector '{connector['name']}'", "description": f"Gửi input: {args.input[:200]}", "impact": "Gọi endpoint bên ngoài, có thể tạo dữ liệu/chi phí và cập nhật Last test.", "confirm_label": "Test connector", "resource": {"type": "connector", "id": connector["id"]}}


def test_connector_action(context: ToolContext, args: TestConnectorInput) -> dict[str, Any]:
    _enabled()
    connector = _connector(context, args.connector_id)
    result = connector_service.test_connector(context.project_slug, connector["id"], ConnectorTestRequest(input=args.input, timeout_seconds=args.timeout_seconds))
    return {"operation": "test_connector", "connector_id": connector["id"], "healthy": result.get("healthy"), "latency_ms": result.get("latency_ms"), "message": result.get("message"), "output_preview": str(result.get("output") or "")[:500], "route": _route(context, "connectors")}


def delete_connector_proposal(context: ToolContext, args: ConnectorRefInput) -> dict[str, Any]:
    connector = _connector(context, args.connector_id)
    dependencies = _connector_dependencies(context, connector["id"])
    if dependencies:
        raise HTTPException(status_code=409, detail="Không thể xóa: connector đang được Online Eval Session dùng: " + ", ".join(str(item["name"]) for item in dependencies))
    return {"title": f"Xóa vĩnh viễn connector '{connector['name']}'", "description": "Xóa endpoint, cấu hình và credential liên quan.", "impact": "Không thể hoàn tác.", "confirm_label": "Xóa connector", "resource": {"type": "connector", "id": connector["id"]}}


def delete_connector_action(context: ToolContext, args: ConnectorRefInput) -> dict[str, Any]:
    _enabled()
    connector = _connector(context, args.connector_id)
    if _connector_dependencies(context, connector["id"]):
        raise HTTPException(status_code=409, detail="Connector vừa được Online Eval Session sử dụng nên không thể xóa")
    connector_service.delete_connector(context.project_slug, connector["id"])
    return {"operation": "delete_connector", "connector_id": connector["id"], "name": connector["name"], "route": _route(context, "connectors")}


for _spec in (
    ToolSpec("list_model_catalog", "List supported LLM providers and model IDs without credentials.", EmptyInput, list_model_catalog, "Đọc catalog LLM Models"),
    ToolSpec("list_llm_models", "List public LLM model configurations in the project.", EmptyInput, list_llm_models, "Đọc danh sách LLM Models"),
    ToolSpec("get_llm_model", "Read one LLM model configuration without API key.", ModelRefInput, get_llm_model, "Đọc chi tiết LLM Model"),
    ToolSpec("create_llm_model", "Propose creating a disabled LLM model without credentials.", CreateModelInput, create_model_action, "Chuẩn bị tạo LLM Model", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=create_model_proposal),
    ToolSpec("update_llm_model", "Propose changing public LLM model configuration or enabled state; API key is managed in Setup.", UpdateModelInput, update_model_action, "Chuẩn bị sửa LLM Model", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=update_model_proposal),
    ToolSpec("test_llm_model", "Propose testing an LLM model with one readiness call.", ModelRefInput, test_model_action, "Chuẩn bị test LLM Model", permission="model_cost", requires_approval=True, minimum_role="Editor", proposal_builder=test_model_proposal),
    ToolSpec("delete_llm_model", "Propose deleting an LLM model when no Online Eval Session uses it.", ModelRefInput, delete_model_action, "Chuẩn bị xóa LLM Model", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=delete_model_proposal),
    ToolSpec("list_connectors", "List project connectors with sanitized endpoint and readiness status.", EmptyInput, list_connectors, "Đọc danh sách Connectors"),
    ToolSpec("get_connector", "Read one connector without auth values, headers values, or raw body template.", ConnectorRefInput, get_connector, "Đọc chi tiết Connector"),
    ToolSpec("validate_connector_config", "Validate stored connector URL and template without calling its endpoint.", ConnectorRefInput, validate_connector_config, "Kiểm tra cấu hình Connector"),
    ToolSpec("create_connector", "Propose creating a credential-free connector; credentials are entered in Setup.", CreateConnectorInput, create_connector_action, "Chuẩn bị tạo Connector", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=create_connector_proposal),
    ToolSpec("update_connector", "Propose changing public connector configuration while preserving credentials.", UpdateConnectorInput, update_connector_action, "Chuẩn bị sửa Connector", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=update_connector_proposal),
    ToolSpec("test_connector", "Propose calling a connector with a displayed sample input.", TestConnectorInput, test_connector_action, "Chuẩn bị test Connector", permission="model_cost", requires_approval=True, minimum_role="Editor", proposal_builder=test_connector_proposal),
    ToolSpec("delete_connector", "Propose deleting a connector when no Online Eval Session uses it.", ConnectorRefInput, delete_connector_action, "Chuẩn bị xóa Connector", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=delete_connector_proposal),
):
    register(_spec)
