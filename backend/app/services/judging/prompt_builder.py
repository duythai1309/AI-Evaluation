"""Ghép prompt LLM-judge từ rubric evaluator lưu trong DB.

Tách từ runEvalController — dùng chung cho offline eval (run_eval._eval_set_prompt)
lẫn online eval. Renderer chỉ viết một lần nhờ normalize_rubric() (xem .rubric).

Text prompt (JUDGE_PROMPT + các đuôi hướng dẫn) nằm ở `app/prompt/judging.py`; ở đây
chỉ còn LOGIC ghép. `JUDGE_PROMPT` được re-export để các module cũ import từ đây vẫn chạy.
"""
from __future__ import annotations

from typing import Any, Optional

from ...prompt.judging import (
    AXIS_NO_RUBRIC_FALLBACK,
    CHOICE_INSTRUCTION,
    JUDGE_PROMPT,  # noqa: F401 — re-export giữ tương thích (.prompt_builder)
    NUMERIC_INSTRUCTION,
    NUMERIC_INSTRUCTION_NO_BAND,
    NUMERIC_THRESHOLD_TAIL,
    ONE_EVALUATOR_ONLY,
    PASS_FAIL_BAND_TAIL,
    PASS_FAIL_INSTRUCTION,
    SET_PROMPT_BODY,
)
from .rubric import PASS_FAIL_SCORES, normalize_rubric


def render_axis_block(
    name: str, skill_md: str, rubrics: Optional[dict], show_band_scores: bool = False
) -> str:
    """Một trục -> khối text có section rõ ràng (không phải JSON thô).

    show_band_scores: hiện điểm số kèm mỗi band. Bật khi đầu ra là `final_score`
    dạng số — model cần biết band nào ứng với điểm nào thì mới neo được vào rubric
    thay vì bịa số. Tắt khi chấm bằng nhãn chữ, vì lúc đó hệ thống tự map và việc
    khoe điểm chỉ dụ model tự tính.
    """
    n = normalize_rubric(rubrics)
    lines = [f"### {name}"]

    if n["metric_definition"]:
        lines.append(f"ĐỊNH NGHĨA: {n['metric_definition']}")

    if n["criteria"]:
        lines.append("CÁC CHIỀU CẦN XÉT:")
        lines += [f"  - {k}: {v}" for k, v in n["criteria"]]
    if n["criteria_note"]:
        lines.append(f"  Lưu ý: {n['criteria_note']}")

    if n["rating_rubric"]:
        bands = n["choice_scores"] or {}
        if show_band_scores and bands:
            lines.append("RATING RUBRIC — chọn mức khớp nhất rồi lấy ĐÚNG điểm của mức đó:")
            lines += [
                f"  {c} ({bands[c]}) = {d}" if c in bands else f"  {c} = {d}"
                for c, d in n["rating_rubric"].items()
            ]
        else:
            lines.append("RATING RUBRIC — chọn ĐÚNG MỘT chữ cái:")
            lines += [f"  {c} = {d}" for c, d in n["rating_rubric"].items()]

    # Ranh giới B/C đứng RIÊNG một section: đây là chỗ judge lệch nhiều nhất,
    # A và D/E dễ chấm còn B/C mới quyết định pass/fail.
    if n["boundary_BC"]:
        lines.append(f"RANH GIỚI B/C (quyết định pass/fail): {n['boundary_BC']}")

    if n["gate_rule"]:
        lines.append(f"CỔNG CỨNG: {n['gate_rule']}")

    if n["evaluation_steps"]:
        lines.append("CÁC BƯỚC:")
        lines += [f"  {i}. {s}" for i, s in enumerate(n["evaluation_steps"], 1)]

    # Không có mục này thì mọi trục hội tụ về "đánh giá tổng thể" và bộ evaluator
    # mất hết giá trị phân biệt.
    if n["out_of_scope"]:
        lines.append("NGOÀI PHẠM VI — KHÔNG hạ điểm vì các lỗi sau (thuộc trục khác):")
        lines += [f"  - {o}" for o in n["out_of_scope"]]

    if n["extra_notes"]:
        lines.append("GHI CHÚ RIÊNG CỦA TRỤC:")
        lines += [f"  - {t}" for t in n["extra_notes"]]

    if n["mode"]:
        lines.append(f"GHI `mode` theo nhánh áp dụng — chọn một trong: {n['mode']}.")

    if skill_md and skill_md.strip():
        lines.append("HƯỚNG DẪN CHI TIẾT (skill definition):")
        lines.append(skill_md.strip())

    return "\n".join(lines)


def _choice_instruction(choice_scores: dict[str, float]) -> str:
    return CHOICE_INSTRUCTION.format(letters="/".join(choice_scores))


def _pass_fail_instruction(n: dict[str, Any]) -> str:
    """Hướng dẫn cho evaluator hai trạng thái, neo vào band nếu rubric có band."""
    tail = PASS_FAIL_INSTRUCTION
    bands, threshold = n["choice_scores"], n["threshold"]
    if bands and threshold is not None:
        passing = [c for c, v in bands.items() if v >= threshold]
        failing = [c for c, v in bands.items() if v < threshold]
        if passing and failing:
            # Rubric vừa khai band vừa đặt Pass/fail: nói rõ lằn ranh, nếu không
            # model phải tự đoán band nào tính là đạt.
            tail += PASS_FAIL_BAND_TAIL.format(
                passing="/".join(passing), failing="/".join(failing)
            )
    return tail


def _numeric_instruction(n: dict[str, Any]) -> str:
    """Hướng dẫn cho đầu ra `final_score` dạng số, neo vào band của rubric.

    Không neo thì model tự bịa số thực (0.82, 0.67…) và cùng một ca chấm hai lần
    ra hai điểm khác nhau — chính là hành vi cũ. Neo vào band thì rubric người dùng
    viết mới thực sự điều khiển điểm số.
    """
    bands = n["choice_scores"]
    if not bands:
        return NUMERIC_INSTRUCTION_NO_BAND
    allowed = " / ".join(str(v) for v in bands.values())
    tail = NUMERIC_INSTRUCTION.format(allowed=allowed)
    if n["threshold"] is not None:
        tail += NUMERIC_THRESHOLD_TAIL.format(threshold=n["threshold"])
    return tail


def build_axis_prompt(
    name: str, skill_md: str, rubrics: Optional[dict], header: str, numeric: bool = False
) -> tuple[str, Optional[dict[str, float]]]:
    """Prompt chấm MỘT trục -> (prompt, choice_scores | None).

    choice_scores khác None => gọi phía trên sẽ bật chế độ chấm bằng nhãn rời rạc
    (A–E với rubric Scoring, PASS/FAIL với rubric hard-gate).

    numeric=True: ép đầu ra về `final_score` dạng số và trả choice_scores=None.
    Dùng khi phía gọi CHƯA truyền choice_scores xuống CustomLLMScoreSettings — lúc
    đó tool schema chỉ có field `final_score`, nếu prompt vẫn đòi chữ cái thì hai
    bên mâu thuẫn và judge hỏng. Điểm vẫn neo vào band nên rubric không mất tác dụng.
    """
    n = normalize_rubric(rubrics)
    scores = n["choice_scores"]

    if numeric:
        block = render_axis_block(name, skill_md, rubrics, show_band_scores=True)
        tail = _numeric_instruction(n)
        scores = None
    elif n["output_format"] == "pass_fail":
        block = render_axis_block(name, skill_md, rubrics)
        tail = _pass_fail_instruction(n)
        scores = PASS_FAIL_SCORES
    elif scores:
        block = render_axis_block(name, skill_md, rubrics)
        tail = _choice_instruction(scores)
    else:
        block = render_axis_block(name, skill_md, rubrics)
        tail = AXIS_NO_RUBRIC_FALLBACK

    return f"{header}\n\n{ONE_EVALUATOR_ONLY}\n\n{block}\n\n{tail}", scores


def build_set_prompt(set_name: str, blocks: list[str], header: str) -> str:
    """Prompt chấm NHIỀU trục trong một lần gọi (aggregate).

    Giữ thang số 0.0–1.0: gộp nhiều trục thành một chữ cái A–E là vô nghĩa vì mỗi
    trục có rating_rubric riêng. Muốn chấm theo chữ cái thì phải tách mỗi trục một
    lần gọi (xem build_axis_prompt).
    """
    return (
        header
        + SET_PROMPT_BODY.format(set_name=set_name, count=len(blocks))
        + "\n\n".join(blocks)
    )
