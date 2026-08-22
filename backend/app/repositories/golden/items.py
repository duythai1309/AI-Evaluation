"""Golden Dataset — thao tác cấp item (golden_items) trên MongoDB Atlas."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .base import NO_ID, collections, now


def find_items(filt: dict[str, Any], limit: int, offset: int) -> tuple[list[dict[str, Any]], int]:
    _, items, _ = collections()
    docs = list(items.find(filt, NO_ID).sort("id", 1).skip(offset).limit(limit))
    return docs, items.count_documents(filt)


def find_item(slug: str, code: str, item_id: str) -> Optional[dict[str, Any]]:
    _, items, _ = collections()
    return items.find_one({"project_slug": slug, "dataset_code": code, "id": item_id}, NO_ID)


def new_item_id() -> str:
    return f"gold-{uuid.uuid4().hex[:8]}"


def create_item(
    slug: str, code: str, item_id: str, payload: "GoldenItemCreate"
) -> Optional[dict[str, Any]]:
    """Tạo item với id đã chốt ở controller. Trả None nếu id đã tồn tại trong bộ câu."""
    _, items, _ = collections()
    doc = {
        "project_slug": slug,
        "dataset_code": code,
        "id": item_id,
        "input": payload.input,
        "expected_output": payload.expected_output,
        "reviewed_by": payload.reviewed_by,
        "reviewed_at": payload.reviewed_at,
        "review_note": payload.review_note,
        "metadata": payload.metadata,
        "created_at": now(),
        "updated_at": now(),
    }
    try:
        items.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc.pop("_id", None)
    return doc


def update_item(
    slug: str, code: str, item_id: str, changes: dict[str, Any]
) -> Optional[dict[str, Any]]:
    _, items, _ = collections()
    return items.find_one_and_update(
        {"project_slug": slug, "dataset_code": code, "id": item_id},
        {"$set": {**changes, "updated_at": now()}},
        projection=NO_ID,
        return_document=ReturnDocument.AFTER,
    )


def delete_item(slug: str, code: str, item_id: str) -> bool:
    _, items, _ = collections()
    return (
        items.delete_one(
            {"project_slug": slug, "dataset_code": code, "id": item_id}
        ).deleted_count
        > 0
    )
