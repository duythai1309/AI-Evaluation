"""Online Eval — bootstrap cột/bảng phụ cho các database đã tồn tại."""
from __future__ import annotations

from ...db import db


def ensure_online_columns() -> None:
    with db() as conn:
        # Kết quả từng case đã được chuẩn hoá trong online_eval_traces.
        conn.execute("ALTER TABLE online_evals DROP COLUMN IF EXISTS detail")
        conn.execute("ALTER TABLE online_evals ADD COLUMN IF NOT EXISTS insight_summary JSONB")
        conn.execute("ALTER TABLE online_sessions ADD COLUMN IF NOT EXISTS dataset_code TEXT")
        conn.execute("ALTER TABLE online_sessions ADD COLUMN IF NOT EXISTS connector_id TEXT")
        conn.execute("ALTER TABLE online_sessions ADD COLUMN IF NOT EXISTS langfuse_config_id TEXT")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS online_langfuse_configs (
                id TEXT PRIMARY KEY,
                project_slug TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
                name TEXT NOT NULL,
                host TEXT NOT NULL,
                public_key TEXT NOT NULL,
                secret_key TEXT NOT NULL,
                environment TEXT NOT NULL DEFAULT 'production',
                enabled BOOLEAN NOT NULL DEFAULT TRUE,
                last_sync_at TIMESTAMPTZ,
                last_error TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS online_langfuse_logs (
                id TEXT PRIMARY KEY,
                project_slug TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
                config_id TEXT NOT NULL REFERENCES online_langfuse_configs(id) ON DELETE CASCADE,
                trace_id TEXT NOT NULL,
                session_id TEXT,
                user_id TEXT,
                input_text TEXT,
                output_text TEXT,
                metadata JSONB,
                started_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE(project_slug, config_id, trace_id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS online_eval_traces (
                id BIGSERIAL PRIMARY KEY,
                online_eval_id TEXT NOT NULL REFERENCES online_evals(id) ON DELETE CASCADE,
                trace TEXT NOT NULL,
                session TEXT,
                "user" TEXT,
                topic TEXT,
                turns INTEGER NOT NULL DEFAULT 1,
                turn_type TEXT,
                worst_criterion TEXT,
                worst_pct NUMERIC(5,2),
                ttlt TEXT,
                event_time TIMESTAMPTZ,
                verdict TEXT,
                score NUMERIC(6,4),
                judge NUMERIC(6,4),
                reason TEXT,
                input TEXT,
                output TEXT,
                output_text TEXT,
                criteria_scores JSONB,
                criteria_reasons JSONB,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE (online_eval_id, trace)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_eval "
            "ON online_eval_traces(online_eval_id)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_verdict "
            "ON online_eval_traces(online_eval_id, verdict)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_score "
            "ON online_eval_traces(online_eval_id, score)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_session "
            "ON online_eval_traces(online_eval_id, session)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_trace "
            "ON online_eval_traces(trace)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_online_eval_traces_row "
            "ON online_eval_traces(online_eval_id, id)"
        )
