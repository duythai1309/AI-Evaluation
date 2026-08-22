"""Routes nhóm Admin — thao tác quản trị dữ liệu."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import admin as adminController

router = APIRouter()


@router.post("/api/admin/reset", tags=["Admin"])
def reset_store():
    """Xoá toàn bộ dữ liệu và nạp lại seed (db/init/02-seed.sql)."""
    return adminController.reset_store()
