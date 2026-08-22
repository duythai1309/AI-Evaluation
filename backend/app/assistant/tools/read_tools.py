"""Các tool chỉ đọc dữ liệu thật của project hiện tại."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...builders import eval_target
from ...repositories import connector as connector_repo
from ...repositories import dataset as dataset_repo
from ...repositories import evaluation_set as evaluation_set_repo
from ...repositories import model as model_repo
from ...repositories import offline_eval as offline_eval_repo
from ...repositories import project as project_repo
from ...services.judging import _resolve_judge
from ...services.run_eval.input_requirements import input_requirements
from .registry import ToolContext, ToolSpec, register

PASS_THRESHOLD = 0.75


class EmptyInput(BaseModel):
    pass


class RunInput(BaseModel):
    run_id: str = Field(min_length=1, max_length=160)


class RunFailuresInput(RunInput):
    limit: int = Field(default=10, ge=1, le=30)


class DatasetInput(BaseModel):
    dataset_code: str = Field(min_length=1, max_length=160)


class DatasetSampleInput(DatasetInput):
    limit: int = Field(default=10, ge=1, le=30)


class DatasetQualityInput(DatasetInput):
    sample_limit: int = Field(default=100, ge=10, le=200)


class EvaluatorInput(BaseModel):
    evaluator_code: str = Field(min_length=1, max_length=160)


class EvaluationSetInput(BaseModel):
    evaluation_set_id: str = Field(min_length=1, max_length=160)


class ProjectReadinessInput(BaseModel):
    issue_limit: int = Field(default=40, ge=1, le=100)


def _run(context: ToolContext, run_id: str) -> dict[str, Any]:
    run = offline_eval_repo.find_detail(context.project_slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    return run


def _dataset(context: ToolContext, code: str) -> dict[str, Any]:
    dataset = dataset_repo.find_one(context.project_slug, code)
    if dataset is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{code}' không tồn tại")
    return dataset


def get_project_overview(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    return {
        "project": project_repo.find_brief(context.project_slug, context.user_id),
        "stats": project_repo.find_stats(context.project_slug),
        "recent_runs": [
            {
                "id": run.get("id"),
                "name": run.get("name"),
                "status": run.get("status"),
                "avg_score": run.get("avg_score"),
                "created_at": run.get("created_at"),
            }
            for run in offline_eval_repo.find_all(context.project_slug)[:5]
        ],
    }


def _readiness_issue(
    severity: str,
    code: str,
    category: str,
    message: str,
    route: str,
    resource: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "severity": severity,
        "code": code,
        "category": category,
        "message": message,
        "resource": resource or {},
        "route": route,
    }


def diagnose_project_readiness(
    context: ToolContext, args: ProjectReadinessInput
) -> dict[str, Any]:
    """Đọc các dependency chính trước khi người dùng bắt đầu build/evaluate.

    Tool này cố ý kiểm tra cấu hình, không test provider/connector qua mạng và không
    trả endpoint, API key hay raw error từ provider.
    """
    from . import evaluation_set_tools

    routes = {
        "models": f"/projects/{context.project_slug}/setup/models",
        "connectors": f"/projects/{context.project_slug}/setup/connectors",
        "evaluators": f"/projects/{context.project_slug}/setup/metrics",
        "evaluation_sets": f"/projects/{context.project_slug}/setup/evaluators",
        "datasets": f"/projects/{context.project_slug}/runs/datasets",
        "runs": f"/projects/{context.project_slug}/runs",
    }
    issues: list[dict[str, Any]] = []

    models = model_repo.find_all(context.project_slug)
    enabled_models = [row for row in models if row.get("enabled")]
    judge_ready_count = 0
    for model in enabled_models:
        try:
            judge_ready_count += int(bool(_resolve_judge(context.project_slug, str(model.get("code") or ""))))
        except HTTPException:
            issues.append(
                _readiness_issue(
                    "warning",
                    "llm_model_not_ready",
                    "models",
                    f"LLM Model '{model.get('name') or model.get('code')}' đang bật nhưng chưa sẵn sàng làm judge.",
                    routes["models"],
                    {"code": model.get("code"), "name": model.get("name")},
                )
            )
    if not enabled_models:
        issues.append(
            _readiness_issue(
                "warning", "no_enabled_llm_model", "models",
                "Chưa có LLM Model nào đang bật; không thể dùng LLM judge cho Offline Evaluation.",
                routes["models"],
            )
        )
    elif not judge_ready_count:
        issues.append(
            _readiness_issue(
                "warning", "no_judge_model_ready", "models",
                "Chưa có LLM Model đang bật nào sẵn sàng làm judge; chỉ có thể chạy golden-match nếu Dataset có expected output.",
                routes["models"],
            )
        )

    connectors = connector_repo.find_all(context.project_slug)
    connected_connector_count = 0
    for connector in connectors:
        if str(connector.get("status") or "").casefold() == "connected":
            connected_connector_count += 1
            continue
        issues.append(
            _readiness_issue(
                "warning", "connector_not_connected", "connectors",
                f"Connector '{connector.get('name') or connector.get('id')}' chưa ở trạng thái connected.",
                routes["connectors"],
                {"id": connector.get("id"), "name": connector.get("name")},
            )
        )

    evaluators = eval_target.catalog(context.project_slug)
    active_ready_evaluators = [
        row for row in evaluators
        if row.get("ready") and str(row.get("status") or "").casefold() == "active"
    ]
    if not active_ready_evaluators:
        issues.append(
            _readiness_issue(
                "warning", "no_active_ready_evaluator", "evaluators",
                "Chưa có Evaluator Active nào có rubrics hợp lệ để tạo Evaluation Set mới.",
                routes["evaluators"],
            )
        )
    for evaluator in evaluators:
        if not evaluator.get("ready"):
            issues.append(
                _readiness_issue(
                    "warning", "evaluator_missing_rubrics", "evaluators",
                    f"Evaluator '{evaluator.get('name') or evaluator.get('code')}' chưa có rubrics hợp lệ.",
                    routes["evaluators"],
                    {"code": evaluator.get("code"), "name": evaluator.get("name")},
                )
            )

    evaluation_sets = evaluation_set_repo.find_all(context.project_slug)
    if not evaluation_sets:
        issues.append(
            _readiness_issue(
                "warning", "no_evaluation_set", "evaluation_sets",
                "Chưa có Evaluation Set; chưa thể chạy đánh giá theo evaluator set.",
                routes["evaluation_sets"],
            )
        )
    valid_set_count = 0
    for evaluation_set in evaluation_sets:
        set_id = str(evaluation_set.get("id") or "")
        set_route = f"{routes['evaluation_sets']}/{set_id}"
        try:
            validation = evaluation_set_tools.validate_evaluation_set(
                context, evaluation_set_tools.ValidateEvaluationSetInput(evaluation_set_id=set_id)
            )
        except HTTPException:
            issues.append(
                _readiness_issue(
                    "blocker", "evaluation_set_cannot_be_validated", "evaluation_sets",
                    f"Không thể xác thực Evaluation Set '{evaluation_set.get('name') or set_id}'.",
                    set_route,
                    {"id": set_id, "name": evaluation_set.get("name")},
                )
            )
            continue
        if validation.get("valid"):
            valid_set_count += 1
        for error in validation.get("errors") or []:
            issues.append(
                _readiness_issue(
                    "blocker", f"evaluation_set_{error.get('code') or 'invalid'}", "evaluation_sets",
                    f"Evaluation Set '{evaluation_set.get('name') or set_id}' chưa sẵn sàng: {error.get('code') or 'lỗi cấu hình'}.",
                    set_route,
                    {"id": set_id, "name": evaluation_set.get("name")},
                )
            )
        for warning in validation.get("warnings") or []:
            issues.append(
                _readiness_issue(
                    "warning", f"evaluation_set_{warning.get('code') or 'warning'}", "evaluation_sets",
                    f"Evaluation Set '{evaluation_set.get('name') or set_id}' cần lưu ý: {warning.get('code') or 'cảnh báo cấu hình'}.",
                    set_route,
                    {"id": set_id, "name": evaluation_set.get("name")},
                )
            )

    datasets = dataset_repo.find_all(context.project_slug)
    if not datasets:
        issues.append(
            _readiness_issue(
                "warning", "no_dataset", "datasets",
                "Chưa có Dataset; chưa thể chạy Offline Evaluation.",
                routes["datasets"],
            )
        )
    runnable_dataset_count = 0
    for dataset in datasets:
        code = str(dataset.get("code") or "")
        dataset_route = f"{routes['datasets']}/{code}"
        columns = dataset.get("columns") or []
        row_count = dataset_repo.count_rows(context.project_slug, code)
        if not columns:
            issues.append(
                _readiness_issue(
                    "blocker", "dataset_missing_schema", "datasets",
                    f"Dataset '{dataset.get('name') or code}' chưa có schema cột.",
                    dataset_route,
                    {"code": code, "name": dataset.get("name")},
                )
            )
        if row_count < 1:
            issues.append(
                _readiness_issue(
                    "blocker", "dataset_empty", "datasets",
                    f"Dataset '{dataset.get('name') or code}' chưa có row để chạy evaluation.",
                    dataset_route,
                    {"code": code, "name": dataset.get("name")},
                )
            )
        if str(dataset.get("status") or "published").casefold() == "draft":
            issues.append(
                _readiness_issue(
                    "warning", "dataset_draft", "datasets",
                    f"Dataset '{dataset.get('name') or code}' đang là Draft; run vẫn có thể chạy nhưng khó tái lập nếu dữ liệu tiếp tục đổi.",
                    dataset_route,
                    {"code": code, "name": dataset.get("name")},
                )
            )
        if columns and row_count > 0:
            runnable_dataset_count += 1

    runs = offline_eval_repo.find_all(context.project_slug)
    failed_run_count = 0
    for run in runs:
        if str(run.get("status") or "").casefold() not in {"failed", "error"}:
            continue
        failed_run_count += 1
        issues.append(
            _readiness_issue(
                "warning", "offline_run_failed", "runs",
                f"Offline Run '{run.get('name') or run.get('id')}' đã thất bại; hãy mở run để kiểm tra cấu hình hoặc lỗi chấm.",
                f"{routes['runs']}/{run.get('id')}",
                {"id": run.get("id"), "name": run.get("name")},
            )
        )

    severity_order = {"blocker": 0, "warning": 1, "info": 2}
    issues.sort(key=lambda item: (severity_order.get(item["severity"], 9), item["category"], item["code"]))
    blocker_count = sum(item["severity"] == "blocker" for item in issues)
    warning_count = sum(item["severity"] == "warning" for item in issues)
    return {
        "status": "blocked" if blocker_count else "needs_attention" if warning_count else "ready",
        "summary": {
            "blocker_count": blocker_count,
            "warning_count": warning_count,
            "issue_count": len(issues),
            "returned_issue_count": min(len(issues), args.issue_limit),
            "issues_truncated": len(issues) > args.issue_limit,
        },
        "readiness": {
            "models": {"total": len(models), "enabled": len(enabled_models), "judge_ready": judge_ready_count},
            "connectors": {"total": len(connectors), "connected": connected_connector_count},
            "evaluators": {"total": len(evaluators), "active_ready": len(active_ready_evaluators)},
            "evaluation_sets": {"total": len(evaluation_sets), "valid": valid_set_count},
            "datasets": {"total": len(datasets), "runnable": runnable_dataset_count},
            "offline_runs": {"total": len(runs), "failed": failed_run_count},
        },
        "issues": issues[: args.issue_limit],
        "note": "Kiểm tra cấu hình đang lưu; không gọi test model/connector và không thay đổi dữ liệu.",
    }


def _metric_summary(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    values: dict[str, list[float]] = defaultdict(list)
    errors: Counter[str] = Counter()
    for row in results:
        for name, raw in (row.get("criteria_scores") or {}).items():
            if raw is None or raw == "":
                errors[str(name)] += 1
                continue
            try:
                values[str(name)].append(float(raw))
            except (TypeError, ValueError):
                errors[str(name)] += 1
    return sorted(
        (
            {
                "metric": name,
                "avg_score": round(sum(scores) / len(scores), 4) if scores else None,
                "scored_count": len(scores),
                "error_count": errors[name],
                "below_threshold_count": sum(score < PASS_THRESHOLD for score in scores),
            }
            for name, scores in {**{k: [] for k in errors}, **values}.items()
        ),
        key=lambda item: (item["avg_score"] is not None, item["avg_score"] or 0),
    )


def get_run_summary(context: ToolContext, args: RunInput) -> dict[str, Any]:
    run = _run(context, args.run_id)
    results = run.get("results") or []
    score_values = [float(row["score"]) for row in results if row.get("score") is not None]
    errored = sum(
        1
        for row in results
        if row.get("score") is None
        or any(value is None for value in (row.get("criteria_scores") or {}).values())
    )
    return {
        "id": run.get("id"),
        "name": run.get("name"),
        "status": run.get("status"),
        "dataset": run.get("dataset"),
        "dataset_code": run.get("dataset_code"),
        "evaluation_set": run.get("evaluator_set"),
        "rows_total": run.get("rows_total") or len(results),
        "done_count": run.get("done_count"),
        "pass_count": run.get("pass_count"),
        "fail_count": run.get("fail_count"),
        "error_count": errored,
        "avg_score": (
            round(sum(score_values) / len(score_values), 4)
            if score_values
            else run.get("avg_score")
        ),
        "error": run.get("error"),
        "metrics": _metric_summary(results),
        "route": f"/projects/{context.project_slug}/runs/{args.run_id}",
    }


def _failed(row: dict[str, Any]) -> bool:
    if row.get("score") is None or row.get("verdict") == "error":
        return True
    scores = row.get("criteria_scores") or {}
    for value in scores.values():
        if value is None:
            return True
        try:
            if float(value) < PASS_THRESHOLD:
                return True
        except (TypeError, ValueError):
            return True
    return False


def _preview(value: Any, limit: int = 500) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def get_run_failures(context: ToolContext, args: RunFailuresInput) -> dict[str, Any]:
    run = _run(context, args.run_id)
    failures = [row for row in (run.get("results") or []) if _failed(row)]
    items = []
    for row in failures[: args.limit]:
        items.append(
            {
                "index": row.get("index"),
                "row_id": row.get("row_id"),
                "input": _preview(row.get("input")),
                "output": _preview(row.get("output")),
                "score": row.get("score"),
                "verdict": row.get("verdict"),
                "criteria_scores": row.get("criteria_scores") or {},
                "criteria_reasons": {
                    str(key): _preview(value, 700)
                    for key, value in (row.get("criteria_reasons") or {}).items()
                },
                "reason": _preview(row.get("reason"), 700),
            }
        )
    return {
        "run_id": args.run_id,
        "failure_count": len(failures),
        "returned_count": len(items),
        "items": items,
        "route": f"/projects/{context.project_slug}/runs/{args.run_id}",
    }


def get_run_insights(context: ToolContext, args: RunInput) -> dict[str, Any]:
    run = _run(context, args.run_id)
    return {
        "run_id": args.run_id,
        "available": bool(run.get("insight_summary")),
        "insight": run.get("insight_summary"),
        "note": "Tool chỉ đọc cache hiện có và không tạo insight LLM mới.",
    }


def get_dataset_schema(context: ToolContext, args: DatasetInput) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    return {
        "code": dataset.get("code"),
        "name": dataset.get("name"),
        "status": dataset.get("status"),
        "version": dataset.get("version"),
        "generated": dataset.get("generated"),
        "columns": dataset.get("columns") or [],
        "row_count": dataset_repo.count_rows(context.project_slug, args.dataset_code),
        "tags": dataset.get("tags") or [],
        "latest_change": dataset.get("latest_change"),
        "route": f"/projects/{context.project_slug}/runs/datasets/{args.dataset_code}",
    }


def sample_dataset_rows(context: ToolContext, args: DatasetSampleInput) -> dict[str, Any]:
    _dataset(context, args.dataset_code)
    rows, total = dataset_repo.find_rows(
        context.project_slug, args.dataset_code, args.limit, 0
    )
    return {
        "dataset_code": args.dataset_code,
        "total": total,
        "returned_count": len(rows),
        "items": [
            {"row_id": row.get("row_id"), "order": row.get("order"), "data": row.get("data") or {}}
            for row in rows
        ],
    }


def inspect_dataset_quality(context: ToolContext, args: DatasetQualityInput) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    rows, total = dataset_repo.find_rows(
        context.project_slug, args.dataset_code, args.sample_limit, 0
    )
    columns = [
        str(column.get("key")) if isinstance(column, dict) else str(column)
        for column in (dataset.get("columns") or [])
    ]
    missing: Counter[str] = Counter()
    duplicates: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        data = row.get("data") or {}
        for column in columns:
            if data.get(column) in (None, "", [], {}):
                missing[column] += 1
        fingerprint = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        duplicates[fingerprint].append(str(row.get("row_id") or row.get("order")))
    duplicate_groups = [ids for ids in duplicates.values() if len(ids) > 1]
    return {
        "dataset_code": args.dataset_code,
        "total_rows": total,
        "sampled_rows": len(rows),
        "coverage": [
            {
                "field": column,
                "missing_count": missing[column],
                "present_rate": round((len(rows) - missing[column]) / len(rows), 4)
                if rows
                else None,
            }
            for column in columns
        ],
        "duplicate_group_count": len(duplicate_groups),
        "duplicate_row_count": sum(len(group) for group in duplicate_groups),
        "duplicate_examples": duplicate_groups[:10],
        "sampling_note": (
            f"Phân tích {len(rows)}/{total} rows đầu tiên; đây là sample, không phải toàn bộ."
            if len(rows) < total
            else "Đã phân tích toàn bộ rows."
        ),
    }


def get_evaluator_requirements(context: ToolContext, args: EvaluatorInput) -> dict[str, Any]:
    evaluator = eval_target.find(context.project_slug, args.evaluator_code)
    if evaluator is None:
        raise HTTPException(
            status_code=404, detail=f"Evaluator '{args.evaluator_code}' không tồn tại"
        )
    return {
        "code": evaluator.get("code"),
        "name": evaluator.get("name"),
        "kind": evaluator.get("kind"),
        "status": evaluator.get("status"),
        "version": evaluator.get("version"),
        "ready": evaluator.get("ready"),
        "input_variables": evaluator.get("input_variables") or [],
        "required_fields": [
            field for field in (evaluator.get("item_fields") or []) if field.get("required")
        ],
        "criteria": evaluator.get("criteria") or [],
        "threshold": evaluator.get("threshold"),
        "route": f"/projects/{context.project_slug}/setup/metrics/{args.evaluator_code}",
    }


def get_evaluation_set_requirements(
    context: ToolContext, args: EvaluationSetInput
) -> dict[str, Any]:
    result = input_requirements(context.project_slug, args.evaluation_set_id)
    return {
        **result,
        "evaluation_set_id": args.evaluation_set_id,
        "route": (
            f"/projects/{context.project_slug}/setup/evaluators/"
            f"{args.evaluation_set_id}"
        ),
    }


for _spec in (
    ToolSpec(
        "get_project_overview",
        "Read project counters and the five most recent offline runs.",
        EmptyInput,
        get_project_overview,
        "Đọc tổng quan project",
    ),
    ToolSpec(
        "diagnose_project_readiness",
        "Diagnose project readiness for Dataset and Offline Evaluation. Checks sanitized LLM model, connector, evaluator, Evaluation Set, dataset and failed-run configuration without modifying data or calling external tests.",
        ProjectReadinessInput,
        diagnose_project_readiness,
        "Kiểm tra độ sẵn sàng project",
    ),
    ToolSpec(
        "get_run_summary",
        "Read one offline evaluation run summary and per-metric score statistics.",
        RunInput,
        get_run_summary,
        "Đọc tổng quan run",
    ),
    ToolSpec(
        "get_run_failures",
        "Read a bounded sample of failed or below-threshold rows from an offline run.",
        RunFailuresInput,
        get_run_failures,
        "Đọc các sample lỗi",
    ),
    ToolSpec(
        "get_run_insights",
        "Read cached insights for an offline run without generating new insights.",
        RunInput,
        get_run_insights,
        "Đọc insight đã có",
    ),
    ToolSpec(
        "get_dataset_schema",
        "Read dataset metadata, columns, roles and row count.",
        DatasetInput,
        get_dataset_schema,
        "Đọc schema dataset",
    ),
    ToolSpec(
        "sample_dataset_rows",
        "Read a bounded sample of dataset rows. Use only when row contents are necessary.",
        DatasetSampleInput,
        sample_dataset_rows,
        "Lấy mẫu dataset",
    ),
    ToolSpec(
        "inspect_dataset_quality",
        "Inspect missing-field coverage and exact duplicate rows on a bounded dataset sample.",
        DatasetQualityInput,
        inspect_dataset_quality,
        "Kiểm tra chất lượng dataset",
    ),
    ToolSpec(
        "get_evaluator_requirements",
        "Read one evaluator's required fields, input variables, criteria and threshold. evaluator_code must be an evaluator the user explicitly named/confirmed for this conversation — never guess it from a dataset's name or from an example in Product Knowledge; use recommend_evaluator_for_dataset when the user hasn't named one.",
        EvaluatorInput,
        get_evaluator_requirements,
        "Đọc yêu cầu evaluator",
    ),
    ToolSpec(
        "get_evaluation_set_requirements",
        "Read the combined input requirements of an Evaluation Set.",
        EvaluationSetInput,
        get_evaluation_set_requirements,
        "Đọc yêu cầu Evaluation Set",
    ),
):
    register(_spec)
