"""Chuyển AppContext đã validate thành phần context dành cho model."""
from __future__ import annotations

import json
from typing import Any

_PAGE_LABELS = {
    "overview": "Tổng quan project",
    "data_builder": "Data Builder",
    "datasets": "Datasets",
    "evaluators": "Evaluators (Tiêu chí đánh giá)",
    "evaluator_builder": "Evaluator Builder",
    "evaluation_sets": "Evaluation Sets",
    "offline_evaluation": "Offline Evaluation",
    "online_evaluation": "Online Evaluation",
    "models": "LLM Models",
    "connectors": "Connectors",
    "members": "Members",
    "tags_labels": "Tags & Labels",
    "data_sources": "Data Sources",
    "golden_datasets": "Golden Datasets",
    "online_setup": "Online Evaluation Setup",
}


def context_block(project_slug: str, context: dict[str, Any]) -> str:
    """Chỉ đưa ngữ nghĩa UI cho model; route/slug kỹ thuật ở lại backend."""
    page = context.get("page")
    safe = {
        "current_page": _PAGE_LABELS.get(str(page), "Màn hình trong Eval Platform"),
        "resources": context.get("resources") or {},
        "ui_state": context.get("ui_state") or {},
    }
    return "<app_context>\n" + json.dumps(safe, ensure_ascii=False) + "\n</app_context>"
