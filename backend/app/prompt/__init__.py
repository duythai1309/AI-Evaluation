"""Kho prompt tĩnh của backend — MỘT nơi duy nhất khai báo text gửi cho LLM.

Xem `README.md` cùng thư mục để biết prompt nào nằm ở file nào và module code nào dùng.
Mỗi module con chỉ chứa hằng số text; logic dựng prompt động vẫn ở nơi cũ và import
text từ đây.
"""
from __future__ import annotations

from .evaluator_builder import (
    NUDGE_PROMPT as EVALUATOR_NUDGE_PROMPT,
    SUMMARY_PROMPT as EVALUATOR_SUMMARY_PROMPT,
    SYSTEM_BRIEF as EVALUATOR_SYSTEM_BRIEF,
)
from .golden_builder import (
    BATCH_NUDGE,
    DATASET_TEMPLATE,
    SUMMARY_PROMPT as GOLDEN_SUMMARY_PROMPT,
    SYSTEM_BRIEF as GOLDEN_SYSTEM_BRIEF,
    SYSTEM_TAIL as GOLDEN_SYSTEM_TAIL,
)
from .judging import (
    AXIS_NO_RUBRIC_FALLBACK,
    CHOICE_INSTRUCTION,
    GROUND_TRUTH_LABEL,
    JUDGE_PROMPT,
    NUMERIC_INSTRUCTION,
    NUMERIC_INSTRUCTION_NO_BAND,
    NUMERIC_THRESHOLD_TAIL,
    ONE_EVALUATOR_ONLY,
    PASS_FAIL_BAND_TAIL,
    PASS_FAIL_INSTRUCTION,
    SET_PROMPT_BODY,
)
from .web_source import SOURCE_BLOCK
from .wizard import (
    SUBTOPIC_SCHEMA,
    SYSTEM as WIZARD_SYSTEM,
    TOPIC_SCHEMA,
    TRAP_ANSWER_RULE_HEAD,
    TRAP_ANSWER_RULE_TAIL,
    TRAP_INPUT_RULE,
    TYPE_GLOSSARY,
)

__all__ = [
    # evaluator builder
    "EVALUATOR_SYSTEM_BRIEF",
    "EVALUATOR_SUMMARY_PROMPT",
    "EVALUATOR_NUDGE_PROMPT",
    # golden builder
    "DATASET_TEMPLATE",
    "GOLDEN_SYSTEM_BRIEF",
    "GOLDEN_SYSTEM_TAIL",
    "GOLDEN_SUMMARY_PROMPT",
    "BATCH_NUDGE",
    # wizard
    "WIZARD_SYSTEM",
    "TOPIC_SCHEMA",
    "SUBTOPIC_SCHEMA",
    "TYPE_GLOSSARY",
    "TRAP_INPUT_RULE",
    "TRAP_ANSWER_RULE_HEAD",
    "TRAP_ANSWER_RULE_TAIL",
    # judging
    "JUDGE_PROMPT",
    "GROUND_TRUTH_LABEL",
    "ONE_EVALUATOR_ONLY",
    "CHOICE_INSTRUCTION",
    "PASS_FAIL_INSTRUCTION",
    "PASS_FAIL_BAND_TAIL",
    "NUMERIC_INSTRUCTION",
    "NUMERIC_INSTRUCTION_NO_BAND",
    "NUMERIC_THRESHOLD_TAIL",
    "AXIS_NO_RUBRIC_FALLBACK",
    "SET_PROMPT_BODY",
    # web source
    "SOURCE_BLOCK",
]
