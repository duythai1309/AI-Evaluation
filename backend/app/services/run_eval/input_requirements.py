"""Evaluation set đòi những đầu vào gì — endpoint FE chặn TRƯỚC khi chạy.

Engine chuyển 3 trường (input/output/expected) sang judge qua ô mapping chính, và
field evaluator-specific BẮT BUỘC khác (contexts, expected_flagged...) qua
mapping.extra — field nào KHÔNG được map (dù bắt buộc) thì judge chấm mà không có
căn cứ, và đây là kiểu hỏng tệ nhất vì không ai phát hiện. Field không bắt buộc
(vd key_points) không nằm trong phạm vi này — không vào `needs`, không cần map.
Endpoint này để FE chặn TRƯỚC khi chạy: mọi field bắt buộc phải có nguồn (cột
trùng tên, ô mapping, hoặc mapping.extra) trước khi cho bắt đầu run.
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ...builders import eval_target
from ...db import check_slug
from ...repositories import evaluation_set as evaluationSetModel

# Trường item được thoả bằng chính 3 ô mapping, không cần cột riêng
_MAPPED_BY = {
    "question": "input",
    "task": "input",
    "conversation": "input",
    "reference_answer": "expected",
}
# Trường tổ chức, không phải dữ liệu evaluator đọc
_ORGANISATIONAL = {"id", "tags", "must_pass"}


def fields_by_evaluator(
    catalog_rows: list[dict[str, Any]], evaluator_names: list[str]
) -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Field bắt buộc (kèm nguồn thoả) mà TỪNG evaluator cần, và evaluator chưa có trong catalog.

    Trả (by_evaluator, unknown_evaluators). by_evaluator[name] gồm cả field nguồn
    "input"/"expected" (thoả bằng ô mapping) lẫn "column" (thoả bằng cột riêng hoặc
    mapping.extra) — caller lọc theo source nếu chỉ cần một loại. Dùng chung cho
    input_requirements() (gộp theo field cho FE) và engine chạy run (biết field nào
    cần lấy từ mapping.extra khi chấm từng evaluator).
    """
    by_key: dict[str, dict[str, Any]] = {}
    for row in catalog_rows:
        for key in filter(None, (row.get("name"), row.get("code"))):
            by_key.setdefault(str(key).lower(), row)

    by_evaluator: dict[str, list[dict[str, Any]]] = {}
    unknown: list[str] = []
    for name in evaluator_names:
        target = by_key.get(str(name).lower())
        if target is None:
            unknown.append(name)  # evaluator chỉ có tên trong set, chưa import rubric
            continue
        fields: list[dict[str, Any]] = []
        for f in target.get("item_fields") or []:
            field = f.get("field")
            if not f.get("required") or field in _ORGANISATIONAL:
                continue
            fields.append({
                **f,
                "source": _MAPPED_BY.get(field, "column"),
                "evaluator": target.get("name") or name,
            })
        by_evaluator[name] = fields
    return by_evaluator, unknown


def input_requirements(slug: str, set_id: str) -> dict[str, Any]:
    """Các trường mọi evaluator trong set cần, kèm cách thoả (ô mapping hay cột riêng)."""
    check_slug(slug)
    v = evaluationSetModel.find_latest_version(slug, set_id)
    if v is None:
        raise HTTPException(status_code=404, detail=f"Evaluation set '{set_id}' không tồn tại")

    by_evaluator, unknown = fields_by_evaluator(eval_target.catalog(slug), v.get("evaluators") or [])

    needs: dict[str, dict[str, Any]] = {}
    for fields in by_evaluator.values():
        for f in fields:
            entry = needs.setdefault(f["field"], {
                "field": f["field"],
                "source": f["source"],
                "desc": f.get("desc") or "",
                "evaluators": [],
            })
            entry["evaluators"].append(f["evaluator"])

    return {
        "set_name": v.get("name"),
        "requirements": sorted(needs.values(), key=lambda e: (e["source"] != "column", e["field"])),
        "unknown_evaluators": unknown,
    }
