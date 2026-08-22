"""Dataset — thao tác cấp row (collection `dataset_rows`) trên MongoDB Atlas."""
from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from pymongo.errors import DuplicateKeyError

from .base import NO_ID, _now, collections


def find_rows(slug: str, code: str, limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
    _, ds_rows = collections()
    filt = {"project_slug": slug, "dataset_code": code}
    items = list(ds_rows.find(filt, NO_ID).sort("order", 1).skip(offset).limit(limit))
    return items, ds_rows.count_documents(filt)


def find_row(slug: str, code: str, row_id: str) -> Optional[dict[str, Any]]:
    _, ds_rows = collections()
    return ds_rows.find_one(
        {"project_slug": slug, "dataset_code": code, "row_id": row_id}, NO_ID
    )


def count_rows(slug: str, code: str) -> int:
    _, ds_rows = collections()
    return ds_rows.count_documents({"project_slug": slug, "dataset_code": code})


def add_row(slug: str, code: str, data: dict[str, Any]) -> tuple[dict[str, Any], int]:
    """Thêm 1 row vào cuối dataset; trả (row, tổng số row sau khi thêm)."""
    ds, ds_rows = collections()
    filt = {"project_slug": slug, "dataset_code": code}
    last = ds_rows.find_one(filt, {"order": 1}, sort=[("order", -1)])
    order = (last or {}).get("order", 0) + 1
    row = {
        "project_slug": slug,
        "dataset_code": code,
        "row_id": f"{code}-row-{order - 1:04d}",
        "order": order,
        "data": data,
        "state": "draft",
        "review": None,
        "executions": {},
        "ref_free": None,
    }
    try:
        ds_rows.insert_one(row)
    except DuplicateKeyError:
        # row_id theo order có thể trùng nếu từng xoá row — fallback uuid
        row.pop("_id", None)
        row["row_id"] = f"{code}-row-{uuid4().hex[:8]}"
        ds_rows.insert_one(row)
    row.pop("_id", None)
    total = ds_rows.count_documents(filt)
    ds.update_one(
        {"project_slug": slug, "code": code},
        {"$set": {"rows": total, "updated": _now()}},
    )
    return row, total


def update_row(slug: str, code: str, row_id: str, data: dict[str, Any]) -> Optional[dict[str, Any]]:
    """Thay toàn bộ `data` của 1 row đã có; None nếu không tìm thấy row."""
    _, ds_rows = collections()
    filt = {"project_slug": slug, "dataset_code": code, "row_id": row_id}
    ds_rows.update_one(filt, {"$set": {"data": data}})
    return ds_rows.find_one(filt, NO_ID)


def delete_row(slug: str, code: str, row_id: str) -> Optional[int]:
    """Xóa đúng một row; trả tổng rows còn lại hoặc None nếu row không tồn tại."""
    ds, ds_rows = collections()
    filt = {"project_slug": slug, "dataset_code": code, "row_id": row_id}
    if ds_rows.delete_one(filt).deleted_count != 1:
        return None
    total = ds_rows.count_documents({"project_slug": slug, "dataset_code": code})
    ds.update_one(
        {"project_slug": slug, "code": code},
        {"$set": {"rows": total, "updated": _now()}},
    )
    return total


def apply_columns(
    slug: str,
    code: str,
    new_cols: list[dict[str, Any]],
    renames: dict[str, str],
    removed: list[str],
) -> dict[str, Any]:
    """Ghi schema cột mới + migrate data trong rows ($rename / $unset)."""
    ds, ds_rows = collections()
    filt = {"project_slug": slug, "dataset_code": code}
    if renames:
        ds_rows.update_many(filt, {"$rename": renames})
    if removed:
        ds_rows.update_many(filt, {"$unset": {f"data.{k}": "" for k in removed}})
    ds.update_one(
        {"project_slug": slug, "code": code},
        {"$set": {"columns": new_cols, "updated": _now()}},
    )
    return ds.find_one({"project_slug": slug, "code": code}, NO_ID)


def find_rows_for_run(slug: str, code: str, sample_limit: Optional[int]) -> list[dict[str, Any]]:
    """Rows theo thứ tự `order` để engine offline eval chấm (giới hạn sample_limit nếu có)."""
    _, ds_rows = collections()
    cursor = ds_rows.find({"project_slug": slug, "dataset_code": code}, NO_ID).sort("order", 1)
    if sample_limit:
        cursor = cursor.limit(sample_limit)
    return list(cursor)
