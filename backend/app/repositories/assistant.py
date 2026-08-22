"""Persistence cho Assistant sessions/messages trên PostgreSQL."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from psycopg.types.json import Jsonb

from ..assistant.prompts import PROMPT_VERSION
from ..db import db, row1, rows


def ensure_assistant_tables() -> None:
    """Idempotent DDL cho DB đã tồn tại, cùng pattern với auth tables."""
    with db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assistant_sessions (
                id             TEXT PRIMARY KEY,
                project_slug   TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
                user_id        TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title          TEXT NOT NULL DEFAULT 'Cuộc trò chuyện mới',
                status         TEXT NOT NULL DEFAULT 'active'
                               CHECK (status IN ('active', 'archived')),
                model_code     TEXT,
                prompt_version TEXT NOT NULL DEFAULT 'v3',
                created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assistant_messages (
                id               TEXT PRIMARY KEY,
                session_id       TEXT NOT NULL REFERENCES assistant_sessions(id) ON DELETE CASCADE,
                role             TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
                content          TEXT NOT NULL,
                context_snapshot JSONB,
                status           TEXT NOT NULL DEFAULT 'completed'
                                 CHECK (status IN ('streaming', 'completed', 'failed', 'canceled')),
                created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS assistant_tool_calls (
                id                TEXT PRIMARY KEY,
                session_id        TEXT NOT NULL REFERENCES assistant_sessions(id) ON DELETE CASCADE,
                name              TEXT NOT NULL,
                arguments         JSONB NOT NULL DEFAULT '{}'::jsonb,
                execution_context JSONB,
                result            JSONB,
                status            TEXT NOT NULL DEFAULT 'running'
                                  CHECK (status IN ('proposed', 'approved', 'running', 'succeeded', 'failed', 'skipped')),
                requires_approval BOOLEAN NOT NULL DEFAULT FALSE,
                approved_by       TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
                finished_at       TIMESTAMPTZ
            )
            """
        )
        conn.execute(
            "ALTER TABLE assistant_tool_calls "
            "ADD COLUMN IF NOT EXISTS execution_context JSONB"
        )
        # Migrate database local đã có table từ phase read-only.
        constraint = conn.execute(
            """
            SELECT pg_get_constraintdef(oid) AS definition
            FROM pg_constraint
            WHERE conrelid = 'assistant_tool_calls'::regclass
              AND conname = 'assistant_tool_calls_status_check'
            """
        ).fetchone()
        if constraint and "proposed" not in constraint["definition"]:
            conn.execute(
                "ALTER TABLE assistant_tool_calls "
                "DROP CONSTRAINT assistant_tool_calls_status_check"
            )
            conn.execute(
                """
                ALTER TABLE assistant_tool_calls
                ADD CONSTRAINT assistant_tool_calls_status_check
                CHECK (status IN ('proposed', 'approved', 'running', 'succeeded', 'failed', 'skipped'))
                """
            )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_assistant_sessions_owner "
            "ON assistant_sessions(project_slug, user_id, updated_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_assistant_messages_session "
            "ON assistant_messages(session_id, created_at, id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_assistant_tool_calls_session "
            "ON assistant_tool_calls(session_id, created_at, id)"
        )


def create_session(
    project_slug: str, user_id: str, model_code: Optional[str] = None
) -> dict[str, Any]:
    session_id = uuid.uuid4().hex
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO assistant_sessions
                (id, project_slug, user_id, model_code, prompt_version)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, project_slug, title, status, model_code, prompt_version,
                      created_at, updated_at
            """,
            (session_id, project_slug, user_id, model_code, PROMPT_VERSION),
        ).fetchone()


def list_sessions(project_slug: str, user_id: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT id, project_slug, title, status, model_code, prompt_version,
               created_at, updated_at
        FROM assistant_sessions
        WHERE project_slug = %s AND user_id = %s
        ORDER BY updated_at DESC
        LIMIT 100
        """,
        (project_slug, user_id),
    )


def find_session(
    session_id: str, project_slug: str, user_id: str
) -> Optional[dict[str, Any]]:
    return row1(
        """
        SELECT id, project_slug, title, status, model_code, prompt_version,
               created_at, updated_at
        FROM assistant_sessions
        WHERE id = %s AND project_slug = %s AND user_id = %s
        """,
        (session_id, project_slug, user_id),
    )


def update_session_model(
    session_id: str,
    project_slug: str,
    user_id: str,
    model_code: Optional[str],
) -> Optional[dict[str, Any]]:
    """Đổi model từ lượt chat kế tiếp; messages/tool calls cũ được giữ nguyên."""
    with db() as conn:
        return conn.execute(
            """
            UPDATE assistant_sessions
            SET model_code = %s, updated_at = now()
            WHERE id = %s AND project_slug = %s AND user_id = %s
            RETURNING id, project_slug, title, status, model_code, prompt_version,
                      created_at, updated_at
            """,
            (model_code, session_id, project_slug, user_id),
        ).fetchone()


def delete_session(session_id: str, project_slug: str, user_id: str) -> bool:
    with db() as conn:
        deleted = conn.execute(
            """
            DELETE FROM assistant_sessions
            WHERE id = %s AND project_slug = %s AND user_id = %s
            RETURNING id
            """,
            (session_id, project_slug, user_id),
        ).fetchone()
    return deleted is not None


def list_messages(session_id: str, limit: int = 100) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT id, role, content, context_snapshot, status, created_at
        FROM (
            SELECT id, role, content, context_snapshot, status, created_at
            FROM assistant_messages
            WHERE session_id = %s
            ORDER BY created_at DESC, id DESC
            LIMIT %s
        ) recent
        ORDER BY created_at, id
        """,
        (session_id, limit),
    )


def append_message(
    session_id: str,
    role: str,
    content: str,
    *,
    context_snapshot: Optional[dict[str, Any]] = None,
    status: str = "completed",
) -> dict[str, Any]:
    message_id = uuid.uuid4().hex
    with db() as conn:
        message = conn.execute(
            """
            INSERT INTO assistant_messages
                (id, session_id, role, content, context_snapshot, status)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, role, content, context_snapshot, status, created_at
            """,
            (
                message_id,
                session_id,
                role,
                content,
                Jsonb(context_snapshot) if context_snapshot is not None else None,
                status,
            ),
        ).fetchone()
        title_sql = ""
        params: tuple[Any, ...]
        if role == "user":
            title = " ".join(content.split())[:80]
            title_sql = (
                ", title = CASE WHEN title = 'Cuộc trò chuyện mới' "
                "THEN %s ELSE title END"
            )
            params = (title, session_id)
        else:
            params = (session_id,)
        conn.execute(
            f"UPDATE assistant_sessions SET updated_at = now(){title_sql} WHERE id = %s",
            params,
        )
    return message


def start_tool_call(
    session_id: str, tool_call_id: str, name: str, arguments: dict[str, Any]
) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO assistant_tool_calls (id, session_id, name, arguments, status)
            VALUES (%s, %s, %s, %s, 'running')
            ON CONFLICT (id) DO NOTHING
            """,
            (tool_call_id, session_id, name, Jsonb(arguments)),
        )


def propose_tool_call(
    session_id: str,
    tool_call_id: str,
    name: str,
    arguments: dict[str, Any],
    proposal: dict[str, Any],
    execution_context: Optional[dict[str, Any]] = None,
) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO assistant_tool_calls
                (id, session_id, name, arguments, execution_context, result,
                 status, requires_approval)
            VALUES (%s, %s, %s, %s, %s, %s, 'proposed', TRUE)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                tool_call_id,
                session_id,
                name,
                Jsonb(arguments),
                Jsonb(execution_context) if execution_context else None,
                Jsonb({"proposal": proposal}),
            ),
        )


def find_tool_call(session_id: str, tool_call_id: str) -> Optional[dict[str, Any]]:
    return row1(
        """
        SELECT id, session_id, name, arguments, result, status,
               requires_approval, approved_by, created_at, finished_at
        FROM assistant_tool_calls
        WHERE session_id = %s AND id = %s
        """,
        (session_id, tool_call_id),
    )


def list_tool_calls(session_id: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT id, name, arguments, result, status, requires_approval,
               created_at, finished_at
        FROM assistant_tool_calls
        WHERE session_id = %s
        ORDER BY created_at, id
        """,
        (session_id,),
    )


def get_tool_execution_context(
    session_id: str, tool_call_id: str
) -> Optional[dict[str, Any]]:
    record = row1(
        """
        SELECT execution_context
        FROM assistant_tool_calls
        WHERE session_id = %s AND id = %s
        """,
        (session_id, tool_call_id),
    )
    return record.get("execution_context") if record else None


def decide_tool_call(
    session_id: str,
    tool_call_id: str,
    decision: str,
    approved_by: str,
) -> tuple[dict[str, Any] | None, bool]:
    """Atomically claim proposal. `claimed=False` khiến retry/double-click không chạy lại."""
    target_status = "running" if decision == "approve" else "skipped"
    with db() as conn:
        claimed = conn.execute(
            """
            UPDATE assistant_tool_calls
            SET status = %s,
                approved_by = CASE WHEN %s = 'approve' THEN %s ELSE approved_by END,
                finished_at = CASE WHEN %s = 'skip' THEN now() ELSE finished_at END
            WHERE session_id = %s AND id = %s AND status = 'proposed'
            RETURNING id, session_id, name, arguments, result, status,
                      requires_approval, approved_by, created_at, finished_at
            """,
            (
                target_status,
                decision,
                approved_by,
                decision,
                session_id,
                tool_call_id,
            ),
        ).fetchone()
        if claimed:
            return claimed, True
        current = conn.execute(
            """
            SELECT id, session_id, name, arguments, result, status,
                   requires_approval, approved_by, created_at, finished_at
            FROM assistant_tool_calls
            WHERE session_id = %s AND id = %s
            """,
            (session_id, tool_call_id),
        ).fetchone()
        return current, False


def finish_tool_call(
    session_id: str, tool_call_id: str, result: dict[str, Any]
) -> None:
    status = "succeeded" if result.get("ok") else "failed"
    with db() as conn:
        payload = Jsonb(result)
        conn.execute(
            """
            UPDATE assistant_tool_calls
            SET result = CASE
                    WHEN requires_approval THEN
                        COALESCE(result, '{}'::jsonb) || jsonb_build_object('execution', %s::jsonb)
                    ELSE %s::jsonb
                END,
                status = %s,
                finished_at = now()
            WHERE id = %s AND session_id = %s
            """,
            (payload, payload, status, tool_call_id, session_id),
        )
