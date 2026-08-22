"""Online Eval — phiên đánh giá online (online_sessions): cấu hình chấm liên tục."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ...db import db, row1, rows
from ...schemas.online_eval import SessionPayload

SESSION_COLS = """
    s.id, s.name, s.source_id, s.dataset_code, s.connector_id, s.langfuse_config_id, s.eval_set, s.judge_model, s.threshold,
    s.sample_strategy, s.sample_limit, s.time_from, s.time_to,
    s.target_pass_rate, s.alert_on_low, s.status, s.last_run_at, s.last_result
"""


def find_sessions(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"""
        SELECT {SESSION_COLS},
               COALESCE(src.name, c.name, lf.name) AS source_name,
               c.name AS connector_name,
               lf.name AS langfuse_name
        FROM online_sessions s LEFT JOIN online_sources src ON src.id = s.source_id
        LEFT JOIN connectors c ON c.id = s.connector_id
        LEFT JOIN online_langfuse_configs lf ON lf.id = s.langfuse_config_id
        WHERE s.project_slug = %s ORDER BY s.name
        """,
        (slug,),
    )


def find_by_eval_set_names(slug: str, set_names: list[str]) -> list[dict[str, Any]]:
    """Online Session lưu label set thay vì ID; match mọi tên snapshot đã biết."""
    normalized = {str(name).strip().casefold() for name in set_names if str(name).strip()}
    if not normalized:
        return []
    return [
        session
        for session in find_sessions(slug)
        if str(session.get("eval_set") or "").strip().casefold() in normalized
    ]


def find_session(slug: str, session_id: str) -> Optional[dict[str, Any]]:
    return row1(
        """
        SELECT s.*, COALESCE(src.name, c.name, lf.name) AS source_name,
               c.name AS connector_name,
               lf.name AS langfuse_name
        FROM online_sessions s
        LEFT JOIN online_sources src ON src.id = s.source_id
        LEFT JOIN connectors c ON c.id = s.connector_id
        LEFT JOIN online_langfuse_configs lf ON lf.id = s.langfuse_config_id
        WHERE s.project_slug = %s AND s.id = %s
        """,
        (slug, session_id),
    )


def create_session(slug: str, payload: SessionPayload, status: str) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO online_sessions (id, project_slug, name, source_id, dataset_code, connector_id,
                                         langfuse_config_id, eval_set, judge_model,
                                         threshold, sample_strategy, sample_limit, time_from, time_to,
                                         target_pass_rate, alert_on_low, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, name, status
            """,
            (
                f"ses-{uuid.uuid4().hex[:8]}", slug, payload.name.strip(), payload.source_id,
                payload.dataset_code, payload.connector_id, payload.langfuse_config_id,
                payload.eval_set, payload.judge_model, payload.threshold, payload.sample_strategy,
                payload.sample_limit, payload.time_from, payload.time_to,
                payload.target_pass_rate, payload.alert_on_low, status,
            ),
        ).fetchone()


def update_session(slug: str, session_id: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    with db() as conn:
        return conn.execute(
            """
            UPDATE online_sessions SET
                name = %s, source_id = %s, dataset_code = %s, connector_id = %s,
                langfuse_config_id = %s, eval_set = %s, judge_model = %s,
                threshold = %s, sample_strategy = %s, sample_limit = %s,
                time_from = %s, time_to = %s, target_pass_rate = %s,
                alert_on_low = %s, status = %s
            WHERE project_slug = %s AND id = %s
            RETURNING id, name, status
            """,
            (
                changes["name"], changes["source_id"], changes["dataset_code"],
                changes["connector_id"], changes["langfuse_config_id"], changes["eval_set"],
                changes["judge_model"], changes["threshold"], changes["sample_strategy"],
                changes["sample_limit"], changes["time_from"], changes["time_to"],
                changes["target_pass_rate"], changes["alert_on_low"], changes["status"],
                slug, session_id,
            ),
        ).fetchone()


def save_session_result(session_id: str, last_result: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE online_sessions SET last_run_at = now(), last_result = %s WHERE id = %s",
            (last_result, session_id),
        )


def delete_session(slug: str, session_id: str) -> bool:
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM online_sessions WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, session_id),
        ).fetchone()
    return deleted is not None
