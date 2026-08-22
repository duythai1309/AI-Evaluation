"""Chấm bằng CODE thật cho evaluator kind=agentic, eval_mode=trajectory_match
(routing-accuracy: match_on=tool_name, tool-call-correctness: match_on=tool_name_args).

Trước bản này, .config.json của 2 evaluator đã định nghĩa rõ match_on/match_mode/
scoring, nhưng chưa từng chạy code thật — engine chỉ nhét `scoring` thành 1 dòng
mô tả vào prompt rồi để LLM đoán, giống hệt lỗi `heuristic` trước khi sửa (xem
heuristic.py). `TrajectoryJudge` đọc trajectory JSON đã lưu ở cột `output` (mảng
message kiểu LangChain agentevals: {role, content, tool_calls:[{function:{name,
arguments}}]}) và đối chiếu với `expected_tools` của CHÍNH DÒNG dataset đang chấm
— khác `HeuristicJudge` (reference cố định cho cả evaluator), nên `.score()` nhận
thêm `extra_values` (giá trị THÔ, không stringify, của field 'column' — tính riêng
cho từng dòng, xem `_row_extra_values` ở run_eval/engine.py).
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ...repositories import evaluator as evaluatorModel

_MATCH_ON_VALUES = {"tool_name", "tool_name_args"}


def trajectory_kind_info(slug: str, evaluator_key: str) -> Optional[dict[str, Any]]:
    """{match_on} nếu evaluator này kind=agentic, eval_mode=trajectory_match — None nếu không.

    Khác `heuristic_kind_info`: không có trạng thái "chưa cấu hình" — match_on cố định
    theo định nghĩa evaluator (routing-accuracy luôn tool_name, tool-call-correctness
    luôn tool_name_args), người dùng không tuỳ biến việc này.
    """
    if evaluator_key == "judge_score":
        return None
    ev = evaluatorModel.find_criteria(slug, evaluator_key)
    if not ev:
        return None
    rubrics = ev.get("rubrics") or {}
    if rubrics.get("kind") != "agentic" or rubrics.get("eval_mode") != "trajectory_match":
        return None
    match = rubrics.get("trajectory_match") if isinstance(rubrics.get("trajectory_match"), dict) else {}
    match_on = match.get("match_on")
    return {"match_on": match_on if match_on in _MATCH_ON_VALUES else "tool_name"}


def trajectory_spec(slug: str, evaluator_key: str) -> Optional[dict[str, Any]]:
    """SẴN SÀNG chấm hay không — luôn trùng `trajectory_kind_info` (không có override)."""
    return trajectory_kind_info(slug, evaluator_key)


def _extract_tool_calls(trajectory: Any) -> list[dict[str, Any]]:
    """Gom mọi tool_calls trong trajectory — bỏ qua message sai hình dạng thay vì lỗi cả run."""
    calls: list[dict[str, Any]] = []
    for msg in trajectory if isinstance(trajectory, list) else []:
        if not isinstance(msg, dict):
            continue
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") if isinstance(tc, dict) else None
            if not isinstance(fn, dict) or not fn.get("name"):
                continue
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append({"name": str(fn["name"]), "arguments": args if isinstance(args, dict) else {}})
    return calls


def _normalize_expected(expected_tools: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in expected_tools if isinstance(expected_tools, list) else []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        args = item.get("args") if item.get("args") is not None else item.get("arguments")
        out.append({"name": str(item["name"]), "arguments": args if isinstance(args, dict) else {}})
    return out


def score_trajectory_match(output: str, expected_tools: Any, match_on: str) -> tuple[Optional[float], str]:
    """score = số tool call ĐÚNG / TỔNG số tool call agent thực hiện (unordered).

    match_on="tool_name": chỉ so tên. match_on="tool_name_args": so cả tên lẫn tham số
    (JSON-equal). Tool thừa làm tăng mẫu số nên giảm score — đúng luật đã ghi trong
    .config.json của routing-accuracy/tool-call-correctness.
    """
    try:
        trajectory = json.loads(output) if isinstance(output, str) else output
    except (json.JSONDecodeError, TypeError):
        return None, "trajectory_match: output không phải JSON hợp lệ (cần mảng message có tool_calls)"

    expected = _normalize_expected(expected_tools)
    if not expected:
        return None, "trajectory_match: dòng dataset thiếu expected_tools"

    calls = _extract_tool_calls(trajectory)
    if not calls:
        names = ", ".join(e["name"] for e in expected)
        return 0.0, f"trajectory_match: agent không gọi tool nào, kỳ vọng {names}"

    def key(item: dict[str, Any]):
        if match_on == "tool_name_args":
            return (item["name"], json.dumps(item["arguments"], sort_keys=True, ensure_ascii=False))
        return item["name"]

    remaining = [key(e) for e in expected]
    matched_tools: list[str] = []
    extra_tools: list[str] = []
    for c in calls:
        k = key(c)
        if k in remaining:
            remaining.remove(k)
            matched_tools.append(c["name"])
        else:
            extra_tools.append(c["name"])
    missing_tools = [k[0] if isinstance(k, tuple) else k for k in remaining]

    score = round(len(matched_tools) / len(calls), 4)
    detail = (
        f"trajectory_match ({match_on}): {len(matched_tools)}/{len(calls)} tool call đúng. "
        f"matched={matched_tools}, missing={missing_tools}, extra={extra_tools}"
    )
    return score, detail


class TrajectoryJudge:
    """Cùng interface `.score()`/`.close()` với LLMJudge/HeuristicJudge — cắm thẳng vào
    `judges` dict. Khác HeuristicJudge: cần `extra_values['expected_tools']`, giá trị
    THAY ĐỔI THEO TỪNG DÒNG dataset chứ không phải cấu hình cố định của evaluator.
    """

    def __init__(self, spec: dict[str, Any]):
        self._match_on = spec.get("match_on", "tool_name")

    def score(
        self,
        inp: str,
        output: str,
        expected: str,
        extra_contexts: Optional[list[str]] = None,
        extra_values: Optional[dict[str, Any]] = None,
    ) -> tuple[Optional[float], str]:
        expected_tools = (extra_values or {}).get("expected_tools")
        return score_trajectory_match(output, expected_tools, self._match_on)

    def close(self) -> None:
        pass
