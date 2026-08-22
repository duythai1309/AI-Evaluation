"""Regex tách file/questions cho Evaluators Builder.

System prompt (SYSTEM_BRIEF/SUMMARY_PROMPT/NUDGE_PROMPT) đã chuyển sang
`app/prompt/evaluator_builder.py` (kho prompt tập trung). Re-import ở đây để giữ
nguyên API cũ `.prompts` cho các module đang dùng.
"""
from __future__ import annotations

import re

from ...prompt.evaluator_builder import (  # noqa: F401 — re-export giữ tương thích
    NUDGE_PROMPT,
    SUMMARY_PROMPT,
    SYSTEM_BRIEF,
)

FILE_OPEN_RE = re.compile(r"```file:([\w.\-]+)[ \t]*\n")
FENCE_LINE_RE = re.compile(r"^```[ \t]*$", re.MULTILINE)
QUESTIONS_RE = re.compile(r"```questions\s*\n(.*?)```", re.DOTALL)
