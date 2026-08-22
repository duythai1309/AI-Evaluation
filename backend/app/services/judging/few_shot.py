"""Few-shot hiệu chuẩn cho LLM-judge — tách từ runEvalController.

Sinh list message user/assistant chèn TRƯỚC turn thật để neo model vào rubric.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ...prompt.judging import GROUND_TRUTH_LABEL
from .rubric import PASS_FAIL_SCORES, _as_text, _score_to_choice

_INPUT_KEYS = ("input", "prompt", "question")
_OUTPUT_KEYS = ("output", "response", "answer")


def _pick(ex: dict, keys: tuple[str, ...]) -> str:
    for k in keys:
        v = ex.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


# Key đủ để nhận ra một dict là ĐÁP ÁN CHẤM chứ không phải dữ liệu đầu vào.
_VERDICT_KEYS = ("choice", "score", "pass", "reason")


def _is_verdict(value: Any) -> bool:
    return isinstance(value, dict) and any(k in value for k in _VERDICT_KEYS)


def _fmt_turn(turn: dict) -> str:
    """Một turn -> 'role: content' + tool call kèm tham số (nếu có).

    Trace agentic (goal-completion / trajectory-efficiency) mang thông tin ở
    `tool_calls`, thường với content rỗng. Bỏ phần này thì mọi bước gọi tool
    biến mất và few-shot chỉ còn vài dòng user/assistant trống rỗng.
    """
    line = f"{turn.get('role', 'user')}: {turn.get('content', '')}".rstrip()
    for call in turn.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        fn = call.get("function") or {}
        name = fn.get("name") or call.get("name") or "?"
        args = fn.get("arguments")
        line += f"\n  → tool_call {name}({args})" if args else f"\n  → tool_call {name}()"
    return line


def _fmt_conversation(conv: Any) -> str:
    if isinstance(conv, list):
        return "\n".join(_fmt_turn(t) for t in conv if isinstance(t, dict))
    return _as_text(conv)


def _example_contexts(ex: dict) -> list[str]:
    """Gom các field phụ thuộc trục thành contexts — đúng thứ tự với ca thật."""
    out: list[str] = []
    for key, label in (
        ("tone_spec", "Tone Spec"),
        ("scope_spec", "Scope Spec"),
        ("context", "Context"),
        ("reference", GROUND_TRUTH_LABEL),
        ("expected", GROUND_TRUTH_LABEL),
    ):
        v = ex.get(key)
        # `expected` mang HAI nghĩa tuỳ shape: đáp án chuẩn (chuỗi, shape axis) hoặc
        # đáp án CHẤM (dict choice/score/reason, shape agentic). Nhận nhầm nghĩa hai
        # là rò kết quả mong đợi vào chính user message mà model phải tự chấm.
        if v and not _is_verdict(v):
            out.append(f"{label}: {_as_text(v)}")
    if ex.get("key_points"):
        kp = ex["key_points"]
        body = "\n".join(f"- {p}" for p in kp) if isinstance(kp, list) else _as_text(kp)
        out.append(f"Key Points:\n{body}")
    if ex.get("conversation"):
        out.append(f"Conversation:\n{_fmt_conversation(ex['conversation'])}")
    if ex.get("trajectory"):
        out.append(f"Trajectory:\n{_fmt_conversation(ex['trajectory'])}")
    return out


def build_few_shot(
    reference: Optional[dict], choice_scores: Optional[dict[str, float]]
) -> list[dict[str, str]]:
    """Ví dụ hiệu chuẩn -> list message user/assistant chèn TRƯỚC turn thật.

    Nhận cả hai shape: {"few_shot_examples":[...]} (file trục) và
    {"examples":[...]} (template builder).

    Gửi HẾT ví dụ, không cắt: band D/E và ca `out-of-scope` luôn nằm cuối file,
    cắt k ví dụ đầu là chúng không bao giờ tới tay judge.
    """
    if not reference:
        return []
    examples = reference.get("few_shot_examples") or reference.get("examples") or []
    if not isinstance(examples, list):
        return []

    # Import cục bộ: image_support nằm trong langevals_core, chỉ cần khi có few-shot.
    from langevals_core.image_support import build_content_parts

    msgs: list[dict[str, str]] = []
    for ex in examples:
        if not isinstance(ex, dict):
            continue
        content = build_content_parts(
            input=_pick(ex, _INPUT_KEYS) or None,
            output=_pick(ex, _OUTPUT_KEYS) or None,
            contexts=_example_contexts(ex) or None,
        )
        if not isinstance(content, str):  # ví dụ chứa ảnh — bỏ, few-shot giữ text
            continue

        # Shape agentic gói đáp án trong `expected{}`; shape axis để phẳng ở
        # top-level. `note` của shape agentic là chú thích biên tập cho người đọc
        # file, KHÔNG phải reasoning mẫu — chỉ dùng khi không có nguồn nào khác.
        verdict = ex["expected"] if _is_verdict(ex.get("expected")) else ex

        answer: dict[str, Any] = {
            "reasoning": _pick(verdict, ("reason", "reasoning")) or _pick(ex, ("note",))
        }
        if ex.get("steps"):
            answer["reasoning"] = (
                _as_text([s.get("conclusion") for s in ex["steps"] if isinstance(s, dict)])
                + (" " + answer["reasoning"] if answer["reasoning"] else "")
            ).strip()
        if ex.get("mode"):
            answer["mode"] = _as_text(ex["mode"])

        if choice_scores:
            choice = _as_text(verdict.get("choice")).upper()
            if choice not in choice_scores:
                # Ví dụ shape "bands" (evaluator_templates.REFERENCE_TEMPLATE) chỉ
                # mang `score`, không mang nhãn chữ — trong khi choice_scores lại
                # suy được từ scoreBands. Không map ngược thì MỌI ví dụ của
                # evaluator người dùng tự thêm bị bỏ, few-shot luôn rỗng.
                choice = _score_to_choice(verdict.get("score"), choice_scores) or ""
            if not choice and choice_scores == PASS_FAIL_SCORES:
                # Thang nhị phân: ví dụ neo theo band A–E nên `score` gần như không
                # bao giờ trúng 1.0/0.0. Cờ `pass` mới là nhãn đúng nghĩa ở đây.
                flag = verdict.get("pass")
                if isinstance(flag, bool):
                    choice = "PASS" if flag else "FAIL"
            if not choice:
                continue
            answer["choice"] = choice
        else:
            try:
                answer["final_score"] = float(verdict.get("score"))
            except (TypeError, ValueError):
                continue

        msgs.append({"role": "user", "content": content})
        msgs.append({"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)})

    return msgs
