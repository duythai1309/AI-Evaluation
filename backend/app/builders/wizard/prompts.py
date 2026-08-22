"""System prompt + bóc JSON + resolve model cho Data Builder dạng wizard."""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from fastapi import HTTPException

from ...prompt.wizard import SYSTEM  # noqa: F401 — re-export giữ tương thích (.prompts)
from ..evaluator import _find_chat_model

# Trần tài liệu nhét vào 1 prompt. Cắt là chuyện bắt buộc, nhưng phải BÁO — tin rằng
# model đã đọc cả nghị định trong khi nó chỉ thấy phần đầu là kiểu sai nguy hiểm nhất.
MAX_DOC_CHARS = 20000

_JSON_RE = re.compile(r"\{.*\}|\[.*\]", re.S)


def _parse_json(reply: str) -> Any:
    """Bóc JSON khỏi câu trả lời — model hay bọc thêm fence hoặc một câu dẫn."""
    text = (reply or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = _JSON_RE.search(text)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    raise HTTPException(
        status_code=502,
        detail="Model không trả về JSON hợp lệ. Thử lại, hoặc đổi model ở Setup / LLM Models.",
    )


def _model_or_422(slug: str, model: Optional[str]):
    config = _find_chat_model(slug, model)
    if config is None:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Model '{model}' không dùng được — kiểm tra ở Setup / LLM Models."
                if model
                else "Chưa có model LLM nào enabled kèm api_key — thêm ở Setup / LLM Models."
            ),
        )
    return config
