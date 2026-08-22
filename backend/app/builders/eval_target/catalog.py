"""Mô tả evaluator cho màn chọn loại eval — đọc catalog rubric, dựng mô tả đủ dùng."""
from __future__ import annotations

from typing import Any, Optional

from ...repositories import evaluator as evaluatorModel
from .fields import RUNTIME_VARS, _as_list, item_fields


def _kind_of(row: dict[str, Any], rubrics: dict[str, Any]) -> str:
    """`kind` lấy từ rubric (file .config.json) hoặc tags (frontmatter lúc import)."""
    kind = rubrics.get("kind")
    if isinstance(kind, str) and kind.strip():
        return kind.strip()
    for tag in _as_list(row.get("tags")):
        if isinstance(tag, str) and tag.strip():
            return tag.strip()
    return "judge"


def _criteria_pairs(rubrics: dict[str, Any]) -> list[dict[str, str]]:
    """criteria đã được evaluatorsController chuẩn hoá về list[{id, description}]."""
    out = []
    for c in _as_list(rubrics.get("criteria")):
        if isinstance(c, dict) and c.get("id"):
            out.append({"id": str(c["id"]), "description": str(c.get("description") or "")})
    return out


def _failure_modes(rubrics: dict[str, Any]) -> list[dict[str, str]]:
    """Các KIỂU LỖI cần bắt — lấy từ band thấp của rating_rubric + boundary_BC.

    Đây là thứ làm nên bộ eval phân biệt được model tốt/xấu: nếu mọi câu đều là
    câu dễ mà model nào cũng qua thì điểm số không nói lên gì. Band C/D/E mô tả
    sẵn "thế nào là sai" nên dùng thẳng, không cần bịa.
    """
    judge = rubrics.get("llm_judge") if isinstance(rubrics.get("llm_judge"), dict) else {}
    rating = judge.get("rating_rubric") or rubrics.get("rating_rubric") or {}
    out = []
    if isinstance(rating, dict):
        for band in ("C", "D", "E"):
            text = rating.get(band)
            if isinstance(text, str) and text.strip():
                out.append({"band": band, "description": text.strip()})
    boundary = judge.get("boundary_BC") or rubrics.get("boundary_BC")
    if isinstance(boundary, str) and boundary.strip():
        out.append({"band": "B/C", "description": boundary.strip()})
    return out


def describe(row: dict[str, Any]) -> dict[str, Any]:
    """1 evaluator -> mô tả đủ để dựng màn chọn + dựng prompt sinh dữ liệu."""
    rubrics = row.get("rubrics") if isinstance(row.get("rubrics"), dict) else {}
    kind = _kind_of(row, rubrics)
    judge = rubrics.get("llm_judge") if isinstance(rubrics.get("llm_judge"), dict) else {}
    return {
        "code": row.get("code"),
        "name": row.get("name") or row.get("code"),
        "description": row.get("description"),
        "kind": kind,
        "source": row.get("source"),
        "status": row.get("status"),
        "version": row.get("version"),
        "output_format": rubrics.get("outputFormat"),
        "threshold": rubrics.get("passThreshold"),
        "input_variables": [v for v in _as_list(rubrics.get("input_variables")) if isinstance(v, str)],
        "runtime_variables": [
            v for v in _as_list(rubrics.get("input_variables")) if v in RUNTIME_VARS
        ],
        "item_fields": item_fields(rubrics, kind),
        "criteria": _criteria_pairs(rubrics),
        "criteria_note": judge.get("criteria_note") or rubrics.get("criteria_note"),
        "failure_modes": _failure_modes(rubrics),
        "out_of_scope": [str(x) for x in _as_list(rubrics.get("out_of_scope"))],
        "ready": bool(rubrics),
    }


def catalog(slug: str) -> list[dict[str, Any]]:
    """Toàn bộ evaluator của project, đã mô tả sẵn — cho màn chọn loại eval."""
    return [describe(row) for row in evaluatorModel.find_all_with_rubrics(slug)]


# Tạm ẩn khỏi Data Builder: bước "Sinh output" chỉ gọi Connector lấy 1 field text
# (xem connector_outputs.py/_extract_output) — không có cách nào lấy `trajectory`
# THẬT của agent khách hàng (agent bên ngoài, không phải Evalain) trừ khi API của
# họ tự trả nguyên mảng trajectory thô (cạnh biên hiếm gặp). Cả 4 evaluator agentic
# đều cần `trajectory` thật để chấm đúng, không riêng 2 cái dùng trajectory_match:
# - routing-accuracy/tool-call-correctness: không có trajectory thật thì AI phải tự
#   bịa `expected_tools`, so khớp CHUỖI ra toàn sai, trông như agent khách hàng lỗi.
# - goal-completion/trajectory-efficiency: cố tình đọc trajectory (không chỉ output
#   cuối) để xác nhận qua KẾT QUẢ TOOL THẬT agent có thật sự hoàn thành hay chỉ nói
#   suông — thiếu trajectory thì không có gì để chấm, không phải chấm sai mà là
#   không chấm được.
# Vẫn dùng bình thường ở Evaluation Set/Offline/Online Eval, và vẫn chấm được qua
# "Nhập phiên Evalain" (đọc trajectory thật từ DB nội bộ) — chỉ ẩn khỏi luồng
# AI-tự-sinh của Data Builder.
_DATA_BUILDER_EXCLUDED_CODES = {
    "routing-accuracy", "tool-call-correctness", "goal-completion", "trajectory-efficiency",
}


def is_data_builder_eligible(row: dict[str, Any]) -> bool:
    """Evaluator có hợp với mô hình Data Builder ("chấm output AI khách hàng sinh
    ra") hay không.

    Chỉ evaluator NGUỒN HỆ THỐNG (`source == "system"`) mới được dùng — evaluator
    nội bộ (người dùng tự tạo/upload) chỉ có xác nhận DUY NHẤT là chính tác giả tự
    bấm publish (status Active), không qua review/calibration nào khác, nên chưa đủ
    tin cậy để làm chuẩn sinh dữ liệu đánh giá. Vẫn dùng bình thường ở Evaluation
    Set/Offline/Online Eval — chỉ ẩn khỏi Data Builder.

    Với evaluator hệ thống: classifier không đọc `response` (vd jailbreak-detection
    — chấm thẳng câu hỏi, không cần AI khách hàng trả lời gì) cũng không khớp mô
    hình Data Builder, vì bước Sinh đáp án sẽ luôn thừa và không đo được AI khách
    hàng có sao không.
    """
    if row.get("source") != "system":
        return False
    if row.get("code") in _DATA_BUILDER_EXCLUDED_CODES:
        return False
    if row.get("kind") != "classifier":
        return True
    return "response" in (row.get("input_variables") or [])


def data_builder_catalog(slug: str) -> list[dict[str, Any]]:
    """Catalog evaluator cho màn chọn loại eval CỦA DATA BUILDER — bớt evaluator
    không khớp mô hình "chấm output" (xem `is_data_builder_eligible`)."""
    return [row for row in catalog(slug) if is_data_builder_eligible(row)]


def find(slug: str, code: Optional[str]) -> Optional[dict[str, Any]]:
    """Mô tả 1 evaluator theo code; None nếu không truyền code hoặc không tìm thấy."""
    if not code:
        return None
    for row in evaluatorModel.find_all_with_rubrics(slug):
        if row.get("code") == code:
            return describe(row)
    return None


def find_many(slug: str, codes: list[Any]) -> list[dict[str, Any]]:
    """Mô tả nhiều evaluator theo code — bỏ qua code rỗng/không tìm thấy, giữ thứ tự."""
    codes = [c for c in codes or [] if c]
    if not codes:
        return []
    rows = {row.get("code"): row for row in evaluatorModel.find_all_with_rubrics(slug)}
    return [describe(rows[c]) for c in codes if c in rows]


def merge(targets: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Gộp nhiều evaluator THÍCH HỢP (cùng khuôn item) thành 1 target tổng hợp.

    Chỉ dùng cho multi-select ở Bước 1 — FE (StepEvaluator.jsx) đã giới hạn chỉ cho
    chọn nhóm cùng keyField và không evaluator nào bắt buộc ground-truth có cấu trúc,
    nên khuôn item (item_fields/kind/key field) lấy từ evaluator ĐẦU TIÊN là an toàn.
    `criteria`/`out_of_scope` gộp UNION từ tất cả để Bước 3 (chủ đề nội dung) phủ được
    mối quan tâm của mọi evaluator đã chọn.

    `failure_modes` gộp vào đây CHỈ để hiển thị ngữ cảnh (target_brief) cho các bước
    sinh input/output — KHÔNG dùng để suy `band` hợp lệ (đó là việc của
    `topics._distribute_failure_slots`, phải xin RIÊNG từng evaluator vì band là tập
    đóng của từng rubric, gộp vào sẽ không biết "mức C" thuộc rubric nào). Band ở đây
    được gắn thêm mã evaluator cho khỏi lẫn khi hiển thị.
    """
    targets = [t for t in targets or [] if t]
    if not targets:
        return None
    if len(targets) == 1:
        return targets[0]

    base = dict(targets[0])
    base["name"] = " + ".join(t["name"] for t in targets)

    seen_criteria: set[str] = set()
    criteria = []
    for t in targets:
        for c in t.get("criteria") or []:
            if c.get("id") in seen_criteria:
                continue
            seen_criteria.add(c.get("id"))
            criteria.append(c)
    base["criteria"] = criteria

    base["failure_modes"] = [
        {**m, "band": f'{m.get("band")}·{t.get("code")}'}
        for t in targets
        for m in (t.get("failure_modes") or [])
    ]
    base["out_of_scope"] = sorted({x for t in targets for x in (t.get("out_of_scope") or [])})
    return base
