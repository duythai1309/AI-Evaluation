"""Data Builder — lõi dùng chung cho luồng wizard (backend/app/builders/wizard/):
chia ô kế hoạch, chuẩn hoá/dọn item, đối chiếu bộ thật với kế hoạch.

Từng có thêm 1 luồng "chat với AI" riêng (chat_turn/build_batch) — đã bỏ, không màn
hình nào còn gọi tới; phần lõi chat/feedback dùng chung với Evaluators Builder vẫn
nằm nguyên ở backend/app/builders/evaluator/, không đụng tới ở đây.
"""
from __future__ import annotations

from .audit import audit, plan_next
from .dedup import (
    _PUNCT_RE,
    _SPACE_RE,
    _STOPWORDS,
    _content_tokens,
    _field_text,
    _near_duplicates,
    _norm_question,
    _norm_text,
    _slug_key,
)
from .profile import target_brief
from .prompts import (
    AVOID_SAMPLE,
    BATCH_SIZE,
    DATASET_TEMPLATE,
    DEFAULT_DIFFICULTY_MIX,
    DEFAULT_MUST_PASS,
    DEFAULT_TYPE_MIX,
    DIFFICULTIES,
    MAX_CELLS_PER_BATCH,
    MAX_EMPTY_ROUNDS,
    MAX_TOPICS,
    NEAR_DUP_RATIO,
    QTYPES,
    SUMMARY_PROMPT,
    SYSTEM_BRIEF,
    SYSTEM_TAIL,
)
from .sanitize import _canonize_tags, _missing_fields, _sanitize_items, _ungrounded_context_ids
from .spec_planning import (
    _cell_of,
    _counts_by_cell,
    _group_batches,
    _largest_remainder,
    _mix,
    deficit_cells,
    normalize_spec,
    plan_cells,
)

__all__ = [
    "BATCH_SIZE",
    "MAX_EMPTY_ROUNDS",
    "AVOID_SAMPLE",
    "DIFFICULTIES",
    "QTYPES",
    "DEFAULT_DIFFICULTY_MIX",
    "DEFAULT_TYPE_MIX",
    "DEFAULT_MUST_PASS",
    "MAX_TOPICS",
    "MAX_CELLS_PER_BATCH",
    "NEAR_DUP_RATIO",
    "DATASET_TEMPLATE",
    "SYSTEM_BRIEF",
    "SYSTEM_TAIL",
    "SUMMARY_PROMPT",
    "target_brief",
    "_PUNCT_RE",
    "_SPACE_RE",
    "_norm_question",
    "_norm_text",
    "_slug_key",
    "_largest_remainder",
    "_mix",
    "normalize_spec",
    "plan_cells",
    "_group_batches",
    "_cell_of",
    "_counts_by_cell",
    "deficit_cells",
    "_STOPWORDS",
    "_content_tokens",
    "_near_duplicates",
    "audit",
    "plan_next",
    "_field_text",
    "_missing_fields",
    "_sanitize_items",
    "_ungrounded_context_ids",
    "_canonize_tags",
]
