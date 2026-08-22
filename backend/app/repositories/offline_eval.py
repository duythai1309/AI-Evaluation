"""Repository Offline Eval — bảng offline_evals (PostgreSQL): run chấm điểm offline."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from ..db import db, row1, rows

RUN_COLS = """
    id, name, dataset, dataset_code, evaluator_set, evaluation_set, avg_score,
    status, rows_total, done_count, pass_count, fail_count, error, insight_summary, created_at
"""

LIST_COLS = """
    id, name, dataset, dataset_code, evaluator_set, avg_score, status,
    rows_total, done_count, pass_count, fail_count, error, created_at
"""


def _next_run_name(preferred: str, existing: list[str]) -> str:
    """Tên kiểu Windows: Foo, Foo (1), Foo (2)...; so khớp không phân biệt hoa thường."""
    base = preferred.strip()
    used = {str(name).strip().casefold() for name in existing}
    if base.casefold() not in used:
        return base
    n = 1
    while f"{base} ({n})".casefold() in used:
        n += 1
    return f"{base} ({n})"


def find_all(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {LIST_COLS} FROM offline_evals WHERE project_slug = %s "
        "ORDER BY created_at DESC NULLS LAST",
        (slug,),
    )


def find_by_evaluation_set(slug: str, set_id: str) -> list[dict[str, Any]]:
    """Các run từng/chưa hoàn tất dùng set — phục vụ impact check trước khi xóa."""
    return rows(
        """
        SELECT id, name, status, created_at
        FROM offline_evals
        WHERE project_slug = %s AND evaluation_set = %s
        ORDER BY created_at DESC NULLS LAST
        """,
        (slug, set_id),
    )


def find_detail(slug: str, run_id: str) -> Optional[dict[str, Any]]:
    """Run metadata; kết quả từng row được đọc từ bảng riêng."""
    run = row1(
        f"SELECT {RUN_COLS} FROM offline_evals WHERE project_slug = %s AND id = %s",
        (slug, run_id),
    )
    if run is not None:
        run["results"] = find_results(run_id)
    return run


def find_results(run_id: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT row_index AS index, row_id, input, output, expected, golden,
               judge, criteria_scores, criteria_reasons, score, verdict,
               reason, created_at
        FROM offline_eval_results
        WHERE offline_eval_id = %s
        ORDER BY row_index, id
        """,
        (run_id,),
    )


def upsert_result(run_id: str, result: dict[str, Any]) -> None:
    """Lưu một row chấm; retry cùng run/index sẽ update, không nhân đôi."""
    import json

    with db() as conn:
        conn.execute(
            """
            INSERT INTO offline_eval_results (
                offline_eval_id, row_index, row_id, input, output, expected,
                golden, judge, criteria_scores, criteria_reasons, score,
                verdict, reason
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb,
                %s, %s, %s
            )
            ON CONFLICT (offline_eval_id, row_index) DO UPDATE SET
                row_id = EXCLUDED.row_id, input = EXCLUDED.input,
                output = EXCLUDED.output, expected = EXCLUDED.expected,
                golden = EXCLUDED.golden, judge = EXCLUDED.judge,
                criteria_scores = EXCLUDED.criteria_scores,
                criteria_reasons = EXCLUDED.criteria_reasons,
                score = EXCLUDED.score, verdict = EXCLUDED.verdict,
                reason = EXCLUDED.reason
            """,
            (
                run_id,
                result.get("index", 0),
                result.get("row_id"),
                result.get("input"),
                result.get("output"),
                result.get("expected"),
                result.get("golden"),
                result.get("judge"),
                json.dumps(result.get("criteria_scores") or {}, ensure_ascii=False),
                json.dumps(result.get("criteria_reasons") or {}, ensure_ascii=False),
                result.get("score"),
                result.get("verdict"),
                result.get("reason"),
            ),
        )


def create_run(
    run_id: str,
    slug: str,
    name: str,
    dataset: str,
    dataset_code: str,
    evaluator_set: str,
    evaluation_set_id: Optional[str],
    created_at: datetime,
) -> dict[str, Any]:
    """Tạo run queued; tự thêm hậu tố nếu project đã có run cùng tên.

    Advisory lock giữ bước đọc-tên + insert thành một critical section theo project,
    nên hai request đến đồng thời cũng không thể cùng nhận một tên.
    """
    with db() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (slug,))
        existing = conn.execute(
            "SELECT name FROM offline_evals WHERE project_slug = %s", (slug,)
        ).fetchall()
        name = _next_run_name(name, [row["name"] for row in existing])
        return conn.execute(
            f"""
            INSERT INTO offline_evals (id, project_slug, name, dataset, dataset_code,
                                       evaluator_set, evaluation_set, status, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'queued', %s)
            RETURNING {RUN_COLS}
            """,
            (run_id, slug, name, dataset, dataset_code, evaluator_set, evaluation_set_id, created_at),
        ).fetchone()


def update_run(run_id: str, **fields: Any) -> None:
    """Cập nhật metadata và tiến độ run."""
    sets = ", ".join(f"{k} = %s" for k in fields)
    with db() as conn:
        conn.execute(
            f"UPDATE offline_evals SET {sets} WHERE id = %s",
            (*fields.values(), run_id),
        )


def save_insight(run_id: str, summary: dict[str, Any]) -> None:
    """Cache kết luận LLM cấp run; payload evidence không được lưu ở đây."""
    import json
    with db() as conn:
        conn.execute(
            "UPDATE offline_evals SET insight_summary = %s::jsonb WHERE id = %s",
            (json.dumps(summary, ensure_ascii=False), run_id),
        )


def ensure_results_table() -> None:
    """Tạo bảng row results, backfill JSONB legacy rồi xóa cột results cũ."""
    with db() as conn:
        conn.execute("ALTER TABLE offline_evals ADD COLUMN IF NOT EXISTS insight_summary JSONB")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS offline_eval_results (
                id BIGSERIAL PRIMARY KEY,
                offline_eval_id TEXT NOT NULL REFERENCES offline_evals(id) ON DELETE CASCADE,
                row_index INTEGER NOT NULL,
                row_id TEXT,
                input TEXT,
                output TEXT,
                expected TEXT,
                golden NUMERIC(8,6),
                judge NUMERIC(8,6),
                criteria_scores JSONB NOT NULL DEFAULT '{}'::jsonb,
                criteria_reasons JSONB NOT NULL DEFAULT '{}'::jsonb,
                score NUMERIC(8,6),
                verdict TEXT,
                reason TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                UNIQUE (offline_eval_id, row_index)
            )
            """
        )
        has_legacy = conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = 'offline_evals' AND column_name = 'results'
            ) AS present
            """
        ).fetchone()["present"]
        if has_legacy:
            conn.execute(
                """
                INSERT INTO offline_eval_results (
                    offline_eval_id, row_index, row_id, input, output, expected,
                    golden, judge, criteria_scores, criteria_reasons, score,
                    verdict, reason
                )
                SELECT e.id,
                       COALESCE(NULLIF(item.value->>'index', '')::int, item.ordinality::int - 1),
                       item.value->>'row_id', item.value->>'input', item.value->>'output',
                       item.value->>'expected', NULLIF(item.value->>'golden', '')::numeric,
                       NULLIF(item.value->>'judge', '')::numeric,
                       COALESCE(item.value->'criteria_scores', '{}'::jsonb),
                       COALESCE(item.value->'criteria_reasons', '{}'::jsonb),
                       NULLIF(item.value->>'score', '')::numeric,
                       item.value->>'verdict',
                       COALESCE(item.value->>'reason', item.value->>'details')
                FROM offline_evals e
                CROSS JOIN LATERAL jsonb_array_elements(COALESCE(e.results, '[]'::jsonb))
                    WITH ORDINALITY AS item(value, ordinality)
                ON CONFLICT (offline_eval_id, row_index) DO NOTHING
                """
            )
            conn.execute("ALTER TABLE offline_evals DROP COLUMN results")
        conn.execute("ALTER TABLE offline_eval_results DROP COLUMN IF EXISTS status")
        conn.execute("ALTER TABLE offline_eval_results DROP COLUMN IF EXISTS details")
        conn.execute("ALTER TABLE offline_eval_results DROP COLUMN IF EXISTS cost_usd")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_offline_eval_results_run "
            "ON offline_eval_results(offline_eval_id, row_index)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_offline_eval_results_verdict "
            "ON offline_eval_results(offline_eval_id, verdict)"
        )


def create_adhoc_run(
    run_id: str, slug: str, name: str, avg_score: Optional[float], status: str, created_at: datetime
) -> dict[str, Any]:
    """Run ad-hoc của endpoint LLM-as-a-Judge (không gắn dataset)."""
    with db() as conn:
        return conn.execute(
            """
            INSERT INTO offline_evals (id, project_slug, name, dataset, evaluator_set,
                                       avg_score, status, created_at)
            VALUES (%s, %s, %s, 'ad-hoc', 'llm_score (LLM-as-a-Judge)', %s, %s, %s)
            RETURNING id, name, dataset, evaluator_set, avg_score, status, created_at
            """,
            (run_id, slug, name, avg_score, status, created_at),
        ).fetchone()


def delete(slug: str, run_id: str) -> bool:
    """Xoá run — False nếu không tồn tại."""
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM offline_evals WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, run_id),
        ).fetchone()
    return deleted is not None
