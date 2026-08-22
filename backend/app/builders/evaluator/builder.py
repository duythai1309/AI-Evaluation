"""Lõi builder chat — BuilderProfile, dispatch provider, API cho route."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from fastapi import HTTPException

from .connector_provider import _connector_turn, _sessions
from .llm_chat import llm_chat
from .llm_provider import (
    LLMProviderError,
    PROVIDER_WIRE,
    _find_chat_model,
)
from .prompts import NUDGE_PROMPT, SUMMARY_PROMPT, SYSTEM_BRIEF
from .reply_parsing import _classify_files, _package_reply, _strip_blocks
from .session_store import has_llm_session


@dataclass(frozen=True)
class BuilderProfile:
    """Cấu hình 1 builder chat dùng chung lõi này (Evaluators Builder, Data Builder…).

    classify: hàm nhận list (tên file, nội dung) -> dict key file cho FE;
    json_keys: các key trong dict đó cần validate JSON trước khi trả về.
    """

    system: str
    summary_prompt: str
    classify: Callable[[list[tuple[str, str]]], dict[str, str]]
    json_keys: tuple[str, ...]


def _llm_turn(
    slug: str,
    chat_id: Optional[str],
    message: str,
    profile: "BuilderProfile",
    model: Optional[str] = None,
) -> dict:
    """1 lượt chat qua LLM (litellm). `model` = code model được chọn (None = auto)."""
    config = _find_chat_model(slug, model)
    if config is None:
        raise HTTPException(
            status_code=503,
            detail=(
                f"Model '{model}' không tồn tại, đã tắt, hoặc thiếu api_key — "
                "kiểm tra ở trang Setup / LLM Models."
                if model
                else "Chưa có model LLM nào enabled trong bảng models (kèm api_key riêng "
                "hoặc OPENAI_API_KEY/GEMINI_API_KEY/ANTHROPIC_API_KEY... trong .env) — "
                "thêm ở trang Setup / LLM Models trước."
            ),
        )
    first_turn = chat_id is None or not has_llm_session(chat_id)
    if first_turn:
        chat_id = str(uuid.uuid4())
    try:
        full = llm_chat(chat_id, message, config, system=profile.system)
    except LLMProviderError as e:
        raise HTTPException(status_code=502, detail=f"LLM lỗi: {e}")
    result = _package_reply(chat_id, full, PROVIDER_WIRE, profile)
    # Lượt đầu mà model trả văn xuôi (hay gặp khi user chỉ chào hỏi) → nhắc đúng 1 lần
    if first_turn and not result["files"] and not result["questions"]:
        try:
            retry = _package_reply(
                chat_id, llm_chat(chat_id, NUDGE_PROMPT, config), PROVIDER_WIRE, profile
            )
            if retry["files"] or retry["questions"]:
                result = retry
        except LLMProviderError:
            pass
    # Build xong file → gọi thêm 1 lượt để LLM tóm tắt bộ file (lỗi thì bỏ qua)
    if result["files"]:
        try:
            result["summary"] = _strip_blocks(
                llm_chat(chat_id, profile.summary_prompt, config)
            ) or None
        except LLMProviderError:
            pass
    return result


# Profile mặc định của lõi này — Evaluators Builder (3 file evaluator)
EVALUATOR_PROFILE = BuilderProfile(
    system=SYSTEM_BRIEF,
    summary_prompt=SUMMARY_PROMPT,
    classify=_classify_files,
    json_keys=("rubrics", "reference"),
)


def chat_turn(
    slug: str,
    chat_id: Optional[str],
    message: str,
    provider: Optional[str] = None,
    profile: Optional[BuilderProfile] = None,
    model: Optional[str] = None,
) -> dict:
    """1 lượt chat của builder — chọn provider rồi trả reply + files.

    Chọn provider: lượt sau đi tiếp theo phiên đã mở; lượt đầu theo `provider`,
    mặc định auto — có model LLM kèm key trong DB thì dùng LLM, không thì connector.
    `model` = code model cụ thể (dropdown FE) — chọn model là đi đường LLM.
    `profile` đổi system prompt + bộ file build ra (mặc định: Evaluators Builder).

    Nhãn provider trả về/nhận vào vẫn là "openai" (PROVIDER_WIRE) cho tương thích FE.
    """
    profile = profile or EVALUATOR_PROFILE
    message = message.strip()
    if not message:
        raise HTTPException(status_code=422, detail="Tin nhắn trống")

    if has_llm_session(chat_id):
        provider = PROVIDER_WIRE
    elif chat_id in _sessions:
        provider = "connector"
    else:
        provider = provider or (
            PROVIDER_WIRE if model or _find_chat_model(slug) else "connector"
        )
    if provider not in (PROVIDER_WIRE, "connector"):
        raise HTTPException(
            status_code=422, detail="provider phải là 'openai' hoặc 'connector'"
        )

    if provider == PROVIDER_WIRE:
        return _llm_turn(slug, chat_id, message, profile, model)
    return _connector_turn(slug, chat_id, message, profile)
