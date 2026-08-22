"""Model — truy vấn/ghi bảng models (PostgreSQL), trang Setup · LLM Models."""
from __future__ import annotations

from typing import Any, Optional

import psycopg

from ...db import db, refresh_overview, row1, rows
from ...schemas.model import ModelCreate
from .catalog import CHAT_PROVIDERS

# Cột trả ra ngoài cho bảng models — api_key KHÔNG trả raw, chỉ báo có/không
MODEL_COLS = """
    id, name, code, provider, model_id, base_url,
    (api_key IS NOT NULL) AS has_api_key,
    temperature, max_tokens, top_p, top_k, reasoning_effort, stop_sequences,
    enabled, last_test, last_test_at
"""


def find_all(slug: str) -> list[dict[str, Any]]:
    return rows(
        f"SELECT {MODEL_COLS} FROM models WHERE project_slug = %s ORDER BY id", (slug,)
    )


def find_public(slug: str, code: str) -> Optional[dict[str, Any]]:
    """Model theo code — bản đã ẩn api_key (dùng để trả ra API)."""
    return row1(
        f"SELECT {MODEL_COLS} FROM models WHERE project_slug = %s AND code = %s", (slug, code)
    )


def find_raw(slug: str, code: str) -> Optional[dict[str, Any]]:
    """Model theo code — bản đầy đủ (kèm api_key), chỉ dùng nội bộ khi gọi LLM."""
    return row1("SELECT * FROM models WHERE project_slug = %s AND code = %s", (slug, code))


def find_raw_by_code_or_id(slug: str, code_or_id: str) -> Optional[dict[str, Any]]:
    """Model theo code HOẶC id — dùng khi FE gửi model_code cho run/judge."""
    return row1(
        "SELECT * FROM models WHERE project_slug = %s AND (code = %s OR id = %s)",
        (slug, code_or_id, code_or_id),
    )


def first_enabled_with_key(slug: str) -> Optional[dict[str, Any]]:
    """Model đang bật + có api_key đầu tiên (auto chọn judge khi không chỉ định)."""
    return row1(
        """
        SELECT * FROM models
        WHERE project_slug = %s AND enabled AND api_key IS NOT NULL
        ORDER BY id LIMIT 1
        """,
        (slug,),
    )


def find_first_chat_model(slug: str, code: Optional[str] = None) -> Optional[dict[str, Any]]:
    """Model enabled đầu tiên gọi chat được qua litellm (ưu tiên model có api_key riêng).

    `code` chỉ định model cụ thể (dropdown chọn model ở FE); bỏ trống = auto chọn.
    Trả row đầy đủ (kèm api_key) — chỉ dùng nội bộ, không trả thẳng ra API.
    """
    cond = "AND code = %s" if code else ""
    params = (slug, CHAT_PROVIDERS, code) if code else (slug, CHAT_PROVIDERS)
    return row1(
        f"""
        SELECT * FROM models
        WHERE project_slug = %s AND enabled AND provider = ANY(%s) {cond}
        ORDER BY (api_key IS NOT NULL) DESC, id LIMIT 1
        """,
        params,
    )


def borrow_api_key(slug: str, provider: str) -> Optional[str]:
    """api_key của model cùng provider đang bật — dùng khi model đích không có key riêng."""
    krow = row1(
        """
        SELECT api_key FROM models
        WHERE project_slug = %s AND provider = %s AND api_key IS NOT NULL AND enabled
        ORDER BY id LIMIT 1
        """,
        (slug, provider),
    )
    return krow["api_key"] if krow else None


def borrow_api_key_for_providers(slug: str, providers: list[str]) -> Optional[str]:
    """api_key của model đang bật thuộc một trong các provider truyền vào."""
    krow = row1(
        """
        SELECT api_key FROM models
        WHERE project_slug = %s AND api_key IS NOT NULL AND enabled
          AND provider = ANY(%s)
        ORDER BY id LIMIT 1
        """,
        (slug, providers),
    )
    return krow["api_key"] if krow else None


def create(slug: str, payload: ModelCreate) -> Optional[dict[str, Any]]:
    """Thêm model. Trả None nếu code đã tồn tại trong project."""
    with db() as conn:
        dup = conn.execute(
            "SELECT 1 FROM models WHERE project_slug = %s AND code = %s", (slug, payload.code)
        ).fetchone()
        if dup:
            return None
        model = conn.execute(
            f"""
            INSERT INTO models (id, project_slug, name, code, provider, model_id, base_url,
                                api_key, temperature, max_tokens, top_p, top_k,
                                reasoning_effort, stop_sequences, enabled, last_test)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '-')
            RETURNING {MODEL_COLS}
            """,
            (
                payload.code, slug, payload.name, payload.code,
                payload.provider, payload.model_id, payload.base_url,
                payload.api_key, payload.temperature, payload.max_tokens,
                payload.top_p, payload.top_k, payload.reasoning_effort,
                psycopg.types.json.Jsonb(payload.stop_sequences)
                if payload.stop_sequences is not None
                else None,
                payload.enabled,
            ),
        ).fetchone()
        refresh_overview(conn, slug)
    return model


def update(slug: str, code: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    """UPDATE các cột trong `changes` (tên cột đã qua whitelist pydantic ở controller)."""
    if changes.get("stop_sequences") is not None:
        changes = {**changes, "stop_sequences": psycopg.types.json.Jsonb(changes["stop_sequences"])}
    set_clause = ", ".join(f"{col} = %s" for col in changes)
    with db() as conn:
        return conn.execute(
            f"""
            UPDATE models SET {set_clause}
            WHERE project_slug = %s AND code = %s
            RETURNING {MODEL_COLS}
            """,
            (*changes.values(), slug, code),
        ).fetchone()


def save_test_result(slug: str, code: str, last_test: str) -> None:
    with db() as conn:
        conn.execute(
            "UPDATE models SET last_test = %s, last_test_at = now() "
            "WHERE project_slug = %s AND code = %s",
            (last_test, slug, code),
        )


def delete(slug: str, code: str) -> bool:
    """Xoá model — False nếu không tồn tại."""
    with db() as conn:
        gone = conn.execute(
            "DELETE FROM models WHERE project_slug = %s AND code = %s RETURNING id",
            (slug, code),
        ).fetchone()
        if gone is None:
            return False
        refresh_overview(conn, slug)
    return True
