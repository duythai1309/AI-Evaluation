"""Repository LLM Model — bảng models (PostgreSQL), trang Setup · LLM Models.

Re-export toàn bộ tên public để caller dùng `from ..repositories.model import <name>`.
"""
from .catalog import (
    CHAT_PROVIDERS,
    MODEL_CATALOG,
    MODEL_NOT_NULL_FIELDS,
    PROVIDER_ENV_KEYS,
    PROVIDER_PREFIX,
    PROVIDERS_NEED_BASE_URL,
    to_litellm,
)
from .crud import (
    MODEL_COLS,
    borrow_api_key,
    borrow_api_key_for_providers,
    create,
    delete,
    find_all,
    find_first_chat_model,
    find_public,
    find_raw,
    find_raw_by_code_or_id,
    first_enabled_with_key,
    save_test_result,
    update,
)

__all__ = [
    "CHAT_PROVIDERS",
    "MODEL_CATALOG",
    "MODEL_NOT_NULL_FIELDS",
    "PROVIDER_ENV_KEYS",
    "PROVIDER_PREFIX",
    "PROVIDERS_NEED_BASE_URL",
    "to_litellm",
    "MODEL_COLS",
    "borrow_api_key",
    "borrow_api_key_for_providers",
    "create",
    "delete",
    "find_all",
    "find_first_chat_model",
    "find_public",
    "find_raw",
    "find_raw_by_code_or_id",
    "first_enabled_with_key",
    "save_test_result",
    "update",
]
