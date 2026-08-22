"""LLM Insights for Langfuse traces persisted in online_eval_traces."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException

from ..builders.evaluator.llm_provider import _find_chat_model, llm_once
from ..repositories import online_eval as onlineEvalModel
from .run_eval.insights import MAP_SYSTEM, REDUCE_SYSTEM, _chunks, _json_reply

PASS = 0.75


def _records(traces: list[dict[str, Any]]) -> list[str]:
    records = []
    for trace in traces:
        scores = trace.get("criteria_scores") or {}
        failing = [key for key, value in scores.items() if value is not None and float(value) < PASS]
        if not failing and trace.get("score") is not None and float(trace["score"]) >= PASS:
            continue
        if not failing:
            failing = ["system_error" if trace.get("score") is None else "overall"]
        for metric in failing:
            records.append(json.dumps({
                "trace_id": str(trace.get("trace") or trace.get("id")),
                "metric": metric,
                "score": scores.get(metric, trace.get("score")),
                "reason": str((trace.get("criteria_reasons") or {}).get(metric) or trace.get("reason") or "Không có reasoning"),
            }, ensure_ascii=False))
    return records


def summarize_online_run(slug: str, eval_id: str) -> dict[str, Any]:
    run = onlineEvalModel.find_run(slug, eval_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Online eval không tồn tại")
    if run.get("status") != "done":
        raise HTTPException(status_code=409, detail="Chỉ tổng hợp được run đã hoàn tất")
    cached = run.get("insight_summary") or {}
    if int(cached.get("schema_version") or 0) >= 2:
        return cached
    records = _records(onlineEvalModel.find_run_traces(eval_id))
    if not records:
        return {"has_failures": False, "schema_version": 2}
    config = _find_chat_model(slug)
    if config is None:
        raise HTTPException(status_code=409, detail="Chưa có LLM Model đang bật và có API key để tổng hợp Insights")
    ledgers = [_json_reply(llm_once(config, MAP_SYSTEM, f"Lô evidence {i}:\n{chunk}"))
               for i, chunk in enumerate(_chunks(records), 1)]
    final = _json_reply(llm_once(config, REDUCE_SYSTEM,
        "Các theme ledger:\n" + json.dumps(ledgers, ensure_ascii=False)))
    allowed_ids = {json.loads(item)["trace_id"] for item in records}
    covered = set()
    findings = final.get("findings") if isinstance(final.get("findings"), list) else []
    for finding in findings:
        ids = [str(value) for value in finding.get("trace_ids", []) if str(value) in allowed_ids]
        finding["trace_ids"] = list(dict.fromkeys(ids)); covered.update(ids)
    missing = allowed_ids - covered
    if missing:
        source = [json.loads(item) for item in records if json.loads(item)["trace_id"] in missing]
        findings.append({"title":"Các lỗi riêng lẻ chưa được hợp nhất","severity":"warning",
            "metrics":list(dict.fromkeys(item["metric"] for item in source)),"trace_ids":sorted(missing),
            "summary":"Giữ lại failure mode hiếm để không mất ý.",
            "evidence":[f"{item['trace_id']} · {item['metric']}: {item['reason']}" for item in source],
            "recommendation":"Mở từng trace và xử lý nguyên nhân riêng trước khi gom nhóm."})
    final.update({"findings":findings,"has_failures":True,"failed_trace_count":len(allowed_ids),
        "evidence_count":len(records),"model":config.label or config.model,"schema_version":2})
    onlineEvalModel.save_insight(eval_id, final)
    return final
