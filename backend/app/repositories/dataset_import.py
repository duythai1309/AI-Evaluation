"""Staging snapshot cho Dataset Import từ Evalain.

Rows sống tạm ở MongoDB (TTL), không bao giờ đi vào assistant_messages/tool_calls.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from pymongo import ReturnDocument

from ..db import mongo_db


NO_ID = {"_id": 0}
TTL_MINUTES = 60
MAX_ROWS = 50_000
MAX_COLUMNS = 100
MAX_BYTES = 12_000_000
_ready = False


def _collection():
    global _ready
    col = mongo_db()["assistant_dataset_imports"]
    if not _ready:
        col.create_index("expires_at", expireAfterSeconds=0)
        col.create_index([("project_slug", 1), ("user_id", 1), ("token", 1)], unique=True)
        _ready = True
    return col


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate(columns: list[str], rows: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    cleaned_columns = [str(column).strip() for column in columns]
    if not cleaned_columns or len(cleaned_columns) > MAX_COLUMNS:
        raise ValueError(f"File cần từ 1 đến {MAX_COLUMNS} cột")
    if any(not column or len(column) > 160 for column in cleaned_columns):
        raise ValueError("Tên cột phải dài 1–160 ký tự")
    if len(set(cleaned_columns)) != len(cleaned_columns):
        raise ValueError("Tên cột bị trùng")
    if not rows or len(rows) > MAX_ROWS:
        raise ValueError(f"File cần từ 1 đến {MAX_ROWS:,} rows hợp lệ")
    cleaned_rows: list[dict[str, Any]] = []
    known = set(cleaned_columns)
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or len(row) > MAX_COLUMNS:
            raise ValueError(f"Row {index} không phải object hợp lệ")
        unknown = set(row) - known
        if unknown:
            raise ValueError(f"Row {index} có field ngoài schema: {', '.join(sorted(unknown)[:5])}")
        cleaned_rows.append({str(key): value for key, value in row.items() if value is not None})
    raw_size = len(json.dumps({"columns": cleaned_columns, "rows": cleaned_rows}, ensure_ascii=False, default=str).encode("utf-8"))
    if raw_size > MAX_BYTES:
        raise ValueError("File sau khi parse vượt giới hạn 12 MB")
    return cleaned_columns, cleaned_rows


def _public(doc: dict[str, Any], include_rows: bool = False) -> dict[str, Any]:
    rows = doc.get("rows") or []
    result = {
        "token": doc["token"], "source_file": doc.get("source_file"),
        "columns": doc.get("columns") or [], "row_count": len(rows),
        "reject_count": len(doc.get("rejects") or []), "rejects": (doc.get("rejects") or [])[:20],
        "created_at": doc.get("created_at"), "expires_at": doc.get("expires_at"),
        "state": doc.get("state"), "dataset": doc.get("dataset"),
    }
    if include_rows:
        result["preview_rows"] = rows[:5]
    return result


def stage(
    slug: str, user_id: str, source_file: str, columns: list[str], rows: list[dict[str, Any]], rejects: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    columns, rows = validate(columns, rows)
    now = _now()
    doc = {
        "token": f"imp-{uuid4().hex}", "project_slug": slug, "user_id": user_id,
        "source_file": str(source_file or "upload")[:240], "columns": columns, "rows": rows,
        "rejects": list(rejects or [])[:200], "state": "ready", "dataset": None,
        "created_at": now, "expires_at": now + timedelta(minutes=TTL_MINUTES),
    }
    _collection().insert_one(doc)
    doc.pop("_id", None)
    return _public(doc, include_rows=True)


def get(slug: str, user_id: str, token: str, include_rows: bool = False) -> dict[str, Any] | None:
    doc = get_document(slug, user_id, token)
    return _public(doc, include_rows=include_rows) if doc else None


def get_document(slug: str, user_id: str, token: str) -> dict[str, Any] | None:
    return _collection().find_one(
        {"project_slug": slug, "user_id": user_id, "token": token, "expires_at": {"$gt": _now()}},
        NO_ID,
    )


def claim(slug: str, user_id: str, token: str) -> dict[str, Any] | None:
    doc = _collection().find_one_and_update(
        {"project_slug": slug, "user_id": user_id, "token": token, "state": "ready", "expires_at": {"$gt": _now()}},
        {"$set": {"state": "committing"}}, return_document=ReturnDocument.AFTER, projection=NO_ID,
    )
    return doc


def finish(slug: str, user_id: str, token: str, dataset: dict[str, Any]) -> None:
    _collection().update_one(
        {"project_slug": slug, "user_id": user_id, "token": token, "state": "committing"},
        {"$set": {"state": "committed", "dataset": dataset, "expires_at": _now() + timedelta(minutes=10)}, "$unset": {"rows": ""}},
    )


def release(slug: str, user_id: str, token: str) -> None:
    _collection().update_one(
        {"project_slug": slug, "user_id": user_id, "token": token, "state": "committing"},
        {"$set": {"state": "ready"}},
    )


def discard(slug: str, user_id: str, token: str) -> bool:
    return bool(_collection().delete_one({"project_slug": slug, "user_id": user_id, "token": token, "state": "ready"}).deleted_count)
