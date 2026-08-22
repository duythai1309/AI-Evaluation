"""Chọn model làm judge từ bảng models — tách từ runEvalController."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import HTTPException

from ...repositories import model as modelModel
from ...repositories.model import PROVIDER_PREFIX


def _resolve_judge(slug: str, model_code: Optional[str]) -> Optional[tuple[str, dict[str, str], str]]:
    """Chọn model làm judge từ bảng models → (model litellm, env, label) | None.

    model_code chỉ định → model đó (sai/tắt thì HTTPException). Không chỉ định →
    model đang bật có api_key đầu tiên; không có → None (run chỉ chạy Golden-match).
    """
    if model_code:
        m = modelModel.find_raw_by_code_or_id(slug, model_code)
        if m is None:
            raise HTTPException(
                status_code=404,
                detail=f"Model '{model_code}' không có trong DB (xem GET .../models)",
            )
        if not m["enabled"]:
            raise HTTPException(
                status_code=400, detail=f"Model '{model_code}' đang bị tắt (enabled=false)"
            )
    else:
        m = modelModel.first_enabled_with_key(slug)
        if m is None:
            return None

    prefix = PROVIDER_PREFIX.get(m["provider"], "openai")
    model_str = f"{prefix}/{m['model_id']}"
    env: dict[str, str] = {}
    if m.get("base_url"):  # base_url tuỳ chỉnh/self-host → trỏ base qua litellm
        env["X_LITELLM_api_base"] = m["base_url"]
    if m.get("api_key"):
        env["X_LITELLM_api_key"] = m["api_key"]
    else:
        # model chỉ định không có key riêng → mượn key của model cùng provider đang bật
        api_key = modelModel.borrow_api_key(slug, m["provider"])
        if api_key is None:
            raise HTTPException(
                status_code=503,
                detail=f"Không có api_key nào cho provider {m['provider']} trong bảng models. "
                'Thêm key qua PATCH .../models/{code} với body {"api_key": "sk-..."}',
            )
        env["X_LITELLM_api_key"] = api_key
    # Tham số nâng cao (litellm_patch convert type từ env X_LITELLM_*)
    for col in ("temperature", "max_tokens", "top_p", "top_k", "reasoning_effort"):
        if m.get(col) is not None:
            env[f"X_LITELLM_{col}"] = str(m[col])
    if m.get("stop_sequences"):
        env["X_LITELLM_stop"] = json.dumps(m["stop_sequences"])
    return model_str, env, m["name"]
