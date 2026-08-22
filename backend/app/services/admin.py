"""Service Admin — thao tác quản trị dữ liệu."""
from __future__ import annotations

from fastapi import HTTPException

from ..repositories import admin as adminModel
from ..core.paths import REPO_DIR, SEED_SQL


def reset_store():
    """Xoá toàn bộ dữ liệu và nạp lại seed (db/init/02-seed.sql)."""
    if not SEED_SQL.exists():
        raise HTTPException(status_code=500, detail=f"Không thấy file seed: {SEED_SQL}")
    adminModel.reset(SEED_SQL.read_text(encoding="utf-8"))
    return {"status": "reset", "seed": str(SEED_SQL.relative_to(REPO_DIR))}
