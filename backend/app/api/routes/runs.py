"""Routes nhóm Runs/Production — datasets (MongoDB), offline-evals, online-evals."""
from __future__ import annotations

from fastapi import APIRouter, Query

from ...services import runs as runsController
from ...schemas.dataset import (
    DatasetColumnsUpdate,
    DatasetCreate,
    DatasetImport,
    DatasetMetadataUpdate,
    DatasetRowCreate,
    DatasetRowUpdate,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/datasets", tags=["Runs"])
def datasets(slug: str):
    return runsController.datasets(slug)


@router.post("/api/projects/{slug}/datasets", status_code=201, tags=["Runs"])
def create_dataset(slug: str, payload: DatasetCreate):
    return runsController.create_dataset(slug, payload)


@router.post("/api/projects/{slug}/datasets/import", status_code=201, tags=["Runs"])
def import_dataset(slug: str, payload: DatasetImport):
    """Bước Confirm của flow Upload Dataset — tạo Draft + bulk insert rows (MongoDB)."""
    return runsController.import_dataset(slug, payload)


@router.get("/api/projects/{slug}/datasets/{code}/rows", tags=["Runs"])
def dataset_rows(
    slug: str,
    code: str,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """Rows của dataset (data{} cột động + eval plane) — dùng cho nút Open."""
    return runsController.dataset_rows(slug, code, limit, offset)


@router.post("/api/projects/{slug}/datasets/{code}/rows", status_code=201, tags=["Runs"])
def create_dataset_row(slug: str, code: str, payload: DatasetRowCreate):
    """Thêm 1 row vào cuối dataset — data theo schema cột động (nút Add row)."""
    return runsController.create_dataset_row(slug, code, payload)


@router.put("/api/projects/{slug}/datasets/{code}/rows/{row_id}", tags=["Runs"])
def update_dataset_row(slug: str, code: str, row_id: str, payload: DatasetRowUpdate):
    """Sửa nội dung 1 row đã có (nút bút ở bảng Dataset)."""
    return runsController.update_dataset_row(slug, code, row_id, payload)


@router.delete("/api/projects/{slug}/datasets/{code}/rows/{row_id}", tags=["Runs"])
def delete_dataset_row(slug: str, code: str, row_id: str):
    return runsController.delete_dataset_row(slug, code, row_id)


@router.patch("/api/projects/{slug}/datasets/{code}", tags=["Runs"])
def update_dataset_metadata(slug: str, code: str, payload: DatasetMetadataUpdate):
    return runsController.update_dataset_metadata(slug, code, payload)


@router.put("/api/projects/{slug}/datasets/{code}/columns", tags=["Runs"])
def update_dataset_columns(slug: str, code: str, payload: DatasetColumnsUpdate):
    """Thay toàn bộ schema cột (nút Edit columns)."""
    return runsController.update_dataset_columns(slug, code, payload)


@router.get("/api/projects/{slug}/datasets/{code}/versions", tags=["Runs"])
def dataset_versions(slug: str, code: str):
    """Danh sách version của dataset — hiện mỗi dataset có 1 version đang active."""
    return runsController.dataset_versions(slug, code)


@router.post("/api/projects/{slug}/datasets/{code}/duplicate", status_code=201, tags=["Runs"])
def duplicate_dataset(slug: str, code: str):
    """Nhân bản dataset: copy metadata + toàn bộ rows sang code mới `<code>-copy[-n]`."""
    return runsController.duplicate_dataset(slug, code)


@router.delete("/api/projects/{slug}/datasets/{code}", tags=["Runs"])
def delete_dataset(slug: str, code: str):
    """Xoá dataset + toàn bộ rows của nó trên MongoDB."""
    return runsController.delete_dataset(slug, code)


# ---------------------------------------------------------------------------
# Danh sách run
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/offline-evals", tags=["Runs"])
def offline_evals(slug: str):
    return runsController.offline_evals(slug)


@router.get("/api/projects/{slug}/online-evals", tags=["Production"])
def online_evals(slug: str):
    return runsController.online_evals(slug)


@router.get("/api/projects/{slug}/online-evals/{eval_id}", tags=["Production"])
def online_eval_detail(slug: str, eval_id: str):
    """Chi tiết 1 lần chạy online eval và logs từ online_eval_traces."""
    return runsController.online_eval_detail(slug, eval_id)


@router.post("/api/projects/{slug}/online-evals/{eval_id}/insights", tags=["Production"])
def online_eval_insights(slug: str, eval_id: str):
    return runsController.online_eval_insights(slug, eval_id)


@router.delete("/api/projects/{slug}/online-evals/{eval_id}", tags=["Production"])
def delete_online_eval(slug: str, eval_id: str):
    return runsController.delete_online_eval(slug, eval_id)
