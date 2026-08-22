"""Golden · datasets + items CRUD — ground-truth items đã được người review (MongoDB).

Tách từ solveDatasetController: quản lý bộ câu (datasets) và các item bên trong.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException

from ...repositories import golden as goldenModel
from ...schemas.golden import GoldenDatasetCreate, GoldenItemCreate, GoldenItemUpdate
from ...db import check_slug


def _check_dataset(slug: str, code: str) -> dict[str, Any]:
    doc = goldenModel.find_dataset(slug, code)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Golden dataset '{code}' không tồn tại")
    return doc


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

def golden_datasets(slug: str):
    check_slug(slug)
    return goldenModel.find_datasets(slug)


def create_golden_dataset(slug: str, payload: GoldenDatasetCreate):
    check_slug(slug)
    doc = goldenModel.create_dataset(slug, payload)
    if doc is None:
        raise HTTPException(status_code=409, detail=f"Code '{payload.code}' đã tồn tại")
    return {**doc, "items_count": 0}


def delete_golden_dataset(slug: str, code: str):
    check_slug(slug)
    _check_dataset(slug, code)
    deleted_items = goldenModel.delete_dataset(slug, code)
    return {"deleted": code, "deleted_items": deleted_items}


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

def golden_items(
    slug: str,
    code: str,
    category: Optional[str],
    difficulty: Optional[str],
    tag: Optional[str],
    search: Optional[str],
    limit: int,
    offset: int,
):
    check_slug(slug)
    _check_dataset(slug, code)
    filt = goldenModel.build_item_filter(
        {"project_slug": slug, "dataset_code": code}, category, difficulty, tag, search
    )
    docs, total = goldenModel.find_items(filt, limit, offset)
    for doc in docs:
        doc["metadata"] = goldenModel.normalize_item_metadata(doc.get("metadata"))
    return {"items": docs, "total": total, "limit": limit, "offset": offset}


def get_golden_item(slug: str, code: str, item_id: str):
    check_slug(slug)
    doc = goldenModel.find_item(slug, code, item_id)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Item '{item_id}' không tồn tại")
    return doc


def create_golden_item(slug: str, code: str, payload: GoldenItemCreate):
    check_slug(slug)
    _check_dataset(slug, code)
    item_id = payload.id or goldenModel.new_item_id()
    doc = goldenModel.create_item(slug, code, item_id, payload)
    if doc is None:
        raise HTTPException(status_code=409, detail=f"Item '{item_id}' đã tồn tại")
    return doc


def update_golden_item(slug: str, code: str, item_id: str, payload: GoldenItemUpdate):
    check_slug(slug)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Không có field nào để cập nhật")
    doc = goldenModel.update_item(slug, code, item_id, changes)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Item '{item_id}' không tồn tại")
    return doc


def delete_golden_item(slug: str, code: str, item_id: str):
    check_slug(slug)
    if not goldenModel.delete_item(slug, code, item_id):
        raise HTTPException(status_code=404, detail=f"Item '{item_id}' không tồn tại")
    return {"deleted": item_id}
