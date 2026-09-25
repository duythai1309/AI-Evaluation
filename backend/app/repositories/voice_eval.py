"""PostgreSQL repository for Voice Eval sets, clips, runs, and results."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from ..db import db, row1, rows


CLIP_COLUMNS = """
    id, set_id, filename, mime, size_bytes, reference, annotated_at, created_at
"""
RUN_COLUMNS = """
    id, set_id, name, status, jarvis_config, clips_total, done_count, error_count,
    wer, cer, wake_accuracy, error, created_at, finished_at
"""
RESULT_COLUMNS = """
    r.clip_id, c.filename, COALESCE(r.reference, c.reference) AS reference, r.hypothesis, r.command, r.wake_detected,
    r.wake_expected, r.ref_words, r.subs, r.dels, r.ins, r.wer, r.cer,
    r.alignment, r.engine_meta, r.error, r.latency_ms
"""


def ensure_voice_tables() -> None:
    with db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_sets (
                id TEXT PRIMARY KEY,
                project_slug TEXT NOT NULL,
                name TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_clips (
                id TEXT PRIMARY KEY,
                set_id TEXT NOT NULL REFERENCES voice_sets(id) ON DELETE CASCADE,
                project_slug TEXT NOT NULL,
                filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                mime TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                reference TEXT,
                annotated_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_runs (
                id TEXT PRIMARY KEY,
                set_id TEXT NOT NULL REFERENCES voice_sets(id) ON DELETE CASCADE,
                project_slug TEXT NOT NULL,
                name TEXT NOT NULL,
                status TEXT NOT NULL,
                jarvis_config JSONB NOT NULL DEFAULT '{}'::jsonb,
                clips_total INTEGER NOT NULL DEFAULT 0,
                done_count INTEGER NOT NULL DEFAULT 0,
                error_count INTEGER NOT NULL DEFAULT 0,
                wer REAL,
                cer REAL,
                wake_accuracy REAL,
                error TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                finished_at TIMESTAMPTZ
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS voice_results (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES voice_runs(id) ON DELETE CASCADE,
                clip_id TEXT NOT NULL REFERENCES voice_clips(id) ON DELETE CASCADE,
                hypothesis TEXT,
                command TEXT,
                wake_detected BOOLEAN,
                wake_expected BOOLEAN,
                ref_words INTEGER NOT NULL DEFAULT 0,
                subs INTEGER NOT NULL DEFAULT 0,
                dels INTEGER NOT NULL DEFAULT 0,
                ins INTEGER NOT NULL DEFAULT 0,
                wer REAL,
                cer REAL,
                alignment JSONB NOT NULL DEFAULT '[]'::jsonb,
                engine_meta JSONB NOT NULL DEFAULT '{}'::jsonb,
                error TEXT,
                latency_ms INTEGER,
                UNIQUE (run_id, clip_id)
            )
            """
        )
        # Reference tại thời điểm chạy; bảng tạo trước bản này chưa có cột.
        conn.execute("ALTER TABLE voice_results ADD COLUMN IF NOT EXISTS reference TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_voice_sets_project ON voice_sets(project_slug, created_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_voice_clips_set ON voice_clips(set_id, created_at)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_voice_runs_project ON voice_runs(project_slug, created_at DESC)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_voice_results_run ON voice_results(run_id, clip_id)"
        )


def list_sets(slug: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT s.id, s.name, s.created_at,
               count(DISTINCT c.id)::int AS clips_total,
               count(DISTINCT c.id) FILTER (
                   WHERE c.reference IS NOT NULL AND btrim(c.reference) <> ''
               )::int AS annotated_count,
               CASE WHEN lr.id IS NULL THEN NULL ELSE jsonb_build_object(
                   'id', lr.id, 'name', lr.name, 'wer', lr.wer,
                   'status', lr.status, 'created_at', lr.created_at
               ) END AS last_run
        FROM voice_sets s
        LEFT JOIN voice_clips c ON c.set_id = s.id
        LEFT JOIN LATERAL (
            SELECT id, name, wer, status, created_at
            FROM voice_runs WHERE set_id = s.id ORDER BY created_at DESC LIMIT 1
        ) lr ON TRUE
        WHERE s.project_slug = %s
        GROUP BY s.id, s.name, s.created_at, lr.id, lr.name, lr.wer, lr.status, lr.created_at
        ORDER BY s.created_at DESC
        """,
        (slug,),
    )


def create_set(set_id: str, slug: str, name: str) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO voice_sets (id, project_slug, name) VALUES (%s, %s, %s)
            RETURNING id, name, created_at
            """,
            (set_id, slug, name),
        ).fetchone()


def find_set(slug: str, set_id: str) -> dict[str, Any] | None:
    return row1(
        "SELECT id, name, created_at FROM voice_sets WHERE project_slug = %s AND id = %s",
        (slug, set_id),
    )


def update_set(slug: str, set_id: str, name: str) -> dict[str, Any] | None:
    with db() as conn:
        return conn.execute(
            """
            UPDATE voice_sets SET name = %s WHERE project_slug = %s AND id = %s
            RETURNING id, name, created_at
            """,
            (name, slug, set_id),
        ).fetchone()


def delete_set(slug: str, set_id: str) -> list[str] | None:
    with db() as conn:
        found = conn.execute(
            "SELECT id FROM voice_sets WHERE project_slug = %s AND id = %s",
            (slug, set_id),
        ).fetchone()
        if found is None:
            return None
        paths = [
            item["stored_path"]
            for item in conn.execute("SELECT stored_path FROM voice_clips WHERE set_id = %s", (set_id,))
        ]
        conn.execute("DELETE FROM voice_sets WHERE id = %s", (set_id,))
        return paths


def list_clips(slug: str, set_id: str, *, only_annotated: bool = False) -> list[dict[str, Any]]:
    predicate = " AND reference IS NOT NULL AND btrim(reference) <> ''" if only_annotated else ""
    return rows(
        f"""
        SELECT {CLIP_COLUMNS}, stored_path
        FROM voice_clips
        WHERE project_slug = %s AND set_id = %s {predicate}
        ORDER BY created_at, id
        """,
        (slug, set_id),
    )


def create_clip(
    clip_id: str,
    set_id: str,
    slug: str,
    filename: str,
    stored_path: str,
    mime: str,
    size_bytes: int,
) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            f"""
            INSERT INTO voice_clips
                (id, set_id, project_slug, filename, stored_path, mime, size_bytes)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING {CLIP_COLUMNS}
            """,
            (clip_id, set_id, slug, filename, stored_path, mime, size_bytes),
        ).fetchone()


def find_clip(slug: str, clip_id: str) -> dict[str, Any] | None:
    return row1(
        f"SELECT {CLIP_COLUMNS}, stored_path FROM voice_clips WHERE project_slug = %s AND id = %s",
        (slug, clip_id),
    )


def update_clip_reference(slug: str, clip_id: str, reference: str | None) -> dict[str, Any] | None:
    annotated = bool(reference and reference.strip())
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE voice_clips
            SET reference = %s, annotated_at = CASE WHEN %s THEN now() ELSE NULL END
            WHERE project_slug = %s AND id = %s
            RETURNING {CLIP_COLUMNS}
            """,
            (reference, annotated, slug, clip_id),
        ).fetchone()


def delete_clip(slug: str, clip_id: str) -> str | None:
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM voice_clips WHERE project_slug = %s AND id = %s RETURNING stored_path",
            (slug, clip_id),
        ).fetchone()
        return deleted["stored_path"] if deleted else None


def create_run(
    run_id: str,
    set_id: str,
    slug: str,
    name: str,
    jarvis_config: dict[str, Any],
    clips_total: int,
) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            f"""
            INSERT INTO voice_runs
                (id, set_id, project_slug, name, status, jarvis_config, clips_total)
            VALUES (%s, %s, %s, %s, 'queued', %s::jsonb, %s)
            RETURNING {RUN_COLUMNS}
            """,
            (run_id, set_id, slug, name, json.dumps(jarvis_config), clips_total),
        ).fetchone()


def list_runs(slug: str, set_id: str | None = None) -> list[dict[str, Any]]:
    if set_id:
        return rows(
            f"SELECT {RUN_COLUMNS} FROM voice_runs "
            "WHERE project_slug = %s AND set_id = %s ORDER BY created_at DESC",
            (slug, set_id),
        )
    return rows(
        f"SELECT {RUN_COLUMNS} FROM voice_runs WHERE project_slug = %s ORDER BY created_at DESC",
        (slug,),
    )


def find_run(slug: str, run_id: str) -> dict[str, Any] | None:
    return row1(
        f"SELECT {RUN_COLUMNS} FROM voice_runs WHERE project_slug = %s AND id = %s",
        (slug, run_id),
    )


def update_run(run_id: str, **fields: Any) -> None:
    if not fields:
        return
    values: list[Any] = []
    assignments: list[str] = []
    for name, value in fields.items():
        assignments.append(f"{name} = %s")
        values.append(json.dumps(value) if name == "jarvis_config" else value)
    with db() as conn:
        conn.execute(
            f"UPDATE voice_runs SET {', '.join(assignments)} WHERE id = %s",
            (*values, run_id),
        )


def delete_run(slug: str, run_id: str) -> bool:
    with db() as conn:
        return (
            conn.execute(
                "DELETE FROM voice_runs WHERE project_slug = %s AND id = %s RETURNING id",
                (slug, run_id),
            ).fetchone()
            is not None
        )


def save_result(result_id: str, run_id: str, clip_id: str, result: dict[str, Any]) -> None:
    with db() as conn:
        conn.execute(
            """
            INSERT INTO voice_results (
                id, run_id, clip_id, reference, hypothesis, command, wake_detected, wake_expected,
                ref_words, subs, dels, ins, wer, cer, alignment, engine_meta, error, latency_ms
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s::jsonb, %s::jsonb, %s, %s
            )
            ON CONFLICT (run_id, clip_id) DO UPDATE SET
                reference = EXCLUDED.reference, hypothesis = EXCLUDED.hypothesis, command = EXCLUDED.command,
                wake_detected = EXCLUDED.wake_detected, wake_expected = EXCLUDED.wake_expected,
                ref_words = EXCLUDED.ref_words, subs = EXCLUDED.subs, dels = EXCLUDED.dels,
                ins = EXCLUDED.ins, wer = EXCLUDED.wer, cer = EXCLUDED.cer,
                alignment = EXCLUDED.alignment, engine_meta = EXCLUDED.engine_meta,
                error = EXCLUDED.error, latency_ms = EXCLUDED.latency_ms
            """,
            (
                result_id,
                run_id,
                clip_id,
                result.get("reference"),
                result.get("hypothesis"),
                result.get("command"),
                result.get("wake_detected"),
                result.get("wake_expected"),
                result.get("ref_words", 0),
                result.get("subs", 0),
                result.get("dels", 0),
                result.get("ins", 0),
                result.get("wer"),
                result.get("cer"),
                json.dumps(result.get("alignment") or []),
                json.dumps(result.get("engine_meta") or {}),
                result.get("error"),
                result.get("latency_ms"),
            ),
        )


def list_results(run_id: str) -> list[dict[str, Any]]:
    return rows(
        f"""
        SELECT {RESULT_COLUMNS}
        FROM voice_results r
        JOIN voice_clips c ON c.id = r.clip_id
        WHERE r.run_id = %s
        ORDER BY c.created_at, c.id
        """,
        (run_id,),
    )


def find_runs(slug: str, run_ids: list[str]) -> list[dict[str, Any]]:
    if not run_ids:
        return []
    return rows(
        f"SELECT {RUN_COLUMNS} FROM voice_runs WHERE project_slug = %s AND id = ANY(%s)",
        (slug, run_ids),
    )
