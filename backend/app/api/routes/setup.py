"""Routes nhóm Setup — evaluation sets (bộ tiêu chí gồm nhiều evaluator)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter

from ...services import setup as setupController
from ...schemas.evaluation_set import EvaluationSetCreate, EvaluationSetUpdate

router = APIRouter()


@router.get("/api/projects/{slug}/evaluation-sets", tags=["Setup · Evaluation Sets"])
def evaluation_sets(slug: str):
    """Danh sách set + version hiện tại + số evaluator (bảng danh mục)."""
    return setupController.evaluation_sets(slug)


@router.post(
    "/api/projects/{slug}/evaluation-sets", status_code=201, tags=["Setup · Evaluation Sets"]
)
def create_evaluation_set(slug: str, payload: EvaluationSetCreate):
    """Tạo suite mới từ wizard — snapshot đầu tiên là v1.0."""
    return setupController.create_evaluation_set(slug, payload)


@router.get("/api/projects/{slug}/evaluation-sets/{set_id}", tags=["Setup · Evaluation Sets"])
def evaluation_set_detail(slug: str, set_id: str, version: Optional[str] = None):
    """Chi tiết set: meta + danh sách versions + nội dung version yêu cầu."""
    return setupController.evaluation_set_detail(slug, set_id, version)


@router.put("/api/projects/{slug}/evaluation-sets/{set_id}", tags=["Setup · Evaluation Sets"])
def update_evaluation_set(slug: str, set_id: str, payload: EvaluationSetUpdate):
    """"Lưu là vX.Y" — snapshot mới; version tự bump từ bản mới nhất (v3.0 -> v3.1)."""
    return setupController.update_evaluation_set(slug, set_id, payload)


@router.delete("/api/projects/{slug}/evaluation-sets/{set_id}", tags=["Setup · Evaluation Sets"])
def delete_evaluation_set(slug: str, set_id: str):
    return setupController.delete_evaluation_set(slug, set_id)
