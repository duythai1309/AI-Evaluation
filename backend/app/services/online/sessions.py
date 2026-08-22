"""Online eval · phiên đánh giá (sessions) CRUD + chạy ngay.

"Chạy ngay" tạo 1 lần chạy trong online_evals rồi chấm nền bằng LLM judge thật
(xem .engine). update_session_status ở đây là bản cập nhật toàn phần phiên (bản
đơn giản chỉ đổi status cũ + engine mô phỏng tiến độ đã bị bỏ vì là code chết).
"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from ...db import check_slug
from ...repositories import online_eval as onlineEvalModel
from ...schemas.online_eval import SessionPayload
from .engine import _execute_online_run


def online_setup(slug: str):
    """Toàn bộ dữ liệu trang setup: sessions (kèm tên nguồn) + sources."""
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    return {
        "sessions": onlineEvalModel.find_sessions(slug),
        "sources": onlineEvalModel.find_sources(slug),
        "langfuse_sources": onlineEvalModel.find_langfuse_configs(slug),
    }


def create_session(slug: str, payload: SessionPayload):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Tên phiên là trường bắt buộc")
    status = payload.status if payload.status in ("draft", "active") else "draft"
    return onlineEvalModel.create_session(slug, payload, status)


def update_session_status(slug: str, session_id: str, payload: dict):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    current = onlineEvalModel.find_session(slug, session_id)
    if current is None:
        raise HTTPException(status_code=404, detail="Phiên không tồn tại")
    changes = {
        "name": str(payload.get("name", current.get("name")) or "").strip(),
        "source_id": payload.get("source_id", current.get("source_id")),
        "dataset_code": payload.get("dataset_code", current.get("dataset_code")),
        "connector_id": payload.get("connector_id", current.get("connector_id")),
        "langfuse_config_id": payload.get("langfuse_config_id", current.get("langfuse_config_id")),
        "eval_set": payload.get("eval_set", current.get("eval_set")),
        "judge_model": payload.get("judge_model", current.get("judge_model")),
        "threshold": payload.get("threshold", current.get("threshold")),
        "sample_strategy": payload.get("sample_strategy", current.get("sample_strategy")),
        "sample_limit": payload.get("sample_limit", current.get("sample_limit")),
        "time_from": payload.get("time_from", current.get("time_from")),
        "time_to": payload.get("time_to", current.get("time_to")),
        "target_pass_rate": payload.get("target_pass_rate", current.get("target_pass_rate")),
        "alert_on_low": payload.get("alert_on_low", current.get("alert_on_low")),
        "status": payload.get("status", current.get("status")),
    }
    if not changes["name"]:
        raise HTTPException(status_code=422, detail="Tên phiên là trường bắt buộc")
    if changes["status"] not in ("active", "paused", "draft"):
        raise HTTPException(status_code=422, detail="status phải là active | paused | draft")
    return onlineEvalModel.update_session(slug, session_id, changes)


def delete_session(slug: str, session_id: str):
    check_slug(slug)
    if not onlineEvalModel.delete_session(slug, session_id):
        raise HTTPException(status_code=404, detail="Phiên không tồn tại")
    return {"ok": True, "deleted": session_id}


def run_session(slug: str, session_id: str):
    check_slug(slug)
    onlineEvalModel.ensure_online_columns()
    ses = onlineEvalModel.find_session(slug, session_id)
    if ses is None:
        raise HTTPException(status_code=404, detail="Phiên không tồn tại")
    now = datetime.now(timezone.utc)
    run_id = f"online-{uuid.uuid4().hex[:8]}"
    source_label = (
        f"connector · {ses.get('connector_name') or ses.get('connector_id')}"
        if ses.get("connector_id")
        else f"langfuse · {ses.get('langfuse_name') or ses.get('langfuse_config_id')}"
        if ses.get("langfuse_config_id")
        else f"dataset · {ses.get('source_name') or '—'}"
    )
    run = onlineEvalModel.create_run(
        run_id,
        slug,
        f"Online eval · {now.strftime('%d/%m %H:%M')}",
        source_label,
        now,
    )
    threading.Thread(
        target=_execute_online_run,
        args=(slug, run_id, session_id, ses, source_label),
        daemon=True,
    ).start()
    return run
