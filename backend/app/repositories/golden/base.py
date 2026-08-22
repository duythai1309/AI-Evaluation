"""Golden Dataset — helper dùng chung (collections, index, filter, chuẩn hoá metadata).

Collections (db evaldb):
    golden_datasets — doc cấp dataset (bộ câu): project_slug, code, name, version, tags
    golden_items    — doc cấp item: project_slug, dataset_code, id, input,
                      expected_output, reviewed_by/at, review_note, metadata
    golden_suites   — doc cấp suite (bộ dataset gồm nhiều bộ câu): project_slug,
                      code, name, description, dataset_codes[], tags

Unique index: (project_slug, code) cho datasets/suites và (project_slug, dataset_code, id)
cho items — tạo lazy ở lần truy cập đầu tiên (Atlas down thì trả 503 per-request như Postgres).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Optional

from pymongo.collection import Collection

from ...db import mongo_db

# Projection loại _id (ObjectId không serialize được qua JSON)
NO_ID = {"_id": 0}

_indexes_ready = False


def normalize_item_metadata(value: Any) -> dict[str, Any]:
    """Convert Data Builder taxonomy tags to the Golden Dataset API shape."""
    metadata = dict(value) if isinstance(value, dict) else {}
    tags = metadata.get("tags")
    if not isinstance(tags, dict):
        return metadata

    topic = tags.get("topic")
    difficulty = tags.get("difficulty")
    question_type = tags.get("type")
    if topic and not metadata.get("category"):
        metadata["category"] = topic
    if difficulty and not metadata.get("difficulty"):
        metadata["difficulty"] = difficulty
    metadata["tags"] = [question_type] if question_type else []
    return metadata


def normalize_optional_item_metadata(value: Any) -> Optional[dict[str, Any]]:
    return None if value is None else normalize_item_metadata(value)


def collections() -> tuple[Collection, Collection, Collection]:
    """Trả về (golden_datasets, golden_items, golden_suites); đảm bảo unique index lần đầu."""
    global _indexes_ready
    mdb = mongo_db()
    ds, items, suites = mdb["golden_datasets"], mdb["golden_items"], mdb["golden_suites"]
    if not _indexes_ready:
        ds.create_index([("project_slug", 1), ("code", 1)], unique=True)
        items.create_index(
            [("project_slug", 1), ("dataset_code", 1), ("id", 1)], unique=True
        )
        suites.create_index([("project_slug", 1), ("code", 1)], unique=True)
        _indexes_ready = True
    return ds, items, suites


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_item_filter(
    base: dict[str, Any],
    category: Optional[str],
    difficulty: Optional[str],
    tag: Optional[str],
    search: Optional[str],
) -> dict[str, Any]:
    """Thêm điều kiện lọc/tìm kiếm vào filter gốc."""
    filt = dict(base)
    clauses: list[dict[str, Any]] = []
    if category:
        clauses.append({"$or": [
            {"metadata.category": category},
            {"metadata.tags.topic": category},
        ]})
    if difficulty:
        clauses.append({"$or": [
            {"metadata.difficulty": difficulty},
            {"metadata.tags.difficulty": difficulty},
        ]})
    if tag:
        clauses.append({"$or": [
            {"metadata.tags": tag},
            {"metadata.tags.type": tag},
        ]})
    if search:
        rx = {"$regex": re.escape(search), "$options": "i"}
        clauses.append({"$or": [{"id": rx}, {"input": rx}, {"expected_output": rx}]})
    if clauses:
        filt["$and"] = clauses
    return filt
