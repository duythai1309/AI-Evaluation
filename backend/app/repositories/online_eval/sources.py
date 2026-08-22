"""Online Eval — nguồn dữ liệu (online_sources): kết nối Langfuse/OTLP kéo trace production."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ...db import db, row1, rows
from ...schemas.online_eval import SourcePayload

SOURCE_COLS = """
    id, name, kind, environment, host, public_key,
    (secret_key IS NOT NULL) AS has_secret, sync_schedule, auto_pause, enabled,
    trace_count, trace_window, last_sync_at, last_test
"""


def find_sources(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {SOURCE_COLS} FROM online_sources WHERE project_slug = %s ORDER BY name",
        (slug,),
    )


def find_source_secret(slug: str, source_id: str) -> Optional[dict[str, Any]]:
    return row1(
        "SELECT id, secret_key FROM online_sources WHERE project_slug = %s AND id = %s",
        (slug, source_id),
    )


def find_source_host(slug: str, source_id: str) -> Optional[dict[str, Any]]:
    return row1(
        "SELECT host FROM online_sources WHERE project_slug = %s AND id = %s", (slug, source_id)
    )


def create_source(slug: str, payload: SourcePayload) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            f"""
            INSERT INTO online_sources (id, project_slug, name, kind, environment, host,
                                        public_key, secret_key, sync_schedule, auto_pause, enabled)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, TRUE)
            RETURNING {SOURCE_COLS}
            """,
            (
                f"src-{uuid.uuid4().hex[:8]}", slug, payload.name.strip(), payload.kind,
                payload.environment, payload.host, payload.public_key, payload.secret_key,
                payload.sync_schedule, payload.auto_pause,
            ),
        ).fetchone()


def update_source(source_id: str, payload: SourcePayload, secret: Optional[str]) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE online_sources SET name = %s, kind = %s, environment = %s, host = %s,
                   public_key = %s, secret_key = %s, sync_schedule = %s, auto_pause = %s,
                   enabled = COALESCE(%s, enabled)
            WHERE id = %s RETURNING {SOURCE_COLS}
            """,
            (
                payload.name.strip(), payload.kind, payload.environment, payload.host,
                payload.public_key, secret, payload.sync_schedule, payload.auto_pause,
                payload.enabled, source_id,
            ),
        ).fetchone()


def save_source_test(source_id: str, message: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE online_sources SET last_test = %s WHERE id = %s", (message, source_id)
        )


def touch_source_sync(slug: str, source_id: str) -> Optional[dict[str, Any]]:
    """Đồng bộ ngay — cập nhật mốc last_sync_at. None nếu nguồn không tồn tại."""
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE online_sources SET last_sync_at = now()
            WHERE project_slug = %s AND id = %s RETURNING {SOURCE_COLS}
            """,
            (slug, source_id),
        ).fetchone()


def delete_source(slug: str, source_id: str) -> bool:
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM online_sources WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, source_id),
        ).fetchone()
    return deleted is not None
