"""Repository Tag — bảng tags (PostgreSQL), trang Tags & Labels."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ..db import db, rows

TAG_COLS = "id, name, color, kind, description, created_at"


def find_all(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {TAG_COLS} FROM tags WHERE project_slug = %s ORDER BY created_at, id",
        (slug,),
    )


def create(
    slug: str, name: str, color: Optional[str], kind: str, description: Optional[str]
) -> Optional[dict[str, Any]]:
    """Tạo nhãn. Trả None nếu trùng tên trong project."""
    with db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM tags WHERE project_slug = %s AND lower(name) = lower(%s)",
            (slug, name),
        ).fetchone()
        if dup:
            return None
        return conn.execute(
            f"""
            INSERT INTO tags (id, project_slug, name, color, kind, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING {TAG_COLS}
            """,
            (f"t-{uuid.uuid4().hex[:8]}", slug, name, color, kind, description),
        ).fetchone()


def update(
    slug: str,
    tag_id: str,
    name: Optional[str],
    color: Optional[str],
    kind: Optional[str],
    description: Optional[str],
    description_sent: bool,
) -> tuple[str, Optional[dict[str, Any]]]:
    """Sửa nhãn (merge với bản hiện tại). Trả ('not_found'|'empty_name'|'duplicate'|'ok', tag)."""
    with db() as conn:
        tag = conn.execute(
            "SELECT id, name, color, kind, description FROM tags WHERE project_slug = %s AND id = %s",
            (slug, tag_id),
        ).fetchone()
        if not tag:
            return "not_found", None
        new_name = (name or tag["name"]).strip()
        if not new_name:
            return "empty_name", None
        dup = conn.execute(
            "SELECT 1 FROM tags WHERE project_slug = %s AND lower(name) = lower(%s) AND id <> %s",
            (slug, new_name, tag_id),
        ).fetchone()
        if dup:
            return "duplicate", {"name": new_name}
        new_description = (
            (description or "").strip() or None if description_sent else tag["description"]
        )
        updated = conn.execute(
            f"""
            UPDATE tags SET name = %s, color = %s, kind = %s, description = %s
            WHERE project_slug = %s AND id = %s
            RETURNING {TAG_COLS}
            """,
            (
                new_name,
                color or tag["color"],
                kind or tag["kind"],
                new_description,
                slug,
                tag_id,
            ),
        ).fetchone()
    return "ok", updated


def delete(slug: str, tag_id: str) -> bool:
    """Xoá nhãn — False nếu không tồn tại."""
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM tags WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, tag_id),
        ).fetchone()
    return deleted is not None
