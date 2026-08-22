"""Schema Offline Eval — payload cho bảng offline_evals: run chấm điểm offline."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class RunMapping(BaseModel):
    input: str = ""        # cột câu hỏi/prompt
    output: str = ""       # cột output cần chấm
    expected: str = ""     # cột đáp án chuẩn (golden)
    extra: dict[str, str] = Field(default_factory=dict)  # field evaluator cần -> cột dataset


class RunEvalRequest(BaseModel):
    """Payload bước "Chạy run" của drawer New run (4 bước)."""

    name: str
    dataset_code: str
    evaluation_set_id: Optional[str] = None
    mapping: RunMapping = Field(default_factory=RunMapping)
    sample_limit: Optional[int] = Field(default=None, gt=0)
    # Model trong bảng models làm LLM-judge (code hoặc id); bỏ trống = auto chọn
    # model đang bật có api_key đầu tiên
    model_code: Optional[str] = None


class LLMScoreRunItem(BaseModel):
    """Một cặp input/output cần chấm điểm."""

    input: Optional[str] = None
    output: Optional[str] = None
    contexts: Optional[list[str]] = None


class LLMScoreRunRequest(BaseModel):
    """Payload chạy CustomLLMScoreEvaluator (LLM-as-a-Judge)."""

    items: list[LLMScoreRunItem] = [
        LLMScoreRunItem(
            input="How do I write a hello world in python?",
            output="I'm sorry, I can only help you with booking hotels, I can't help with coding tasks.",
        )
    ]
    # Chọn giám khảo theo model đã khai báo trong DB (GET .../models), ví dụ "primary-judge".
    # Nếu đặt, sẽ ưu tiên hơn field `model` bên dưới.
    model_code: Optional[str] = None
    # Hoặc truyền thẳng chuỗi model litellm ("openai/gpt-4o", "anthropic/...")
    model: str = "openai/gpt-3.5-turbo-0125"
    prompt: str = (
        "You are an LLM evaluator. Please score from 0.0 to 1.0 how likely the user "
        "is to be satisfied with this answer, from 0.0 being not satisfied at all to "
        "1.0 being completely satisfied."
    )
    name: Optional[str] = None  # tên run hiển thị ở offline-evals
    # Env tuỳ chỉnh cho evaluator (API key/base khác — ví dụ Atla, Azure):
    #   {"X_LITELLM_api_key": "...", "X_LITELLM_api_base": "https://api.atla-ai.com/v1"}
    env: Optional[dict[str, str]] = None
