"""
Kết nối + query helper PostgreSQL cho Eval Platform API.

Cấu hình theo APP_ENV (dev | test | prod) — xem core/config.py. Biến:
    DATABASE_URL — chuỗi kết nối PostgreSQL (theo .env.{APP_ENV})
"""
from __future__ import annotations

import os
import logging
from contextlib import contextmanager
from typing import Any, Optional

import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException

# Nạp .env + .env.{APP_ENV} (side-effect) — phải import trước khi đọc os.environ
from ..core.config import APP_ENV
from .mongo import mongo_db

logger = logging.getLogger("eval_platform.database")

DATABASE_URL = os.environ.get("DATABASE_URL")
if APP_ENV == "dev" and (
    not DATABASE_URL
    or "supabase.com" in DATABASE_URL
    or "postgres.xxxxx" in DATABASE_URL
):
    DATABASE_URL = "postgresql://eval:evalpass@localhost:5433/evaldb"
elif not DATABASE_URL:
    DATABASE_URL = "postgresql://eval:evalpass@localhost:5433/evaldb"


@contextmanager
def db():
    """Mở connection Postgres (dict_row). Trả 503 nếu DB chưa chạy.

    Dùng dạng `with db() as conn:` — tự commit khi thành công, rollback khi lỗi.
    """
    try:
        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    except psycopg.OperationalError as e:
        logger.exception("PostgreSQL connection failed env=%s", APP_ENV)
        hint = (
            "Kiểm tra kết nối Supabase / Network trên dashboard."
            if APP_ENV == "prod"
            else "Chạy `docker compose up -d` trước."
        )
        raise HTTPException(
            status_code=503,
            detail=f"[{APP_ENV}] Không kết nối được PostgreSQL ({DATABASE_URL}). "
            f"{hint} Lỗi: {e}",
        )
    logger.debug("PostgreSQL connection opened env=%s", APP_ENV)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    """SELECT trả về nhiều dòng (list dict)."""
    with db() as conn:
        return conn.execute(sql, params).fetchall()


def row1(sql: str, params: tuple = ()) -> Optional[dict[str, Any]]:
    """SELECT trả về 1 dòng (dict) hoặc None."""
    with db() as conn:
        return conn.execute(sql, params).fetchone()


def check_slug(slug: str) -> None:
    """404 nếu project không tồn tại."""
    if row1("SELECT 1 FROM projects WHERE slug = %s", (slug,)) is None:
        raise HTTPException(status_code=404, detail=f"Project '{slug}' không tồn tại")


def refresh_overview(conn: psycopg.Connection, slug: str) -> None:
    """Đồng bộ lại các counter trong bảng overview từ dữ liệu thật.

    datasets giờ nằm trên MongoDB — đếm best-effort: Atlas down thì giữ counter cũ
    thay vì làm hỏng cả transaction Postgres đang chạy.
    """
    conn.execute(
        """
        UPDATE overview SET
            members  = (SELECT count(*) FROM members  WHERE project_slug = %(s)s),
            models   = (SELECT count(*) FROM models   WHERE project_slug = %(s)s)
        WHERE project_slug = %(s)s
        """,
        {"s": slug},
    )
    try:
        n = mongo_db()["datasets"].count_documents({"project_slug": slug})
    except Exception:
        return
    conn.execute(
        "UPDATE overview SET datasets = %s WHERE project_slug = %s", (n, slug)
    )
