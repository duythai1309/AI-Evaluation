"""
Kết nối MongoDB (Atlas / local) cho Eval Platform API.

Cấu hình theo APP_ENV — xem core/config.py. Biến:
    MONGODB_URI       — chuỗi kết nối Mongo đầy đủ (ưu tiên nếu có), hoặc:
    MONGODB_USER      — user Atlas
    MONGODB_PASSWORD  — password Atlas
    MONGODB_HOST      — host cluster, ví dụ: cluster0.ab1cd.mongodb.net
    MONGODB_DB        — tên database Mongo (mặc định: evaldb)

Dùng:
    from ..db.mongo import mongo_db
    col = mongo_db()["ten_collection"]
    col.insert_one({...})
"""
from __future__ import annotations

import os
import logging
from typing import Optional
from urllib.parse import quote_plus

from fastapi import HTTPException
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

# Nạp .env + .env.{APP_ENV} (side-effect) — phải import trước khi đọc os.environ
from ..core.config import APP_ENV, REPO_DIR

logger = logging.getLogger("eval_platform.database")

MONGODB_DB = os.environ.get("MONGODB_DB", "evaldb")

# Client dùng chung cho cả app (pymongo tự quản lý connection pool, thread-safe)
_mongo_client: Optional[MongoClient] = None


def _build_mongo_uri() -> str:
    """Lấy MONGODB_URI, hoặc ghép từ USER/PASSWORD/HOST. Raise 503 nếu thiếu."""
    uri = os.environ.get("MONGODB_URI")
    if uri:
        return uri

    if APP_ENV == "dev":
        return f"mongodb://localhost:{os.environ.get('MONGO_PORT', '27017')}/"

    user = os.environ.get("MONGODB_USER")
    password = os.environ.get("MONGODB_PASSWORD")
    host = os.environ.get("MONGODB_HOST")
    missing = [
        name
        for name, val in [
            ("MONGODB_USER", user),
            ("MONGODB_PASSWORD", password),
            ("MONGODB_HOST", host),
        ]
        if not val
    ]
    if missing:
        logger.error("MongoDB config missing env=%s keys=%s", APP_ENV, ",".join(missing))
        raise HTTPException(
            status_code=503,
            detail=f"Thiếu cấu hình MongoDB trong {REPO_DIR / '.env'}: "
            f"{', '.join(missing)}. Điền MONGODB_HOST từ nút Connect trên Atlas "
            f"hoặc dán cả chuỗi MONGODB_URI.",
        )
    # quote_plus để password chứa ký tự đặc biệt (@ : / ...) không phá vỡ URI
    return (
        f"mongodb+srv://{quote_plus(user)}:{quote_plus(password)}@{host}/"
        f"?retryWrites=true&w=majority"
    )


def mongo_client() -> MongoClient:
    """Trả về MongoClient dùng chung. Trả 503 nếu không kết nối được Atlas."""
    global _mongo_client
    if _mongo_client is None:
        logger.info("Opening MongoDB connection env=%s db=%s", APP_ENV, MONGODB_DB)
        client = MongoClient(_build_mongo_uri(), serverSelectionTimeoutMS=5000)
        try:
            client.admin.command("ping")  # xác nhận kết nối + auth ngay
        except PyMongoError as e:
            client.close()
            logger.exception("MongoDB connection failed env=%s db=%s", APP_ENV, MONGODB_DB)
            raise HTTPException(
                status_code=503,
                detail=f"Không kết nối được MongoDB Atlas. Kiểm tra user/password, "
                f"MONGODB_HOST và Network Access (IP whitelist) trên Atlas. Lỗi: {e}",
            )
        _mongo_client = client
        logger.info("MongoDB connection ready env=%s db=%s", APP_ENV, MONGODB_DB)
    return _mongo_client


def mongo_db() -> Database:
    """Trả về database Mongo mặc định (MONGODB_DB)."""
    return mongo_client()[MONGODB_DB]


def close_mongo() -> None:
    """Đóng Mongo client (gọi khi app shutdown)."""
    global _mongo_client
    if _mongo_client is not None:
        logger.info("Closing MongoDB connection env=%s db=%s", APP_ENV, MONGODB_DB)
        _mongo_client.close()
        _mongo_client = None
