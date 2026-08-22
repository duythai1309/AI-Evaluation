"""Các tool chỉ đọc cho Online Evaluation — cấu hình chấm liên tục (Online Session)
và từng lần chạy sinh ra từ cấu hình đó (Online Eval run + trace đã chấm).

Chưa có tool ghi/xóa ở đây: tạo/sửa/pause Online Session hay xóa Online Eval run vẫn
phải làm thủ công ở màn Production — xem giới hạn đã ghi trong capability checklist.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...repositories import online_eval as online_eval_repo
from .registry import ToolContext, ToolSpec, register

PASS_THRESHOLD = 0.75


class EmptyInput(BaseModel):
    pass


class SessionIdInput(BaseModel):
    session_id: str = Field(min_length=1, max_length=160)


class ListOnlineRunsInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


class OnlineRunIdInput(BaseModel):
    run_id: str = Field(min_length=1, max_length=160)


class OnlineRunFailuresInput(OnlineRunIdInput):
    limit: int = Field(default=10, ge=1, le=30)


def _preview(value: Any, limit: int = 500) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def _session_view(context: ToolContext, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row.get("id"),
        "name": row.get("name"),
        "status": row.get("status"),
        "source": row.get("source_name"),
        "dataset_code": row.get("dataset_code"),
        "connector_id": row.get("connector_id"),
        "connector_name": row.get("connector_name"),
        "langfuse_config_id": row.get("langfuse_config_id"),
        "langfuse_config_name": row.get("langfuse_name"),
        "eval_set": row.get("eval_set"),
        "judge_model": row.get("judge_model"),
        "threshold": row.get("threshold"),
        "sample_strategy": row.get("sample_strategy"),
        "sample_limit": row.get("sample_limit"),
        "time_from": row.get("time_from"),
        "time_to": row.get("time_to"),
        "target_pass_rate": row.get("target_pass_rate"),
        "alert_on_low": row.get("alert_on_low"),
        "last_run_at": row.get("last_run_at"),
        "last_result": row.get("last_result"),
        "route": f"/projects/{context.project_slug}/production/setup",
    }


def list_online_eval_sessions(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    """Cấu hình chấm liên tục (nguồn + lấy mẫu + judge + ngưỡng) — trang Production · Setup."""
    online_eval_repo.ensure_online_columns()
    rows = online_eval_repo.find_sessions(context.project_slug)
    return {
        "count": len(rows),
        "items": [_session_view(context, row) for row in rows],
    }


def get_online_eval_session(context: ToolContext, args: SessionIdInput) -> dict[str, Any]:
    online_eval_repo.ensure_online_columns()
    row = online_eval_repo.find_session(context.project_slug, args.session_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Online Session '{args.session_id}' không tồn tại")
    return _session_view(context, row)


def list_online_eval_runs(context: ToolContext, args: ListOnlineRunsInput) -> dict[str, Any]:
    """Từng lần chạy sinh ra từ Online Session — trang Production · Online Eval."""
    rows = online_eval_repo.find_runs(context.project_slug)[: args.limit]
    return {
        "count": len(rows),
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "source": row.get("source"),
                "status": row.get("status"),
                "progress": row.get("progress"),
                "avg_score": row.get("avg_score"),
                "pass_rate": row.get("pass_rate"),
                "pass_label": row.get("pass_label"),
                "started_at": row.get("started_at"),
                "route": f"/projects/{context.project_slug}/production/evals/{row.get('id')}",
            }
            for row in rows
        ],
    }


def _online_run(context: ToolContext, run_id: str) -> dict[str, Any]:
    online_eval_repo.ensure_online_columns()
    run = online_eval_repo.find_run(context.project_slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Online Eval run '{run_id}' không tồn tại")
    return run


def _trace_failed(trace: dict[str, Any]) -> bool:
    if trace.get("score") is None or trace.get("verdict") not in {"Đạt", "Cần sửa"}:
        return trace.get("verdict") != "Đạt"
    scores = trace.get("criteria_scores") or {}
    for value in scores.values():
        if value is None:
            return True
        try:
            if float(value) < PASS_THRESHOLD:
                return True
        except (TypeError, ValueError):
            return True
    return trace.get("verdict") != "Đạt"


def get_online_eval_run_summary(context: ToolContext, args: OnlineRunIdInput) -> dict[str, Any]:
    run = _online_run(context, args.run_id)
    traces = online_eval_repo.find_run_traces(args.run_id)
    scores = [float(t["score"]) for t in traces if t.get("score") is not None]
    passed = sum(1 for t in traces if t.get("verdict") == "Đạt")

    criterion_values: dict[str, list[float]] = {}
    criterion_errors: dict[str, int] = {}
    for trace in traces:
        for key, raw in (trace.get("criteria_scores") or {}).items():
            name = str(key)
            try:
                criterion_values.setdefault(name, []).append(float(raw))
            except (TypeError, ValueError):
                criterion_errors[name] = criterion_errors.get(name, 0) + 1

    metrics = sorted(
        (
            {
                "metric": name,
                "avg_score": round(sum(vals) / len(vals), 4) if vals else None,
                "scored_count": len(vals),
                "error_count": criterion_errors.get(name, 0),
            }
            for name, vals in {**{k: [] for k in criterion_errors}, **criterion_values}.items()
        ),
        key=lambda item: (item["avg_score"] is not None, item["avg_score"] or 0),
    )
    return {
        "id": run.get("id"),
        "name": run.get("name"),
        "status": run.get("status"),
        "source": run.get("source"),
        "progress": run.get("progress"),
        "case_count": len(traces),
        "pass_count": passed,
        "fail_count": len(traces) - passed,
        "avg_score": round(sum(scores) / len(scores), 4) if scores else run.get("avg_score"),
        "metrics": metrics,
        "route": f"/projects/{context.project_slug}/production/evals/{args.run_id}",
    }


def get_online_eval_run_failures(
    context: ToolContext, args: OnlineRunFailuresInput
) -> dict[str, Any]:
    _online_run(context, args.run_id)
    traces = online_eval_repo.find_run_traces(args.run_id)
    failures = [t for t in traces if _trace_failed(t)]
    items = []
    for trace in failures[: args.limit]:
        items.append(
            {
                "trace": trace.get("trace"),
                "topic": trace.get("topic"),
                "turn_type": trace.get("turn_type"),
                "input": _preview(trace.get("input")),
                "output": _preview(trace.get("output") or trace.get("output_text")),
                "score": trace.get("score"),
                "verdict": trace.get("verdict"),
                "worst_criterion": trace.get("worst_criterion"),
                "criteria_scores": trace.get("criteria_scores") or {},
                "criteria_reasons": {
                    str(key): _preview(value, 700)
                    for key, value in (trace.get("criteria_reasons") or {}).items()
                },
                "reason": _preview(trace.get("reason"), 700),
                "event_time": trace.get("event_time"),
            }
        )
    return {
        "run_id": args.run_id,
        "failure_count": len(failures),
        "returned_count": len(items),
        "items": items,
        "route": f"/projects/{context.project_slug}/production/evals/{args.run_id}",
    }


def get_online_eval_run_insights(context: ToolContext, args: OnlineRunIdInput) -> dict[str, Any]:
    run = _online_run(context, args.run_id)
    return {
        "run_id": args.run_id,
        "available": bool(run.get("insight_summary")),
        "insight": run.get("insight_summary"),
        "note": "Tool chỉ đọc cache hiện có và không tạo insight LLM mới.",
    }


for _spec in (
    ToolSpec(
        "list_online_eval_sessions",
        "List configured Online Evaluation sessions (continuous scoring config: source, dataset, connector, judge model, threshold, sampling).",
        EmptyInput,
        list_online_eval_sessions,
        "Đọc danh sách Online Session",
    ),
    ToolSpec(
        "get_online_eval_session",
        "Read one Online Evaluation session's full configuration by ID.",
        SessionIdInput,
        get_online_eval_session,
        "Đọc cấu hình Online Session",
    ),
    ToolSpec(
        "list_online_eval_runs",
        "List recent Online Evaluation runs (executions produced by an Online Session) with status, progress and score.",
        ListOnlineRunsInput,
        list_online_eval_runs,
        "Đọc danh sách Online Eval runs",
    ),
    ToolSpec(
        "get_online_eval_run_summary",
        "Read one Online Evaluation run's aggregated stats: pass/fail case counts and per-criterion average score across its scored traces.",
        OnlineRunIdInput,
        get_online_eval_run_summary,
        "Đọc tổng quan Online Eval run",
    ),
    ToolSpec(
        "get_online_eval_run_failures",
        "Read a bounded sample of failed or below-threshold traces from an Online Evaluation run.",
        OnlineRunFailuresInput,
        get_online_eval_run_failures,
        "Đọc các trace lỗi Online Eval",
    ),
    ToolSpec(
        "get_online_eval_run_insights",
        "Read cached insights for an Online Evaluation run without generating new insights.",
        OnlineRunIdInput,
        get_online_eval_run_insights,
        "Đọc insight Online Eval đã có",
    ),
):
    register(_spec)
