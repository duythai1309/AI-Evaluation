"""Shared judge/prompt library — dùng chung cho offline (run_eval) + online eval.

Extract từ runEvalController: chuẩn hoá rubric, ghép prompt judge, few-shot hiệu
chuẩn, LLMJudge/golden_match, resolve model judge, và cấu hình evaluator-set
(canonical, gộp bản trùng của online). Re-export toàn bộ surface công khai.
"""
from __future__ import annotations

from .eval_config import _evaluation_keys, _single_evaluator_config
from .heuristic import HeuristicJudge, heuristic_kind_info, heuristic_spec, score_heuristic
from .few_shot import (
    _example_contexts,
    _fmt_conversation,
    _fmt_turn,
    _is_verdict,
    build_few_shot,
)
from .judge import LLMJudge, golden_match
from .model_resolver import _resolve_judge
from .prompt_builder import (
    JUDGE_PROMPT,
    build_axis_prompt,
    build_set_prompt,
    render_axis_block,
)
from .rubric import (
    PASS_FAIL_SCORES,
    _bands_to_rubric,
    _score_to_choice,
    normalize_rubric,
    to_unit_scale,
)
from .trajectory import (
    TrajectoryJudge,
    score_trajectory_match,
    trajectory_kind_info,
    trajectory_spec,
)

__all__ = [
    "JUDGE_PROMPT",
    "normalize_rubric",
    "_bands_to_rubric",
    "to_unit_scale",
    "_score_to_choice",
    "PASS_FAIL_SCORES",
    "render_axis_block",
    "build_axis_prompt",
    "build_set_prompt",
    "build_few_shot",
    "_fmt_turn",
    "_fmt_conversation",
    "_example_contexts",
    "_is_verdict",
    "LLMJudge",
    "golden_match",
    "_resolve_judge",
    "_evaluation_keys",
    "_single_evaluator_config",
    "HeuristicJudge",
    "heuristic_kind_info",
    "heuristic_spec",
    "score_heuristic",
    "TrajectoryJudge",
    "trajectory_kind_info",
    "trajectory_spec",
    "score_trajectory_match",
]
