"""Lưu feedback like/dislike lượt trả lời của builder vào bảng builder_feedback."""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from ...db import db

FEEDBACK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS builder_feedback (
    project_slug   TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    chat_id        TEXT NOT NULL,
    message_index  INTEGER NOT NULL,
    rating         TEXT NOT NULL,          -- like | dislike
    content        TEXT,                   -- text câu trả lời được đánh giá
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (project_slug, chat_id, message_index)
)
"""


def save_feedback(
    slug: str,
    chat_id: Optional[str],
    message_index: int,
    rating: str,
    content: Optional[str] = None,
) -> dict:
    """Like/dislike 1 câu trả lời — rating "none" xoá đánh giá, còn lại upsert."""
    if rating not in ("like", "dislike", "none"):
        raise HTTPException(
            status_code=422, detail="rating phải là 'like', 'dislike' hoặc 'none'"
        )
    chat_id = chat_id or "no-session"
    with db() as conn:
        conn.execute(FEEDBACK_TABLE_SQL)
        if rating == "none":
            conn.execute(
                "DELETE FROM builder_feedback"
                " WHERE project_slug = %s AND chat_id = %s AND message_index = %s",
                (slug, chat_id, message_index),
            )
        else:
            conn.execute(
                """
                INSERT INTO builder_feedback (project_slug, chat_id, message_index, rating, content)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (project_slug, chat_id, message_index)
                DO UPDATE SET rating = EXCLUDED.rating, content = EXCLUDED.content,
                              created_at = now()
                """,
                (slug, chat_id, message_index, rating, content),
            )
    return {"chat_id": chat_id, "message_index": message_index, "rating": rating}
