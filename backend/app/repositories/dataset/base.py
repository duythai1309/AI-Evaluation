"""Dataset — helper dùng chung (collections, index, chuẩn hoá public shape, slug).

    datasets      — 1 doc/dataset: metadata + columns[{key, role}] (schema cột động)
    dataset_rows  — 1 doc/row: data{...cột động} + eval plane (state, review, executions)
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from pymongo.collection import Collection

from ...db import mongo_db

# Projection loại _id (ObjectId không serialize được qua JSON)
NO_ID = {"_id": 0}

_indexes_ready = False


def collections() -> tuple[Collection, Collection]:
    """Trả về (datasets, dataset_rows); đảm bảo unique index ở lần gọi đầu."""
    global _indexes_ready
    mdb = mongo_db()
    ds, ds_rows = mdb["datasets"], mdb["dataset_rows"]
    if not _indexes_ready:
        ds.create_index([("project_slug", 1), ("code", 1)], unique=True)
        ds_rows.create_index(
            [("project_slug", 1), ("dataset_code", 1), ("row_id", 1)], unique=True
        )
        ds_rows.create_index([("project_slug", 1), ("dataset_code", 1), ("order", 1)])
        _indexes_ready = True
    return ds, ds_rows


def to_public(doc: dict[str, Any]) -> dict[str, Any]:
    """Map doc Mongo về shape FE đang dùng (columns = list tên cột)."""
    return {
        "id": doc["code"],
        "name": doc["name"],
        "code": doc["code"],
        "columns": [c["key"] for c in doc.get("columns", [])],
        "extra_cols": doc.get("extra_cols", 0),
        "rows": doc.get("rows", 0),
        "version": doc.get("version", "v1"),
        "latest_change": doc.get("latest_change"),
        "tags": doc.get("tags", []),
        "updated": doc.get("updated"),
        # Trạng thái vòng đời: draft (mới upload, chưa publish) | published
        "status": doc.get("status", "published"),
        # Dataset sinh tự động (LLM solve) — filter "Hiện generated" ở list
        "generated": doc.get("generated", False),
    }


def slugify_code(name: str) -> str:
    """'Labor law advisory' -> 'labor-law-advisory' (bỏ dấu, non-alnum -> '-')."""
    s = unicodedata.normalize("NFD", name)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "dataset"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
