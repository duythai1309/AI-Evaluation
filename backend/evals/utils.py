import importlib
import importlib.metadata
import math
import os
import pkgutil
import re
import textwrap
from typing import Any, Optional, Type, get_args

from langevals_core.base_evaluator import (
    BaseEvaluator,
    EvaluationResult,
    EvaluatorEntry,
)
from pydantic import BaseModel


def load_evaluator_packages():
    evaluators = {}
    for distribution in importlib.metadata.distributions():
        normalized_name = distribution.metadata["Name"].replace("-", "_")
        if normalized_name == "langevals_core":
            continue
        if normalized_name.startswith("eval_platform_"):
            try:
                evaluators[normalized_name] = importlib.import_module(normalized_name)
            except ImportError:
                pass
    return evaluators


def get_evaluator_classes(evaluator_package):
    evaluator_classes: list[BaseEvaluator] = []
    package_path = evaluator_package.__path__
    for _, module_name, _ in pkgutil.walk_packages(package_path):
        print(f"Loading {evaluator_package.__name__}.{module_name}")
        module = importlib.import_module(f"{evaluator_package.__name__}.{module_name}")
        for name, cls in module.__dict__.items():
            if (
                isinstance(cls, type)
                and issubclass(cls, BaseEvaluator)
                and cls is not BaseEvaluator
            ):
                evaluator_classes.append(cls)  # type: ignore

    return evaluator_classes


class EvaluatorDefinitions(BaseModel):
    module_name: str
    evaluator_name: str
    entry_type: Type[EvaluatorEntry]
    settings_type: Type[BaseModel]
    result_type: Type[EvaluationResult]
    name: str
    description: str
    docs_url: Optional[str]
    env_vars: list[str]
    is_guardrail: bool
    category: str


def get_evaluator_definitions(evaluator_cls: BaseEvaluator):
    fields = evaluator_cls.model_fields

    settings_type = fields["settings"].annotation
    entry_type = get_args(fields["entry"].annotation)[0]
    result_type = get_args(fields["result"].annotation)[0]

    namespaces = evaluator_cls.__module__.split(".", 1)
    if len(namespaces) == 2:
        module_name, evaluator_name = namespaces
        module_name = module_name.split("eval_platform_")[1]
    else:
        module_name = ""
        evaluator_name = evaluator_cls.__class__.__name__
        # CamelCase to snake_case
        evaluator_name = re.sub(r"(?<!^)(?=[A-Z])", "_", evaluator_name).lower()

    if getattr(evaluator_cls, "name", None) is None:
        raise ValueError(f"Missing name attribute in {evaluator_cls}")

    name = evaluator_cls.name
    docs_url = evaluator_cls.docs_url
    description = textwrap.dedent(evaluator_cls.__doc__ or "")
    docs_url = evaluator_cls.docs_url
    env_vars = evaluator_cls.env_vars
    is_guardrail = evaluator_cls.is_guardrail
    category = evaluator_cls.category

    return EvaluatorDefinitions(
        module_name=module_name,
        evaluator_name=evaluator_name,
        entry_type=entry_type,
        settings_type=settings_type,  # type: ignore
        result_type=result_type,
        name=name,
        description=description,
        docs_url=docs_url,
        env_vars=env_vars,
        is_guardrail=is_guardrail,
        category=category,
    )


# --- Metrics: mô hình 1 thước đo ---
# Nguồn dữ liệu là DATABASE (bảng evaluators + evaluator_versions) chứ không còn
# quét backend/metrics/. Loader nằm ở app/services/evaluators/metric_defs.py;
# module này chỉ giữ phần model + parse frontmatter nên không kéo theo tầng db.


def _criterion_text(c: Any) -> str:
    """1 phần tử criteria -> dòng checklist. Chấp nhận cả str lẫn dict nhiều shape."""
    if isinstance(c, str):
        return c.strip()
    if isinstance(c, dict):
        for key in ("question", "description", "desc", "id"):
            value = c.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


class MetricDefinition(BaseModel):
    name: str
    scale: Optional[str] = None
    pass_floor: Optional[float] = None
    hard_gate: Optional[bool] = None
    kind: Optional[str] = None
    scope: Optional[str] = None
    status: Optional[str] = None
    description: str = ""  # thân markdown của skill_md (đã bỏ frontmatter)
    rubrics: Optional[dict] = None  # evaluator_versions.rubrics
    reference: Optional[dict] = None  # evaluator_versions.reference
    path: str = ""  # nguồn của metric, dạng "db://<project-slug>/<code>"

    def build_judge_prompt(self) -> str:
        """Ghép spec + checklist thành system prompt cho LLM-as-a-Judge
        (dùng làm `prompt` của CustomLLMScoreSettings)."""
        parts = [
            f"You are an LLM evaluator judging responses on the '{self.name}' axis only.",
            self.description.strip(),
        ]
        # rubrics đọc từ DB đã qua chuẩn hoá: `general_criteria` bị đổi tên thành
        # `criteria` (xem services/evaluators/normalization.py). Đọc cả hai khoá để
        # rubric thô chưa qua chuẩn hoá vẫn dựng được prompt.
        rubrics = self.rubrics or {}
        criteria = rubrics.get("criteria") or rubrics.get("general_criteria") or []
        if criteria:
            lines = "\n".join(
                f"- {_criterion_text(c)}" for c in criteria if _criterion_text(c)
            )
            parts.append(
                "General criteria checklist (use these to derive a per-case checklist):\n"
                + lines
            )
        if self.pass_floor is not None:
            parts.append(f"A response passes this metric when score >= {self.pass_floor}.")
        return "\n\n".join(p for p in parts if p)


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Tách YAML frontmatter dạng `key: value` đơn giản khỏi thân markdown."""
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if not match:
        return {}, text

    meta: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        value = value.strip()
        if value.lower() in ("true", "false"):
            meta[key.strip()] = value.lower() == "true"
        else:
            try:
                meta[key.strip()] = float(value)
            except ValueError:
                meta[key.strip()] = value
    return meta, text[match.end():]


def get_cpu_count():
    cpu_count = os.getenv("CPU_COUNT", None)
    if cpu_count is not None:
        return int(cpu_count)
    try:
        # Kubernetes
        with open("/sys/fs/cgroup/cpu/cpu.shares") as f:
            cpu_shares = int(f.read().strip())
        return max(1, math.ceil(cpu_shares / 1024))
    except FileNotFoundError:
        try:
            # Local for UNIX
            return len(os.sched_getaffinity(0))
        except AttributeError:
            # Local fallback
            return os.cpu_count() or 4
