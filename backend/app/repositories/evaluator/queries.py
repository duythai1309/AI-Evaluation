"""Evaluator — truy vấn đọc bảng evaluators + evaluator_versions (PostgreSQL)."""
from __future__ import annotations

from typing import Any, Optional

from ...db import row1, rows
from .base import EVAL_COLS


def find_codes(slug: str) -> set[str]:
    """Tập code evaluator đã có trong DB (dùng để bỏ qua khi import tay backend/metrics/)."""
    return {r["code"] for r in rows("SELECT code FROM evaluators WHERE project_slug = %s", (slug,))}


def find_all_with_content(slug: str) -> list[dict[str, Any]]:
    """Danh sách evaluator kèm TOÀN BỘ nội dung version mới nhất (skill_md + rubrics + reference).

    Khác `find_all_with_rubrics` (không lấy skill_md/reference): dùng cho loader
    MetricDefinition — thứ trước đây đọc từng folder trong backend/metrics/.
    """
    return rows(
        """
        SELECT e.name, e.code, e.tags, e.source, e.status,
               v.version, v.skill_md, v.rubrics, v.reference
        FROM evaluators e
        LEFT JOIN LATERAL (
            SELECT version, skill_md, rubrics, reference FROM evaluator_versions
            WHERE evaluator_id = e.id ORDER BY created_at DESC LIMIT 1
        ) v ON TRUE
        WHERE e.project_slug = %s
        ORDER BY e.code
        """,
        (slug,),
    )


def find_all_with_version(slug: str) -> list[dict[str, Any]]:
    """Danh sách evaluator + thông tin version hiện tại (cột Output/Version của bảng)."""
    return rows(
        """
        SELECT e.id, e.name, e.code, e.description, e.tags, e.source, e.status,
               e.updated_at, v.version, v.rubrics ->> 'outputFormat' AS output,
               v.rubrics ->> 'kind' AS kind
        FROM evaluators e
        LEFT JOIN LATERAL (
            SELECT version, rubrics FROM evaluator_versions
            WHERE evaluator_id = e.id ORDER BY created_at DESC LIMIT 1
        ) v ON TRUE
        WHERE e.project_slug = %s
        ORDER BY e.source DESC, e.updated_at DESC
        """,
        (slug,),
    )


def find_one(slug: str, code: str) -> Optional[dict[str, Any]]:
    return row1(
        f"SELECT {EVAL_COLS} FROM evaluators WHERE project_slug = %s AND code = %s", (slug, code)
    )


def find_versions(evaluator_id: str) -> list[dict[str, Any]]:
    return rows(
        """
        SELECT version, note, created_at FROM evaluator_versions
        WHERE evaluator_id = %s ORDER BY created_at DESC
        """,
        (evaluator_id,),
    )


def find_version_content(evaluator_id: str, version: str) -> Optional[dict[str, Any]]:
    return row1(
        """
        SELECT version, note, skill_md, rubrics, reference, created_at
        FROM evaluator_versions WHERE evaluator_id = %s AND version = %s
        """,
        (evaluator_id, version),
    )


def find_all_with_rubrics(slug: str) -> list[dict[str, Any]]:
    """Danh sách evaluator kèm RUBRIC ĐẦY ĐỦ của version mới nhất.

    Khác `find_all_with_version` (chỉ lấy outputFormat cho cột bảng): Data Builder
    cần đọc `input_variables`, `criteria`, `rating_rubric`, `out_of_scope` của cả
    catalog trong một lượt để dựng màn chọn loại eval.
    """
    return rows(
        """
        SELECT e.name, e.code, e.description, e.tags, e.source, e.status,
               v.version, v.rubrics
        FROM evaluators e
        LEFT JOIN LATERAL (
            SELECT version, rubrics FROM evaluator_versions
            WHERE evaluator_id = e.id ORDER BY created_at DESC LIMIT 1
        ) v ON TRUE
        WHERE e.project_slug = %s
        ORDER BY e.code
        """,
        (slug,),
    )


def find_criteria(slug: str, name_or_code: str) -> Optional[dict[str, Any]]:
    """skill_md + rubrics của version mới nhất, tra theo tên hoặc code evaluator."""
    return row1(
        """
        SELECT ver.skill_md, ver.rubrics, ver.reference
        FROM evaluators e
        JOIN evaluator_versions ver ON ver.evaluator_id = e.id
        WHERE e.project_slug = %s AND (lower(e.name) = lower(%s) OR e.code = %s)
        ORDER BY ver.created_at DESC LIMIT 1
        """,
        (slug, name_or_code, name_or_code),
    )
