"""Evaluator — ghi bảng evaluators + evaluator_versions (tạo/sửa/snapshot/xoá)."""
from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from ...db import db
from .base import EVAL_COLS, _insert, _unique_code, next_version


def create(
    slug: str,
    *,
    name: str,
    code_base: str,
    description: Optional[str],
    tags: list[str],
    source: str,
    status: str,
    version: str,
    note: Optional[str],
    skill_md: str,
    rubrics: Optional[dict],
    reference: Optional[dict],
    reject_duplicate_name: bool = False,
) -> Optional[dict[str, Any]]:
    """Tạo evaluator + version đầu tiên (code tự sinh duy nhất từ `code_base`).

    Trả None nếu `reject_duplicate_name` và đã có evaluator trùng tên.
    """
    with db() as conn:
        if reject_duplicate_name:
            dup = conn.execute(
                "SELECT 1 FROM evaluators WHERE project_slug = %s AND lower(name) = lower(%s)",
                (slug, name),
            ).fetchone()
            if dup:
                return None
        return _insert(
            conn, slug,
            name=name,
            code=_unique_code(conn, slug, code_base),
            description=description,
            tags=tags,
            source=source,
            status=status,
            version=version,
            note=note,
            skill_md=skill_md,
            rubrics=rubrics,
            reference=reference,
        )


def create_many(slug: str, items: list[dict[str, Any]]) -> None:
    """Insert hàng loạt trong 1 transaction — dùng khi sync metric hệ thống."""
    if not items:
        return
    with db() as conn:
        for item in items:
            _insert(conn, slug, **item)


def update(evaluator_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """PATCH các field trong `data` (tên field đã qua whitelist pydantic ở controller)."""
    sets, params = [], []
    for field, value in data.items():
        sets.append(f"{field} = %s")
        params.append(json.dumps(value) if field == "tags" else value)
    sets.append("updated_at = now()")
    with db() as conn:
        return conn.execute(
            f"UPDATE evaluators SET {', '.join(sets)} WHERE id = %s RETURNING {EVAL_COLS}",
            (*params, evaluator_id),
        ).fetchone()


def add_version(
    evaluator_id: str,
    note: Optional[str],
    skill_md: str,
    rubrics: Optional[dict],
    reference: Optional[dict],
) -> dict[str, Any]:
    """Snapshot mới — version tự bump từ bản mới nhất (v2.4 -> v2.5)."""
    with db() as conn:
        latest = conn.execute(
            """
            SELECT version FROM evaluator_versions
            WHERE evaluator_id = %s ORDER BY created_at DESC LIMIT 1
            """,
            (evaluator_id,),
        ).fetchone()
        row = conn.execute(
            """
            INSERT INTO evaluator_versions (id, evaluator_id, version, note, skill_md, rubrics, reference)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING version, note, skill_md, rubrics, reference, created_at
            """,
            (
                f"evv-{uuid.uuid4().hex[:8]}", evaluator_id,
                next_version(latest["version"] if latest else None), note, skill_md,
                json.dumps(rubrics) if rubrics is not None else None,
                json.dumps(reference) if reference is not None else None,
            ),
        ).fetchone()
        conn.execute("UPDATE evaluators SET updated_at = now() WHERE id = %s", (evaluator_id,))
    return row


def delete(evaluator_id: str) -> None:
    with db() as conn:
        conn.execute("DELETE FROM evaluators WHERE id = %s", (evaluator_id,))
