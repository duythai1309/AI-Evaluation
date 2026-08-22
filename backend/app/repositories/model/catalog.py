"""Model — bảng tra provider/catalog + dựng chuỗi litellm cho bảng models."""
from __future__ import annotations

from typing import Any

# Cột NOT NULL — không cho PATCH về null
MODEL_NOT_NULL_FIELDS = {"name", "model_id", "enabled"}

# provider trong DB models → prefix litellm
PROVIDER_PREFIX = {
    "OpenAI": "openai",
    "OpenRouter": "openrouter",
    # Endpoint tự dựng nói giao thức OpenAI (vLLM, Ollama, LM Studio, proxy nội bộ).
    # Khác OpenRouter: OpenRouter là router thương mại có endpoint cố định, còn đây
    # là "máy chủ của chính tôi" nên base_url là bắt buộc.
    "OpenAI-compatible": "openai",
    "Anthropic": "anthropic",
    "Google": "gemini",
    "Azure": "azure",
}

# Provider chat được qua litellm — dùng cho Data Builder / Evaluators Builder
CHAT_PROVIDERS = list(PROVIDER_PREFIX)

# provider → biến .env dùng làm api_key dự phòng khi model trong DB không có key riêng
PROVIDER_ENV_KEYS = {
    "OpenAI": ("OPENAI_API_KEY",),
    "OpenRouter": ("OPENROUTER_API_KEY",),
    "OpenAI-compatible": ("OPENAI_API_KEY",),
    "Anthropic": ("ANTHROPIC_API_KEY",),
    "Google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "Azure": ("AZURE_API_KEY", "AZURE_OPENAI_API_KEY"),  # kèm AZURE_API_VERSION trong .env
}

# Model ID chọn được cho từng provider — nguồn DUY NHẤT cho dropdown ở FE.
# Azure và OpenAI-compatible cố ý để RỖNG (list rỗng = FE hiện ô nhập tay):
#   - Azure: model_id là tên deployment người dùng tự đặt trên portal
#   - OpenAI-compatible: model chạy trên máy chủ của chính người dùng
# Cả hai đều không thể liệt kê trước được.
# OpenRouter: đây chỉ là danh sách DỰ PHÒNG; bình thường controller lấy live từ
# https://openrouter.ai/api/v1/models vì họ thêm model liên tục.
# Cập nhật 08/2026. Xếp theo mức khuyên dùng cho LLM-judge: flagship trước,
# bản mini/flash rẻ (chấm hàng trăm row) ngay sau, chốt bằng legacy còn phổ biến.
# KHÔNG đưa model đã retire vào đây — dropdown là select, người dùng chọn phải
# gọi được: claude-3-5-* (retired 10/2025–02/2026) và claude-opus-4-1 (nghỉ hưu
# 05/08/2026) đã bị loại vì chọn là 404.
MODEL_CATALOG: dict[str, list[str]] = {
    "OpenAI": [
        "gpt-5.1",
        "gpt-5",
        "gpt-5-mini",
        "gpt-5-nano",
        "gpt-4.1",
        "gpt-4o",
    ],
    "Anthropic": [
        "claude-sonnet-5",
        "claude-opus-5",
        "claude-haiku-4-5",
        "claude-sonnet-4-6",
    ],
    "Google": [
        "gemini-3-pro-preview",
        "gemini-3-flash-preview",
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-pro",
        "gemini-3.5-flash-lite"
    ],
    # Fallback khi không fetch được catalog live của OpenRouter (mất mạng/timeout)
    "OpenRouter": [
        "openai/gpt-5.1",
        "openai/gpt-5-mini",
        "anthropic/claude-sonnet-4.6",
        "google/gemini-3-pro-preview",
        "google/gemini-3.7-flash",
        "google/gemini-2.5-flash",
        "deepseek/deepseek-chat",
        "meta-llama/llama-3.3-70b-instruct",
    ],
    "OpenAI-compatible": [],
    "Azure": [],
}

# Provider bắt buộc có base_url: endpoint do người dùng tự dựng, không có mặc định
PROVIDERS_NEED_BASE_URL = ("OpenAI-compatible",)

# Endpoint OpenAI-compatible của Gemini — row Google cũ có thể còn lưu base_url này.
# litellm gọi prefix "gemini/" bằng API native nên phải BỎ, không thì ghép sai đường dẫn.
_GEMINI_OPENAI_HOST = "generativelanguage.googleapis.com"


def to_litellm(row: dict[str, Any], api_key: str) -> tuple[str, dict[str, Any]]:
    """1 row bảng models → (chuỗi model litellm, kwargs cho litellm.completion).

    Hàm thuần: không đụng DB, không đọc .env — caller tự quyết api_key.
    Cột NUMERIC của Postgres trả về Decimal nên phải ép float/int cho litellm.
    """
    prefix = PROVIDER_PREFIX.get(row["provider"], "openai")
    kwargs: dict[str, Any] = {"api_key": api_key}

    base_url = row.get("base_url")
    if prefix == "gemini" and base_url and _GEMINI_OPENAI_HOST in base_url:
        base_url = None  # gemini/* dùng API native, không nhận endpoint OpenAI-compatible
    if base_url:
        kwargs["api_base"] = base_url

    if row.get("temperature") is not None:
        kwargs["temperature"] = float(row["temperature"])
    if row.get("max_tokens") is not None:
        # litellm tự đổi sang max_completion_tokens cho model o*/gpt-5
        kwargs["max_tokens"] = int(row["max_tokens"])
    if row.get("top_p") is not None:
        kwargs["top_p"] = float(row["top_p"])
    # OpenAI/Azure KHÔNG có param top_k — litellm nhét vào extra_body và API trả 400
    # "Unrecognized request argument". Chỉ gửi cho provider hỗ trợ native.
    if row.get("top_k") is not None and prefix not in ("openai", "azure"):
        kwargs["top_k"] = int(row["top_k"])
    if row.get("reasoning_effort"):
        kwargs["reasoning_effort"] = row["reasoning_effort"]
    if row.get("stop_sequences"):
        kwargs["stop"] = list(row["stop_sequences"])

    return f"{prefix}/{row['model_id']}", kwargs
