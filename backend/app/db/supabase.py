"""
Kết nối Supabase cho Eval Platform API.

Biến môi trường:
    SUPABASE_URL — URL project Supabase, ví dụ: https://xxxx.supabase.co
    SUPABASE_KEY — API key (publishable/anon key từ trang Settings > API)

Dùng:
    from ..db.supabase import supabase_client
    sb = supabase_client()
    sb.table("ten_bang").select("*").execute()
"""
from __future__ import annotations

import os

from fastapi import HTTPException

from ..core.config import REPO_DIR

_supabase_client = None  # lazy singleton, giống _mongo_client


def supabase_client():
    """Trả về Supabase client dùng chung. Trả 503 nếu thiếu config hoặc key sai."""
    global _supabase_client
    if _supabase_client is None:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_KEY")
        missing = [
            name
            for name, val in [("SUPABASE_URL", url), ("SUPABASE_KEY", key)]
            if not val
        ]
        if missing:
            raise HTTPException(
                status_code=503,
                detail=f"Thiếu cấu hình Supabase trong {REPO_DIR / '.env'}: "
                f"{', '.join(missing)}. Lấy URL + publishable key ở "
                f"Settings > API trên dashboard Supabase.",
            )
        try:
            from supabase import create_client

            _supabase_client = create_client(url, key)
        except Exception as e:
            raise HTTPException(
                status_code=503,
                detail=f"Không kết nối được Supabase ({url}). Lỗi: {e}",
            )
    return _supabase_client
