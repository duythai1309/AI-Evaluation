"""Evaluators · loader MetricDefinition — đọc từ DATABASE (thay cho backend/metrics/).

Trước đây `backend/evals/utils.py: load_metrics()` quét từng folder trong
backend/metrics/ để dựng MetricDefinition. Giờ nguồn là bảng `evaluators` +
`evaluator_versions`: mỗi evaluator lấy version MỚI NHẤT, `skill_md` đóng vai
trò file .md (frontmatter + spec), `rubrics`/`reference` là hai file JSON cũ.

Vì evaluator gắn theo project nên loader BẮT BUỘC nhận `slug` — khác bản
filesystem không có khái niệm project.

Dùng:
    from ...services.evaluators.metric_defs import load_metrics, load_metric
    metrics = load_metrics("travel-team")          # {tên: MetricDefinition}
    accuracy = load_metric("travel-team", "accuracy")
"""
from __future__ import annotations

from typing import Any, Optional

# paths phải import TRƯỚC evals.utils — side-effect sys.path cho langevals_core
from ...core import paths as _paths  # noqa: F401
from ...repositories import evaluator as evaluatorModel
from evals.utils import MetricDefinition, _parse_frontmatter


def _as_dict(value: Any) -> Optional[dict]:
    """jsonb trả về dict thì giữ, kiểu khác (list/str/None) coi như không có."""
    return value if isinstance(value, dict) else None


def _first_tag(tags: Any) -> Optional[str]:
    """`kind` lúc import được nhét vào evaluators.tags — lấy phần tử đầu nếu có."""
    if isinstance(tags, list):
        for tag in tags:
            if isinstance(tag, str) and tag.strip():
                return tag.strip()
    return None


def to_metric(slug: str, row: dict[str, Any]) -> MetricDefinition:
    """1 dòng `find_all_with_content` -> MetricDefinition.

    Frontmatter parse lại từ `skill_md` để giữ nguyên các trường mà bảng
    evaluators không có cột riêng: scale, pass_floor, hard_gate, scope.
    """
    meta, body = _parse_frontmatter(row.get("skill_md") or "")
    code = row.get("code") or ""
    return MetricDefinition(
        name=str(meta.get("name") or row.get("name") or code),
        scale=meta.get("scale"),
        pass_floor=meta.get("pass_floor"),
        hard_gate=meta.get("hard_gate"),
        # Cột DB là nguồn chính (đã chuẩn hoá lúc import), frontmatter chỉ là dự phòng.
        kind=_first_tag(row.get("tags")) or meta.get("kind"),
        scope=meta.get("scope"),
        status=row.get("status") or meta.get("status"),
        description=body.strip(),
        rubrics=_as_dict(row.get("rubrics")),
        reference=_as_dict(row.get("reference")),
        path=f"db://{slug}/{code}",
    )


def load_metrics(slug: str) -> dict[str, MetricDefinition]:
    """Toàn bộ evaluator của project -> {tên_metric: MetricDefinition}."""
    metrics: dict[str, MetricDefinition] = {}
    for row in evaluatorModel.find_all_with_content(slug):
        if not row.get("skill_md"):
            continue  # evaluator chưa có version nào -> không dựng được spec
        metric = to_metric(slug, row)
        metrics[metric.name] = metric
    return metrics


def load_metric(slug: str, name_or_code: str) -> Optional[MetricDefinition]:
    """1 evaluator theo tên hoặc code (không phân biệt hoa thường)."""
    key = name_or_code.strip().lower()
    for row in evaluatorModel.find_all_with_content(slug):
        if not row.get("skill_md"):
            continue
        if key in {str(row.get("code") or "").lower(), str(row.get("name") or "").lower()}:
            return to_metric(slug, row)
    return None
