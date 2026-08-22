"""Map-reduce LLM summary backed by failed-trace reasoning only."""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import HTTPException

from ...builders.evaluator.llm_provider import _find_chat_model, llm_once
from ...repositories import offline_eval as offlineEvalModel

PASS = 0.75
CHUNK_CHARS = 18_000


def _passes_all(row: dict[str, Any]) -> bool:
    if row.get("verdict") == "error" or row.get("score") is None:
        return False
    scores = [float(v) for v in (row.get("criteria_scores") or {}).values() if v is not None]
    return all(v >= PASS for v in scores) if scores else row.get("verdict") == "pass"


def _records(rows: list[dict[str, Any]]) -> list[str]:
    records: list[str] = []
    for row in rows:
        if _passes_all(row):
            continue
        trace_id = row.get("row_id") or f"trace-{int(row.get('index') or 0) + 1}"
        scores, reasons = row.get("criteria_scores") or {}, row.get("criteria_reasons") or {}
        failing = [key for key, value in scores.items() if value is not None and float(value) < PASS]
        if not failing:
            failing = ["system_error" if row.get("score") is None else "overall"]
        for metric in failing:
            records.append(json.dumps({
                "trace_id": str(trace_id),
                "metric": metric,
                "score": scores.get(metric, row.get("score")),
                "reason": str(reasons.get(metric) or row.get("reason") or "Không có reasoning"),
            }, ensure_ascii=False))
    return records


def _chunks(records: list[str]) -> list[str]:
    output, current, size = [], [], 0
    for record in records:
        if current and size + len(record) > CHUNK_CHARS:
            output.append("\n".join(current)); current, size = [], 0
        current.append(record); size += len(record)
    if current:
        output.append("\n".join(current))
    return output


def _json_reply(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        result = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="LLM trả kết luận không đúng JSON") from exc
    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail="LLM trả kết luận sai cấu trúc")
    return result


MAP_SYSTEM = """Bạn phân tích lỗi AI evaluation. Chỉ dùng evidence được cấp và không bỏ lỗi ít gặp.
Gom reason cùng nguyên nhân gốc thành theme ledger. Mỗi theme bắt buộc giữ trace_ids duy nhất.
Trả JSON thuần: {"themes":[{"title":"...","metrics":["..."],"trace_ids":["..."],
"summary":"...","evidence":["2-3 chi tiết cụ thể"]}]}"""

REDUCE_SYSTEM = """Hợp nhất TOÀN BỘ theme ledger thành kết luận evaluation bằng tiếng Việt.
Không loại theme ít trace. Gộp theme trùng, hợp trace_ids theo tập hợp duy nhất và không bịa.
Trả JSON thuần: {"headline":"...","narrative":"...","findings":[{"title":"...",
"severity":"critical|warning|context","metrics":["..."],"trace_ids":["..."],
"summary":"reason tổng hợp từ toàn bộ reason thuộc theme", "evidence":["..."],
"recommendation":"đề xuất cụ thể để xử lý đúng theme này"}],
"recommendations":["các hành động ưu tiên cấp toàn run"]}"""


def summarize_run(slug: str, run_id: str) -> dict[str, Any]:
    run = offlineEvalModel.find_detail(slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run không tồn tại")
    if run.get("status") != "done":
        raise HTTPException(status_code=409, detail="Chỉ tổng hợp được run đã hoàn tất")
    if run.get("insight_summary") and int(run["insight_summary"].get("schema_version") or 0) >= 2:
        return run["insight_summary"]
    records = _records(run.get("results") or [])
    if not records:
        return {"has_failures": False}
    config = _find_chat_model(slug)
    if config is None:
        raise HTTPException(status_code=409, detail="Chưa có LLM Model đang bật và có API key để tổng hợp Insights")
    ledgers = [
        _json_reply(llm_once(config, MAP_SYSTEM, f"Lô evidence {index}:\n{chunk}"))
        for index, chunk in enumerate(_chunks(records), 1)
    ]
    final = _json_reply(llm_once(
        config, REDUCE_SYSTEM,
        "Các theme ledger:\n" + json.dumps(ledgers, ensure_ascii=False),
    ))
    # Coverage audit: LLM không được phép làm rơi một failure mode ít gặp.
    parsed = [json.loads(item) for item in records]
    allowed_ids = {item["trace_id"] for item in parsed}
    findings = final.get("findings") if isinstance(final.get("findings"), list) else []
    covered_ids: set[str] = set()
    for finding in findings:
        if not isinstance(finding, dict):
            continue
        clean_ids = [str(value) for value in (finding.get("trace_ids") or []) if str(value) in allowed_ids]
        finding["trace_ids"] = list(dict.fromkeys(clean_ids))
        covered_ids.update(clean_ids)
    missing_ids = allowed_ids - covered_ids
    if missing_ids:
        missing = [item for item in parsed if item["trace_id"] in missing_ids]
        findings.append({
            "title": "Các lỗi riêng lẻ chưa được LLM hợp nhất vào chủ đề lớn",
            "severity": "warning",
            "metrics": list(dict.fromkeys(str(item["metric"]) for item in missing)),
            "trace_ids": sorted(missing_ids),
            "summary": "Giữ lại nguyên văn các failure mode hiếm để bảo đảm kết luận không mất ý.",
            "evidence": [f"{item['trace_id']} · {item['metric']}: {item['reason']}" for item in missing],
            "recommendation": "Mở từng trace trong nhóm này để xác định biện pháp riêng trước khi gộp vào một nguyên nhân chung.",
        })
    final["findings"] = findings
    final.update({
        "has_failures": True,
        "failed_trace_count": len(allowed_ids),
        "evidence_count": len(records),
        "model": config.label or config.model,
        "schema_version": 2,
    })
    offlineEvalModel.save_insight(run_id, final)
    return final
