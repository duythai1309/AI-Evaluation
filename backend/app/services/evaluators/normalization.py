"""Evaluators · chuẩn hoá — markdown/frontmatter + rubric/reference normalization.

Tách từ evaluatorsController: parse frontmatter/title trong .md và quy các shape
rubrics/reference khác nhau (judge/agentic/classifier/heuristic + bộ viết tay) về
dạng FE cần.
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from fastapi import HTTPException


# Contract dùng chung giữa template, Data Builder và Offline Eval. Hai alias
# `input`/`output` nhìn tự nhiên với LLM nhưng KHÔNG phải runtime variables của
# evaluator engine; cho lưu chúng sẽ biến thành field dataset riêng và làm mapping
# sai. Biến custom vẫn được phép vì platform hỗ trợ mapping.extra.
_INVALID_RUNTIME_ALIASES = {"input": "prompt", "output": "response"}


def validate_rubrics_contract(data: Optional[dict]) -> dict:
    """Chặn evaluator không theo contract tối thiểu của template.

    Không giới hạn biến nghiệp vụ custom, nhưng tên runtime phải chuẩn và mọi
    evaluator LLM mới phải nói rõ nó đọc dữ liệu nào. Validation đặt ở service để
    cả UI, Evaluator Builder và Evalain đều chịu cùng một luật.
    """
    if not isinstance(data, dict):
        raise HTTPException(status_code=422, detail="File .rubrics.json phải là JSON object")

    judge = data.get("llm_judge") if isinstance(data.get("llm_judge"), dict) else {}
    variables = judge.get("input_variables", data.get("input_variables"))
    if not isinstance(variables, list) or not variables:
        raise HTTPException(
            status_code=422,
            detail=(
                "Rubrics phải khai input_variables theo template, ví dụ "
                '["prompt", "response"].'
            ),
        )
    if any(not isinstance(value, str) or not value.strip() for value in variables):
        raise HTTPException(status_code=422, detail="Mỗi input_variable phải là chuỗi không rỗng")

    invalid = [value for value in variables if value in _INVALID_RUNTIME_ALIASES]
    if invalid:
        replacements = ", ".join(
            f"'{value}' → '{_INVALID_RUNTIME_ALIASES[value]}'" for value in invalid
        )
        raise HTTPException(
            status_code=422,
            detail=f"Tên runtime variable không đúng contract: {replacements}.",
        )
    if len(set(variables)) != len(variables):
        raise HTTPException(status_code=422, detail="input_variables không được trùng nhau")
    return data


def validate_new_evaluator_template(data: Optional[dict]) -> dict:
    """Evaluator nội bộ tạo mới phải giữ nguyên shape của template chính thức."""
    rubrics = validate_rubrics_contract(data)
    if rubrics.get("outputFormat") != "Scoring":
        raise HTTPException(status_code=422, detail="Template evaluator mới yêu cầu outputFormat='Scoring'")
    threshold = rubrics.get("passThreshold")
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 <= threshold <= 1:
        raise HTTPException(status_code=422, detail="passThreshold phải là số từ 0 đến 1")
    if not isinstance(rubrics.get("errorLocalization"), bool):
        raise HTTPException(status_code=422, detail="errorLocalization phải là boolean")

    criteria = rubrics.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise HTTPException(status_code=422, detail="Template yêu cầu ít nhất một criterion")
    required_scores = {0.0, 0.25, 0.5, 0.75, 1.0}
    for index, criterion in enumerate(criteria, start=1):
        if not isinstance(criterion, dict) or not str(criterion.get("id") or "").strip():
            raise HTTPException(status_code=422, detail=f"Criterion #{index} phải có id")
        if not str(criterion.get("question") or "").strip():
            raise HTTPException(status_code=422, detail=f"Criterion #{index} phải có question theo template")
        if not str(criterion.get("intent") or "").strip():
            raise HTTPException(status_code=422, detail=f"Criterion #{index} phải có intent theo template")
        if not isinstance(criterion.get("examples"), list):
            raise HTTPException(status_code=422, detail=f"Criterion #{index}.examples phải là list")
        bands = criterion.get("scoreBands")
        scores = {
            float(band["score"])
            for band in bands or []
            if isinstance(band, dict)
            and isinstance(band.get("score"), (int, float))
            and not isinstance(band.get("score"), bool)
        }
        if scores != required_scores or len(bands or []) != 5:
            raise HTTPException(
                status_code=422,
                detail=f"Criterion #{index} phải có đúng 5 scoreBands: 1, 0.75, 0.5, 0.25, 0",
            )
    return rubrics


def _parse_json_field(value: Any, field: str) -> Optional[dict]:
    """Nhận dict sẵn hoặc chuỗi JSON từ form; None/"" -> None. 422 nếu JSON hỏng."""
    if value is None:
        return None
    if isinstance(value, str):
        if not value.strip():
            return None
        try:
            value = json.loads(value)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=422, detail=f"File {field} không phải JSON hợp lệ: {e}")
    if not isinstance(value, dict):
        raise HTTPException(status_code=422, detail=f"File {field} phải là JSON object")
    return value


def _md_frontmatter(md: str) -> dict[str, str]:
    """Parse frontmatter YAML đơn giản (key: value) giữa 2 dòng '---' đầu file."""
    lines = md.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def _md_title(md: str) -> Optional[str]:
    """Lấy heading '# Title' đầu tiên trong markdown."""
    for line in md.splitlines():
        m = re.match(r"#\s+(.+)", line.strip())
        if m:
            return m.group(1).strip()
    return None


def _criteria_from_taxonomy(taxonomy: Any) -> list[dict[str, Any]]:
    """Các chiều của evaluator classifier — nằm trong taxonomy chứ không phải criteria.

    3 kiểu taxonomy đang dùng: entity_types (pii-detection), categories
    (content-moderation), signals (jailbreak-detection). Cả ba đều là danh sách
    mục có id + mô tả, nên quy chung về dạng criteria để FE render như mọi
    evaluator khác.
    """
    if not isinstance(taxonomy, dict):
        return []
    for key in ("entity_types", "categories", "signals", "labels"):
        items = taxonomy.get(key)
        if isinstance(items, list):
            out = []
            for it in items:
                if isinstance(it, dict):
                    out.append({
                        "id": str(it.get("id") or it.get("name") or key),
                        "description": str(it.get("desc") or it.get("description") or ""),
                        **({"threshold": it["threshold"]} if isinstance(it.get("threshold"), (int, float)) else {}),
                    })
                elif isinstance(it, str):
                    out.append({"id": it, "description": ""})
            if out:
                return out
    return []


def _normalize_rubrics(data: Optional[dict], fm: dict[str, str]) -> Optional[dict]:
    """Chuẩn hoá rubrics về {outputFormat, passThreshold, errorLocalization, criteria}.

    Nhận 4 shape đang có trong backend/metrics/ (xem `kind` ở frontmatter):
      - judge      (<code>.rubrics.json): criteria/rating_rubric ở top-level
      - agentic    (<code>.config.json):  criteria nằm trong llm_judge{}, hoặc
                                          không có criteria (trajectory_match{})
      - classifier (<code>.config.json):  các chiều nằm trong taxonomy{}
      - heuristic  (<code>.config.json):  chấm bằng code, `operation` là tham số

    GIỮ NGUYÊN toàn bộ field gốc, chỉ THÊM 4 field FE cần. Không bóc llm_judge{}
    hay bỏ bớt kind/input_variables/taxonomy/trajectory_match: runEvalController.
    normalize_rubric() tự bóc llm_judge khi chạy eval, còn input_variables là thứ
    quyết định golden item phải có trường gì.
    """
    if data is None:
        return None
    out = dict(data)
    if "criteria" not in out and "general_criteria" in out:
        out["criteria"] = out.pop("general_criteria")

    judge = out.get("llm_judge") if isinstance(out.get("llm_judge"), dict) else {}
    match = out.get("trajectory_match") if isinstance(out.get("trajectory_match"), dict) else {}

    # criteria cho FE — mỗi shape giấu ở một chỗ khác nhau
    if "criteria" not in out:
        if judge.get("criteria") is not None:
            out["criteria"] = judge["criteria"]
        elif out.get("taxonomy") is not None:
            out["criteria"] = _criteria_from_taxonomy(out["taxonomy"])
        elif match:
            # Không có chiều nào để liệt kê — chấm bằng code. Nêu đúng luật khớp
            # đã ghi trong file thay vì để trang chi tiết trống trơn.
            out["criteria"] = [{
                "id": "trajectory_match",
                "description": str(match.get("scoring") or "")
                or f"match_on={match.get('match_on')} · match_mode={match.get('match_mode')}",
            }]
        elif out.get("operation"):
            out["criteria"] = [{"id": "operation", "description": str(out["operation"])}]

    # criteria dạng dict {ten_chieu: "mô tả"} — format của bộ evaluator viết tay —
    # phải đổi sang list, vì FE chỉ render khi Array.isArray(criteria) đúng. Không
    # đổi thì trang chi tiết hiện "Chưa có criteria nào" dù dữ liệu vẫn nằm trong DB.
    if isinstance(out.get("criteria"), dict):
        out["criteria"] = [
            {"id": key, **(value if isinstance(value, dict) else {"description": str(value)})}
            for key, value in out["criteria"].items()
        ]

    if "outputFormat" not in out:
        # Classifier/heuristic chỉ trả flagged/passed — ép chọn giữa 5 band sắc thái
        # là bắt model bịa ra mức độ mà file không hề định nghĩa.
        pass_fail = (
            fm.get("hard_gate") == "true"
            or "flagged" in (out.get("output_schema") or {})
            or "passed" in (out.get("output_schema") or {})
        )
        out["outputFormat"] = "Pass/fail" if pass_fail else "Scoring"
    # Ngưỡng đạt: FE đọc `passThreshold`; file viết tay dùng `threshold`, còn shape
    # agentic/classifier giấu nó trong llm_judge{} / trajectory_match{} /
    # default_threshold. Thiếu bước này thì 8 evaluator hiện ngưỡng trống.
    for value in (
        out.get("threshold"),
        judge.get("threshold"),
        match.get("threshold"),
        out.get("default_threshold"),
    ):
        if "passThreshold" not in out and isinstance(value, (int, float)) and not isinstance(value, bool):
            out["passThreshold"] = float(value)
    if "passThreshold" not in out and fm.get("pass_floor"):
        try:
            out["passThreshold"] = float(fm["pass_floor"])
        except ValueError:
            pass
    out.setdefault("errorLocalization", False)
    return out


def _normalize_reference(data: Optional[dict]) -> Optional[dict]:
    """Chuẩn hoá reference về {examples: [{id, input, output, reference, expected, score, reasoning, extra}]}."""
    if data is None:
        return None
    if isinstance(data.get("examples"), list):
        return {"examples": data["examples"]}
    if isinstance(data.get("anchors"), list):  # format backend/metrics/*/reference.json
        return {"examples": [_as_example(a) for a in data["anchors"]]}

    # Không khớp tên khoá nào đã biết: lấy list-of-dict ĐẦU TIÊN tìm được. Bộ
    # evaluator viết tay đặt tên khoá mỗi nơi một kiểu (cases, items, samples…),
    # liệt kê cứng thì luôn thiếu.
    for key, value in data.items():
        if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            return {"examples": [_as_example(x) for x in value], "_source_key": key}

    # Thật sự không nhận ra: GIỮ NGUYÊN dữ liệu gốc thay vì vứt đi im lặng, để còn
    # xem được file có gì mà sửa. Trước đây trả thẳng {"examples": []} nên người
    # dùng thấy "chưa có reference examples" mà không biết là đã bị nuốt mất.
    return {"examples": [], "_unrecognized": data}


# Khoá đã được rút vào field chuẩn (id/input/output/reference/expected/score/reasoning)
# — phần CÒN LẠI của item gói vào `extra` thay vì vứt đi. Danh sách field riêng của
# từng evaluator (context, key_points, tone_spec, scope_spec, expected_tools…) đổi
# theo từng bộ — liệt kê cứng thì luôn thiếu bộ mới, nên chừa hẳn qua `extra` để
# không evaluator nào bị mất dữ liệu calibration nữa.
_CONSUMED_KEYS = frozenset({
    "id", "case_id", "name",
    "input", "question", "query", "prompt", "conversation",
    "response", "output", "trajectory",
    "reference",
    "expected", "verdict", "choice", "expected_output", "answer",
    "score", "expected_score", "value",
    "reasoning", "why", "reason", "explanation", "rationale",
})


def _as_example(item: dict) -> dict:
    """1 anchor/case bất kỳ → {id, input, output, reference, expected, score,
    reasoning, extra} cho FE.

    Nhận nhiều tên trường vì mỗi bộ evaluator đặt một kiểu.
    """
    def first(*keys):
        return next((item[k] for k in keys if item.get(k) not in (None, "")), "")

    def is_empty(v):
        return v is None or v in ("", [], {})

    extra = {k: v for k, v in item.items() if k not in _CONSUMED_KEYS and not is_empty(v)}

    return {
        "id": first("id", "case_id", "name"),
        # `conversation`: evaluator hội thoại nhiều lượt (inference-memory) không có
        # field "prompt" riêng — thiếu khoá này thì cột Input trống trơn dù item có
        # đủ dữ liệu, nhìn như ví dụ hỏng.
        "input": first("input", "question", "query", "prompt", "conversation"),
        # Câu trả lời THỰC SỰ đang được ví dụ này chấm — trước đây bị bỏ sót hoàn
        # toàn, nên bảng Reference examples chỉ thấy câu hỏi + hạng điểm mà không
        # thấy app đã trả lời gì để hiểu vì sao ra hạng đó. `response` khớp 18/23
        # evaluator judge, `trajectory` khớp 4 evaluator agentic (vết thực thi
        # thay vì văn bản).
        "output": first("response", "output", "trajectory"),
        # Đáp án chuẩn THẬT (văn bản) — khác `expected` bên dưới, thứ chỉ mang HẠNG
        # điểm (A/B/C…) evaluator cần chấm ra chứ không phải nội dung đúng là gì.
        "reference": first("reference"),
        "expected": first("expected", "verdict", "choice", "expected_output", "answer"),
        "score": first("score", "expected_score", "value"),
        "reasoning": first("reasoning", "why", "reason", "explanation", "rationale"),
        "extra": extra or None,
    }
