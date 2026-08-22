"""Repository Member — bảng members (PostgreSQL)."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ..db import db, refresh_overview, row1, rows

MEMBER_COLS = "id, name, email, role, status"


def find_all(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {MEMBER_COLS} FROM members WHERE project_slug = %s ORDER BY id", (slug,)
    )


def find_role(slug: str, user_id: str) -> Optional[str]:
    """Role của user trong project, None nếu không phải thành viên đang hoạt động."""
    row = row1(
        "SELECT role FROM members "
        "WHERE project_slug = %s AND user_id = %s AND status = 'active'",
        (slug, user_id),
    )
    return row["role"] if row else None


def _get(conn, slug: str, member_id: str) -> Optional[dict[str, Any]]:
    return conn.execute(
        f"SELECT {MEMBER_COLS} FROM members WHERE project_slug = %s AND id = %s",
        (slug, member_id),
    ).fetchone()


def _count_owners(conn, slug: str) -> int:
    return conn.execute(
        "SELECT count(*) AS n FROM members WHERE project_slug = %s AND role = 'Owner'",
        (slug,),
    ).fetchone()["n"]


def invite(slug: str, name: str, email: str, role: str) -> Optional[dict[str, Any]]:
    """Thêm thành viên trạng thái invited. Trả None nếu email đã là thành viên."""
    with db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM members WHERE project_slug = %s AND email = %s", (slug, email)
        ).fetchone()
        if dup:
            return None
        member = conn.execute(
            f"""
            INSERT INTO members (id, project_slug, name, email, role, status)
            VALUES (%s, %s, %s, %s, %s, 'invited')
            RETURNING {MEMBER_COLS}
            """,
            (f"m-{uuid.uuid4().hex[:8]}", slug, name, email, role),
        ).fetchone()
        refresh_overview(conn, slug)
    return member


def update(
    slug: str, member_id: str, name: Optional[str], role: Optional[str]
) -> tuple[str, Optional[dict[str, Any]]]:
    """Sửa tên/vai trò. Trả ('not_found'|'last_owner'|'ok', member)."""
    with db() as conn:
        member = _get(conn, slug, member_id)
        if not member:
            return "not_found", None
        new_name = (name or member["name"]).strip()
        new_role = role or member["role"]
        if member["role"] == "Owner" and new_role != "Owner" and _count_owners(conn, slug) <= 1:
            return "last_owner", None
        updated = conn.execute(
            f"""
            UPDATE members SET name = %s, role = %s
            WHERE project_slug = %s AND id = %s
            RETURNING {MEMBER_COLS}
            """,
            (new_name, new_role, slug, member_id),
        ).fetchone()
    return "ok", updated


def delete(slug: str, member_id: str) -> str:
    """Xoá thành viên. Trả 'not_found' | 'last_owner' | 'ok'."""
    with db() as conn:
        member = _get(conn, slug, member_id)
        if not member:
            return "not_found"
        if member["role"] == "Owner" and _count_owners(conn, slug) <= 1:
            return "last_owner"
        conn.execute(
            "DELETE FROM members WHERE project_slug = %s AND id = %s", (slug, member_id)
        )
        refresh_overview(conn, slug)
    return "ok"
