"""Repository Project — bảng projects + overview (PostgreSQL), health check storage."""
from __future__ import annotations

import re
import unicodedata
import uuid
from typing import Any, Optional

from ..db import MONGODB_DB, db, mongo_db, row1, rows


def slugify(name: str) -> str:
    """'Law AI' -> 'law-ai' (bỏ dấu tiếng Việt, non-alnum -> '-')."""
    s = unicodedata.normalize("NFD", name)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "project"


def first_slug() -> Optional[str]:
    """Slug của project đầu tiên (dùng cho /api/health) — None nếu chưa có project."""
    p = row1("SELECT slug FROM projects ORDER BY slug LIMIT 1")
    return p["slug"] if p else None


def mongo_health() -> dict[str, Any]:
    """Tên database + danh sách collection trên MongoDB Atlas."""
    return {"database": MONGODB_DB, "collections": mongo_db().list_collection_names()}


# Vai trò nằm ở members, không ở projects — mọi truy vấn project đều join qua đây.
_ROLE_JOIN = (
    "JOIN members m ON m.project_slug = p.slug AND m.user_id = %s AND m.status = 'active'"
)


def find_all_for_user(user_id: str) -> list[dict[str, Any]]:
    """Chỉ project mà user là thành viên đang hoạt động; role lấy từ members."""
    return rows(
        f"SELECT p.slug, p.name, m.role, p.active, p.owner_team "
        f"FROM projects p {_ROLE_JOIN} ORDER BY p.slug",
        (user_id,),
    )


def find_by_slug(slug: str, user_id: str) -> Optional[dict[str, Any]]:
    return row1(
        f"SELECT p.slug, p.name, m.role, p.active, p.description, p.owner_team, p.updated_at "
        f"FROM projects p {_ROLE_JOIN} WHERE p.slug = %s",
        (user_id, slug),
    )


def find_brief(slug: str, user_id: str) -> Optional[dict[str, Any]]:
    """Bản rút gọn dùng cho trang Overview (không kèm owner_team)."""
    return row1(
        f"SELECT p.slug, p.name, m.role, p.active, p.description, p.updated_at "
        f"FROM projects p {_ROLE_JOIN} WHERE p.slug = %s",
        (user_id, slug),
    )


def find_stats(slug: str) -> Optional[dict[str, Any]]:
    return row1(
        "SELECT members, models, datasets, average_score FROM overview WHERE project_slug = %s",
        (slug,),
    )


def create(
    name: str, description: Optional[str], owner_team: str, user: dict[str, Any]
) -> Optional[dict[str, Any]]:
    """Tạo project + overview rỗng + người tạo thành Owner.

    Không chèn dòng members thì chính người vừa tạo cũng không vào được project
    của mình, vì phân quyền đọc từ bảng members.
    Trả None nếu trùng tên (không phân biệt hoa thường).
    """
    with db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM projects WHERE lower(name) = lower(%s)", (name,)
        ).fetchone()
        if dup:
            return None
        # slug tự sinh — nếu trùng thì thêm hậu tố -2, -3...
        base = slugify(name)
        slug, n = base, 2
        while conn.execute("SELECT 1 FROM projects WHERE slug = %s", (slug,)).fetchone():
            slug, n = f"{base}-{n}", n + 1
        project = conn.execute(
            """
            INSERT INTO projects (slug, name, active, description, owner_team)
            VALUES (%s, %s, TRUE, %s, %s)
            RETURNING slug, name, active, description, owner_team, updated_at
            """,
            (slug, name, description or None, owner_team),
        ).fetchone()
        conn.execute("INSERT INTO overview (project_slug) VALUES (%s)", (slug,))
        conn.execute(
            """
            INSERT INTO members (id, project_slug, name, email, role, status, user_id)
            VALUES (%s, %s, %s, %s, 'Owner', 'active', %s)
            """,
            (f"m-{uuid.uuid4().hex[:8]}", slug, user["name"], user["email"], user["id"]),
        )
        conn.execute("UPDATE overview SET members = 1 WHERE project_slug = %s", (slug,))
    project["role"] = "Owner"
    return project
