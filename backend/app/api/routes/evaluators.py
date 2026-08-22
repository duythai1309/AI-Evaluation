"""Routes trang Setup / Evaluators — evaluator library có versioning."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, UploadFile

from ...services import evaluators as evaluatorsController
from ...schemas.evaluator import EvaluatorCreate, EvaluatorUpdate, EvaluatorVersionCreate

router = APIRouter()


# ---------------------------------------------------------------------------
# Templates (không gắn project)
# ---------------------------------------------------------------------------

@router.get("/api/evaluator-templates", tags=["Setup · Evaluators"])
def evaluator_templates():
    """Nội dung 3 file template — FE prefill tab "Soạn từ template"."""
    return evaluatorsController.evaluator_templates()


@router.get("/api/evaluator-templates.zip", tags=["Setup · Evaluators"])
def evaluator_templates_zip():
    """Zip 3 file template — nút "Download templates" trong modal upload."""
    return evaluatorsController.evaluator_templates_zip()


# ---------------------------------------------------------------------------
# CRUD theo project
# ---------------------------------------------------------------------------

@router.get("/api/projects/{slug}/evaluators", tags=["Setup · Evaluators"])
def evaluators(slug: str):
    """Danh sách evaluator + thông tin version hiện tại (Output/Version cột bảng)."""
    return evaluatorsController.evaluators(slug)


@router.post("/api/projects/{slug}/evaluators", status_code=201, tags=["Setup · Evaluators"])
def create_evaluator(slug: str, payload: EvaluatorCreate):
    """Tạo evaluator từ tab "Soạn từ template" — nguồn internal, trạng thái draft."""
    return evaluatorsController.create_evaluator(slug, payload)


@router.post("/api/projects/{slug}/evaluators/upload", status_code=201, tags=["Setup · Evaluators"])
async def upload_evaluator(slug: str, file: UploadFile):
    """Upload zip: [name].md (bắt buộc) + [name].rubrics.json (bắt buộc) + [name].reference.json."""
    return await evaluatorsController.upload_evaluator(slug, file)


@router.get("/api/projects/{slug}/evaluators/{code}", tags=["Setup · Evaluators"])
def evaluator_detail(slug: str, code: str, version: Optional[str] = None):
    """Chi tiết evaluator: meta + danh sách versions + nội dung version yêu cầu."""
    return evaluatorsController.evaluator_detail(slug, code, version)


@router.patch("/api/projects/{slug}/evaluators/{code}", tags=["Setup · Evaluators"])
def update_evaluator(slug: str, code: str, payload: EvaluatorUpdate):
    """Đổi status (toggle Active/Draft), tags, name, description."""
    return evaluatorsController.update_evaluator(slug, code, payload)


@router.post(
    "/api/projects/{slug}/evaluators/{code}/versions",
    status_code=201,
    tags=["Setup · Evaluators"],
)
def save_evaluator_version(slug: str, code: str, payload: EvaluatorVersionCreate):
    """"Save as vX.Y" — snapshot mới; version tự bump từ bản mới nhất (v2.4 -> v2.5)."""
    return evaluatorsController.save_evaluator_version(slug, code, payload)


@router.delete("/api/projects/{slug}/evaluators/{code}", tags=["Setup · Evaluators"])
def delete_evaluator(slug: str, code: str):
    return evaluatorsController.delete_evaluator(slug, code)
