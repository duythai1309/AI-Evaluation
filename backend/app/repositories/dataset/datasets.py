"""Dataset — thao tác cấp dataset (collection `datasets`) trên MongoDB Atlas."""
from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from ...db import db, refresh_overview
from ...schemas.dataset import DatasetCreate, DatasetImport
from .base import NO_ID, _now, collections, slugify_code


def _next_dataset_name(preferred: str, existing: list[str]) -> str:
    """Tên hiển thị kiểu Windows: Foo, Foo (1), Foo (2)..."""
    base = preferred.strip()
    used = {str(name).strip().casefold() for name in existing}
    if base.casefold() not in used:
        return base
    n = 1
    while f"{base} ({n})".casefold() in used:
        n += 1
    return f"{base} ({n})"


def find_all(slug: str) -> list[dict[str, Any]]:
    """Mới cập nhật lên đầu; `updated` là ISO-8601 UTC nên sort chuỗi = sort thời gian."""
    ds, _ = collections()
    return [
        doc
        for doc in ds.find({"project_slug": slug}, NO_ID).sort([("updated", -1), ("code", 1)])
    ]


def find_one(slug: str, code: str) -> Optional[dict[str, Any]]:
    ds, _ = collections()
    return ds.find_one({"project_slug": slug, "code": code}, NO_ID)


def create(slug: str, payload: DatasetCreate) -> Optional[dict[str, Any]]:
    """Tạo dataset rỗng. Trả None nếu code đã tồn tại."""
    ds, _ = collections()
    doc = {
        "project_slug": slug,
        "code": payload.code,
        "name": payload.name,
        "columns": [],
        "extra_cols": 0,
        "rows": payload.rows,
        "version": "v1",
        "latest_change": "raw import",
        "tags": payload.tags,
        "updated": _now(),
    }
    try:
        ds.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc.pop("_id", None)  # insert_one gắn ObjectId vào doc
    with db() as conn:
        refresh_overview(conn, slug)
    return doc


def create_draft(slug: str, name: str, tags: list[str], columns: list[str]) -> dict[str, Any]:
    """Tạo Dataset Draft rỗng với code/name tự tránh trùng như import."""
    ds, _ = collections()
    existing_names = [row.get("name", "") for row in ds.find({"project_slug": slug}, {"_id": 0, "name": 1})]
    name = _next_dataset_name(name, existing_names)
    base = slugify_code(name)
    code, n = base, 2
    while ds.find_one({"project_slug": slug, "code": code}):
        code, n = f"{base}-{n}", n + 1
    doc = {
        "project_slug": slug, "code": code, "name": name,
        "columns": [{"key": c, "role": None} for c in columns], "extra_cols": 0,
        "rows": 0, "version": "v1", "status": "draft", "generated": False,
        "latest_change": "empty draft · Evalain", "tags": tags, "updated": _now(),
    }
    ds.insert_one(doc)
    doc.pop("_id", None)
    with db() as conn:
        refresh_overview(conn, slug)
    return doc


def import_rows(slug: str, payload: DatasetImport) -> dict[str, Any]:
    """Tạo Draft; tên trùng được phân biệt bằng (1), (2)... như Windows."""
    ds, ds_rows = collections()
    existing_names = [
        row.get("name", "")
        for row in ds.find({"project_slug": slug}, {"_id": 0, "name": 1})
    ]
    name = _next_dataset_name(payload.name, existing_names)
    base = slugify_code(name)
    code, n = base, 2
    while ds.find_one({"project_slug": slug, "code": code}):
        code, n = f"{base}-{n}", n + 1
    columns = payload.columns or sorted({k for r in payload.rows for k in r})
    doc = {
        "project_slug": slug,
        "code": code,
        "name": name,
        "columns": [{"key": c, "role": None} for c in columns],
        "extra_cols": 0,
        "rows": len(payload.rows),
        "version": "v1",
        "status": "draft",   # Confirm tạo Draft — Publish mới ra snapshot v1 bất biến
        "generated": False,
        "latest_change": f"raw import · {payload.source_file or 'upload'} · chưa map role",
        "tags": payload.tags,
        "updated": _now(),
    }
    ds.insert_one(doc)
    ds_rows.insert_many(
        {
            "project_slug": slug,
            "dataset_code": code,
            "row_id": f"r-{uuid4().hex[:10]}",
            "order": i,
            "data": {k: v for k, v in row.items() if v is not None},
            "state": "new",
        }
        for i, row in enumerate(payload.rows)
    )
    doc.pop("_id", None)
    with db() as conn:
        refresh_overview(conn, slug)
    return doc


def duplicate(slug: str, code: str, src: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Copy metadata + toàn bộ rows sang code mới `<code>-copy[-n]`."""
    ds, ds_rows = collections()
    new_code = f"{code}-copy"
    n = 2
    while ds.find_one({"project_slug": slug, "code": new_code}) is not None:
        new_code = f"{code}-copy-{n}"
        n += 1

    new_doc = {
        **src,
        "code": new_code,
        "name": f"{src['name']} (copy)",
        "latest_change": f"duplicated · từ {code}",
        "updated": _now(),
    }
    ds.insert_one(dict(new_doc))

    rows_src = list(
        ds_rows.find({"project_slug": slug, "dataset_code": code}, NO_ID).sort("order", 1)
    )
    if rows_src:
        ds_rows.insert_many(
            {
                **r,
                "dataset_code": new_code,
                "row_id": f"{new_code}-row-{r.get('order', i + 1) - 1:04d}",
            }
            for i, r in enumerate(rows_src)
        )
    with db() as conn:
        refresh_overview(conn, slug)
    new_doc.pop("_id", None)
    return new_doc, len(rows_src)


def delete(slug: str, code: str) -> int:
    """Xoá dataset + toàn bộ rows của nó; trả số row đã xoá."""
    ds, ds_rows = collections()
    deleted_rows = ds_rows.delete_many(
        {"project_slug": slug, "dataset_code": code}
    ).deleted_count
    ds.delete_one({"project_slug": slug, "code": code})
    with db() as conn:
        refresh_overview(conn, slug)
    return deleted_rows


def update_metadata(slug: str, code: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    ds, _ = collections()
    if not changes:
        return find_one(slug, code)
    result = ds.find_one_and_update(
        {"project_slug": slug, "code": code},
        {"$set": {**changes, "updated": _now()}},
        return_document=ReturnDocument.AFTER,
        projection=NO_ID,
    )
    return result
