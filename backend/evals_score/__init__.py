"""evals_score — bộ khung evaluator cho Eval Platform (phỏng theo langevals_core)."""
from .base_evaluator import (
    BaseEvaluator,
    ConversationEntry,
    EvalCategories,
    EvaluationResult,
    EvaluationResultError,
    EvaluationResultSkipped,
    EvaluatorEntry,
    EvaluatorSettings,
    LLMEvaluatorSettings,
    Money,
    SingleEvaluationResult,
    BatchEvaluationResult,
)

__all__ = [
    "BaseEvaluator",
    "ConversationEntry",
    "EvalCategories",
    "EvaluationResult",
    "EvaluationResultError",
    "EvaluationResultSkipped",
    "EvaluatorEntry",
    "EvaluatorSettings",
    "LLMEvaluatorSettings",
    "Money",
    "SingleEvaluationResult",
    "BatchEvaluationResult",
]
