"""
Nguyên thuỷ bảo mật cho auth: hash mật khẩu, JWT access token, token đục.

Module này KHÔNG chạm database và KHÔNG ném HTTPException — chỉ toán thuần,
để test được mà không cần Postgres.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from .config import AUTH_ACCESS_TTL_MIN, AUTH_JWT_SECRET

_hasher = PasswordHasher()  # mặc định argon2id


def hash_password(password: str) -> str:
    """Hash mật khẩu bằng argon2id (salt ngẫu nhiên nằm trong chuỗi kết quả)."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """So mật khẩu với hash. Trả False thay vì ném khi hash hỏng."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def sha256(raw: str) -> str:
    """Băm token đục trước khi lưu DB — không bao giờ lưu token thô."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_opaque_token() -> tuple[str, str]:
    """Sinh token ngẫu nhiên. Trả (raw gửi cho client, hash lưu vào DB)."""
    raw = secrets.token_urlsafe(32)
    return raw, sha256(raw)


def encode_access_token(user_id: str, ttl_minutes: Optional[int] = None) -> str:
    """Phát JWT HS256. ttl_minutes âm dùng để test token đã hết hạn."""
    ttl = AUTH_ACCESS_TTL_MIN if ttl_minutes is None else ttl_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(minutes=ttl),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, AUTH_JWT_SECRET, algorithm="HS256")


def decode_access_token(token: str) -> Optional[str]:
    """Trả user_id nếu token hợp lệ và còn hạn, ngược lại None."""
    try:
        payload = jwt.decode(token, AUTH_JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    sub = payload.get("sub")
    return sub if isinstance(sub, str) else None
