"""
Base evaluator framework cho Eval Platform.

Phỏng theo langevals_core/base_evaluator.py — cung cấp bộ khung chuẩn để định nghĩa
các evaluator: kiểu dữ liệu đầu vào (EvaluatorEntry), kết quả (EvaluationResult),
lớp cơ sở BaseEvaluator với chạy đơn lẻ (retry) và chạy batch song song.

Khác bản gốc: đã lược bỏ phụ thuộc riêng của langevals (litellm_patch) để file
tự chạy độc lập. Cần cài: pydantic, tenacity, tqdm.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from abc import ABC
import traceback
from typing import (
    Callable,
    ClassVar,
    Generic,
    List,
    Literal,
    Optional,
    TypeVar,
    Union,
    get_type_hints,
)

from pydantic import BaseModel, ConfigDict, Field
from tenacity import Retrying, stop_after_attempt, wait_random_exponential
from tqdm.auto import tqdm as tqdm_auto
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait


EvalCategories = Literal[
    "quality", "rag", "safety", "policy", "other", "custom", "similarity"
]


class EvaluatorSettings(BaseModel):
    pass


TSettings = TypeVar("TSettings", bound=EvaluatorSettings)

DEFAULT_MAX_TOKENS = 128_000
MAX_TOKENS_HARD_LIMIT = 1_048_576


class LLMEvaluatorSettings(EvaluatorSettings):
    model: str = Field(
        default="openai/gpt-4o-mini",
        description="The model to use for evaluation",
    )
    max_tokens: int = Field(
        default=DEFAULT_MAX_TOKENS,
        description="Max tokens allowed for evaluation",
    )


class ConversationEntry(BaseModel):
    input: str = Field(default="")
    output: str = Field(default="")


class EvaluatorEntry(BaseModel):
    """
    Entry datapoint cho một evaluator — chứa mọi thông tin cần thiết để evaluator chạy.

    Các field hợp lệ:

    input: Đầu vào (user hoặc LLM) đưa cho model
    output: Đầu ra do LLM sinh
    contexts: Danh sách các context được cân nhắc khi sinh output
    expected_output: Ground truth để so sánh với output thực tế
    """

    model_config = ConfigDict(extra="ignore")

    def __init_subclass__(cls, allow_extra: bool = False, **kwargs):
        super().__init_subclass__(**kwargs)  # Always call super()!

        required_fields_types = {
            "conversation": [ConversationEntry, Optional[ConversationEntry]],
            "input": [str, Optional[str]],
            "output": [str, Optional[str]],
            "contexts": [
                List[str],
                list[str],
                Optional[List[str]],
                Optional[list[str]],
            ],
            "expected_output": [str, Optional[str]],
            "expected_contexts": [
                List[str],
                list[str],
                Optional[List[str]],
                Optional[list[str]],
            ],
        }

        subclass_fields_types = get_type_hints(cls)

        # `allow_extra=True` cho phép subclass thoát khỏi whitelist bên dưới.
        # Chỉ dùng cho evaluator có shape đặc biệt (vd pairwise / n-way compare).
        if not allow_extra:
            extra_fields = subclass_fields_types.keys() - required_fields_types.keys()
            if extra_fields:
                raise TypeError(
                    f"Extra fields not allowed in {cls.__name__}: {extra_fields}, "
                    f"only {list(required_fields_types.keys())} are allowed. This is "
                    "meant to keep a standard interface across all evaluators, other "
                    "settings should go into the evaluator TSettings type instead. If "
                    "this evaluator genuinely needs a different shape (e.g. "
                    "multi-candidate), pass `allow_extra=True` on the class definition."
                )

        for field, expected_types in required_fields_types.items():
            if (
                field in subclass_fields_types
                and subclass_fields_types[field] not in expected_types
                and field != "conversation"
            ):
                raise TypeError(
                    f"Field '{field}' in {cls.__name__} must be of type "
                    f"{expected_types}, got {subclass_fields_types[field].__name__}"
                )


TEntry = TypeVar("TEntry", bound=EvaluatorEntry)


class Money(BaseModel):
    currency: str
    amount: float


class EvaluationResult(BaseModel):
    """
    Kết quả đánh giá cho một entry được xử lý thành công.

    score: nghĩa tùy evaluator — có thể là phần trăm, xác suất, khoảng cách...
    passed: entry có đạt hay không; None nếu evaluator không có khái niệm pass/fail.
    details: mô tả ngắn gọn (tùy chọn) về kết quả.
    """

    status: Literal["processed"] = "processed"
    score: Optional[float] = None
    passed: Optional[bool] = None
    label: Optional[str] = None
    details: Optional[str] = Field(
        default=None, description="Short human-readable description of the result"
    )
    cost: Optional[Money] = None


class EvaluationResultSkipped(BaseModel):
    """Kết quả đánh dấu entry bị bỏ qua, kèm lý do (tùy chọn)."""

    status: Literal["skipped"] = "skipped"
    details: Optional[str] = None


class EvaluationResultError(BaseModel):
    """Kết quả đánh dấu entry lỗi khi xử lý."""

    status: Literal["error"] = "error"
    error_type: str = Field(description="The type of the exception")
    details: str = Field(description="Error message")
    traceback: List[str] = Field(description="Traceback information for debugging")


TResult = TypeVar("TResult", bound=EvaluationResult)

SingleEvaluationResult = Union[
    EvaluationResult, EvaluationResultSkipped, EvaluationResultError
]

BatchEvaluationResult = List[SingleEvaluationResult]


@dataclass
class EnvMissingException(Exception):
    message: str


models_providers_env_vars = {
    "openai": ["OPENAI_API_KEY", "OPENAI_BASE_URL"],
    "azure": [
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_DEPLOYMENT_NAME",
        "AZURE_EMBEDDINGS_DEPLOYMENT_NAME",
        "AZURE_API_KEY",
        "AZURE_API_BASE",
    ],
    "groq": ["GROQ_API_KEY"],
    "anthropic": ["ANTHROPIC_API_KEY"],
    "vertex_ai": ["GOOGLE_APPLICATION_CREDENTIALS"],
}

models_env_vars = [env for envs in models_providers_env_vars.values() for env in envs]


class BaseEvaluator(BaseModel, Generic[TEntry, TSettings, TResult], ABC):
    default_settings: ClassVar[TSettings]  # type: ignore
    settings: TSettings = Field(default=None)
    env: Optional[dict[str, str]] = None
    entry: Optional[TEntry] = None  # dummy field để đọc type khi tạo route
    result: Optional[TResult] = None  # dummy field để đọc type khi tạo route

    name: ClassVar[str]
    category: ClassVar[EvalCategories]
    env_vars: ClassVar[list[str]] = []
    docs_url: ClassVar[str] = ""
    is_guardrail: ClassVar[bool] = False
    __preloaded: ClassVar[bool] = False

    def __init__(self, **kwargs):
        if "settings" not in kwargs:
            kwargs["settings"] = self.default_settings
        super().__init__(**kwargs)
        if not self.__preloaded:
            self.__class__.preload()
        self.set_model_envs()

    @classmethod
    def preload(cls):
        cls.__preloaded = True

    def get_env(self, var: str):
        if (
            var not in self.env_vars
            and var not in models_env_vars
            and (self.env is None or var not in self.env)
        ):
            raise ValueError(
                f"Variable {var} not defined in evaluator env_vars, cannot access it."
            )

        try:
            return (
                self.env[var]
                if self.env is not None and var in self.env
                else os.environ[var]
            )
        except KeyError:
            raise EnvMissingException(f"Variable {var} not defined in environment.")

    def set_model_envs(self):
        # Những biến này có thể được dùng ngầm, nên set globally cho các arg được đưa vào
        for key, value in (self.env or {}).items():
            if key in models_env_vars or key.startswith("X_LITELLM_"):
                os.environ[key] = value

        # azure alias
        if os.environ.get("AZURE_OPENAI_API_KEY") is not None:
            os.environ["AZURE_API_KEY"] = os.environ["AZURE_OPENAI_API_KEY"]
        if os.environ.get("AZURE_OPENAI_ENDPOINT") is not None:
            os.environ["AZURE_API_BASE"] = os.environ["AZURE_OPENAI_ENDPOINT"]
        if os.environ.get("AZURE_API_KEY") is not None:
            os.environ["AZURE_OPENAI_API_KEY"] = os.environ["AZURE_API_KEY"]
        if os.environ.get("AZURE_API_BASE") is not None:
            os.environ["AZURE_OPENAI_ENDPOINT"] = os.environ["AZURE_API_BASE"]

    def evaluate(self, entry: TEntry) -> SingleEvaluationResult:
        raise NotImplementedError("This method should be implemented by subclasses.")

    def _evaluate_entry(self, entry, retries=0):
        try:
            retryer = Retrying(
                stop=stop_after_attempt(retries),
                wait=wait_random_exponential(multiplier=1, min=4, max=10),
                reraise=True,
            )
            return retryer(self.evaluate, entry)
        except Exception as exception:
            return EvaluationResultError(
                error_type=type(exception).__name__,
                details=str(exception),
                traceback=list(
                    traceback.TracebackException.from_exception(exception).format()
                ),
            )

    def evaluate_batch(
        self,
        data: List[TEntry],
        index=0,
        max_evaluations_in_parallel=50,
        retries=3,
        _executor_ref: Optional[Callable[[ThreadPoolExecutor], None]] = None,
    ) -> BatchEvaluationResult:
        results: list[SingleEvaluationResult] = [
            EvaluationResultSkipped(details="not processed")
        ] * len(data)
        with ThreadPoolExecutor(max_workers=max_evaluations_in_parallel) as executor:
            future_to_index = {
                executor.submit(self._evaluate_entry, entry, retries): idx
                for idx, entry in enumerate(data)
            }

            if _executor_ref is not None:
                _executor_ref(executor)

            not_done = list(future_to_index.keys())
            with tqdm_auto(total=len(future_to_index), position=index) as progress:
                try:
                    while not_done:
                        if hasattr(executor, "interrupted") and executor.__getattribute__(
                            "interrupted"
                        ):
                            raise KeyboardInterrupt()
                        done, not_done = wait(
                            not_done, timeout=0.1, return_when=FIRST_COMPLETED
                        )
                        for future in done:
                            idx = future_to_index[future]
                            results[idx] = future.result()
                            progress.update(1)
                except KeyboardInterrupt:
                    executor.shutdown(wait=False, cancel_futures=True)
                    raise

        return results
