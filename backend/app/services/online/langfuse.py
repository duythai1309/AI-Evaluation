"""Online eval · cấu hình Langfuse CRUD + đồng bộ traces."""
from __future__ import annotations

import json
import logging
import uuid
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

from ...db import check_slug
from ...repositories import online_eval as onlineEvalModel
from ...schemas.online_eval import LangfuseConfigPayload
from .detail import _langfuse_trace_text

logger = logging.getLogger("eval_platform.online_eval")


def _normalize_langfuse_host(raw_host: Any) -> str:
    host = str(raw_host or "").strip().rstrip("/")
    if not host:
        raise HTTPException(status_code=422, detail="LANGFUSE_BASE_URL la bat buoc")
    if not host.startswith(("http://", "https://")):
        host = f"https://{host}"
    parsed = urlparse(host)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=422, detail="LANGFUSE_BASE_URL khong hop le")
    if parsed.path.rstrip("/") == "/api/public/traces":
        host = f"{parsed.scheme}://{parsed.netloc}"
    elif parsed.path and parsed.path != "/":
        raise HTTPException(
            status_code=422,
            detail="LANGFUSE_BASE_URL chi nhap domain, vi du https://cloud.langfuse.com hoac https://us.cloud.langfuse.com",
        )
    return host.rstrip("/")


def create_langfuse_config(slug: str, payload: LangfuseConfigPayload):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    if not payload.name.strip() or not payload.public_key.strip() or not payload.secret_key.strip():
        raise HTTPException(status_code=422, detail="Tên nguồn, public key và secret key là bắt buộc")
    payload.host = _normalize_langfuse_host(payload.host)
    return onlineEvalModel.create_langfuse_config(slug, payload)


def update_langfuse_config(slug: str, config_id: str, payload: dict):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    if not str(payload.get("name") or "").strip():
        raise HTTPException(status_code=422, detail="Tên nguồn là bắt buộc")
    if not str(payload.get("host") or "").strip():
        raise HTTPException(status_code=422, detail="LANGFUSE_BASE_URL là bắt buộc")
    if not str(payload.get("public_key") or "").strip():
        raise HTTPException(status_code=422, detail="LANGFUSE_PUBLIC_KEY là bắt buộc")
    payload["host"] = _normalize_langfuse_host(payload.get("host"))
    cfg = onlineEvalModel.update_langfuse_config(slug, config_id, payload)
    if cfg is None:
        raise HTTPException(status_code=404, detail="Nguồn Langfuse không tồn tại")
    return cfg


def sync_langfuse_logs(slug: str, config_id: str, limit: int = 100):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    cfg = onlineEvalModel.find_langfuse_config(slug, config_id)
    if cfg is None:
        raise HTTPException(status_code=404, detail="Nguồn Langfuse không tồn tại")
    host = _normalize_langfuse_host(cfg["host"])
    limit = max(1, min(int(limit), 100))
    try:
        with httpx.Client(timeout=20) as client:
            url = f"{host}/api/public/traces"
            logger.info(
                "Syncing Langfuse traces project=%s config_id=%s url=%s",
                slug,
                config_id,
                url,
            )
            auth = (cfg["public_key"], cfg["secret_key"])
            resp = client.get(
                url,
                auth=auth,
                params={"limit": limit, "page": 1, "orderBy": "timestamp.desc"},
            )
            resp.raise_for_status()
            payload = resp.json()

            items = payload.get("data") if isinstance(payload, dict) else payload
            if not isinstance(items, list):
                items = []
            # Do not fetch trace detail/observations in a loop. The deprecated
            # Langfuse read API has a low request-rate quota; an N+1 sync of 100
            # traces would otherwise issue up to 201 requests.
            items = [trace for trace in items[:limit] if isinstance(trace, dict)]
    except httpx.ConnectError as e:
        parsed = urlparse(host)
        message = (
            f"Khong phan giai duoc host Langfuse '{parsed.netloc}'. "
            "Kiem tra lai LANGFUSE_BASE_URL, vi du https://cloud.langfuse.com hoac https://us.cloud.langfuse.com."
        )
        logger.exception("Langfuse trace sync DNS/connect failed project=%s config_id=%s host=%s", slug, config_id, host)
        onlineEvalModel.save_langfuse_error(config_id, message)
        raise HTTPException(status_code=502, detail=message) from e
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429:
            retry_after = e.response.headers.get("retry-after")
            wait_hint = f" Thử lại sau {retry_after} giây." if retry_after else " Vui lòng thử lại sau ít phút."
            message = "Langfuse đã giới hạn tần suất đồng bộ (HTTP 429)." + wait_hint
            onlineEvalModel.save_langfuse_error(config_id, message)
            raise HTTPException(
                status_code=429,
                detail=message,
                headers={"Retry-After": retry_after} if retry_after else None,
            ) from e
        # `raise` trần ở đây KHÔNG rơi xuống `except Exception` bên dưới — nó ném
        # thẳng ra khỏi cả câu try, thành exception không ai bắt. Starlette trả
        # 500 text/plain từ ServerErrorMiddleware, mà middleware đó nằm NGOÀI
        # CORSMiddleware nên response không có Access-Control-Allow-Origin →
        # trình duyệt chặn và fetch() báo đúng một chuỗi "Failed to fetch",
        # người dùng không biết sai ở ô nào. Đây là đường đi của mọi lỗi HTTP
        # từ Langfuse trừ 429, phổ biến nhất là 401 do gõ nhầm key.
        status = e.response.status_code
        if status in (401, 403):
            message = (
                "Langfuse từ chối xác thực (HTTP %d). Public key hoặc Secret key không đúng, "
                "hoặc cặp key thuộc project Langfuse khác. Kiểm tra lại LANGFUSE_PUBLIC_KEY "
                "(bắt đầu bằng 'pk-lf-') và LANGFUSE_SECRET_KEY (bắt đầu bằng 'sk-lf-')."
            ) % status
        elif status == 404:
            message = (
                f"Không tìm thấy API traces trên '{urlparse(host).netloc}' (HTTP 404). "
                "Kiểm tra lại LANGFUSE_BASE_URL — chỉ nhập domain, ví dụ "
                "https://cloud.langfuse.com hoặc https://us.cloud.langfuse.com."
            )
        else:
            message = f"Langfuse trả lỗi HTTP {status} khi lấy traces: {e.response.text[:200]}"
        logger.warning(
            "Langfuse trace sync HTTP error project=%s config_id=%s status=%s", slug, config_id, status
        )
        onlineEvalModel.save_langfuse_error(config_id, message)
        raise HTTPException(status_code=502, detail=message) from e
    except Exception as e:  # noqa: BLE001
        logger.exception("Langfuse trace sync failed project=%s config_id=%s", slug, config_id)
        onlineEvalModel.save_langfuse_error(config_id, f"{type(e).__name__}: {e}")
        raise HTTPException(status_code=502, detail=f"Không lấy được logs từ Langfuse: {e}") from e

    logger.info(
        "Langfuse traces response parsed project=%s config_id=%s trace_count=%s",
        slug,
        config_id,
        len(items),
    )
    synced = 0
    for trace in items:
        if not isinstance(trace, dict):
            continue
        trace_id = str(trace.get("id") or trace.get("traceId") or uuid.uuid4())
        inp, out = _langfuse_trace_text(trace)
        onlineEvalModel.upsert_langfuse_log(
            slug,
            config_id,
            trace_id,
            trace.get("sessionId") or trace.get("session_id"),
            trace.get("userId") or trace.get("user_id"),
            inp,
            out,
            json.dumps(trace, ensure_ascii=False),
            trace.get("timestamp") or trace.get("createdAt"),
        )
        synced += 1
    onlineEvalModel.touch_langfuse_sync(config_id)
    return {"ok": True, "synced": synced}
