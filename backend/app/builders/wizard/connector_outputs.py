"""Bước Sinh output — gọi THẬT connector của khách hàng cho từng input.

KHÔNG xin LLM bịa đáp án mẫu (cách cũ, đã bỏ) — gọi thẳng app của khách hàng (connector
đã khai báo ở Setup · Connectors) với chính câu hỏi vừa sinh, và chép NGUYÊN VĂN câu trả
lời thật của app vào làm output. Đây mới đúng luồng: sinh input → app khách hàng trả lời
→ evaluator chấm câu trả lời THẬT đó, không phải chấm một đáp án LLM tự nghĩ ra.

Không gộp lô (mỗi mục xin riêng) vì mỗi mục là MỘT lượt gọi HTTP độc lập tới endpoint
ngoài, không phải một lượt sinh chung của model — gộp lô ở đây không tiết kiệm được gì,
chỉ làm một lỗi mạng giữa chừng kéo sập cả lô.
"""
from __future__ import annotations

from typing import Any, Optional

import httpx
from fastapi import HTTPException

from ...repositories import connector as connectorModel
from ...schemas.connector import ConnectorTestRequest
from ...services.connectors import (
    _extract_output,
    apply_connector_auth,
    render_connector_template,
    resolve_swagger_endpoint,
)
from .. import eval_target
from .fields import _output_fields

CONNECTOR_TIMEOUT = 30.0


def _connector_input(it: dict[str, Any], key_field: str) -> tuple[str, list[dict[str, Any]]]:
    """Chuỗi input + messages gửi cho connector, tuỳ khoá chính của item.

    Trước đây hardcode `it.get("question") or it.get("task")` — bỏ sót hẳn evaluator
    có khoá chính là `conversation` (hội thoại nhiều lượt, vd inference-memory): item
    đó không có field "question"/"task" nào cả nên `inp` luôn rỗng, item bị BỎ QUA
    ÂM THẦM (không gọi connector, không báo lỗi) ở vòng lặp bên dưới.

    `conversation`: input là nội dung LƯỢT CUỐI (để connector dùng template
    `{{input}}` cũ vẫn có nghĩa), messages là CẢ đoạn hội thoại — connector đọc
    `{{messages}}` thì thấy đủ ngữ cảnh trước đó.
    """
    if key_field == "conversation":
        turns = it.get("conversation")
        turns = [t for t in turns if isinstance(t, dict)] if isinstance(turns, list) else []
        last = next((t for t in reversed(turns) if str(t.get("content") or "").strip()), None)
        return (str(last.get("content") or "").strip() if last else ""), turns
    return str(it.get(key_field) or it.get("question") or it.get("task") or "").strip(), []


def _call_connector(
    client: httpx.Client,
    inp: str,
    item_id: str,
    connector: dict[str, Any],
    headers: dict[str, str],
    messages: Optional[list[dict[str, Any]]] = None,
) -> str:
    method = (connector.get("method") or "POST").upper()
    payload = ConnectorTestRequest(
        input=inp, thread_id=f"data-builder-{item_id}", messages=messages or []
    )
    body_text = render_connector_template(connector.get("body_template"), payload)
    kwargs: dict[str, Any] = {"headers": headers}
    if method not in {"GET", "DELETE"}:
        kwargs["content"] = body_text.encode("utf-8")
    resp = client.request(method, connector["endpoint"], **kwargs)
    resp.raise_for_status()
    return _extract_output(resp, connector.get("output_path"))


def run_connector_outputs(
    slug: str,
    evaluators: list[str],
    connector_id: str,
    items: list[dict],
) -> dict:
    """Gọi connector cho từng mục thiếu output, điền field output đầu tiên của evaluator.

    Ghép lỗi theo từng mục (`errors`) thay vì dừng cả lô ở lỗi đầu tiên — một app thật
    có thể timeout/500 ngẫu nhiên vài request, không lý gì bắt sinh lại từ đầu cả lô.
    """
    items = [it for it in items or [] if isinstance(it, dict)]
    if not items:
        return {"items": [], "errors": [], "output_field": None}

    connector = connectorModel.find_one(slug, connector_id)
    if connector is None:
        raise HTTPException(status_code=404, detail="Connector không tồn tại")
    if not connector.get("endpoint"):
        raise HTTPException(status_code=400, detail="Connector chưa có endpoint URL")

    target = eval_target.merge(eval_target.find_many(slug, evaluators or []))
    fields = _output_fields(target)
    if not fields:
        return {"items": items, "errors": [], "output_field": None}
    out_field = fields[0]["field"]
    key_field = eval_target.key_field(target)

    filled: list[dict] = []
    errors: list[str] = []
    with httpx.Client(timeout=CONNECTOR_TIMEOUT, follow_redirects=True) as client:
        try:
            endpoint, method = resolve_swagger_endpoint(
                client,
                connector["endpoint"],
                (connector.get("method") or "POST").upper(),
            )
        except (httpx.HTTPError, ValueError) as exc:
            errors = [f'{it.get("id") or "?"}: {exc}' for it in items]
            return {"items": items, "errors": errors, "output_field": out_field}

        resolved_connector = {**connector, "endpoint": endpoint, "method": method}
        headers: dict[str, str] = {**(connector.get("headers") or {})}
        apply_connector_auth(headers, connector)
        if method not in {"GET", "DELETE"}:
            headers.setdefault("Content-Type", "application/json")

        for it in items:
            inp, turns = _connector_input(it, key_field)
            if not inp:
                filled.append(it)
                continue
            try:
                output = _call_connector(
                    client,
                    inp,
                    str(it.get("id") or ""),
                    resolved_connector,
                    headers,
                    messages=turns,
                )
                filled.append({**it, out_field: output})
            except httpx.HTTPError as exc:
                errors.append(f'{it.get("id") or "?"}: {exc}')
                filled.append(it)

    return {"items": filled, "errors": errors, "output_field": out_field}
