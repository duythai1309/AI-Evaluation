"""Repository User — bảng users (PostgreSQL)."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from ..db import db, row1

USER_COLS = "id, email, name, email_verified_at, status, is_superuser, created_at, last_login_at"


def create(email: str, name: str, password_hash: str) -> Optional[dict[str, Any]]:
    """Tạo user chưa xác thực email. Trả None nếu email đã tồn tại."""
    email = email.strip().lower()
    with db() as conn:
        dup = conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone()
        if dup:
            return None
        return conn.execute(
            f"""
            INSERT INTO users (id, email, name, password_hash)
            VALUES (%s, %s, %s, %s)
            RETURNING {USER_COLS}
            """,
            (uuid.uuid4().hex, email, name.strip(), password_hash),
        ).fetchone()


def find_by_email(email: str) -> Optional[dict[str, Any]]:
    """Kèm password_hash — chỉ dùng cho luồng đăng nhập, không trả thẳng ra API."""
    return row1(
        f"SELECT {USER_COLS}, password_hash FROM users WHERE email = %s",
        (email.strip().lower(),),
    )


def find_by_id(user_id: str) -> Optional[dict[str, Any]]:
    return row1(f"SELECT {USER_COLS} FROM users WHERE id = %s", (user_id,))


def mark_verified(user_id: str) -> None:
    """Đánh dấu đã xác thực email và link mọi dòng members có email khớp.

    Đây là chỗ lời mời ở trang Members biến thành quyền truy cập thật.
    """
    with db() as conn:
        conn.execute(
            "UPDATE users SET email_verified_at = now() "
            "WHERE id = %s AND email_verified_at IS NULL",
            (user_id,),
        )
        conn.execute(
            """
            UPDATE members m
            SET user_id = u.id,
                status  = CASE WHEN m.status = 'invited' THEN 'active' ELSE m.status END
            FROM users u
            WHERE u.id = %s AND lower(m.email) = u.email AND m.user_id IS NULL
            """,
            (user_id,),
        )


def touch_login(user_id: str) -> None:
    with db() as conn:
        conn.execute("UPDATE users SET last_login_at = now() WHERE id = %s", (user_id,))


def set_password(user_id: str, password_hash: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE users SET password_hash = %s WHERE id = %s", (password_hash, user_id)
        )


def set_superuser(user_id: str, value: bool = True) -> None:
    """Chỉ gọi từ CLI create_user — không có đường nào trong app cấp cờ này."""
    with db() as conn:
        conn.execute("UPDATE users SET is_superuser = %s WHERE id = %s", (value, user_id))
