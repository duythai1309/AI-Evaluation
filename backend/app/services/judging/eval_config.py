"""Canonical evaluator-set resolution — SINGLE source cho offline + online eval.

Trước đây `_evaluation_keys` / `_single_evaluator_config` bị NHÂN ĐÔI ở cả
runEvalController lẫn onlineSetupController; bản online chỉ khác thêm logging (và
tra version mới nhất bằng SQL nhận CẢ id lẫn tên set). Gộp về một bản duy nhất
giữ hợp của hai hành vi: dùng SQL id-or-name (superset) + giữ nguyên các dòng log.
Cả run_eval lẫn online đều import từ đây.
"""
from __future__ import annotations

import logging
from typing import Optional

from ...db import row1
from ...prompt.judging import ONE_EVALUATOR_ONLY
from ...repositories import evaluator as evaluatorModel
from .few_shot import build_few_shot
from .prompt_builder import JUDGE_PROMPT, build_axis_prompt

logger = logging.getLogger("eval_platform.online_eval")


def _evaluation_keys(slug: str, eval_set: Optional[str]) -> list[str]:
    if not eval_set:
        logger.info("Online eval has no evaluation set; using fallback evaluator judge_score project=%s", slug)
        return ["judge_score"]
    row = row1(
        """
        SELECT v.evaluators
        FROM evaluation_sets s
        JOIN LATERAL (
            SELECT evaluators FROM evaluation_set_versions
            WHERE set_id = s.id ORDER BY created_at DESC LIMIT 1
        ) v ON TRUE
        WHERE s.project_slug = %s AND (s.id = %s OR lower(s.name) = lower(%s))
        """,
        (slug, eval_set, eval_set),
    )
    evaluators = row.get("evaluators") if row else None
    if not isinstance(evaluators, list) or not evaluators:
        logger.warning(
            "Online eval evaluation set missing/empty; using fallback evaluator project=%s eval_set=%s",
            slug,
            eval_set,
        )
        return ["judge_score"]
    keys = [str(x) for x in evaluators if str(x).strip()] or ["judge_score"]
    logger.info(
        "Online eval loaded real evaluators project=%s eval_set=%s evaluators=%s",
        slug,
        eval_set,
        keys,
    )
    return keys


def _needs_reference(rubrics: Optional[dict]) -> bool:
    """Evaluator này có khai `reference` trong input_variables không.

    Quyết định xem `expected` (đáp án chuẩn) có được đính kèm vào context của
    evaluator này hay không (xem `judge.py: LLMJudge.score`). Chỉ evaluator THỰC
    SỰ cần so với đáp án chuẩn (answer-correctness, context-recall...) mới nên
    thấy nó — evaluator không khai (accuracy, completeness...) tự loại việc này
    ra khỏi phạm vi qua chính `out_of_scope` của rubric, nhưng model vẫn ưu tiên
    một field dán nhãn "ground truth" nằm sờ sờ trong context hơn một câu văn
    xuôi out_of_scope. Phải chặn từ trước khi vào prompt, dặn suông không đủ.
    """
    r = rubrics or {}
    judge = r.get("llm_judge")
    if isinstance(judge, dict):  # shape "agentic": input_variables nằm trong llm_judge{}
        r = judge
    variables = r.get("input_variables")
    return isinstance(variables, list) and "reference" in variables


def _single_evaluator_config(
    slug: str, evaluator_key: str
) -> tuple[str, Optional[dict[str, float]], list[dict[str, str]], bool]:
    if evaluator_key == "judge_score":
        logger.info("Online eval building fallback judge prompt project=%s evaluator=%s", slug, evaluator_key)
        return JUDGE_PROMPT, None, [], True
    ev = evaluatorModel.find_criteria(slug, evaluator_key)
    if not ev:
        logger.warning(
            "Online eval evaluator criteria not found; judging by evaluator name only project=%s evaluator=%s",
            slug,
            evaluator_key,
        )
        return f"{JUDGE_PROMPT}\n\n{ONE_EVALUATOR_ONLY}\n\n### {evaluator_key}", None, [], True

    logger.info(
        "Online eval loaded evaluator criteria project=%s evaluator=%s has_skill=%s has_rubrics=%s",
        slug,
        evaluator_key,
        bool(ev.get("skill_md")),
        bool(ev.get("rubrics")),
    )
    prompt, choice_scores = build_axis_prompt(
        evaluator_key, ev.get("skill_md") or "", ev.get("rubrics"), JUDGE_PROMPT
    )
    return (
        prompt,
        choice_scores,
        build_few_shot(ev.get("reference"), choice_scores),
        _needs_reference(ev.get("rubrics")),
    )
