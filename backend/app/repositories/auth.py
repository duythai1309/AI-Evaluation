"""Repository Auth — auth_sessions + auth_tokens (PostgreSQL)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Optional

from ..db import db, row1

SESSION_COLS = "id, user_id, refresh_hash, issued_at, expires_at, revoked_at, rotated_from"


def ensure_auth_tables() -> None:
    """Tạo bảng auth + cột members.user_id nếu chưa có, và bỏ cột projects.role.

    Idempotent, gọi từ lifespan — vì db/init/*.sql chỉ chạy khi container
    Postgres init lần đầu, DB đang chạy sẽ không nhận DDL mới. Cùng pattern với
    offline_eval.ensure_results_table().
    """
    with db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id                TEXT PRIMARY KEY,
                email             TEXT NOT NULL UNIQUE,
                name              TEXT NOT NULL,
                password_hash     TEXT NOT NULL,
                email_verified_at TIMESTAMPTZ,
                status            TEXT NOT NULL DEFAULT 'active',
                is_superuser      BOOLEAN NOT NULL DEFAULT FALSE,
                created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
                last_login_at     TIMESTAMPTZ
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                id           TEXT PRIMARY KEY,
                user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                refresh_hash TEXT NOT NULL UNIQUE,
                issued_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
                expires_at   TIMESTAMPTZ NOT NULL,
                revoked_at   TIMESTAMPTZ,
                rotated_from TEXT,
                user_agent   TEXT,
                ip           TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_tokens (
                id         TEXT PRIMARY KEY,
                user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                kind       TEXT NOT NULL CHECK (kind IN ('verify_email', 'reset_password')),
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TIMESTAMPTZ NOT NULL,
                used_at    TIMESTAMPTZ
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_tokens_user ON auth_tokens(user_id)")
        conn.execute(
            "ALTER TABLE members ADD COLUMN IF NOT EXISTS user_id TEXT "
            "REFERENCES users(id) ON DELETE SET NULL"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_members_user ON members(user_id)")
        # projects.role là hằng 'Owner' cho mọi project — vai trò thật nằm ở members.role
        conn.execute("ALTER TABLE projects DROP COLUMN IF EXISTS role")


# ---------------------------------------------------------------------------
# Phiên đăng nhập (refresh token)
# ---------------------------------------------------------------------------

def create_session(
    user_id: str,
    refresh_hash: str,
    expires_at: datetime,
    rotated_from: Optional[str] = None,
    user_agent: Optional[str] = None,
    ip: Optional[str] = None,
) -> str:
    session_id = uuid.uuid4().hex
    with db() as conn:
        conn.execute(
            """
            INSERT INTO auth_sessions
                (id, user_id, refresh_hash, expires_at, rotated_from, user_agent, ip)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (session_id, user_id, refresh_hash, expires_at, rotated_from, user_agent, ip),
        )
    return session_id


def find_session(refresh_hash: str) -> Optional[dict[str, Any]]:
    return row1(
        f"SELECT {SESSION_COLS} FROM auth_sessions WHERE refresh_hash = %s", (refresh_hash,)
    )


def revoke_session(session_id: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE auth_sessions SET revoked_at = now() WHERE id = %s AND revoked_at IS NULL",
            (session_id,),
        )


def revoke_all_sessions(user_id: str) -> None:
    """Thu hồi mọi phiên — khi đổi mật khẩu hoặc phát hiện token bị tái sử dụng."""
    with db() as conn:
        conn.execute(
            "UPDATE auth_sessions SET revoked_at = now() "
            "WHERE user_id = %s AND revoked_at IS NULL",
            (user_id,),
        )


# ---------------------------------------------------------------------------
# Token dùng một lần (xác thực email, đặt lại mật khẩu)
# ---------------------------------------------------------------------------

def create_token(user_id: str, kind: str, token_hash: str, expires_at: datetime) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO auth_tokens (id, user_id, kind, token_hash, expires_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (uuid.uuid4().hex, user_id, kind, token_hash, expires_at),
        )


def consume_token(token_hash: str, kind: str) -> Optional[str]:
    """Đánh dấu token đã dùng và trả user_id. None nếu sai / hết hạn / đã dùng.

    UPDATE ... RETURNING là nguyên tử: hai request đồng thời chỉ một cái thắng.
    """
    with db() as conn:
        row = conn.execute(
            """
            UPDATE auth_tokens SET used_at = now()
            WHERE token_hash = %s AND kind = %s AND used_at IS NULL AND expires_at > now()
            RETURNING user_id
            """,
            (token_hash, kind),
        ).fetchone()
    return row["user_id"] if row else None
