"""Repository Evaluation Set — bảng evaluation_sets + evaluation_set_versions (PostgreSQL).

Versioned giống evaluator: mỗi lần "Lưu là vX.Y" tạo snapshot mới, bản mới nhất
(created_at) là current.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any, Optional

from ..db import db, row1, rows

SET_COLS = "id, name, description, tags, updated_at"


def _ensure_heuristic_overrides_column() -> None:
    """Cột lưu luật heuristic (operation/reference/case_sensitive/threshold) ĐI KÈM
    snapshot version — mọi run/phiên dùng set này tự có sẵn đúng luật, không phải
    cấu hình lại mỗi lần tạo run (xem judging/heuristic.py: heuristic_spec's
    override param). ALTER idempotent nên gọi thoải mái ở đầu mỗi hàm đụng cột này,
    không cần một bước migrate riêng."""
    with db() as conn:
        conn.execute(
            "ALTER TABLE evaluation_set_versions ADD COLUMN IF NOT EXISTS "
            "heuristic_overrides JSONB NOT NULL DEFAULT '{}'::jsonb"
        )


def next_version(version: Optional[str]) -> str:
    """v3.0 -> v3.1 (bump segment cuối); thiếu/lạ -> v1.0."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (version or "").strip())
    if not m:
        return "v1.0"
    parts = m.group(1).split(".")
    parts[-1] = str(int(parts[-1]) + 1)
    return "v" + ".".join(parts)


def _insert_version(
    conn, set_id: str, version: str, name: str, description: Optional[str], evaluators: list[str],
    heuristic_overrides: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    return conn.execute(
        """
        INSERT INTO evaluation_set_versions
            (id, set_id, version, name, description, evaluators, heuristic_overrides)
        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
        RETURNING version, name, description, evaluators, heuristic_overrides, created_at
        """,
        (
            f"sv-{uuid.uuid4().hex[:8]}", set_id, version,
            name, description, json.dumps(evaluators),
            json.dumps(heuristic_overrides or {}, ensure_ascii=False),
        ),
    ).fetchone()


def find_all(slug: str) -> list[dict[str, Any]]:
    """Danh sách set + version hiện tại + số evaluator (bảng danh mục)."""
    return rows(
        """
        SELECT s.id, s.name, s.description, s.tags, s.updated_at,
               v.version, COALESCE(jsonb_array_length(v.evaluators), 0) AS evaluator_count
        FROM evaluation_sets s
        LEFT JOIN LATERAL (
            SELECT version, evaluators FROM evaluation_set_versions
            WHERE set_id = s.id ORDER BY created_at DESC LIMIT 1
        ) v ON TRUE
        WHERE s.project_slug = %s
        ORDER BY s.updated_at DESC
        """,
        (slug,),
    )


def find_one(slug: str, set_id: str) -> Optional[dict[str, Any]]:
    return row1(
        f"SELECT {SET_COLS} FROM evaluation_sets WHERE project_slug = %s AND id = %s",
        (slug, set_id),
    )


def find_name(slug: str, set_id: str) -> Optional[dict[str, Any]]:
    return row1(
        "SELECT name FROM evaluation_sets WHERE project_slug = %s AND id = %s", (slug, set_id)
    )


def find_versions(set_id: str) -> list[dict[str, Any]]:
    return rows(
        "SELECT version, created_at FROM evaluation_set_versions WHERE set_id = %s "
        "ORDER BY created_at DESC",
        (set_id,),
    )


def find_version_content(set_id: str, version: str) -> Optional[dict[str, Any]]:
    _ensure_heuristic_overrides_column()
    return row1(
        """
        SELECT version, name, description, evaluators, heuristic_overrides, created_at
        FROM evaluation_set_versions WHERE set_id = %s AND version = %s
        """,
        (set_id, version),
    )


def find_latest_version(slug: str, set_id_or_name: str) -> Optional[dict[str, Any]]:
    """Tên set + danh sách evaluator + luật heuristic riêng của set (nếu có) — version
    mới nhất, dùng khi ghép prompt judge lẫn khi chạy engine (xem heuristic_spec).

    Tra theo id HOẶC tên: Offline run lưu evaluation_set_id (id thật), còn Online
    session chỉ lưu TÊN set (`eval_set`) — cùng một hàm phải khớp được cả hai,
    giống cách `_evaluation_keys` (judging/eval_config.py) đã tra.
    """
    _ensure_heuristic_overrides_column()
    return row1(
        """
        SELECT v.name, v.evaluators, v.heuristic_overrides
        FROM evaluation_set_versions v
        JOIN evaluation_sets s ON s.id = v.set_id
        WHERE s.project_slug = %s AND (s.id = %s OR lower(s.name) = lower(%s))
        ORDER BY v.created_at DESC LIMIT 1
        """,
        (slug, set_id_or_name, set_id_or_name),
    )


def create(
    slug: str, name: str, description: Optional[str], evaluators: list[str],
    heuristic_overrides: Optional[dict[str, Any]] = None,
) -> Optional[dict[str, Any]]:
    """Tạo suite + snapshot v1.0. Trả None nếu trùng tên trong project."""
    _ensure_heuristic_overrides_column()
    with db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM evaluation_sets WHERE project_slug = %s AND lower(name) = lower(%s)",
            (slug, name),
        ).fetchone()
        if dup:
            return None
        s = conn.execute(
            f"""
            INSERT INTO evaluation_sets (id, project_slug, name, description)
            VALUES (%s, %s, %s, %s)
            RETURNING {SET_COLS}
            """,
            (f"set-{uuid.uuid4().hex[:8]}", slug, name, description),
        ).fetchone()
        version = _insert_version(conn, s["id"], "v1.0", name, description, evaluators, heuristic_overrides)
    return {**s, "version": version["version"], "evaluator_count": len(evaluators)}


def add_version(
    set_id: str, name: str, description: Optional[str], evaluators: list[str],
    heuristic_overrides: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Snapshot mới + cập nhật meta của set — version tự bump (v3.0 -> v3.1)."""
    _ensure_heuristic_overrides_column()
    with db() as conn:
        latest = conn.execute(
            "SELECT version FROM evaluation_set_versions WHERE set_id = %s "
            "ORDER BY created_at DESC LIMIT 1",
            (set_id,),
        ).fetchone()
        version = _insert_version(
            conn, set_id, next_version(latest["version"] if latest else None),
            name, description, evaluators, heuristic_overrides,
        )
        conn.execute(
            "UPDATE evaluation_sets SET name = %s, description = %s, updated_at = now() WHERE id = %s",
            (name, description, set_id),
        )
    return version


def delete(set_id: str) -> None:
    with db() as conn:
        conn.execute("DELETE FROM evaluation_sets WHERE id = %s", (set_id,))
