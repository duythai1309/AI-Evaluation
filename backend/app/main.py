"""
Eval Platform — Backend API (FastAPI).

Dữ liệu nằm trên PostgreSQL (docker compose up -d) + MongoDB Atlas.
Schema + seed: db/init/01-schema.sql, 02-seed.sql.

Chạy (từ root repo):
    uvicorn backend.app.main:app --reload --port 8000
    python -m backend.app.main                # mặc định 0.0.0.0:8000, reload
    python -m backend.app.main --port 8080
    python -m backend.app.main --no-reload

Cấu trúc (layered):
    main.py       — lắp ráp app: CORS, include routers, serve SPA + entrypoint
    core/         — config, logging, paths, docs, middleware
    db/           — kết nối Postgres + MongoDB + Supabase, query helper
    api/          — khai báo endpoint theo domain (routes/) + gộp router (main.py)
    schemas/      — Pydantic request/response
    repositories/ — truy vấn PostgreSQL/MongoDB theo domain
    services/     — logic nghiệp vụ: validate, HTTPException, gọi litellm/httpx
    builders/     — data builder / evaluator builder / wizard

API gốc: http://localhost:8000/api   ·   Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import argparse
import logging
import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .core.logging import setup_logging
from .core.config import APP_ENV
from .core.paths import DIST_DIR  # side-effect: bật sys.path cho langevals_core + eval_platform_evals
from .core.docs import FASTAPI_DOCS_KWARGS
from .core.middleware import add_request_logging, setup_cors
from .api.deps import require_access
from .db import close_mongo
from .services.metrics.s3_sync import pull_metrics_safe
from .repositories import auth as authModel
from .repositories import assistant as assistantModel
from .repositories import offline_eval as offlineEvalModel
from .repositories import voice_eval as voiceEvalModel
from .api.main import all_routers, auth_router

LOG_LEVEL = setup_logging(os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("eval_platform.server")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Eval Platform API env=%s log_level=%s", APP_ENV, LOG_LEVEL)
    pull_metrics_safe()  # best-effort: kéo backend/metrics/ từ S3 (bỏ qua nếu chưa cấu hình)
    offlineEvalModel.ensure_results_table()
    voiceEvalModel.ensure_voice_tables()
    authModel.ensure_auth_tables()  # bảng users/auth_*, cột members.user_id
    assistantModel.ensure_assistant_tables()
    yield
    logger.info("Stopping Eval Platform API")
    close_mongo()  # đóng MongoDB client khi app shutdown


app = FastAPI(lifespan=lifespan, **FASTAPI_DOCS_KWARGS)

# Thứ tự có ý nghĩa: add_middleware chèn vào đầu nên cái gọi SAU nằm NGOÀI.
# CORS phải bọc ngoài cùng để gắn header cho cả response 500 mà request-logging
# sinh ra khi có exception — chi tiết ở core/middleware.py.
add_request_logging(app)
setup_cors(app)


# Routes /api/* — phải include TRƯỚC route SPA catch-all bên dưới
# Auth include đầu tiên và không kèm bảo vệ: chưa đăng nhập vẫn phải gọi được.
app.include_router(auth_router)

# Mọi router còn lại được bảo vệ mặc định. Gắn ở đây thay vì từng route để
# route thêm mới sau này cũng tự động có bảo vệ (fail-closed).
for router in all_routers:
    app.include_router(router, dependencies=[Depends(require_access)])


# ---------------------------------------------------------------------------
# Serve frontend build (nếu đã `npm run build`) với SPA fallback
# ---------------------------------------------------------------------------
if (DIST_DIR / "index.html").exists():
    if (DIST_DIR / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        index = DIST_DIR / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Frontend chưa build")
else:
    @app.get("/")
    def root_hint():
        return JSONResponse(
            {
                "message": "Eval Platform API đang chạy (storage: PostgreSQL).",
                "hint": "docker compose up -d để bật Postgres; npm run build để backend serve frontend.",
                "docs": "/docs",
                "api": "/api/health",
            }
        )


# ---------------------------------------------------------------------------
# Entrypoint khởi chạy (python -m backend.app.main)
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy Eval Platform API (FastAPI + PostgreSQL)")
    parser.add_argument("--host", default="0.0.0.0", help="Host bind (mặc định 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port (mặc định 8000)")
    parser.add_argument("--no-reload", action="store_true", help="Tắt auto-reload khi sửa code")
    args = parser.parse_args()

    uvicorn.run(
        "backend.app.main:app",
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
    )


if __name__ == "__main__":
    main()
