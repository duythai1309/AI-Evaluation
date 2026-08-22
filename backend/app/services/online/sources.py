"""Online eval · nguồn dữ liệu (sources) CRUD + test/sync."""
from __future__ import annotations

import time

import httpx
from fastapi import HTTPException

from ...db import check_slug
from ...repositories import online_eval as onlineEvalModel
from ...schemas.online_eval import SourcePayload


def create_source(slug: str, payload: SourcePayload):
    check_slug(slug)
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Tên nguồn là trường bắt buộc")
    return onlineEvalModel.create_source(slug, payload)


def update_source(slug: str, source_id: str, payload: SourcePayload):
    check_slug(slug)
    src = onlineEvalModel.find_source_secret(slug, source_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Nguồn không tồn tại")
    secret = payload.secret_key if payload.secret_key else src["secret_key"]
    return onlineEvalModel.update_source(source_id, payload, secret)


def delete_source(slug: str, source_id: str):
    check_slug(slug)
    if not onlineEvalModel.delete_source(slug, source_id):
        raise HTTPException(status_code=404, detail="Nguồn không tồn tại")
    return {"ok": True, "deleted": source_id}


def test_source(slug: str, source_id: str):
    """Test kết nối tới host của nguồn (HEAD request, đo latency)."""
    check_slug(slug)
    src = onlineEvalModel.find_source_host(slug, source_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Nguồn không tồn tại")
    if not src["host"]:
        return {"ok": False, "message": "Nguồn chưa khai báo host"}
    start = time.perf_counter()
    try:
        resp = httpx.head(src["host"], timeout=8, follow_redirects=True)
        latency = (time.perf_counter() - start) * 1000
        ok = resp.status_code < 500
        message = f"HTTP {resp.status_code} · {latency:.0f} ms"
    except httpx.HTTPError as e:
        ok, message = False, f"Không kết nối được: {type(e).__name__}"
    onlineEvalModel.save_source_test(source_id, message)
    return {"ok": ok, "message": message}


def sync_source(slug: str, source_id: str):
    """Đồng bộ ngay — cập nhật mốc last_sync_at."""
    check_slug(slug)
    src = onlineEvalModel.touch_source_sync(slug, source_id)
    if src is None:
        raise HTTPException(status_code=404, detail="Nguồn không tồn tại")
    return src
