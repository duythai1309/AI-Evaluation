"""Route chạy LLM-as-a-Judge (CustomLLMScoreEvaluator)."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import llm_score as llmScoreController
from ...schemas.offline_eval import LLMScoreRunRequest

router = APIRouter()


@router.post("/api/projects/{slug}/offline-evals/llm-score", status_code=201, tags=["Runs"])
def run_llm_score(slug: str, payload: LLMScoreRunRequest):
    """Chạy LLM-as-a-Judge (CustomLLMScoreEvaluator) trên các cặp input/output.

    Gọi LLM thật qua litellm — API key lấy từ PostgreSQL (bảng models):
    key riêng của `model_code`, hoặc key của model cùng provider đang bật.
    Metadata lưu trong offline_evals; kết quả từng row lưu trong
    offline_eval_results (PostgreSQL).
    """
    return llmScoreController.run_llm_score(slug, payload)
