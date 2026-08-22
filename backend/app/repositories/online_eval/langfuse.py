"""Online Eval — cấu hình + log Langfuse (online_langfuse_configs / online_langfuse_logs)."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ...db import db, row1, rows
from ...schemas.online_eval import LangfuseConfigPayload


def find_langfuse_configs(slug: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT id, name, host, environment, enabled, last_sync_at, last_error,
               (secret_key IS NOT NULL) AS has_secret
        FROM online_langfuse_configs WHERE project_slug = %s ORDER BY name
        """,
        (slug,),
    )


def find_langfuse_config(slug: str, config_id: str) -> Optional[dict[str, Any]]:
    return row1(
        "SELECT * FROM online_langfuse_configs WHERE project_slug = %s AND id = %s",
        (slug, config_id),
    )


def create_langfuse_config(slug: str, payload: LangfuseConfigPayload) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO online_langfuse_configs
                (id, project_slug, name, host, public_key, secret_key, environment)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, name, host, environment, enabled, last_sync_at, last_error,
                      (secret_key IS NOT NULL) AS has_secret
            """,
            (
                f"lf-{uuid.uuid4().hex[:8]}", slug, payload.name.strip(),
                payload.host.rstrip("/"), payload.public_key.strip(),
                payload.secret_key.strip(), payload.environment,
            ),
        ).fetchone()


def update_langfuse_config(slug: str, config_id: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    current = find_langfuse_config(slug, config_id)
    if current is None:
        return None
    secret = changes.get("secret_key") or current["secret_key"]
    with db() as conn:
        return conn.execute(
            """
            UPDATE online_langfuse_configs SET
                name = %s,
                host = %s,
                public_key = %s,
                secret_key = %s,
                environment = %s,
                enabled = COALESCE(%s, enabled)
            WHERE project_slug = %s AND id = %s
            RETURNING id, name, host, environment, enabled, last_sync_at, last_error,
                      (secret_key IS NOT NULL) AS has_secret
            """,
            (
                str(changes.get("name") or current["name"]).strip(),
                str(changes.get("host") or current["host"]).rstrip("/"),
                str(changes.get("public_key") or current["public_key"]).strip(),
                secret,
                changes.get("environment") or current["environment"],
                changes.get("enabled"),
                slug,
                config_id,
            ),
        ).fetchone()


def save_langfuse_error(config_id: str, error: str) -> None:
    with db() as conn:
        conn.execute("UPDATE online_langfuse_configs SET last_error = %s WHERE id = %s", (error, config_id))


def touch_langfuse_sync(config_id: str) -> None:
    with db() as conn:
        conn.execute("UPDATE online_langfuse_configs SET last_sync_at = now(), last_error = NULL WHERE id = %s", (config_id,))


def upsert_langfuse_log(
    slug: str,
    config_id: str,
    trace_id: str,
    session_id: Optional[str],
    user_id: Optional[str],
    input_text: str,
    output_text: str,
    metadata_json: str,
    started_at: Optional[str],
) -> None:
    with db() as conn:
        saved = conn.execute(
            """
            INSERT INTO online_langfuse_logs
                (id, project_slug, config_id, trace_id, session_id, user_id,
                 input_text, output_text, metadata, started_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
            ON CONFLICT (project_slug, config_id, trace_id) DO UPDATE SET
                session_id = EXCLUDED.session_id,
                user_id = EXCLUDED.user_id,
                input_text = COALESCE(NULLIF(EXCLUDED.input_text, ''), online_langfuse_logs.input_text),
                output_text = COALESCE(NULLIF(EXCLUDED.output_text, ''), online_langfuse_logs.output_text),
                metadata = EXCLUDED.metadata,
                started_at = EXCLUDED.started_at
            RETURNING input_text, output_text
            """,
            (
                f"lflog-{uuid.uuid4().hex[:10]}", slug, config_id, trace_id,
                session_id, user_id, input_text, output_text, metadata_json, started_at,
            ),
        ).fetchone()
        saved_input = saved["input_text"] if saved else input_text
        saved_output = saved["output_text"] if saved else output_text
        # Langfuse logs are the source of truth for trace I/O. Repair rows from
        # earlier runs as well, since old scoring code could copy output into
        # input or blank output when the judge failed.
        conn.execute(
            """
            UPDATE online_eval_traces AS trace
            SET input = %s,
                output = %s,
                output_text = %s
            WHERE trace.trace = %s
              AND EXISTS (
                  SELECT 1
                  FROM online_evals AS run
                  WHERE run.id = trace.online_eval_id
                    AND run.project_slug = %s
              )
            """,
            (saved_input, saved_output, saved_output, trace_id, slug),
        )


def find_langfuse_logs(slug: str, config_id: str, limit: int) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT trace_id AS row_id,
               input_text AS source_input_text,
               output_text AS source_output_text,
               started_at AS source_started_at,
               jsonb_build_object(
                 'input', input_text,
                 'output', output_text,
                 'user_id', user_id,
                 'session_id', session_id,
                 'topic', COALESCE(metadata->>'name', metadata->>'url', 'Langfuse trace')
               ) AS data
        FROM online_langfuse_logs
        WHERE project_slug = %s AND config_id = %s
        ORDER BY started_at DESC NULLS LAST, created_at DESC
        LIMIT %s
        """,
        (slug, config_id, limit),
    )
