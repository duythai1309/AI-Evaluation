"""Data Builder dạng wizard — sinh dữ liệu theo từng bước, KHÔNG dùng phiên chat.

Luồng: chọn evaluator → chủ đề tổng → sinh chủ đề con → đặt số câu mỗi chủ đề →
sinh input → sinh output → nghiệm thu → lưu.

Khác bản chat cũ ở chỗ căn bản: mọi thứ model cần đều là state hiện trên màn hình và
được gửi lại ở MỖI lượt (evaluator, tài liệu, chủ đề, bảng chỉ tiêu). Không giữ hội
thoại trong RAM nên không có 409 "phiên đã hết", sinh tiếp được sau F5/restart, và
không còn cảnh model "quên" một chú thích ẩn là cả vòng lặp im lặng không chạy.

Phần chia ô quota / nghiệm thu vẫn dùng chung với builders/golden/.
"""
from __future__ import annotations

# Tên external mà module gốc tái xuất.
from .. import eval_target
from ..evaluator import LLMProviderError, _find_chat_model, llm_once
from ..golden import (
    BATCH_SIZE,
    _canonize_tags,
    _norm_question,
    _sanitize_items,
    _slug_key,
    target_brief,
)

from .blocks import (
    _band_set,
    _context_block,
    _docs_block,
    _fields_block,
    _norm_band,
    _slot_table,
)
from .fields import (
    INPUT_VOICE_RULE,
    SOURCE_QUOTE,
    TRAP_INPUT_RULE,
    TYPE_GLOSSARY,
    _input_fields,
    _is_trap,
    _output_fields,
    _topic_meta,
)
from .assistant_import import import_session_as_items, list_importable_sessions
from .connector_outputs import run_connector_outputs
from .briefs import briefs_block, plan_input_briefs
from .generate import generate_inputs
from .prompts import MAX_DOC_CHARS, SYSTEM, _JSON_RE, _model_or_422, _parse_json
from .topics import (
    SUBTOPIC_SCHEMA,
    TOPIC_SCHEMA,
    suggest_subtopics,
    suggest_topics,
)

__all__ = [
    "MAX_DOC_CHARS",
    "SYSTEM",
    "_JSON_RE",
    "_parse_json",
    "_model_or_422",
    "_docs_block",
    "_norm_band",
    "_band_set",
    "_context_block",
    "TOPIC_SCHEMA",
    "suggest_topics",
    "SUBTOPIC_SCHEMA",
    "suggest_subtopics",
    "_input_fields",
    "_output_fields",
    "SOURCE_QUOTE",
    "_fields_block",
    "_topic_meta",
    "_is_trap",
    "TYPE_GLOSSARY",
    "TRAP_INPUT_RULE",
    "INPUT_VOICE_RULE",
    "_slot_table",
    "generate_inputs",
    "run_connector_outputs",
    "list_importable_sessions",
    "import_session_as_items",
    "plan_input_briefs",
    "briefs_block",
    # external re-exports giữ cho tương thích với module gốc
    "eval_target",
    "BATCH_SIZE",
    "_canonize_tags",
    "_norm_question",
    "_sanitize_items",
    "_slug_key",
    "target_brief",
    "LLMProviderError",
    "_find_chat_model",
    "llm_once",
]
