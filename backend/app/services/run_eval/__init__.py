"""Offline eval engine — chấm cột output có sẵn của dataset (evaluator-only).

Re-export các endpoint route dùng + helper input_requirements.
"""
from __future__ import annotations

from .engine import PASS_THRESHOLD, _eval_set_prompt, _execute_retry, _execute_run
from .handlers import delete_run, retry_failed_run, run_detail, run_insights, start_run
from .input_requirements import input_requirements
from .report import build_report_html, run_report

__all__ = [
    "start_run",
    "run_detail",
    "run_insights",
    "run_report",
    "build_report_html",
    "retry_failed_run",
    "delete_run",
    "input_requirements",
    "_execute_run",
    "_execute_retry",
    "_eval_set_prompt",
    "PASS_THRESHOLD",
]
