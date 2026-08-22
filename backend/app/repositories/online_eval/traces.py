"""Persistence cho từng trace đã được chấm trong một Online Eval run."""
from __future__ import annotations

import json
from typing import Any

from ...db import db, rows


def find_run_traces(run_id: str) -> list[dict[str, Any]]:
    """Trả log đã chấm, overlay I/O gốc cho các run lấy từ Langfuse.

    ``online_langfuse_logs`` là nguồn chuẩn cho nội dung. Dùng lateral join để
    cả run cũ (được tạo trước khi sửa mapping) cũng trả đúng input/output ngay,
    không phải chờ một lần chấm lại.
    """
    return rows(
        """
        SELECT trace_row.id, trace_row.trace, trace_row.session,
               trace_row."user", trace_row.topic, trace_row.turns,
               trace_row.turn_type, trace_row.worst_criterion,
               trace_row.worst_pct, trace_row.ttlt, trace_row.event_time,
               trace_row.verdict, trace_row.score, trace_row.judge,
               trace_row.reason,
               CASE WHEN source_log.trace_id IS NOT NULL
                    THEN source_log.input_text ELSE trace_row.input END AS input,
               CASE WHEN source_log.trace_id IS NOT NULL
                    THEN source_log.output_text ELSE trace_row.output END AS output,
               CASE WHEN source_log.trace_id IS NOT NULL
                    THEN source_log.output_text ELSE trace_row.output_text END AS output_text,
               trace_row.criteria_scores, trace_row.criteria_reasons,
               trace_row.created_at
        FROM online_eval_traces AS trace_row
        JOIN online_evals AS run ON run.id = trace_row.online_eval_id
        LEFT JOIN LATERAL (
            SELECT log.trace_id, log.input_text, log.output_text
            FROM online_langfuse_logs AS log
            WHERE log.project_slug = run.project_slug
              AND log.trace_id = trace_row.trace
              AND run.source ILIKE 'langfuse%%'
            ORDER BY log.started_at DESC NULLS LAST, log.created_at DESC
            LIMIT 1
        ) AS source_log ON TRUE
        WHERE trace_row.online_eval_id = %s
        ORDER BY trace_row.event_time DESC NULLS LAST, trace_row.id DESC
        """,
        (run_id,),
    )


def upsert_run_trace(run_id: str, trace: dict[str, Any]) -> None:
    """Lưu kết quả trace; chạy lại cùng run/trace sẽ cập nhật thay vì nhân đôi."""
    with db() as conn:
        conn.execute(
            """
            INSERT INTO online_eval_traces (
                online_eval_id, trace, session, "user", topic, turns, turn_type,
                worst_criterion, worst_pct, ttlt, event_time, verdict, score,
                judge, reason, input, output, output_text, criteria_scores,
                criteria_reasons
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s::jsonb, %s::jsonb
            )
            ON CONFLICT (online_eval_id, trace) DO UPDATE SET
                session = EXCLUDED.session,
                "user" = EXCLUDED."user",
                topic = EXCLUDED.topic,
                turns = EXCLUDED.turns,
                turn_type = EXCLUDED.turn_type,
                worst_criterion = EXCLUDED.worst_criterion,
                worst_pct = EXCLUDED.worst_pct,
                ttlt = EXCLUDED.ttlt,
                event_time = EXCLUDED.event_time,
                verdict = EXCLUDED.verdict,
                score = EXCLUDED.score,
                judge = EXCLUDED.judge,
                reason = EXCLUDED.reason,
                input = EXCLUDED.input,
                output = EXCLUDED.output,
                output_text = EXCLUDED.output_text,
                criteria_scores = EXCLUDED.criteria_scores,
                criteria_reasons = EXCLUDED.criteria_reasons
            """,
            (
                run_id,
                trace["trace"],
                trace.get("session"),
                trace.get("user"),
                trace.get("topic"),
                trace.get("turns", 1),
                trace.get("turn_type"),
                trace.get("worst_criterion"),
                trace.get("worst_pct"),
                trace.get("ttlt"),
                trace.get("event_time"),
                trace.get("verdict"),
                trace.get("score"),
                trace.get("judge"),
                trace.get("reason"),
                trace.get("input"),
                trace.get("output"),
                trace.get("output_text"),
                json.dumps(trace.get("criteria_scores") or {}, ensure_ascii=False),
                json.dumps(trace.get("criteria_reasons") or {}, ensure_ascii=False),
            ),
        )
