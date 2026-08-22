"""Đối chiếu bộ THẬT với kế hoạch — nghiệm thu + tính lô cần sinh tiếp."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .dedup import _near_duplicates, _slug_key
from .prompts import DIFFICULTIES, QTYPES
from .spec_planning import (
    _cell_of,
    _group_batches,
    deficit_cells,
    normalize_spec,
    plan_cells,
)


def audit(items: list[dict], spec: dict) -> dict:
    """Đối chiếu bộ THẬT với kế hoạch — thứ quyết định "bộ này có dùng được không".

    Không tin bản tóm tắt của model: nó đếm theo trí nhớ hội thoại và đã từng báo
    120 item trong khi file chỉ có 20.
    """
    topics_by_key = {_slug_key(t["name"]): t["name"] for t in spec["topics"]}
    by_difficulty = {d: 0 for d in DIFFICULTIES}
    by_type = {q: 0 for q in QTYPES}
    by_topic = {t["name"]: 0 for t in spec["topics"]}
    off_plan = 0
    must_pass = 0

    for item in items:
        tags = item.get("tags") if isinstance(item.get("tags"), dict) else {}
        diff = str(tags.get("difficulty") or "").strip().lower()
        qtype = str(tags.get("type") or "").strip().lower()
        topic = topics_by_key.get(_slug_key(str(tags.get("topic") or "")))
        if diff in by_difficulty:
            by_difficulty[diff] += 1
        if qtype in by_type:
            by_type[qtype] += 1
        if topic:
            by_topic[topic] += 1
        if _cell_of(item, topics_by_key) is None:
            off_plan += 1
        if item.get("must_pass"):
            must_pass += 1

    total = len(items)
    missing = deficit_cells(items, spec)
    near = _near_duplicates(items)

    # "Kế hoạch mong đợi" phải lấy từ `plan_cells` — NGUỒN SỰ THẬT DUY NHẤT — chứ không
    # được suy lại bằng % của spec áp thẳng lên tổng. Ô bẫy dùng hẳn một type_mix riêng
    # (luôn 100% negative, xem `_TRAP_TYPE_MIX`) khác hẳn `spec["type"]` — spec["type"]
    # chỉ đúng cho câu nội dung. Suy ngược từ % gốc khiến audit tưởng bộ có câu bẫy là
    # "lệch kế hoạch" trong khi nó đang đúng y hệt kế hoạch thật.
    want_by_difficulty = {d: 0 for d in DIFFICULTIES}
    want_by_type = {q: 0 for q in QTYPES}
    for cell in plan_cells(spec):
        want_by_difficulty[cell["difficulty"]] += cell["n"]
        want_by_type[cell["type"]] += cell["n"]

    issues: list[str] = []
    if total < spec["total"]:
        issues.append(f"Còn thiếu {spec['total'] - total}/{spec['total']} câu so với kế hoạch.")
    for diff in DIFFICULTIES:
        want = want_by_difficulty[diff]
        if total and abs(by_difficulty[diff] - want) > max(2, round(0.1 * total)):
            issues.append(
                f"Độ khó {diff}: có {by_difficulty[diff]} câu, kế hoạch {want} câu."
            )
    for qtype in QTYPES:
        want = want_by_type[qtype]
        if total and abs(by_type[qtype] - want) > max(2, round(0.1 * total)):
            issues.append(f"Loại {qtype}: có {by_type[qtype]} câu, kế hoạch {want} câu.")
    pass_pct = round(must_pass * 100 / total) if total else 0
    if total >= 10 and abs(pass_pct - spec["must_pass_ratio"]) > 15:
        issues.append(
            f"must_pass đang là {pass_pct}% ({must_pass}/{total} câu), kế hoạch "
            f"{spec['must_pass_ratio']}% — cả bộ đặt must_pass=true hết thì gate "
            "'câu bắt buộc đúng' mất ý nghĩa."
        )
    empty_topics = [t for t, n in by_topic.items() if n == 0]
    if empty_topics:
        issues.append("Chủ đề chưa có câu nào: " + ", ".join(empty_topics) + ".")
    if off_plan:
        issues.append(
            f"{off_plan} câu có tags nằm ngoài kế hoạch (chủ đề lạ hoặc "
            "difficulty/type không hợp lệ) — sửa tags hoặc bổ sung chủ đề vào kế hoạch."
        )
    if near:
        issues.append(
            f"{len(near)} cặp câu hỏi có thể trùng ý — đây là so khớp chữ nên chỉ là "
            "gợi ý, phải tự đọc lại mới biết có thật sự trùng không."
        )

    return {
        "total": total,
        "target": spec["total"],
        "by_difficulty": by_difficulty,
        "by_type": by_type,
        "by_topic": by_topic,
        "off_plan": off_plan,
        "must_pass_pct": pass_pct,
        "near_duplicates": near,
        "missing": missing,
        "issues": issues,
        "ok": not issues,
    }


def plan_next(spec_raw: Any, items: list[Any]) -> dict:
    """Kế hoạch + các lô cần sinh tiếp + báo cáo nghiệm thu. Không gọi LLM.

    FE gọi trước mỗi lô: `batches[0]` là lô kế tiếp cần sinh. Vì tính lại từ items
    thật nên cùng một cơ chế lo cả sinh mới lẫn sinh bù phần bị lệch.
    """
    spec = normalize_spec(spec_raw)
    if spec is None:
        raise HTTPException(
            status_code=422,
            detail="Kế hoạch không hợp lệ — cần 'total' là số câu từ 1 đến 1000.",
        )
    clean = [it for it in items or [] if isinstance(it, dict)]
    batches = _group_batches(deficit_cells(clean, spec))
    return {
        "spec": spec,
        "plan": plan_cells(spec),
        "batches": batches,
        "next": batches[0] if batches else [],
        "audit": audit(clean, spec),
        "done": not batches,
    }
