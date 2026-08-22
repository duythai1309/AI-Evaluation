"""Golden Dataset — thao tác cấp suite (golden_suites).

Suite tham chiếu dataset_codes, không copy items.
"""
from __future__ import annotations

from typing import Any, Optional

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .base import NO_ID, collections, now


def suite_items_filter(slug: str, dataset_codes: list[str]) -> dict[str, Any]:
    return {"project_slug": slug, "dataset_code": {"$in": dataset_codes}}


def count_items(filt: dict[str, Any]) -> int:
    _, items, _ = collections()
    return items.count_documents(filt)


def find_suites(slug: str) -> list[dict[str, Any]]:
    """Danh sách suite kèm datasets_count + items_count."""
    _, items, suites = collections()
    result = []
    for doc in suites.find({"project_slug": slug}, NO_ID).sort("code", 1):
        codes = doc.get("dataset_codes", [])
        doc["datasets_count"] = len(codes)
        doc["items_count"] = (
            items.count_documents(suite_items_filter(slug, codes)) if codes else 0
        )
        result.append(doc)
    return result


def find_suite(slug: str, code: str) -> Optional[dict[str, Any]]:
    _, _, suites = collections()
    return suites.find_one({"project_slug": slug, "code": code}, NO_ID)


def create_suite(slug: str, payload: "GoldenSuiteCreate") -> Optional[dict[str, Any]]:
    """Tạo suite. Trả None nếu code đã tồn tại."""
    _, _, suites = collections()
    doc = {
        "project_slug": slug,
        "code": payload.code,
        "name": payload.name,
        "description": payload.description,
        "dataset_codes": payload.dataset_codes,
        "tags": payload.tags,
        "created_at": now(),
        "updated_at": now(),
    }
    try:
        suites.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc.pop("_id", None)
    return doc


def update_suite(slug: str, code: str, changes: dict[str, Any]) -> Optional[dict[str, Any]]:
    _, _, suites = collections()
    return suites.find_one_and_update(
        {"project_slug": slug, "code": code},
        {"$set": {**changes, "updated_at": now()}},
        projection=NO_ID,
        return_document=ReturnDocument.AFTER,
    )


def delete_suite(slug: str, code: str) -> bool:
    """Chỉ xoá suite — các bộ câu (datasets) bên trong giữ nguyên."""
    _, _, suites = collections()
    return suites.delete_one({"project_slug": slug, "code": code}).deleted_count > 0


def find_suite_items(
    filt: dict[str, Any], limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    _, items, _ = collections()
    docs = list(
        items.find(filt, NO_ID).sort([("dataset_code", 1), ("id", 1)]).skip(offset).limit(limit)
    )
    return docs, items.count_documents(filt)
