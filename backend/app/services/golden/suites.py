"""Golden · suites — bộ dataset gồm nhiều bộ câu (tham chiếu dataset_codes).

Tách từ solveDatasetController: CRUD suite + gộp item của mọi bộ câu trong suite.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from ...repositories import golden as goldenModel
from ...schemas.golden import GoldenSuiteCreate, GoldenSuiteUpdate
from ...db import check_slug


def _validate_dataset_codes(slug: str, codes: list[str]) -> None:
    """400 nếu có dataset code không tồn tại trong project."""
    existing = goldenModel.existing_dataset_codes(slug)
    missing = [c for c in codes if c not in existing]
    if missing:
        raise HTTPException(
            status_code=400, detail=f"Dataset không tồn tại: {', '.join(missing)}"
        )


def golden_suites(slug: str):
    check_slug(slug)
    return goldenModel.find_suites(slug)


def create_golden_suite(slug: str, payload: GoldenSuiteCreate):
    check_slug(slug)
    _validate_dataset_codes(slug, payload.dataset_codes)
    doc = goldenModel.create_suite(slug, payload)
    if doc is None:
        raise HTTPException(status_code=409, detail=f"Code '{payload.code}' đã tồn tại")
    return {
        **doc,
        "datasets_count": len(payload.dataset_codes),
        "items_count": goldenModel.count_items(
            goldenModel.suite_items_filter(slug, payload.dataset_codes)
        )
        if payload.dataset_codes
        else 0,
    }


def update_golden_suite(slug: str, code: str, payload: GoldenSuiteUpdate):
    check_slug(slug)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Không có field nào để cập nhật")
    if "dataset_codes" in changes:
        _validate_dataset_codes(slug, changes["dataset_codes"] or [])
    doc = goldenModel.update_suite(slug, code, changes)
    if doc is None:
        raise HTTPException(status_code=404, detail=f"Suite '{code}' không tồn tại")
    return doc


def delete_golden_suite(slug: str, code: str):
    """Chỉ xoá suite — các bộ câu (datasets) bên trong giữ nguyên."""
    check_slug(slug)
    if not goldenModel.delete_suite(slug, code):
        raise HTTPException(status_code=404, detail=f"Suite '{code}' không tồn tại")
    return {"deleted": code}


def golden_suite_items(
    slug: str,
    code: str,
    category: Optional[str],
    difficulty: Optional[str],
    tag: Optional[str],
    search: Optional[str],
    limit: int,
    offset: int,
):
    """Items gộp từ mọi bộ câu trong suite — dùng để chạy eval trên cả bộ."""
    check_slug(slug)
    suite = goldenModel.find_suite(slug, code)
    if suite is None:
        raise HTTPException(status_code=404, detail=f"Suite '{code}' không tồn tại")

    # Bỏ qua dataset đã bị xoá mà suite còn tham chiếu (phòng hờ)
    existing = goldenModel.existing_dataset_codes(slug)
    codes = [c for c in suite.get("dataset_codes", []) if c in existing]
    if not codes:
        return {"items": [], "total": 0, "datasets": [], "limit": limit, "offset": offset}

    filt = goldenModel.build_item_filter(
        goldenModel.suite_items_filter(slug, codes), category, difficulty, tag, search
    )
    docs, total = goldenModel.find_suite_items(filt, limit, offset)
    for doc in docs:
        doc["metadata"] = goldenModel.normalize_item_metadata(doc.get("metadata"))
    return {
        "items": docs,
        "total": total,
        "datasets": codes,
        "limit": limit,
        "offset": offset,
    }
