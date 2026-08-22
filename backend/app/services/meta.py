"""Service Meta — health check, projects, overview."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..repositories import project as projectModel
from ..schemas.project import ProjectCreate
from ..db import check_slug
from .evaluators.metrics_ingest import sync_system_metrics


def health() -> dict[str, Any]:
    return {"status": "ok", "storage": "postgresql", "project": projectModel.first_slug()}


def health_mongo() -> dict[str, Any]:
    """Kiểm tra kết nối MongoDB Atlas (503 nếu chưa cấu hình / không kết nối được)."""
    return {"status": "ok", "storage": "mongodb", **projectModel.mongo_health()}


def list_projects(user_id: str):
    """Chỉ project mà user là thành viên — user mới sẽ thấy danh sách rỗng."""
    return projectModel.find_all_for_user(user_id)


def create_project(payload: ProjectCreate, user: dict):
    """Tạo project mới + overview rỗng + người tạo làm Owner. 409 nếu trùng tên."""
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên project là trường bắt buộc")
    project = projectModel.create(name, payload.description, payload.owner_team, user)
    if project is None:
        raise HTTPException(
            status_code=409,
            detail=f"Tên project '{name}' đã tồn tại hoặc quá khó phân biệt với project khác.",
        )
    sync_system_metrics(project["slug"])
    return project


def get_project(slug: str, user_id: str):
    p = projectModel.find_by_slug(slug, user_id)
    if p is None:
        raise HTTPException(status_code=404, detail=f"Project '{slug}' không tồn tại")
    return p


def overview(slug: str, user_id: str):
    check_slug(slug)
    return {
        "project": projectModel.find_brief(slug, user_id),
        "stats": projectModel.find_stats(slug),
    }
