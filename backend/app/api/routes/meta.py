"""Routes nhóm Meta — health check, projects, overview."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from ...services import meta as metaController
from ...schemas.project import ProjectCreate
from ..deps import CurrentUser

router = APIRouter()


@router.get("/api/health", tags=["Meta"])
def health() -> dict[str, Any]:
    return metaController.health()


@router.get("/api/health/mongo", tags=["Meta"])
def health_mongo() -> dict[str, Any]:
    """Kiểm tra kết nối MongoDB Atlas (503 nếu chưa cấu hình / không kết nối được)."""
    return metaController.health_mongo()


@router.get("/api/projects", tags=["Meta"])
def list_projects(user: dict = CurrentUser):
    return metaController.list_projects(user["id"])


@router.post("/api/projects", status_code=201, tags=["Meta"])
def create_project(payload: ProjectCreate, user: dict = CurrentUser):
    """Tạo project mới + dòng overview rỗng. 409 nếu trùng tên (không phân biệt hoa thường)."""
    return metaController.create_project(payload, user)


@router.get("/api/projects/{slug}", tags=["Meta"])
def get_project(slug: str, user: dict = CurrentUser):
    return metaController.get_project(slug, user["id"])


@router.get("/api/projects/{slug}/overview", tags=["Meta"])
def overview(slug: str, user: dict = CurrentUser):
    return metaController.overview(slug, user["id"])
