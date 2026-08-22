"""
Nạp cấu hình môi trường cho backend theo APP_ENV (dev | test | prod).

Cơ sở dữ liệu theo môi trường:
    dev   — Postgres Docker local  + MongoDB local (Docker)
    test  — Postgres Docker local  + MongoDB Atlas (db riêng: evaldb_test)
    prod  — Supabase Postgres      + MongoDB Atlas

Thứ tự nạp (file sau GHI ĐÈ file trước):
    1. .env            — APP_ENV + secrets dùng chung mọi môi trường
    2. .env.{APP_ENV}  — config riêng từng môi trường (DATABASE_URL, MONGODB_*)

APP_ENV lấy từ biến môi trường hệ thống hoặc trong .env, mặc định: dev.
Đổi môi trường: sửa APP_ENV trong .env, hoặc set khi chạy:
    $env:APP_ENV = "test"; uvicorn backend.app.main:app   (PowerShell)
    APP_ENV=test uvicorn backend.app.main:app             (bash)

Import module này TRƯỚC khi đọc os.environ ở các module khác.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parents[3]  # root repo (backend/app/core -> repo)

try:
    from dotenv import load_dotenv
except ImportError:  # không có python-dotenv thì chỉ dùng env hệ thống
    load_dotenv = None

if load_dotenv is not None:
    load_dotenv(REPO_DIR / ".env")

APP_ENV = os.environ.get("APP_ENV", "dev").strip().lower()
_VALID_ENVS = ("dev", "test", "prod")
if APP_ENV not in _VALID_ENVS:
    raise RuntimeError(
        f"APP_ENV không hợp lệ: '{APP_ENV}' — chỉ nhận: {', '.join(_VALID_ENVS)}"
    )

ENV_FILE = REPO_DIR / f".env.{APP_ENV}"
if load_dotenv is not None and ENV_FILE.exists():
    # override=True để config môi trường thắng giá trị chung trong .env
    load_dotenv(ENV_FILE, override=True)


# ---------------------------------------------------------------------------
# Auth — xác thực và phiên đăng nhập
# ---------------------------------------------------------------------------

def parse_email_domains(raw: str) -> tuple[str, ...]:
    """' Dracaena.IO , @example.com ' -> ('dracaena.io', 'example.com')."""
    return tuple(
        d.strip().lower().lstrip("@") for d in (raw or "").split(",") if d.strip().strip("@")
    )


AUTH_JWT_SECRET = os.environ.get("AUTH_JWT_SECRET", "").strip()
if not AUTH_JWT_SECRET:
    if APP_ENV == "prod":
        raise RuntimeError(
            "Thiếu AUTH_JWT_SECRET khi APP_ENV=prod. Sinh khoá: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    AUTH_JWT_SECRET = "dev-only-insecure-secret-doi-truoc-khi-deploy"

AUTH_ACCESS_TTL_MIN = int(os.environ.get("AUTH_ACCESS_TTL_MIN", "15"))
AUTH_REFRESH_TTL_DAYS = int(os.environ.get("AUTH_REFRESH_TTL_DAYS", "30"))

# Để trống = chặn mọi đăng ký (fail-closed). Bắt buộc cấu hình khi deploy.
AUTH_ALLOWED_EMAIL_DOMAINS = parse_email_domains(
    os.environ.get("AUTH_ALLOWED_EMAIL_DOMAINS", "")
)

AUTH_COOKIE_NAME = "ep_refresh"
# prod: frontend (vercel.app) và backend khác domain -> cross-site -> bắt buộc None+Secure.
# Để Lax ở prod thì trình duyệt không gửi cookie và login hỏng ĐÚNG trên prod dù local chạy tốt.
AUTH_COOKIE_SAMESITE = os.environ.get(
    "AUTH_COOKIE_SAMESITE", "none" if APP_ENV == "prod" else "lax"
).strip().lower()
AUTH_COOKIE_SECURE = os.environ.get(
    "AUTH_COOKIE_SECURE", "true" if APP_ENV == "prod" else "false"
).strip().lower() == "true"

# Gốc URL của frontend — dùng dựng link trong email
APP_PUBLIC_URL = os.environ.get("APP_PUBLIC_URL", "http://localhost:5175").rstrip("/")

# ---------------------------------------------------------------------------
# Assistant — bật mặc định ở local dev để phát triển, tắt ở test/prod cho tới
# khi môi trường chủ động opt-in. Frontend áp dụng cùng quy ước.
# ---------------------------------------------------------------------------

ASSISTANT_ENABLED = os.environ.get(
    "ASSISTANT_ENABLED", "true" if APP_ENV == "dev" else "false"
).strip().lower() == "true"
ASSISTANT_ACTIONS_ENABLED = os.environ.get(
    "ASSISTANT_ACTIONS_ENABLED", "true" if APP_ENV == "dev" else "false"
).strip().lower() == "true"
ASSISTANT_MAX_HISTORY_MESSAGES = max(
    4, int(os.environ.get("ASSISTANT_MAX_HISTORY_MESSAGES", "30"))
)
ASSISTANT_MAX_MESSAGE_CHARS = max(
    500, int(os.environ.get("ASSISTANT_MAX_MESSAGE_CHARS", "10000"))
)
ASSISTANT_MAX_TOOL_CALLS = max(
    1, min(20, int(os.environ.get("ASSISTANT_MAX_TOOL_CALLS", "20")))
)
ASSISTANT_REVIEW_LOG_ENABLED = os.environ.get(
    "ASSISTANT_REVIEW_LOG_ENABLED", "true" if APP_ENV == "dev" else "false"
).strip().lower() == "true"
ASSISTANT_REVIEW_LOG_PATH = Path(
    os.environ.get(
        "ASSISTANT_REVIEW_LOG_PATH",
        str(REPO_DIR / "data" / "assistant" / "assistant-review.jsonl"),
    )
).expanduser()

EMAIL_PROVIDER = os.environ.get(
    "EMAIL_PROVIDER", "console" if APP_ENV == "dev" else "smtp"
).strip().lower()
EMAIL_FROM = os.environ.get("EMAIL_FROM", "Eval Platform <no-reply@localhost>")
