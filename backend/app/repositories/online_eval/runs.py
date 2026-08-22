"""Online Eval — lần chạy online (online_evals): từng lần chạy sinh ra từ phiên."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from ...db import db, row1, rows


def find_runs(slug: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT e.id, e.name, e.source, e.avg_score,
               CASE WHEN COUNT(t.id) > 0
                    THEN round(100.0 * COUNT(t.id) FILTER (WHERE t.verdict = 'Đạt') / COUNT(t.id))::int
                    ELSE NULL END AS pass_rate,
               CASE WHEN COUNT(t.id) > 0
                    THEN CONCAT(COUNT(t.id) FILTER (WHERE t.verdict = 'Đạt'), '/', COUNT(t.id), ' case đạt')
                    ELSE NULL END AS pass_label,
               e.status, e.progress, e.started_at
        FROM online_evals e
        LEFT JOIN online_eval_traces t ON t.online_eval_id = e.id
        WHERE e.project_slug = %s
        GROUP BY e.id
        ORDER BY e.started_at DESC NULLS LAST
        """,
        (slug,),
    )


def find_run(slug: str, eval_id: str) -> Optional[dict[str, Any]]:
    """Metadata của một lần chạy; logs được đọc từ online_eval_traces."""
    return row1(
        """
        SELECT id, name, source, avg_score, status, progress, insight_summary, started_at
        FROM online_evals WHERE project_slug = %s AND id = %s
        """,
        (slug, eval_id),
    )


def delete_run(slug: str, eval_id: str) -> bool:
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM online_evals WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, eval_id),
        ).fetchone()
    return deleted is not None


def create_run(
    run_id: str, slug: str, name: str, source: str, started_at: datetime
) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO online_evals (id, project_slug, name, source, status, progress, started_at)
            VALUES (%s, %s, %s, %s, 'running', 5, %s)
            RETURNING id, name, status, progress
            """,
            (run_id, slug, name, source, started_at),
        ).fetchone()


def set_run_progress(run_id: str, progress: int) -> None:
    with db() as conn:
        conn.execute("UPDATE online_evals SET progress = %s WHERE id = %s", (progress, run_id))


def finish_run(run_id: str, avg_score: Optional[float]) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE online_evals SET status = 'done', progress = 100, avg_score = %s WHERE id = %s",
            (avg_score, run_id),
        )


def fail_run(run_id: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE online_evals SET status = 'failed', progress = 100 WHERE id = %s",
            (run_id,),
        )


def save_insight(run_id: str, summary: dict[str, Any]) -> None:
    import json
    with db() as conn:
        conn.execute(
            "UPDATE online_evals SET insight_summary = %s::jsonb WHERE id = %s",
            (json.dumps(summary, ensure_ascii=False), run_id),
        )
