"""Dashboard/detail assembly cho Online Eval — verdict + text hiển thị + payload."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

PASS_THRESHOLD = 0.75


def _pick_text(data: dict[str, Any], preferred: tuple[str, ...]) -> str:
    lowered = {str(k).lower(): k for k in data}
    for key in preferred:
        actual = lowered.get(key.lower())
        if actual is not None and data.get(actual) not in (None, ""):
            return str(data[actual])
    for _key, value in data.items():
        if value not in (None, "") and isinstance(value, (str, int, float)):
            return str(value)
    return ""


def _langfuse_trace_text(trace: dict[str, Any]) -> tuple[str, str]:
    """Return the conversation input and final response of a Langfuse trace.

    Langfuse v4 deprecated trace-level input/output.  Prefer the root
    observation when trace detail contains observations, while retaining the
    trace-level fields as a fallback for v3/self-hosted installations.
    """
    observations = trace.get("observations")
    io_source = trace
    if isinstance(observations, list):
        usable = [
            observation
            for observation in observations
            if isinstance(observation, dict)
            and (observation.get("input") not in (None, "") or observation.get("output") not in (None, ""))
        ]
        roots = [
            observation
            for observation in usable
            if observation.get("parentObservationId") is None
            and observation.get("parent_observation_id") is None
        ]
        candidates = roots or usable
        if candidates:
            io_source = min(
                candidates,
                key=lambda observation: str(
                    observation.get("startTime")
                    or observation.get("start_time")
                    or observation.get("createdAt")
                    or ""
                ),
            )

    def parsed(v: Any) -> Any:
        if not isinstance(v, str):
            return v
        stripped = v.strip()
        if stripped[:1] not in ("{", "["):
            return v
        try:
            return json.loads(stripped)
        except (TypeError, ValueError):
            return v

    def content_text(v: Any) -> str:
        v = parsed(v)
        if isinstance(v, str):
            return v
        if isinstance(v, list):
            return "".join(content_text(item) for item in v)
        if isinstance(v, dict):
            if isinstance(v.get("text"), str):
                return v["text"]
            if "content" in v:
                return content_text(v["content"])
        return "" if v is None else str(v)

    def judge_text(v: Any) -> str:
        v = parsed(v)
        if isinstance(v, str):
            return v
        if isinstance(v, list):
            messages = []
            for item in v:
                if isinstance(item, dict) and item.get("role"):
                    content = content_text(item.get("content"))
                    if content:
                        messages.append(f'{str(item["role"]).upper()}: {content}')
                else:
                    text = judge_text(item)
                    if text:
                        messages.append(text)
            return "\n".join(messages)
        if isinstance(v, dict):
            for key in ("messages", "input", "output", "content", "text", "message"):
                if key in v:
                    return judge_text(v[key])
            return json.dumps(v, ensure_ascii=False)
        return "" if v is None else str(v)

    def display_text(v: Any) -> str:
        v = parsed(v)
        if isinstance(v, dict):
            choices = v.get("choices")
            if isinstance(choices, list) and choices:
                choice = choices[0]
                if isinstance(choice, dict):
                    return content_text(choice.get("message") or choice.get("delta") or choice)
            for key in ("response", "answer", "output", "message", "content", "text"):
                if key in v:
                    text = content_text(v[key])
                    if text:
                        return text
        if isinstance(v, str):
            return v
        if isinstance(v, (dict, list)):
            return json.dumps(v, ensure_ascii=False, indent=2)
        return "" if v is None else str(v)

    return judge_text(io_source.get("input")), display_text(io_source.get("output"))


def _verdict(score: Optional[float]) -> str:
    if score is None:
        return "Không đạt"
    if score >= PASS_THRESHOLD:
        return "Đạt"
    if score >= 0.5:
        return "Cần sửa"
    return "Không đạt"


def _build_detail(
    *,
    run_id: str,
    source: str,
    judge_label: str,
    dataset_code: Optional[str],
    rows_total: int,
    traces: list[dict[str, Any]],
    avg: Optional[float],
    pass_count: int,
    fail_count: int,
    error_count: int,
    evaluator_keys: list[str],
) -> dict[str, Any]:
    pass_rate = round((pass_count / rows_total) * 100) if rows_total else 0
    priority = sum(1 for t in traces if t["verdict"] == "Không đạt")
    issues = [
        {
            "title": "Case không đạt hoặc cần sửa",
            "impact_pct": round(((fail_count + error_count) / rows_total) * 100) if rows_total else 0,
            "detail": "Xem tab Logs để kiểm tra output_text và lý do judge cho từng trace.",
        }
    ] if fail_count or error_count else []
    return {
        "meta": {
            "run_id": run_id,
            "time_label": datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC"),
            "model": "Online eval app",
            "judge": judge_label,
            "environment": source,
            "window": f"dataset {dataset_code or '—'}",
            "cases": rows_total,
        },
        "insight": {
            "verdict": "Đạt" if pass_rate >= 75 else "Cần sửa",
            "headline": f"Pass rate {pass_rate}% trên {rows_total} case",
            "narrative": f"Online eval đã chấm {rows_total} response bằng LLM judge.",
            "issues_count": len(issues),
            "actions_count": 1 if issues else 0,
            "criteria_affected": ", ".join(evaluator_keys),
            "pass_rate": pass_rate,
            "pass_label": f"{pass_count}/{rows_total} case đạt",
        },
        "stats": {
            "avg": avg,
            "total": rows_total,
            "pass": pass_count,
            "fail": fail_count,
            "priority": priority,
            "error": error_count,
        },
        "issues": issues,
        "criteria": [
            {
                "key": key,
                "score": avg or 0,
                "tags": ["online"],
                "desc": "LLM judge score from selected evaluation set.",
            }
            for key in evaluator_keys
        ],
        "traces": traces,
    }
