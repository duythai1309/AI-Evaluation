"""Golden Dataset — thao tác cấp bộ câu (golden_datasets) trên MongoDB Atlas."""
from __future__ import annotations

from typing import Any, Optional

from pymongo import ReplaceOne
from pymongo.errors import DuplicateKeyError

from .base import NO_ID, collections, now


def find_datasets(slug: str) -> list[dict[str, Any]]:
    """Danh sách bộ câu kèm items_count và SỐ MỤC ĐÃ CÓ NGƯỜI DUYỆT.

    "Golden" nghĩa là ground truth đúng — nó là thước đo, thước sai thì mọi số đo sau
    đó sai mà không có gì báo. Máy sinh ra thì mới là ứng viên. Không đếm số mục đã
    duyệt thì cả hệ thống không phân biệt nổi hai thứ đó, mà cái tên "golden" lại khiến
    ai cũng đinh ninh là đã đúng.
    """
    ds, items, _ = collections()
    result = []
    for doc in ds.find({"project_slug": slug}, NO_ID).sort("code", 1):
        base = {"project_slug": slug, "dataset_code": doc["code"]}
        doc["items_count"] = items.count_documents(base)
        doc["reviewed_count"] = items.count_documents(
            {**base, "reviewed_by": {"$nin": [None, ""]}}
        )
        result.append(doc)
    return result


def count_unreviewed(slug: str, code: str) -> int:
    _, items, _ = collections()
    return items.count_documents(
        {"project_slug": slug, "dataset_code": code, "reviewed_by": {"$in": [None, ""]}}
    )


def find_dataset(slug: str, code: str) -> Optional[dict[str, Any]]:
    ds, _, _ = collections()
    return ds.find_one({"project_slug": slug, "code": code}, NO_ID)


def existing_dataset_codes(slug: str) -> set[str]:
    ds, _, _ = collections()
    return {d["code"] for d in ds.find({"project_slug": slug}, {"_id": 0, "code": 1})}


def create_dataset(slug: str, payload: "GoldenDatasetCreate") -> Optional[dict[str, Any]]:
    """Tạo bộ câu. Trả None nếu code đã tồn tại."""
    ds, _, _ = collections()
    doc = {
        "project_slug": slug,
        "code": payload.code,
        "name": payload.name,
        "version": payload.version,
        "tags": payload.tags,
        "created_at": now(),
        "updated_at": now(),
    }
    try:
        ds.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc.pop("_id", None)  # insert_one gắn ObjectId vào doc
    return doc


def delete_dataset(slug: str, code: str) -> int:
    """Xoá bộ câu + items của nó, gỡ khỏi mọi suite; trả số item đã xoá."""
    ds, items, suites = collections()
    deleted_items = items.delete_many(
        {"project_slug": slug, "dataset_code": code}
    ).deleted_count
    ds.delete_one({"project_slug": slug, "code": code})
    # Gỡ dataset khỏi mọi suite đang tham chiếu nó
    suites.update_many({"project_slug": slug}, {"$pull": {"dataset_codes": code}})
    return deleted_items


def count_dataset_items(slug: str, code: str) -> int:
    """Số item đang có trong 1 bộ câu — để cảnh báo trước khi ghi đè.

    Tên phải khác `count_items(filt)` ở dưới: cùng tên thì định nghĩa sau đè lên
    định nghĩa trước và mọi lời gọi ở đây sẽ vỡ.
    """
    _, items, _ = collections()
    return items.count_documents({"project_slug": slug, "dataset_code": code})


def upsert_import(
    slug: str,
    code: str,
    name: str,
    records: list[dict[str, Any]],
    default_tags: list[str],
    prune: bool = False,
) -> dict[str, Any]:
    """Upsert bộ câu + toàn bộ record theo id — idempotent.

    `prune=True`: xoá luôn item cũ không còn trong `records`, để bộ câu đúng bằng
    payload. Xoá SAU khi upsert xong, nên không có thời điểm nào dữ liệu ít hơn cả
    hai phiên bản — upsert hỏng giữa chừng thì bộ cũ vẫn nguyên.
    """
    ds, items, _ = collections()
    ds.update_one(
        {"project_slug": slug, "code": code},
        {
            "$set": {"name": name, "updated_at": now()},
            "$setOnInsert": {"version": "v1", "tags": default_tags, "created_at": now()},
        },
        upsert=True,
    )
    result = items.bulk_write(
        [
            ReplaceOne(
                {"project_slug": slug, "dataset_code": code, "id": rec["id"]},
                {
                    "project_slug": slug,
                    "dataset_code": code,
                    "id": rec["id"],
                    "input": rec.get("input"),
                    "expected_output": rec.get("expected_output"),
                    "reviewed_by": rec.get("reviewed_by"),
                    "reviewed_at": rec.get("reviewed_at"),
                    "review_note": rec.get("review_note"),
                    "metadata": rec.get("metadata", {}),
                    "updated_at": now(),
                },
                upsert=True,
            )
            for rec in records
        ]
    )
    removed = 0
    if prune:
        removed = items.delete_many(
            {
                "project_slug": slug,
                "dataset_code": code,
                "id": {"$nin": [rec["id"] for rec in records]},
            }
        ).deleted_count
    return {
        "dataset": code,
        "total": len(records),
        "inserted": len(result.upserted_ids),
        "updated": result.modified_count,
        "removed": removed,
    }
