"""Provider "llm" — chat qua litellm, giữ lịch sử theo chat_id.

Nhãn provider trên API vẫn là "openai" (PROVIDER_WIRE) vì frontend đang dựa
vào giá trị này; bên trong đã đi qua litellm nên phủ mọi provider trong
modelModel.PROVIDER_PREFIX (OpenAI, OpenRouter, Anthropic, Google, Azure).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from ...repositories import model as modelModel

# Giá trị "provider" trên dây với FE — đổi ở đây là breaking change
PROVIDER_WIRE = "openai"

LLM_TIMEOUT = 120  # giây cho 1 lượt completion

# Kết nối tới provider hay đứt giữa chừng ("peer closed connection without sending
# complete message body"). Đo thật với OpenRouter + prompt 4KB: 2/3 lượt hỏng khi
# không thử lại, 5/5 thành công với num_retries=3, mỗi lượt vẫn chỉ 3-5 giây.
# Đây là chập chờn hạ tầng chứ không phải lỗi model, nên thử lại là đúng cách.
LLM_RETRIES = 3


@dataclass(frozen=True)
class LLMModelConfig:
    """1 model chat đã resolve sẵn cho litellm (map từ 1 row bảng models)."""

    model: str          # "openai/gpt-4o", "gemini/gemini-2.0-flash", "anthropic/claude-..."
    params: dict        # kwargs litellm: api_key, api_base, temperature, ...
    label: str = ""     # tên model — chỉ dùng cho thông điệp lỗi


class LLMProviderError(RuntimeError):
    """Lỗi phía provider LLM (sai key, hết quota, model không tồn tại, mạng...)."""


def llm_once(config: LLMModelConfig, system: str, message: str) -> str:
    """1 lượt gọi LLM KHÔNG lưu lịch sử — mỗi lần tự mang đủ ngữ cảnh.

    Khác `llm_chat` (giữ phiên theo chat_id): phiên nằm trong RAM nên restart backend
    hoặc bị LRU đá là mất sạch, người dùng nhận 409 giữa chừng và mẻ đang sinh coi như
    bỏ. Data Builder dạng wizard không cần nhớ hội thoại — brief, tài liệu và bảng chỉ
    tiêu đều là state hiện trên màn hình, gửi lại mỗi lượt là xong. Đổi lại: sinh tiếp
    được sau khi F5, sau khi restart, và chạy song song được vì không đụng state chung.
    """
    try:
        from litellm.main import completion as litellm_completion
    except ImportError as e:
        raise LLMProviderError(f"Chưa cài package litellm (pip install litellm): {e}")

    messages = [{"role": "system", "content": system}] if system else []
    messages.append({"role": "user", "content": message})
    try:
        resp = litellm_completion(
            model=config.model,
            messages=messages,
            timeout=LLM_TIMEOUT,
            num_retries=LLM_RETRIES,
            drop_params=True,
            **config.params,
        )
    except Exception as e:
        raise LLMProviderError(_provider_message(e)) from e

    reply = (resp.choices[0].message.content or "").strip()
    if not reply:
        raise LLMProviderError(
            f"Model '{config.label or config.model}' trả về nội dung rỗng — model "
            "reasoning có thể đã tiêu hết max_tokens cho reasoning, thử tăng max_tokens."
        )
    return reply


def _provider_message(exc: Exception) -> str:
    """Thông điệp lỗi gọn cho FE — litellm trả chuỗi rất dài và khó hiểu, dịch lại.

    Người dùng nhận "litellm.Timeout: APITimeoutError - Request timed out" thì không
    biết phải làm gì. Nói thẳng nguyên nhân và bước tiếp theo.
    """
    raw = (str(exc) or "").strip() or exc.__class__.__name__
    name = type(exc).__name__
    low = raw.lower()
    if "timeout" in low or "timed out" in low:
        return (
            f"Model không phản hồi sau {LLM_TIMEOUT}s (đã thử lại {LLM_RETRIES} lần). "
            "Model đang quá tải hoặc quá chậm — thử model khác ở Setup / LLM Models, "
            "hoặc bấm 'Sinh tiếp' để chạy lại từ chỗ đang dở."
        )
    if "peer closed connection" in low or "incomplete chunked read" in low:
        return (
            "Kết nối tới provider bị đứt giữa chừng nhiều lần liên tiếp. "
            "Thường là mạng chập chờn — thử lại sau ít phút."
        )
    if "rate limit" in low or "429" in low:
        return "Provider chặn vì gọi quá dày (rate limit) — chờ một lát rồi bấm 'Sinh tiếp'."
    if "authentication" in low or "invalid_api_key" in low or "401" in low:
        return "API key sai hoặc hết hạn — kiểm tra ở Setup / LLM Models."
    if "insufficient" in low or "quota" in low or "credit" in low:
        return "Tài khoản provider hết hạn mức/credit."
    return f"{name}: {raw[:400]}"


def _env_api_key(provider: str) -> Optional[str]:
    """api_key dự phòng từ .env theo provider (OPENAI_API_KEY, GEMINI_API_KEY...)."""
    for var in modelModel.PROVIDER_ENV_KEYS.get(provider, ("OPENAI_API_KEY",)):
        value = os.environ.get(var)
        if value:
            return value
    return None


def _find_chat_model(slug: str, code: Optional[str] = None) -> Optional[LLMModelConfig]:
    """Tìm model chat được qua litellm (OpenAI / OpenRouter / Anthropic / Google / Azure).

    `code` chỉ định model cụ thể (dropdown chọn model ở FE); bỏ trống thì lấy
    model enabled đầu tiên (ưu tiên model có api_key riêng).
    Model không có api_key riêng thì rơi về key trong .env theo provider — không
    có nốt thì coi như model không dùng được (trả None → auto rơi về connector).
    """
    m = modelModel.find_first_chat_model(slug, code)
    if m is None:
        return None
    api_key = m["api_key"] or _env_api_key(m["provider"])
    if not api_key:
        return None
    model_str, params = modelModel.to_litellm(m, api_key)
    return LLMModelConfig(model=model_str, params=params, label=m["name"])
