"""LLM-judge (CustomLLMScoreEvaluator) + Golden-match — tách từ runEvalController."""
from __future__ import annotations

import json
import os
import re
import unicodedata
from typing import Optional

from ...prompt.judging import GROUND_TRUTH_LABEL
from .prompt_builder import JUDGE_PROMPT


def _norm_tokens(text: str) -> list[str]:
    """Bỏ dấu + lowercase + tách từ để so khớp không phụ thuộc dấu câu."""
    s = unicodedata.normalize("NFD", text or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.findall(r"[a-z0-9đ]+", s)


def golden_match(output: str, expected: str) -> Optional[float]:
    """Token-F1 giữa output và expected — None nếu thiếu một trong hai."""
    if not output or not expected:
        return None
    out, exp = _norm_tokens(output), _norm_tokens(expected)
    if not out or not exp:
        return None
    out_set, exp_set = set(out), set(exp)
    overlap = len(out_set & exp_set)
    if overlap == 0:
        return 0.0
    precision, recall = overlap / len(out_set), overlap / len(exp_set)
    return round(2 * precision * recall / (precision + recall), 4)


class LLMJudge:
    """LLM-judge qua CustomLLMScoreEvaluator (eval_platform_evals/litellm) — 1 evaluator cho cả run."""

    def __init__(
        self,
        model_str: str,
        env: dict[str, str],
        prompt: str = JUDGE_PROMPT,
        choice_scores: Optional[dict[str, float]] = None,
        few_shot: Optional[list[dict[str, str]]] = None,
    ):
        # evaluator ghi env vào os.environ (toàn process) từ evaluate() — backup
        # TRƯỚC khi khởi tạo để close() trả lại nguyên trạng sau run
        self._env_backup = {k: os.environ.get(k) for k in env}
        self.prompt = prompt
        # Import lười: litellm/dspy nặng, chỉ nạp khi run có judge
        # (sys.path cho eval_platform_evals đã được thiết lập ở paths.py)
        from eval_platform_evals.llm_score import (
            CustomLLMScoreEntry,
            CustomLLMScoreEvaluator,
            CustomLLMScoreSettings,
        )

        self._entry_cls = CustomLLMScoreEntry
        self._evaluator = CustomLLMScoreEvaluator(
            settings=CustomLLMScoreSettings(
                model=model_str,
                prompt=prompt,
                choice_scores=choice_scores,
                few_shot=few_shot,
            ),
            env=env or None,
        )

    def score(
        self, inp: str, output: str, expected: str,
        extra_contexts: Optional[list[str]] = None,
        extra_values: Optional[dict] = None,
    ) -> tuple[Optional[float], str]:
        """Trả về (score, reason) — (None, lý do) nếu judge lỗi/skip.

        extra_contexts: field evaluator-specific đã map (vd scope_spec, expected_flagged)
        — nối SAU context ground-truth để judge có căn cứ ngoài input/output/expected.
        extra_values: giá trị thô (không stringify) TrajectoryJudge cần — LLMJudge bỏ qua.
        """
        try:
            contexts = []
            if expected:
                contexts.append(f"{GROUND_TRUTH_LABEL}: {expected}")
            contexts.extend(extra_contexts or [])
            r = self._evaluator.evaluate(self._entry_cls(
                input=inp or None,
                output=output or None,
                contexts=contexts or None,
            ))
            if r.status != "processed":
                return None, r.details or f"judge {r.status}"
            raw = getattr(r, "score", None)
            if raw is None:
                return None, "judge không trả score"
            score = float(raw)
            if score < 0 or score > 1:
                return None, f"judge score ngoài [0,1]: {score}"
            return round(score, 4), r.details or ""
        except Exception as e:  # noqa: BLE001 — judge lỗi thì bỏ metric, không hỏng run
            return None, f"judge lỗi: {type(e).__name__}: {e}"

    def close(self) -> None:
        for k, v in self._env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
