"""Controller Data · Evaluators Builder — chat với AI để build bộ file evaluator.

Toàn bộ logic (chọn provider OpenAI/connector, giữ phiên chat, tách 3 file build ra,
lưu feedback) nằm ở backend/app/builders/evaluator.
"""
from __future__ import annotations

from ..builders import evaluator as builder
from ..schemas.builder import BuilderChatRequest, BuilderFeedbackRequest
from ..db import check_slug


def builder_chat(slug: str, payload: BuilderChatRequest):
    """Gửi 1 lượt chat tới AI (OpenAI hoặc app AI-SDK); trả reply + các file build được."""
    check_slug(slug)
    return builder.chat_turn(
        slug, payload.chat_id, payload.message, payload.provider, model=payload.model
    )


def builder_feedback(slug: str, payload: BuilderFeedbackRequest):
    """Like/dislike 1 câu trả lời của Evaluators Builder — bấm lại cùng nút để bỏ đánh giá.

    rating = "none" xoá đánh giá; like/dislike upsert theo (chat, vị trí message).
    """
    check_slug(slug)
    return builder.save_feedback(
        slug, payload.chat_id, payload.message_index, payload.rating, payload.content
    )
