"""
Middleware dùng chung cho app: CORS + request logging.

Tách khỏi main.py để giữ file lắp ráp app gọn.

THỨ TỰ ĐĂNG KÝ TRONG main.py CÓ Ý NGHĨA: `add_middleware` chèn vào đầu danh sách
nên cái đăng ký SAU nằm NGOÀI. Phải gọi `add_request_logging` trước rồi
`setup_cors` sau, để CORS bọc ngoài cùng và gắn được header cho cả response 500
do request-logging sinh ra — xem giải thích ở `log_requests`.
"""
from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

logger = logging.getLogger("eval_platform.server")


def setup_cors(app: FastAPI) -> None:
    """Cấu hình CORS: localhost dev + bản deploy/preview Vercel."""
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5175",
            "http://127.0.0.1:5175",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def add_request_logging(app: FastAPI) -> None:
    """Log method/path/status/elapsed cho mỗi request; WARNING khi status >= 400."""

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.exception(
                "Request failed method=%s path=%s elapsed_ms=%.1f",
                request.method,
                request.url.path,
                elapsed_ms,
            )
            # Trả JSON tại chỗ thay vì `raise`. Nếu ném tiếp, Starlette để
            # ServerErrorMiddleware xử lý — mà middleware đó nằm NGOÀI CORSMiddleware
            # nên response 500 không có Access-Control-Allow-Origin. Trình duyệt chặn
            # response bị thiếu header đó, và fetch() chỉ nói được đúng một câu
            # "Failed to fetch": người dùng thấy lỗi mạng trong khi thực chất là bug
            # server, còn frontend không đọc được lý do để chỉ chỗ sai.
            # Middleware này đăng ký TRƯỚC setup_cors nên nằm trong CORS, response
            # dựng ở đây vẫn được gắn header đầy đủ.
            return JSONResponse(
                status_code=500,
                content={
                    "detail": "Lỗi máy chủ khi xử lý yêu cầu. Xem log backend để biết chi tiết."
                },
            )

        elapsed_ms = (time.perf_counter() - start) * 1000
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        logger.log(
            level,
            "Request completed method=%s path=%s status=%s elapsed_ms=%.1f",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response
