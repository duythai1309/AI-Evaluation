"""Routes nhóm Golden Dataset — ground-truth items đã review, lưu trên MongoDB."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from ...services import golden as solveDatasetController
from ...schemas.golden import (
    GoldenBulkRequest,
    GoldenDatasetCreate,
    GoldenExportRequest,
    GoldenImportRequest,
    GoldenItemCreate,
    GoldenItemUpdate,
    GoldenSuiteCreate,
    GoldenSuiteUpdate,
)

router = APIRouter()

TAG = "Golden Dataset"


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/golden-datasets", tags=[TAG])
def golden_datasets(slug: str):
    return solveDatasetController.golden_datasets(slug)


@router.post("/api/projects/{slug}/golden-datasets", status_code=201, tags=[TAG])
def create_golden_dataset(slug: str, payload: GoldenDatasetCreate):
    return solveDatasetController.create_golden_dataset(slug, payload)


@router.delete("/api/projects/{slug}/golden-datasets/{code}", tags=[TAG])
def delete_golden_dataset(slug: str, code: str):
    return solveDatasetController.delete_golden_dataset(slug, code)


@router.post("/api/projects/{slug}/golden-datasets/{code}/export", status_code=201, tags=[TAG])
def export_golden_to_dataset(slug: str, code: str, payload: GoldenExportRequest):
    """Đổ bộ câu sang Datasets — engine offline eval chỉ đọc được từ đó.

    Trường riêng của evaluator trong metadata trải phẳng thành cột cùng tên; cột
    `response` để rỗng vì engine chấm câu trả lời có sẵn chứ không tự gọi app.
    """
    return solveDatasetController.export_golden_to_dataset(slug, code, payload)


@router.post("/api/projects/{slug}/golden-datasets/bulk", tags=[TAG])
def bulk_upsert_golden(slug: str, payload: GoldenBulkRequest):
    """Ghi cả bộ câu trong 1 request — idempotent (upsert theo id).

    Dùng cho Data Builder: 150 câu đi 1 lần thay vì 150 request, và chạy lại sau
    khi lỗi không để lại dataset dở dang.
    """
    return solveDatasetController.bulk_upsert_golden(slug, payload)


@router.post("/api/projects/{slug}/golden-datasets/import", tags=[TAG])
def import_golden(slug: str, payload: GoldenImportRequest):
    """Nạp file seed (.jsonl/.csv trong backend/datasets/) vào MongoDB — idempotent."""
    return solveDatasetController.import_golden(slug, payload)


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/golden-datasets/{code}/items", tags=[TAG])
def golden_items(
    slug: str,
    code: str,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    return solveDatasetController.golden_items(
        slug, code, category, difficulty, tag, search, limit, offset
    )


@router.get("/api/projects/{slug}/golden-datasets/{code}/items/{item_id}", tags=[TAG])
def get_golden_item(slug: str, code: str, item_id: str):
    return solveDatasetController.get_golden_item(slug, code, item_id)


@router.post("/api/projects/{slug}/golden-datasets/{code}/items", status_code=201, tags=[TAG])
def create_golden_item(slug: str, code: str, payload: GoldenItemCreate):
    return solveDatasetController.create_golden_item(slug, code, payload)


@router.patch("/api/projects/{slug}/golden-datasets/{code}/items/{item_id}", tags=[TAG])
def update_golden_item(slug: str, code: str, item_id: str, payload: GoldenItemUpdate):
    return solveDatasetController.update_golden_item(slug, code, item_id, payload)


@router.delete("/api/projects/{slug}/golden-datasets/{code}/items/{item_id}", tags=[TAG])
def delete_golden_item(slug: str, code: str, item_id: str):
    return solveDatasetController.delete_golden_item(slug, code, item_id)


# ---------------------------------------------------------------------------
# Suites — bộ dataset gồm nhiều bộ câu
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/golden-suites", tags=[TAG])
def golden_suites(slug: str):
    return solveDatasetController.golden_suites(slug)


@router.post("/api/projects/{slug}/golden-suites", status_code=201, tags=[TAG])
def create_golden_suite(slug: str, payload: GoldenSuiteCreate):
    return solveDatasetController.create_golden_suite(slug, payload)


@router.patch("/api/projects/{slug}/golden-suites/{code}", tags=[TAG])
def update_golden_suite(slug: str, code: str, payload: GoldenSuiteUpdate):
    return solveDatasetController.update_golden_suite(slug, code, payload)


@router.delete("/api/projects/{slug}/golden-suites/{code}", tags=[TAG])
def delete_golden_suite(slug: str, code: str):
    """Chỉ xoá suite — các bộ câu (datasets) bên trong giữ nguyên."""
    return solveDatasetController.delete_golden_suite(slug, code)


@router.get("/api/projects/{slug}/golden-suites/{code}/items", tags=[TAG])
def golden_suite_items(
    slug: str,
    code: str,
    category: Optional[str] = None,
    difficulty: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """Items gộp từ mọi bộ câu trong suite — dùng để chạy eval trên cả bộ."""
    return solveDatasetController.golden_suite_items(
        slug, code, category, difficulty, tag, search, limit, offset
    )
