"""Routes nhóm Setup · LLM Models — CRUD + test call model chấm điểm."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import models as modelsController
from ...schemas.model import ModelCreate, ModelUpdate

router = APIRouter()


@router.get("/api/model-catalog", tags=["Setup · LLM Models"])
def model_catalog():
    """{provider: [model_id]} cho dropdown Model ID — không phụ thuộc project.

    Provider trả list rỗng (Azure) nghĩa là phải nhập tay: model_id của Azure là
    tên deployment người dùng tự đặt.
    """
    return modelsController.model_catalog()


@router.get("/api/projects/{slug}/models", tags=["Setup · LLM Models"])
def models(slug: str):
    return modelsController.models(slug)


@router.post("/api/projects/{slug}/models", status_code=201, tags=["Setup · LLM Models"])
def create_model(slug: str, payload: ModelCreate):
    return modelsController.create_model(slug, payload)


@router.patch("/api/projects/{slug}/models/{code}", tags=["Setup · LLM Models"])
def update_model(slug: str, code: str, payload: ModelUpdate):
    """Chỉnh sửa model — chỉ các field gửi lên mới thay đổi (PATCH semantics).

    - `provider`, `code`: không sửa được
    - `api_key`: bỏ qua = giữ nguyên, chuỗi mới = thay, `""` = xoá key
    - Tham số nâng cao gửi `null` = xoá (quay về default provider)
    """
    return modelsController.update_model(slug, code, payload)


@router.post("/api/projects/{slug}/models/{code}/test", tags=["Setup · LLM Models"])
def test_model(slug: str, code: str):
    """Test call model — gọi LLM thật 1 prompt ngắn, lưu status vào cột Last test."""
    return modelsController.test_model(slug, code)


@router.delete("/api/projects/{slug}/models/{code}", tags=["Setup · LLM Models"])
def delete_model(slug: str, code: str):
    return modelsController.delete_model(slug, code)
