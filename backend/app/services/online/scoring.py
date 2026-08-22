"""Chấm một trace online + gọi connector chat-app — tách khỏi engine để giữ ≤200 dòng.

`_score_trace` bọc trọn phần try/except chấm 1 row của `_execute_online_run`: gọi
connector (hoặc lấy output có sẵn), chạy từng evaluator judge, tổng hợp điểm và
dựng trace dict. Trả (trace, score) để engine cộng dồn counters — logic đếm/điểm
giữ NGUYÊN so với bản gộp cũ (score is None ⇒ error, >=ngưỡng ⇒ pass, còn lại fail).
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

from ...schemas.connector import ConnectorTestRequest
from ..connectors import _extract_output, apply_connector_auth, render_connector_template
from .detail import PASS_THRESHOLD, _pick_text, _verdict

logger = logging.getLogger("eval_platform.online_eval")


def _row_input(data: dict[str, Any]) -> str:
    return _pick_text(data, ("input", "question", "query", "prompt", "message", "user", "utterance"))


def _mean_score(scores: dict[str, Optional[float]]) -> Optional[float]:
    values = [score for score in scores.values() if score is not None]
    return round(sum(values) / len(values), 4) if values else None


def _call_chat_app(
    client: httpx.Client,
    inp: str,
    session_id: str,
    connector: dict[str, Any],
) -> tuple[str, float]:
    started = time.perf_counter()
    endpoint = connector.get("endpoint")
    if not endpoint:
        raise RuntimeError("Connector chưa có endpoint")
    headers: dict[str, str] = {**(connector.get("headers") or {})}
    apply_connector_auth(headers, connector)
    method = (connector.get("method") or "POST").upper()
    payload = ConnectorTestRequest(input=inp, thread_id=session_id, messages=[])
    body_text = render_connector_template(connector.get("body_template"), payload)
    kwargs: dict[str, Any] = {"headers": headers}
    if method not in {"GET", "DELETE"}:
        headers.setdefault("Content-Type", "application/json")
        kwargs["content"] = body_text.encode("utf-8")
    resp = client.request(method, endpoint, **kwargs)
    resp.raise_for_status()
    return _extract_output(resp, connector.get("output_path")), (time.perf_counter() - started) * 1000


def _score_trace(
    client: httpx.Client,
    connector: Optional[dict[str, Any]],
    judges: dict[str, Any],
    evaluator_keys: list[str],
    slug: str,
    run_id: str,
    session_id: str,
    i: int,
    doc: dict[str, Any],
) -> tuple[dict[str, Any], Optional[float]]:
    data = doc.get("data", {})
    is_langfuse = connector is None and "source_input_text" in doc
    inp = (
        "" if doc.get("source_input_text") is None else str(doc["source_input_text"])
    ) if is_langfuse else _row_input(data)
    source_output = (
        "" if doc.get("source_output_text") is None else str(doc["source_output_text"])
    ) if is_langfuse else _pick_text(
        data, ("output", "answer", "response", "completion", "assistant")
    )
    trace_id = doc.get("row_id") or f"trace-{i + 1:04d}"
    session_key = f"{session_id}-{i + 1:04d}"
    output = source_output
    try:
        if is_langfuse and not source_output.strip():
            raise ValueError("Langfuse trace không có output trong observation nguồn")
        if connector:
            output, latency_ms = _call_chat_app(client, inp, session_key, connector)
        else:
            latency_ms = 0
        criteria_scores: dict[str, Optional[float]] = {}
        criteria_reasons: dict[str, str] = {}
        for key, evaluator_judge in judges.items():
            logger.info(
                "Online eval calling real judge project=%s run_id=%s trace=%s evaluator=%s",
                slug,
                run_id,
                trace_id,
                key,
            )
            evaluator_score, evaluator_reason = evaluator_judge.score(inp, output, "")
            criteria_scores[key] = evaluator_score
            criteria_reasons[key] = evaluator_reason
            logger.info(
                "Online eval judge result project=%s run_id=%s trace=%s evaluator=%s score=%s reason_len=%s",
                slug,
                run_id,
                trace_id,
                key,
                evaluator_score,
                len(evaluator_reason or ""),
            )
        score = _mean_score(criteria_scores)
        judge_score = score
        reason = "\n".join(
            f"{key}: {criteria_reasons.get(key) or 'Không có lý do'}"
            for key in evaluator_keys
        )
        verdict = _verdict(score)
        logger.info(
            "Online eval trace scored project=%s run_id=%s trace=%s overall_score=%s verdict=%s criteria_scores=%s",
            slug,
            run_id,
            trace_id,
            score,
            verdict,
            criteria_scores,
        )
    except Exception as e:  # noqa: BLE001
        # A judge failure must not destroy the real Langfuse response.
        if connector:
            output = ""
        reason = f"{type(e).__name__}: {e}"
        criteria_scores, criteria_reasons = {}, {}
        latency_ms, judge_score, score, verdict = 0, None, None, "Không đạt"

    turns = int(data.get("turns") or 1)
    event_time = datetime.now(timezone.utc)
    trace = {
        "trace": str(trace_id),
        "session": session_key,
        "user": str(data.get("user") or data.get("user_id") or "dataset"),
        "topic": str(data.get("intent") or data.get("topic") or inp[:80] or "Online eval"),
        "turns": turns,
        "turn_type": "multi" if turns > 1 else "single",
        "worst_criterion": "judge_score",
        "worst_pct": round((score or 0) * 100),
        "ttlt": f"{latency_ms / 1000:.1f}s",
        "time": event_time.strftime("%d/%m %H:%M"),
        "event_time": event_time.isoformat(),
        "verdict": verdict,
        "input": inp if is_langfuse else inp[:1000],
        "output": output if is_langfuse else output[:1000],
        "output_text": source_output if is_langfuse else output[:10000],
        "judge": judge_score,
        "score": score,
        "criteria_scores": criteria_scores,
        "criteria_reasons": criteria_reasons,
        "reason": reason,
    }
    return trace, score
