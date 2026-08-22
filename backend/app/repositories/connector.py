"""Repository Connector — bảng connectors (PostgreSQL), trang Setup · Connectors.

Schema mở rộng: db/init/03-connectors-endpoint-fields.sql (DB cũ chạy tay file này).
"""
from __future__ import annotations

import json
import uuid
from typing import Any, Optional

from ..db import db, row1, rows
from ..schemas.connector import ConnectorCreate

# Cột trả ra ngoài cho bảng connectors
CONNECTOR_COLS = """
    id, project_slug, name, type, method, endpoint, status,
    body_template, auth_type, auth_config, headers, last_test, last_test_at, output_path
"""


def find_all(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {CONNECTOR_COLS} FROM connectors WHERE project_slug = %s ORDER BY id",
        (slug,),
    )


def find_one(slug: str, connector_id: str) -> Optional[dict[str, Any]]:
    return row1(
        f"SELECT {CONNECTOR_COLS} FROM connectors WHERE project_slug = %s AND id = %s",
        (slug, connector_id),
    )


def create(
    slug: str, payload: ConnectorCreate, auth_type: str, auth_config: dict[str, Any]
) -> dict[str, Any]:
    with db() as conn:
        return conn.execute(
            f"""
            INSERT INTO connectors (
                id, project_slug, name, type, method, endpoint, status,
                body_template, auth_type, auth_config, headers, output_path
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
            RETURNING {CONNECTOR_COLS}
            """,
            (
                f"c-{uuid.uuid4().hex[:8]}",
                slug,
                payload.name,
                payload.type,
                payload.method,
                payload.endpoint_url,
                payload.status,
                payload.body_template,
                auth_type,
                json.dumps(auth_config),
                json.dumps(payload.headers),
                (payload.output_path or "").strip() or None,
            ),
        ).fetchone()


def update(
    slug: str, connector_id: str, merged: dict[str, Any], *, reset_readiness: bool = False
) -> dict[str, Any]:
    """Ghi đè connector bằng bản đã merge sẵn ở controller."""
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE connectors SET
                name = %s, method = %s, endpoint = %s, body_template = %s,
                auth_type = %s, auth_config = %s::jsonb, headers = %s::jsonb, output_path = %s,
                status = %s,
                last_test = CASE WHEN %s THEN NULL ELSE last_test END,
                last_test_at = CASE WHEN %s THEN NULL ELSE last_test_at END
            WHERE project_slug = %s AND id = %s
            RETURNING {CONNECTOR_COLS}
            """,
            (
                merged["name"].strip(),
                merged["method"],
                merged["endpoint"].strip(),
                merged["body_template"],
                merged["auth_type"],
                json.dumps(merged["auth_config"]),
                json.dumps(merged["headers"]),
                merged["output_path"],
                "error" if reset_readiness else merged.get("status", "error"),
                reset_readiness,
                reset_readiness,
                slug,
                connector_id,
            ),
        ).fetchone()


def save_test_result(connector_id: str, healthy: bool, last_test: str) -> dict[str, Any]:
    """Lưu kết quả test vào cột Status + Last test, trả về connector sau khi cập nhật."""
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE connectors
            SET status = %s, last_test = %s, last_test_at = now()
            WHERE id = %s
            RETURNING {CONNECTOR_COLS}
            """,
            ("connected" if healthy else "error", last_test, connector_id),
        ).fetchone()


def delete(slug: str, connector_id: str) -> bool:
    """Xoá connector — False nếu không tồn tại."""
    with db() as conn:
        deleted = conn.execute(
            "DELETE FROM connectors WHERE project_slug = %s AND id = %s RETURNING id",
            (slug, connector_id),
        ).fetchone()
    return deleted is not None
