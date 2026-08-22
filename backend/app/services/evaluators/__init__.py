"""Setup · Evaluators service — evaluator library có versioning.

Re-export toàn bộ endpoint + template constants để routes import từ
``..services.evaluators`` như module cũ evaluatorsController.
"""
from .templates import MD_TEMPLATE, REFERENCE_TEMPLATE, RUBRICS_TEMPLATE
from .metric_defs import load_metric, load_metrics
from .crud import (
    create_evaluator,
    delete_evaluator,
    evaluator_detail,
    evaluator_templates,
    evaluator_templates_zip,
    evaluators,
    save_evaluator_version,
    update_evaluator,
    upload_evaluator,
)

__all__ = [
    "MD_TEMPLATE",
    "RUBRICS_TEMPLATE",
    "REFERENCE_TEMPLATE",
    "evaluator_templates",
    "evaluator_templates_zip",
    "evaluators",
    "create_evaluator",
    "upload_evaluator",
    "evaluator_detail",
    "update_evaluator",
    "save_evaluator_version",
    "delete_evaluator",
    "load_metric",
    "load_metrics",
]
