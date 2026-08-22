"""Helper dùng chung để gọi connector (agent/bot cần đánh giá).

Data Builder + online eval cũng import `CHAT_PAGE_RE`, `sse_text`,
`render_connector_template`, `apply_connector_auth`, `_extract_output` từ đây.
"""
from __future__ import annotations

import base64
import json
import re
from typing import Any, Optional
from urllib.parse import unquote, urlsplit, urlunsplit

import httpx

from ...schemas.connector import ConnectorTestRequest

# Endpoint dạng trang chat của app AI-SDK (Next.js): http://host/chat/<uuid>
# → API thật là POST http://host/api/chat với body AI-SDK + guest auth cookie.
CHAT_PAGE_RE = re.compile(
    r"^(?P<origin>https?://[^/]+)/chat/(?P<chat_id>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})/?$"
)


def resolve_swagger_endpoint(
    client: httpx.Client,
    endpoint: str,
    configured_method: str,
) -> tuple[str, str]:
    """Resolve a Swagger UI operation URL to its real HTTP endpoint.

    Swagger links such as ``/docs#/default/my_operation`` point to a browser UI;
    the fragment is never sent to the server. Calling that URL directly therefore
    posts to ``/docs`` and commonly returns 405.  Resolve the selected operation
    through the same origin's OpenAPI document instead.
    """
    parsed = urlsplit(endpoint)
    if not parsed.fragment or not parsed.path.rstrip("/").endswith("/docs"):
        return endpoint, configured_method

    operation_id = unquote(parsed.fragment).rstrip("/").rsplit("/", 1)[-1]
    if not operation_id:
        raise ValueError("URL Swagger không chứa operationId hợp lệ")

    openapi_url = urlunsplit((parsed.scheme, parsed.netloc, "/openapi.json", "", ""))
    response = client.get(openapi_url)
    response.raise_for_status()
    try:
        spec = response.json()
    except ValueError as exc:
        raise ValueError("Không đọc được OpenAPI JSON từ endpoint Swagger") from exc

    for path, operations in (spec.get("paths") or {}).items():
        if not isinstance(operations, dict):
            continue
        for method, operation in operations.items():
            if (
                method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}
                and isinstance(operation, dict)
                and operation.get("operationId") == operation_id
            ):
                resolved_url = urlunsplit(
                    (parsed.scheme, parsed.netloc, path, parsed.query, "")
                )
                return resolved_url, method.upper()

    raise ValueError(f"Không tìm thấy operationId '{operation_id}' trong OpenAPI schema")


def render_connector_template(template: Optional[str], payload: ConnectorTestRequest) -> str:
    """Điền biến {{input}}, {{threadId}}, {{messages}} vào body template."""
    if not template:
        return json.dumps({"message": payload.input}, ensure_ascii=False)

    messages = payload.messages or [{"role": "user", "content": payload.input}]
    return (
        template
        .replace("{{input}}", payload.input)
        .replace("{{threadId}}", payload.thread_id)
        .replace("{{messages}}", json.dumps(messages, ensure_ascii=False))
    )


def apply_connector_auth(headers: dict[str, str], connector: dict[str, Any]) -> None:
    """Gắn header xác thực theo auth_type/auth_config của connector."""
    auth_type = connector.get("auth_type") or "none"
    auth_config = connector.get("auth_config") or {}

    if auth_type == "bearer":
        token = auth_config.get("token") or auth_config.get("bearer_token")
        if token:
            headers["Authorization"] = f"Bearer {token}"
    elif auth_type == "api_key":
        key = auth_config.get("key") or auth_config.get("api_key")
        name = auth_config.get("name") or auth_config.get("header_name") or "x-api-key"
        location = auth_config.get("location", "header")
        if key and location == "header":
            headers[name] = key
    elif auth_type == "basic":
        username = auth_config.get("username", "")
        password = auth_config.get("password", "")
        credential = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {credential}"


def sse_text(body: str) -> str:
    """Ghép các event `text-delta` trong stream AI-SDK thành text hoàn chỉnh."""
    out: list[str] = []
    for line in body.splitlines():
        if not line.startswith("data:"):
            continue
        try:
            ev = json.loads(line[5:].strip())
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "text-delta":
            out.append(ev.get("delta", ""))
    return "".join(out)


def _resolve_json_path(data: Any, path: str) -> Optional[str]:
    """JSONPath rút gọn cho Output Path: $.a.b[0].c — hỗ trợ key dict và index list."""
    tokens = re.findall(r"\.([A-Za-z0-9_-]+)|\[(\d+)\]", path or "")
    if not tokens:
        return None
    cur = data
    for key, idx in tokens:
        try:
            cur = cur[int(idx)] if idx else cur[key]
        except (KeyError, IndexError, TypeError):
            return None
    if isinstance(cur, str):
        return cur
    return None if cur is None else json.dumps(cur, ensure_ascii=False)


def _extract_output(resp: httpx.Response, output_path: Optional[str] = None) -> str:
    """Rút text trả lời từ response: Output Path (JSONPath) nếu khai báo,
    rồi tới SSE stream, JSON field quen thuộc, hoặc raw text."""
    text = resp.text
    if output_path:
        try:
            resolved = _resolve_json_path(json.loads(text), output_path)
            if resolved is not None:
                return resolved
        except json.JSONDecodeError:
            pass
    if "text/event-stream" in resp.headers.get("content-type", "") or text.lstrip().startswith("data:"):
        return sse_text(text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text.strip()
    if isinstance(data, dict):
        for key in ("output", "response", "answer", "text", "message", "content", "reply"):
            v = data.get(key)
            if isinstance(v, str) and v.strip():
                return v
    return json.dumps(data, ensure_ascii=False)


def _failure_reason(status: Optional[int], exc: Optional[Exception] = None) -> str:
    """Nhãn ngắn cho cột Last test khi Unhealthy — giống trang mẫu (Auth failed, Upstream 500...)."""
    if exc is not None:
        if isinstance(exc, httpx.TimeoutException):
            return "Timeout"
        return "Unreachable"
    if status in (401, 403):
        return "Auth failed"
    if status is not None and status >= 500:
        return f"Upstream {status}"
    return f"HTTP {status}"
