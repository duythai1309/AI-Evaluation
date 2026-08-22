"""JSONL review log cho local/dev — dễ tail và không trộn với server access log."""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.config import ASSISTANT_REVIEW_LOG_ENABLED, ASSISTANT_REVIEW_LOG_PATH

_LOCK = threading.Lock()
_MAX_BYTES = 10 * 1024 * 1024
_SECRET_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "auth_config",
}
_SECRET_TEXT = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{12,}"),
)


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(key): (
                "[credential hidden]"
                if str(key).lower() in _SECRET_KEYS
                else _sanitize(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, str):
        for pattern in _SECRET_TEXT:
            value = pattern.sub("[credential hidden]", value)
        return value
    return value


def _rotate(path: Path) -> None:
    if path.exists() and path.stat().st_size >= _MAX_BYTES:
        rotated = path.with_suffix(path.suffix + ".1")
        path.replace(rotated)


def write_review_event(event: str, **payload: Any) -> None:
    """Best effort: log lỗi không được phép làm hỏng lượt chat."""
    if not ASSISTANT_REVIEW_LOG_ENABLED:
        return
    path = Path(ASSISTANT_REVIEW_LOG_PATH)
    record = _sanitize(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **payload,
        }
    )
    try:
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            _rotate(path)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    except OSError:
        # PostgreSQL vẫn là source of truth của history; review file chỉ để debug.
        return
