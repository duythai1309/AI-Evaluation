"""Controller Setup · Connectors — danh sách, tạo/sửa và test call endpoint.

Connector trỏ tới agent/bot cần đánh giá: endpoint URL + method + body template
(hỗ trợ biến {{input}}, {{threadId}}, {{messages}}) + auth + headers.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from typing import Any, Optional

import httpx
from fastapi import HTTPException

from ...repositories import connector as connectorModel
from ...schemas.connector import ConnectorCreate, ConnectorTestRequest, ConnectorUpdate
from ...db import check_slug
from .calling import (
    CHAT_PAGE_RE,
    _extract_output,
    _failure_reason,
    apply_connector_auth,
    render_connector_template,
    resolve_swagger_endpoint,
)


def connectors(slug: str):
    check_slug(slug)
    return connectorModel.find_all(slug)


def create_connector(slug: str, payload: ConnectorCreate):
    check_slug(slug)
    # Chấp nhận cả alias cũ `auth: {"type": ..., ...}` từ frontend
    auth_config = payload.auth_config or payload.auth
    auth_type = payload.auth_type
    if payload.auth and payload.auth.get("type"):
        auth_type = payload.auth["type"]
    return connectorModel.create(slug, payload, auth_type, auth_config)


def update_connector(slug: str, connector_id: str, payload: ConnectorUpdate):
    check_slug(slug)
    current = connectorModel.find_one(slug, connector_id)
    if not current:
        raise HTTPException(status_code=404, detail="Connector không tồn tại")
    sent = payload.model_dump(exclude_unset=True)
    merged = {
        "name": sent.get("name", current["name"]),
        "method": sent.get("method", current["method"]),
        "endpoint": sent.get("endpoint_url", current["endpoint"]),
        "body_template": sent.get("body_template", current["body_template"]),
        "auth_type": sent.get("auth_type", current["auth_type"]),
        "auth_config": sent.get("auth_config", current["auth_config"]) or {},
        "headers": sent.get("headers", current["headers"]) or {},
        "output_path": (sent.get("output_path", current["output_path"]) or "").strip() or None,
        "status": current["status"],
    }
    if not (merged["name"] or "").strip() or not (merged["endpoint"] or "").strip():
        raise HTTPException(status_code=422, detail="Cần điền Endpoint Name và Endpoint URL")
    # Một request khác có thể cho kết quả hoàn toàn khác khi endpoint/template/method
    # đổi. Không giữ nhãn Healthy từ cấu hình cũ.
    reset_readiness = bool(
        {"endpoint_url", "method", "body_template", "output_path"} & set(sent)
    )
    return connectorModel.update(
        slug, connector_id, merged, reset_readiness=reset_readiness
    )


def delete_connector(slug: str, connector_id: str):
    check_slug(slug)
    if not connectorModel.delete(slug, connector_id):
        raise HTTPException(status_code=404, detail="Connector không tồn tại")
    return {"deleted": connector_id}


def test_connector(slug: str, connector_id: str, payload: ConnectorTestRequest):
    """Test call endpoint với readiness payload tối thiểu — lưu status + last test vào DB.

    Hỗ trợ 2 dạng endpoint:
    - Trang chat app AI-SDK (http://host/chat/<uuid>): tự guest-auth lấy cookie,
      POST http://host/api/chat với body AI-SDK, parse SSE stream thành text.
      403 (chat của user khác) → retry 1 lần với chat id mới.
    - Endpoint generic: gọi theo method + body template + auth/headers đã khai báo.
    """
    check_slug(slug)
    connector = connectorModel.find_one(slug, connector_id)
    if connector is None:
        raise HTTPException(status_code=404, detail="Connector không tồn tại")

    method = (connector.get("method") or "GET").upper()
    endpoint = connector.get("endpoint")
    if not endpoint:
        raise HTTPException(status_code=400, detail="Connector chưa có endpoint URL")

    headers: dict[str, str] = {**(connector.get("headers") or {})}
    apply_connector_auth(headers, connector)

    request_body: Any = None
    url_called = endpoint
    resp: Optional[httpx.Response] = None
    error: Optional[Exception] = None
    start = time.perf_counter()

    try:
        with httpx.Client(timeout=payload.timeout_seconds, follow_redirects=False) as client:
            endpoint, method = resolve_swagger_endpoint(client, endpoint, method)
            url_called = endpoint
            chat = CHAT_PAGE_RE.match(endpoint)
            if chat:
                # App chat AI-SDK: guest auth (cookie) rồi POST /api/chat
                origin = chat.group("origin")
                url_called = f"{origin}/api/chat"
                client.get(
                    f"{origin}/api/auth/guest?redirectUrl=%2F", follow_redirects=True
                )

                def call_chat(chat_id: str) -> httpx.Response:
                    nonlocal request_body
                    request_body = {
                        "id": chat_id,
                        "message": {
                            "id": str(uuid.uuid4()),
                            "role": "user",
                            "parts": [{"type": "text", "text": payload.input}],
                        },
                        "selectedChatModel": "chat-model",
                        "selectedVisibilityType": "private",
                    }
                    return client.post(url_called, json=request_body, headers=headers)

                resp = call_chat(chat.group("chat_id"))
                if resp.status_code == 403:
                    # Chat id thuộc user khác — readiness check dùng chat mới
                    resp = call_chat(str(uuid.uuid4()))
            else:
                body_text = render_connector_template(connector.get("body_template"), payload)
                content = None
                if method not in {"GET", "DELETE"}:
                    headers.setdefault("Content-Type", "application/json")
                    content = body_text.encode("utf-8")
                    try:
                        request_body = json.loads(body_text)
                    except json.JSONDecodeError:
                        request_body = body_text
                resp = client.request(method, endpoint, content=content, headers=headers)
                # App Next.js redirect sang guest auth → lấy cookie rồi gọi lại
                loc = resp.headers.get("location", "")
                if resp.status_code in (301, 302, 307, 308) and "auth/guest" in loc:
                    origin = re.match(r"^https?://[^/]+", endpoint).group(0)
                    client.get(
                        loc if loc.startswith("http") else origin + loc,
                        follow_redirects=True,
                    )
                    resp = client.request(method, endpoint, content=content, headers=headers)
    except (httpx.HTTPError, ValueError) as exc:
        error = exc

    latency = time.perf_counter() - start
    status_code = resp.status_code if resp is not None else None
    output = _extract_output(resp, connector.get("output_path")) if resp is not None else ""
    healthy = error is None and status_code is not None and 200 <= status_code < 300

    if healthy:
        message = "Endpoint is reachable and returned a usable text response."
        last_test = f"{latency:.1f} s"
    elif error is not None:
        message = f"Không connect được endpoint: {error}"
        last_test = _failure_reason(None, error)
    else:
        message = (output or "")[:500] or f"Endpoint trả về HTTP {status_code}."
        last_test = _failure_reason(status_code)

    connector = connectorModel.save_test_result(connector_id, healthy, last_test)

    return {
        "ok": healthy,
        "healthy": healthy,
        "latency_ms": round(latency * 1000),
        "message": message,
        "output": output[:2000],
        "connector": connector,
        "request": {"method": "POST" if CHAT_PAGE_RE.match(endpoint) else method, "url": url_called, "body": request_body},
        "response": {"status_code": status_code},
    }
