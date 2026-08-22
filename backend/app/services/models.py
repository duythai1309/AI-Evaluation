"""Service Setup · LLM Models — CRUD + test call model chấm điểm."""
from __future__ import annotations

import time

from fastapi import HTTPException

from ..repositories import model as modelModel
from ..repositories.model import (
    MODEL_CATALOG,
    MODEL_NOT_NULL_FIELDS,
    PROVIDER_PREFIX,
    PROVIDERS_NEED_BASE_URL,
)
from ..schemas.model import ModelCreate, ModelUpdate
from ..db import check_slug

# Catalog OpenRouter lấy live (endpoint công khai, không cần API key) rồi cache
# trong RAM — họ thêm model liên tục nên danh sách cứng sẽ lỗi thời ngay.
OPENROUTER_CATALOG_URL = "https://openrouter.ai/api/v1/models"
_OPENROUTER_TTL = 3600  # giây
_openrouter_cache: tuple[float, list[str]] | None = None


def _openrouter_models() -> list[str]:
    """Danh sách model id của OpenRouter — live, cache 1 giờ, lỗi thì dùng list cứng.

    Không bao giờ raise: drawer "New model" phải mở được kể cả khi mất mạng.
    """
    global _openrouter_cache
    now = time.time()
    if _openrouter_cache and now - _openrouter_cache[0] < _OPENROUTER_TTL:
        return _openrouter_cache[1]
    try:
        import httpx

        data = httpx.get(OPENROUTER_CATALOG_URL, timeout=5).json()
        ids = sorted(
            {m["id"] for m in data.get("data", []) if isinstance(m.get("id"), str)}
        )
        if not ids:
            raise ValueError("catalog rỗng")
    except Exception:
        return MODEL_CATALOG["OpenRouter"]
    _openrouter_cache = (now, ids)
    return ids


def model_catalog() -> dict[str, list[str]]:
    """{provider: [model_id]} cho dropdown Model ID ở FE.

    Provider có list rỗng (Azure) = FE phải cho nhập tay.
    """
    return {**MODEL_CATALOG, "OpenRouter": _openrouter_models()}


def _failure_reason(exc: Exception) -> str:
    """Nhãn ngắn cho cột Last test khi Unhealthy — cùng phong cách trang Connectors."""
    name = type(exc).__name__
    if "Authentication" in name or "PermissionDenied" in name:
        return "Auth failed"
    if "NotFound" in name:
        return "Model not found"
    if "RateLimit" in name:
        return "Rate limited"
    if "Timeout" in name:
        return "Timeout"
    if "Connection" in name:
        return "Connection error"
    return name


def models(slug: str):
    check_slug(slug)
    return modelModel.find_all(slug)


def create_model(slug: str, payload: ModelCreate):
    check_slug(slug)
    if payload.provider in PROVIDERS_NEED_BASE_URL and not payload.base_url:
        raise HTTPException(
            status_code=422,
            detail=f"base_url là bắt buộc khi provider = {payload.provider}",
        )
    model = modelModel.create(slug, payload)
    if model is None:
        raise HTTPException(status_code=409, detail=f"Code '{payload.code}' đã tồn tại")
    return model


def update_model(slug: str, code: str, payload: ModelUpdate):
    """Chỉnh sửa model — chỉ các field gửi lên mới thay đổi (PATCH semantics).

    - `provider`, `code`: không sửa được
    - `api_key`: bỏ qua = giữ nguyên, chuỗi mới = thay, `""` = xoá key
    - Tham số nâng cao gửi `null` = xoá (quay về default provider)
    """
    check_slug(slug)
    current = modelModel.find_raw(slug, code)
    if current is None:
        raise HTTPException(status_code=404, detail="Model không tồn tại")

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return modelModel.find_public(slug, code)

    # Không cho set null các cột NOT NULL
    for f in MODEL_NOT_NULL_FIELDS & changes.keys():
        if changes[f] is None:
            raise HTTPException(status_code=422, detail=f"'{f}' không được để null")

    # Không cho gỡ base_url của provider bắt buộc phải có (endpoint tự dựng)
    if (
        current["provider"] in PROVIDERS_NEED_BASE_URL
        and "base_url" in changes
        and not changes["base_url"]
    ):
        raise HTTPException(
            status_code=422,
            detail=f"base_url là bắt buộc khi provider = {current['provider']}",
        )

    # api_key = "" nghĩa là xoá key
    if changes.get("api_key") == "":
        changes["api_key"] = None

    return modelModel.update(slug, code, changes)


def test_model(slug: str, code: str):
    """Test call model — gọi LLM thật 1 prompt ngắn, lưu status vào cột Last test.

    API key: dùng key riêng của model, thiếu thì mượn key của model cùng provider
    đang bật (cùng logic với run LLM-as-a-Judge ở llmScoreController).
    """
    check_slug(slug)
    m = modelModel.find_raw(slug, code)
    if m is None:
        raise HTTPException(status_code=404, detail="Model không tồn tại")

    api_key = m["api_key"] or modelModel.borrow_api_key(slug, m["provider"])

    healthy = False
    output = None
    latency = None
    if not api_key:
        message = "Chưa cấu hình API key cho model (hoặc model cùng provider)."
        last_test = "No API key"
    else:
        # Import lười: litellm nặng, chỉ nạp khi endpoint được gọi
        try:
            import litellm
        except ImportError as e:
            raise HTTPException(status_code=503, detail=f"Chưa cài litellm: {e}")

        kwargs = {
            "model": f"{PROVIDER_PREFIX.get(m['provider'], 'openai')}/{m['model_id']}",
            "messages": [{"role": "user", "content": "ping — reply with 'pong'"}],
            "max_tokens": 10,
            "api_key": api_key,
        }
        if m.get("base_url"):
            kwargs["api_base"] = m["base_url"]
        t0 = time.perf_counter()
        try:
            resp = litellm.completion(**kwargs)
            latency = time.perf_counter() - t0
            output = resp.choices[0].message.content
            healthy = True
            message = f"Model phản hồi sau {latency:.1f} s."
            last_test = f"{latency:.1f} s"
        except Exception as e:  # sai key, sai model id, hết quota... → trả kết quả Unhealthy
            message = f"{type(e).__name__}: {e}"
            last_test = _failure_reason(e)

    modelModel.save_test_result(slug, code, last_test)

    return {
        "healthy": healthy,
        "message": message,
        "output": output,
        "latency_s": round(latency, 3) if latency is not None else None,
        "last_test": last_test,
    }


def delete_model(slug: str, code: str):
    check_slug(slug)
    if not modelModel.delete(slug, code):
        raise HTTPException(status_code=404, detail="Model không tồn tại")
    return {"deleted": code}
