"""Evaluators Builder — toàn bộ logic build bộ file evaluator bằng chat với AI.

Route (backend/server/routes/evaluatorsBuilderRoute.py) chỉ khai báo endpoint rồi
gọi vào đây. Module này đảm nhiệm:
  - Provider "openai":    gọi LLM qua litellm — model + api_key + tham số nâng cao
    lấy từ bảng models, phủ mọi provider trong modelModel.PROVIDER_PREFIX
    (OpenAI, OpenRouter, Anthropic, Google, Azure). Nhãn "openai" giữ lại
    cho tương thích frontend, xem PROVIDER_WIRE.
  - Provider "connector": chat qua app AI-SDK (connector dạng http://host/chat/<uuid>)
    Mặc định (auto): có model LLM enabled kèm api_key thì dùng LLM,
    không thì rơi về connector.
  - Tách 3 file build ra ([name].md, [name].rubrics.json, [name].reference.json)
    theo đúng template ở backend/server/evaluator_templates.py
  - Lưu feedback like/dislike vào bảng builder_feedback

Giữ phiên chat theo chat_id (LRU tối đa 30 phiên) để model nhớ ngữ cảnh các
lượt trước: provider LLM giữ list message, provider connector giữ 1
httpx.Client (cookie guest) trên cùng chat của app.
"""
from __future__ import annotations

# Handle upstream mà module gốc mang vào namespace (giữ cho tương thích).
from ...db import db, rows
from ...repositories import model as modelModel
from ...services.connectors import CHAT_PAGE_RE, sse_text
from ...services.evaluators.templates import (
    MD_TEMPLATE,
    REFERENCE_TEMPLATE,
    RUBRICS_TEMPLATE,
)
from .builder import (
    EVALUATOR_PROFILE,
    BuilderProfile,
    _llm_turn,
    chat_turn,
)
from .connector_provider import (
    _connector_send,
    _connector_turn,
    _find_chat_endpoint,
    _origins,
    _sessions,
)
from .feedback import FEEDBACK_TABLE_SQL, save_feedback
from .llm_chat import _llm_chat_locked, llm_chat
from .llm_provider import (
    LLM_RETRIES,
    LLM_TIMEOUT,
    PROVIDER_WIRE,
    LLMModelConfig,
    LLMProviderError,
    _env_api_key,
    _find_chat_model,
    _provider_message,
    llm_once,
)
from .prompts import (
    FENCE_LINE_RE,
    FILE_OPEN_RE,
    NUDGE_PROMPT,
    QUESTIONS_RE,
    SUMMARY_PROMPT,
    SYSTEM_BRIEF,
)
from .reply_parsing import (
    _classify_files,
    _extract_questions,
    _package_reply,
    _split_file_blocks,
    _strip_blocks,
)
from .session_store import (
    MAX_MESSAGES,
    MAX_SESSIONS,
    _chat_locks,
    _histories,
    _lock_for,
    _locks_guard,
    compact_last_turn,
    drop_llm_session,
    has_llm_session,
)

__all__ = [
    "MAX_SESSIONS",
    "MAX_MESSAGES",
    "SYSTEM_BRIEF",
    "SUMMARY_PROMPT",
    "NUDGE_PROMPT",
    "FILE_OPEN_RE",
    "FENCE_LINE_RE",
    "QUESTIONS_RE",
    "BuilderProfile",
    "PROVIDER_WIRE",
    "LLM_TIMEOUT",
    "LLM_RETRIES",
    "LLMModelConfig",
    "LLMProviderError",
    "_histories",
    "_locks_guard",
    "_chat_locks",
    "_lock_for",
    "has_llm_session",
    "llm_once",
    "compact_last_turn",
    "drop_llm_session",
    "_provider_message",
    "llm_chat",
    "_llm_chat_locked",
    "_env_api_key",
    "_find_chat_model",
    "_llm_turn",
    "_sessions",
    "_origins",
    "_find_chat_endpoint",
    "_connector_send",
    "_connector_turn",
    "_split_file_blocks",
    "_classify_files",
    "_extract_questions",
    "_strip_blocks",
    "_package_reply",
    "EVALUATOR_PROFILE",
    "chat_turn",
    "FEEDBACK_TABLE_SQL",
    "save_feedback",
    # handle upstream giữ cho tương thích với module gốc
    "db",
    "rows",
    "modelModel",
    "CHAT_PAGE_RE",
    "sse_text",
    "MD_TEMPLATE",
    "REFERENCE_TEMPLATE",
    "RUBRICS_TEMPLATE",
]
