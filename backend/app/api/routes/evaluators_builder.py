"""Routes trang Data · Evaluators Builder — chat với AI để build bộ file evaluator."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import evaluators_builder as evaluatorsBuilderController
from ...schemas.builder import BuilderChatRequest, BuilderFeedbackRequest

router = APIRouter()


@router.post("/api/projects/{slug}/evaluators-builder/chat", tags=["Data"])
def builder_chat(slug: str, payload: BuilderChatRequest):
    """Gửi 1 lượt chat tới AI (OpenAI hoặc app AI-SDK); trả reply + các file build được."""
    return evaluatorsBuilderController.builder_chat(slug, payload)


@router.post("/api/projects/{slug}/evaluators-builder/feedback", tags=["Data"])
def builder_feedback(slug: str, payload: BuilderFeedbackRequest):
    """Like/dislike 1 câu trả lời của Evaluators Builder — bấm lại cùng nút để bỏ đánh giá."""
    return evaluatorsBuilderController.builder_feedback(slug, payload)
