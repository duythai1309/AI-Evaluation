"""Read tools và approval actions khép kín luồng tạo Offline Evaluation run."""
from __future__ import annotations

import math
import re
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import dataset as dataset_repo
from ...repositories import evaluation_set as evaluation_set_repo
from ...repositories import model as model_repo
from ...repositories import offline_eval as offline_eval_repo
from ...schemas.offline_eval import RunEvalRequest, RunMapping
from ...services import run_eval as run_eval_service
from ...services.judging import _resolve_judge
from ...services.run_eval.input_requirements import input_requirements
from .registry import ToolContext, ToolSpec, register


class EmptyInput(BaseModel):
    pass


class ListRunsInput(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


class OfflineRunMappingInput(BaseModel):
    input: str = Field(default="", max_length=160)
    output: str = Field(default="", max_length=160)
    expected: str = Field(default="", max_length=160)
    extra: dict[str, str] = Field(default_factory=dict)

    @field_validator("extra")
    @classmethod
    def bounded_extra(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 50:
            raise ValueError("Mapping có quá nhiều extra fields")
        clean: dict[str, str] = {}
        for field, column in value.items():
            field, column = str(field).strip(), str(column).strip()
            if not field or not column or len(field) > 120 or len(column) > 160:
                raise ValueError("Extra mapping chứa field hoặc column không hợp lệ")
            clean[field] = column
        return clean


class RunResourceInput(BaseModel):
    dataset_code: str = Field(min_length=1, max_length=160)
    evaluation_set_id: str | None = Field(default=None, max_length=160)


class InspectRunReadinessInput(RunResourceInput):
    mapping: OfflineRunMappingInput
    sample_limit: int | None = Field(default=None, ge=1, le=50_000)
    model_code: str | None = Field(default=None, max_length=160)


class StartOfflineRunInput(InspectRunReadinessInput):
    name: str = Field(min_length=1, max_length=200)


class RunIdInput(BaseModel):
    run_id: str = Field(min_length=1, max_length=160)


class CompareOfflineRunsInput(BaseModel):
    run_ids: list[str] = Field(min_length=2, max_length=10)
    regression_limit: int = Field(default=10, ge=0, le=30)

    @field_validator("run_ids")
    @classmethod
    def distinct_run_ids(cls, value: list[str]) -> list[str]:
        cleaned = [str(run_id).strip() for run_id in value]
        if any(not run_id or len(run_id) > 160 for run_id in cleaned):
            raise ValueError("Mỗi run_id phải dài từ 1 đến 160 ký tự")
        if len({run_id.casefold() for run_id in cleaned}) != len(cleaned):
            raise ValueError("Không được so sánh cùng một run nhiều lần")
        return cleaned


_INPUT_CANDIDATES = (
    "question", "input", "prompt", "message", "task", "conversation", "query"
)
_OUTPUT_CANDIDATES = (
    "response", "output", "actual_output", "model_output", "generated_output",
    "answer", "answer_current", "reply", "prediction", "trajectory",
)
_EXPECTED_CANDIDATES = (
    "expected", "expected_output", "expected_answer", "reference", "reference_answer",
    "answer_reference", "summary_ref", "ground", "ground_truth",
)


def _normal(value: Any) -> str:
    return re.sub(r"[\s-]+", "_", str(value or "").strip().casefold())


def _columns(dataset: dict[str, Any]) -> list[str]:
    return [
        str(column.get("key") if isinstance(column, dict) else column)
        for column in (dataset.get("columns") or [])
        if str(column.get("key") if isinstance(column, dict) else column).strip()
    ]


def _resolve_named(
    rows: list[dict[str, Any]], identifier: str, keys: tuple[str, ...], label: str
) -> dict[str, Any]:
    wanted = str(identifier).strip().casefold()
    matches = [
        row
        for row in rows
        if any(str(row.get(key) or "").strip().casefold() == wanted for key in keys)
    ]
    if not matches:
        raise HTTPException(status_code=404, detail=f"{label} '{identifier}' không tồn tại")
    if len(matches) > 1:
        raise HTTPException(
            status_code=409,
            detail=f"Có nhiều {label.lower()} trùng tên '{identifier}'; hãy dùng code/id",
        )
    return matches[0]


def _dataset(context: ToolContext, identifier: str) -> dict[str, Any]:
    return _resolve_named(
        dataset_repo.find_all(context.project_slug), identifier, ("code", "name"), "Dataset"
    )


def _evaluation_set(
    context: ToolContext, identifier: str | None
) -> dict[str, Any] | None:
    if not identifier:
        return None
    return _resolve_named(
        evaluation_set_repo.find_all(context.project_slug),
        identifier,
        ("id", "name"),
        "Evaluation Set",
    )


def _model(context: ToolContext, identifier: str | None) -> dict[str, Any] | None:
    if not identifier:
        return None
    return _resolve_named(
        model_repo.find_all(context.project_slug),
        identifier,
        ("id", "code", "name"),
        "LLM Model",
    )


def _judge_error_code(exc: HTTPException) -> str:
    """Không đưa message nội bộ (route/provider config) vào tool output."""
    detail = str(exc.detail).casefold()
    if exc.status_code == 404:
        return "judge_model_not_found"
    if "bị tắt" in detail or "enabled=false" in detail:
        return "judge_model_disabled"
    if "api_key" in detail or exc.status_code == 503:
        return "provider_api_key_unavailable"
    return "judge_model_unavailable"


def _guess(columns: list[str], candidates: tuple[str, ...]) -> tuple[str, list[str]]:
    wanted = {_normal(value) for value in candidates}
    matches = [column for column in columns if _normal(column) in wanted]
    return (matches[0] if matches else ""), matches


def _requirements(
    context: ToolContext, evaluation_set: dict[str, Any] | None
) -> dict[str, Any]:
    if evaluation_set is None:
        return {"requirements": [], "unknown_evaluators": [], "set_name": None}
    return input_requirements(context.project_slug, str(evaluation_set["id"]))


def _mapping_recommendation(
    context: ToolContext, dataset: dict[str, Any], evaluation_set: dict[str, Any] | None
) -> dict[str, Any]:
    columns = _columns(dataset)
    input_column, input_matches = _guess(columns, _INPUT_CANDIDATES)
    output_column, output_matches = _guess(columns, _OUTPUT_CANDIDATES)
    expected_column, expected_matches = _guess(columns, _EXPECTED_CANDIDATES)
    requirements = _requirements(context, evaluation_set)
    extra: dict[str, str] = {}
    unresolved: list[dict[str, Any]] = []
    ambiguities: list[dict[str, Any]] = []
    for role, matches in (
        ("input", input_matches), ("output", output_matches), ("expected", expected_matches)
    ):
        if len(matches) > 1:
            ambiguities.append({"role": role, "candidates": matches})
    for need in requirements.get("requirements") or []:
        source = need.get("source")
        if source == "input" and not input_column:
            unresolved.append(need)
        elif source == "expected" and not expected_column:
            unresolved.append(need)
        elif source == "column":
            matches = [
                column for column in columns if _normal(column) == _normal(need.get("field"))
            ]
            if len(matches) == 1:
                extra[str(need["field"])] = matches[0]
            elif not matches:
                unresolved.append(need)
            else:
                ambiguities.append(
                    {"role": f"extra.{need.get('field')}", "candidates": matches}
                )
    confidence = "high"
    if unresolved or ambiguities:
        confidence = "low"
    elif not input_column or not expected_column:
        confidence = "medium"
    return {
        "dataset_code": dataset.get("code"),
        "dataset_name": dataset.get("name"),
        "evaluation_set_id": (evaluation_set or {}).get("id"),
        "evaluation_set_name": (evaluation_set or {}).get("name"),
        "columns": columns,
        "recommended_mapping": {
            "input": input_column,
            "output": output_column,
            "expected": expected_column,
            "extra": extra,
        },
        "requirements": requirements.get("requirements") or [],
        "unknown_evaluators": requirements.get("unknown_evaluators") or [],
        "unresolved_requirements": unresolved,
        "ambiguities": ambiguities,
        "confidence": confidence,
        "note": "Chỉ khớp toàn bộ tên cột sau khi chuẩn hóa; không dùng expected_output làm output.",
    }


def list_offline_runs(context: ToolContext, args: ListRunsInput) -> dict[str, Any]:
    rows = offline_eval_repo.find_all(context.project_slug)[: args.limit]
    return {
        "count": len(rows),
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "dataset": row.get("dataset"),
                "dataset_code": row.get("dataset_code"),
                "evaluation_set": row.get("evaluator_set"),
                "status": row.get("status"),
                "rows_total": row.get("rows_total"),
                "done_count": row.get("done_count"),
                "avg_score": row.get("avg_score"),
                "created_at": row.get("created_at"),
                "route": f"/projects/{context.project_slug}/runs/{row.get('id')}",
            }
            for row in rows
        ],
    }


def list_offline_run_datasets(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    rows = dataset_repo.find_all(context.project_slug)
    return {
        "count": len(rows),
        "items": [
            {
                "code": row.get("code"),
                "name": row.get("name"),
                "status": row.get("status", "published"),
                "version": row.get("version", "v1"),
                "row_count": dataset_repo.count_rows(context.project_slug, str(row.get("code"))),
                "columns": _columns(row),
            }
            for row in rows
        ],
    }


def list_available_judge_models(context: ToolContext, _args: EmptyInput) -> dict[str, Any]:
    rows = model_repo.find_all(context.project_slug)
    items = []
    for row in rows:
        ready, reason = False, None
        try:
            ready = bool(_resolve_judge(context.project_slug, str(row.get("code"))))
        except HTTPException as exc:
            reason = _judge_error_code(exc)
        items.append(
            {
                "id": row.get("id"),
                "code": row.get("code"),
                "name": row.get("name"),
                "provider": row.get("provider"),
                "model_id": row.get("model_id"),
                "enabled": bool(row.get("enabled")),
                "has_api_key": bool(row.get("has_api_key")),
                "judge_ready": ready,
                "unavailable_reason": reason,
                "last_test": row.get("last_test"),
                "last_test_at": row.get("last_test_at"),
            }
        )
    auto_ready = False
    try:
        auto_ready = bool(_resolve_judge(context.project_slug, None))
    except HTTPException:
        auto_ready = False
    return {
        "count": len(items),
        "auto_select_ready": auto_ready,
        "items": items,
        "security_note": "Không trả API key, base URL hoặc judge environment.",
    }


def recommend_offline_run_mapping(
    context: ToolContext, args: RunResourceInput
) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    evaluation_set = _evaluation_set(context, args.evaluation_set_id)
    return _mapping_recommendation(context, dataset, evaluation_set)


def _run_plan(
    context: ToolContext,
    args: InspectRunReadinessInput | StartOfflineRunInput,
) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    evaluation_set = _evaluation_set(context, args.evaluation_set_id)
    model = _model(context, args.model_code)
    mapping = args.mapping.model_dump(mode="json")
    columns = _columns(dataset)
    requirements = _requirements(context, evaluation_set)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    row_count = dataset_repo.count_rows(context.project_slug, str(dataset.get("code")))
    if row_count < 1:
        errors.append({"code": "empty_dataset"})
    if dataset.get("status", "published") == "draft":
        warnings.append(
            {"code": "draft_dataset", "detail": "Run dùng draft nên khó tái lập nếu rows tiếp tục đổi."}
        )
    if not mapping["output"]:
        errors.append({"code": "missing_output_mapping"})
    if mapping["output"] and mapping["output"] not in columns:
        errors.append({"code": "unknown_mapped_column", "role": "output", "column": mapping["output"]})
    if mapping["expected"] and mapping["expected"] not in columns:
        errors.append({"code": "unknown_mapped_column", "role": "expected", "column": mapping["expected"]})
    if mapping["input"] and mapping["input"] not in columns:
        errors.append({"code": "unknown_mapped_column", "role": "input", "column": mapping["input"]})
    if mapping["expected"] and mapping["expected"] == mapping["output"]:
        errors.append({"code": "output_expected_same_column"})
    for field, column in mapping["extra"].items():
        if column not in columns:
            errors.append(
                {"code": "unknown_mapped_column", "role": f"extra.{field}", "column": column}
            )

    for need in requirements.get("requirements") or []:
        source, field = need.get("source"), str(need.get("field"))
        satisfied = False
        if source in {"input", "output", "expected"}:
            satisfied = bool(mapping.get(source))
        elif source == "column":
            satisfied = field in columns or bool(mapping["extra"].get(field))
        if not satisfied:
            errors.append(
                {
                    "code": "missing_evaluator_requirement",
                    "field": field,
                    "source": source,
                    "evaluators": need.get("evaluators") or [],
                }
            )
    unknown_evaluators = requirements.get("unknown_evaluators") or []
    if unknown_evaluators:
        errors.append({"code": "unknown_evaluators", "evaluators": unknown_evaluators})

    selected_model_code = str(model.get("code")) if model else None
    judge_label = None
    judge_available = False
    try:
        resolved = _resolve_judge(context.project_slug, selected_model_code)
        judge_available = resolved is not None
        judge_label = resolved[2] if resolved else None
        if resolved is None:
            if mapping["expected"]:
                warnings.append(
                    {
                        "code": "golden_only_run",
                        "detail": "Không có judge model; run chỉ tính golden match từ cột expected.",
                    }
                )
            else:
                errors.append({"code": "missing_scoring_method"})
    except HTTPException as exc:
        errors.append({"code": _judge_error_code(exc)})

    effective_rows = min(row_count, args.sample_limit) if args.sample_limit else row_count
    evaluator_count = int((evaluation_set or {}).get("evaluator_count") or 1)
    estimated_evaluator_calls = effective_rows * evaluator_count if judge_available else 0
    return {
        "ready": not errors,
        "errors": errors,
        "warnings": warnings,
        "dataset": {
            "code": dataset.get("code"),
            "name": dataset.get("name"),
            "status": dataset.get("status", "published"),
            "row_count": row_count,
            "columns": columns,
        },
        "evaluation_set": (
            {
                "id": evaluation_set.get("id"),
                "name": evaluation_set.get("name"),
                "version": evaluation_set.get("version"),
                "evaluator_count": evaluator_count,
            }
            if evaluation_set
            else None
        ),
        "mapping": mapping,
        "model": {
            "code": selected_model_code,
            "name": judge_label,
            "judge_available": judge_available,
        },
        "sample_limit": args.sample_limit,
        "effective_rows": effective_rows,
        "estimated_evaluator_calls_upper_bound": estimated_evaluator_calls,
        "requirements": requirements.get("requirements") or [],
    }


def inspect_offline_run_readiness(
    context: ToolContext, args: InspectRunReadinessInput
) -> dict[str, Any]:
    return _run_plan(context, args)


def start_run_proposal(
    context: ToolContext, args: StartOfflineRunInput
) -> dict[str, Any]:
    plan = _run_plan(context, args)
    if not plan["ready"]:
        raise HTTPException(
            status_code=422,
            detail="Cấu hình Offline Run chưa sẵn sàng: " + ", ".join(
                str(error.get("code")) for error in plan["errors"]
            ),
        )
    evaluation_set = plan.get("evaluation_set") or {}
    judge_available = bool((plan.get("model") or {}).get("judge_available"))
    scoring_label = (
        evaluation_set.get("name") or "judge mặc định"
        if judge_available
        else "golden-match"
    )
    impact = (
        "Tạo run mới và gọi judge model ở background; có thể phát sinh tối đa "
        f"khoảng {plan['estimated_evaluator_calls_upper_bound']} lượt evaluator."
        if judge_available
        else "Tạo run mới ở background và chỉ tính golden-match; không gọi judge model."
    )
    return {
        "title": f"Bắt đầu Offline Run '{args.name.strip()}'",
        "description": (
            f"Chấm {plan['effective_rows']} rows của dataset '{plan['dataset']['name']}' "
            f"bằng {scoring_label}."
        ),
        "impact": impact,
        "warnings": [warning.get("detail") or warning.get("code") for warning in plan["warnings"]],
        "confirm_label": "Bắt đầu run",
        "estimated_rows": plan["effective_rows"],
        "estimated_model_calls": plan["estimated_evaluator_calls_upper_bound"],
        "resource": {"type": "dataset", "id": plan["dataset"]["code"]},
        "configuration": {
            "dataset": plan["dataset"],
            "evaluation_set": plan.get("evaluation_set"),
            "mapping": plan["mapping"],
            "model": plan["model"],
            "sample_limit": plan["sample_limit"],
        },
    }


def start_run_action(
    context: ToolContext, args: StartOfflineRunInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _run_plan(context, args)
    if not plan["ready"]:
        raise HTTPException(
            status_code=422,
            detail="Cấu hình Offline Run không còn sẵn sàng: " + ", ".join(
                str(error.get("code")) for error in plan["errors"]
            ),
        )
    run = run_eval_service.start_run(
        context.project_slug,
        RunEvalRequest(
            name=args.name.strip(),
            dataset_code=str(plan["dataset"]["code"]),
            evaluation_set_id=(plan.get("evaluation_set") or {}).get("id"),
            mapping=RunMapping(**plan["mapping"]),
            sample_limit=args.sample_limit,
            model_code=(plan.get("model") or {}).get("code"),
        ),
    )
    return {
        "operation": "start_offline_run",
        "run_id": run.get("id"),
        "name": run.get("name"),
        "status": run.get("status"),
        "effective_rows": plan["effective_rows"],
        "route": f"/projects/{context.project_slug}/runs/{run.get('id')}",
    }


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _comparison_metrics(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    values: dict[str, list[float]] = {}
    errors: dict[str, int] = {}
    for row in results:
        for metric, raw_score in (row.get("criteria_scores") or {}).items():
            name = str(metric)
            score = _number(raw_score)
            if score is None:
                errors[name] = errors.get(name, 0) + 1
            else:
                values.setdefault(name, []).append(score)
    return {
        metric: {
            "avg_score": round(sum(scores) / len(scores), 4) if scores else None,
            "scored_count": len(scores),
            "error_count": errors.get(metric, 0),
        }
        for metric, scores in {**{name: [] for name in errors}, **values}.items()
    }


def _comparison_summary(context: ToolContext, run: dict[str, Any]) -> dict[str, Any]:
    results = run.get("results") or []
    scores = [score for row in results if (score := _number(row.get("score"))) is not None]
    average = round(sum(scores) / len(scores), 4) if scores else _number(run.get("avg_score"))
    metrics = _comparison_metrics(results)
    return {
        "id": run.get("id"),
        "name": run.get("name"),
        "status": run.get("status"),
        "dataset": run.get("dataset"),
        "dataset_code": run.get("dataset_code"),
        "evaluation_set": run.get("evaluator_set") or run.get("evaluation_set"),
        "rows_total": run.get("rows_total") or len(results),
        "done_count": run.get("done_count"),
        "avg_score": average,
        "scored_count": len(scores),
        "error_count": len(results) - len(scores),
        "metrics": [
            {"metric": metric, **metrics[metric]}
            for metric in sorted(metrics)
        ],
        "route": f"/projects/{context.project_slug}/runs/{run.get('id')}",
    }


def _row_key(row: dict[str, Any], position: int) -> str:
    if row.get("row_id") not in (None, ""):
        return f"row_id:{row['row_id']}"
    return f"index:{row.get('index', position)}"


def _rows_by_key(run: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        _row_key(row, position): row
        for position, row in enumerate(run.get("results") or [])
    }


def _same_resource(first: dict[str, Any], second: dict[str, Any], key: str) -> bool:
    first_value = first.get(key)
    second_value = second.get(key)
    return bool(first_value and second_value and str(first_value) == str(second_value))


def compare_offline_runs(
    context: ToolContext, args: CompareOfflineRunsInput
) -> dict[str, Any]:
    """So sánh có điều kiện nhiều run mà không để model tự suy diễn từ score rời rạc."""
    runs: list[dict[str, Any]] = []
    for run_id in args.run_ids:
        run = offline_eval_repo.find_detail(context.project_slug, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
        runs.append(run)

    baseline, baseline_summary = runs[0], _comparison_summary(context, runs[0])
    baseline_metrics = {
        item["metric"]: item for item in baseline_summary["metrics"]
    }
    baseline_rows = _rows_by_key(baseline)
    comparisons: list[dict[str, Any]] = []
    regressions: list[dict[str, Any]] = []
    all_same_dataset = True
    all_same_evaluation_set = True

    for run in runs[1:]:
        summary = _comparison_summary(context, run)
        same_dataset = _same_resource(baseline, run, "dataset_code")
        same_evaluation_set = _same_resource(baseline, run, "evaluator_set")
        all_same_dataset = all_same_dataset and same_dataset
        all_same_evaluation_set = all_same_evaluation_set and same_evaluation_set
        current_metrics = {item["metric"]: item for item in summary["metrics"]}
        metric_deltas = []
        for metric in sorted(set(baseline_metrics) | set(current_metrics)):
            before = (baseline_metrics.get(metric) or {}).get("avg_score")
            after = (current_metrics.get(metric) or {}).get("avg_score")
            metric_deltas.append(
                {
                    "metric": metric,
                    "baseline_avg_score": before,
                    "run_avg_score": after,
                    "delta": round(after - before, 4)
                    if before is not None and after is not None
                    else None,
                }
            )

        current_rows = _rows_by_key(run)
        shared_keys = set(baseline_rows) & set(current_rows) if same_dataset else set()
        comparisons.append(
            {
                "run_id": summary["id"],
                "same_dataset_as_baseline": same_dataset,
                "same_evaluation_set_as_baseline": same_evaluation_set,
                "comparable_for_ranking": same_dataset and same_evaluation_set,
                "overall_score": {
                    "baseline": baseline_summary["avg_score"],
                    "run": summary["avg_score"],
                    "delta": round(summary["avg_score"] - baseline_summary["avg_score"], 4)
                    if summary["avg_score"] is not None and baseline_summary["avg_score"] is not None
                    else None,
                },
                "metric_deltas": metric_deltas,
                "row_matching": {
                    "matched_count": len(shared_keys),
                    "baseline_only_count": len(baseline_rows) - len(shared_keys),
                    "run_only_count": len(current_rows) - len(shared_keys),
                    "skipped_reason": None if same_dataset else "different_dataset",
                },
            }
        )
        for key in shared_keys:
            before, after = _number(baseline_rows[key].get("score")), _number(current_rows[key].get("score"))
            if before is None or after is None or after >= before:
                continue
            metric_regressions = {
                str(metric): round(current_score - baseline_score, 4)
                for metric in set(baseline_rows[key].get("criteria_scores") or {})
                & set(current_rows[key].get("criteria_scores") or {})
                if (baseline_score := _number((baseline_rows[key].get("criteria_scores") or {}).get(metric))) is not None
                and (current_score := _number((current_rows[key].get("criteria_scores") or {}).get(metric))) is not None
                and current_score < baseline_score
            }
            regressions.append(
                {
                    "run_id": summary["id"],
                    "row_id": baseline_rows[key].get("row_id") or current_rows[key].get("row_id"),
                    "baseline_index": baseline_rows[key].get("index"),
                    "run_index": current_rows[key].get("index"),
                    "baseline_score": before,
                    "run_score": after,
                    "score_delta": round(after - before, 4),
                    "metric_deltas": metric_regressions,
                }
            )

    summaries = [_comparison_summary(context, run) for run in runs]
    all_completed = all(summary["status"] == "done" for summary in summaries)
    can_rank = all_completed and all_same_dataset and all_same_evaluation_set
    ranked = sorted(
        (summary for summary in summaries if summary["avg_score"] is not None),
        key=lambda summary: summary["avg_score"],
        reverse=True,
    ) if can_rank else []
    regressions.sort(key=lambda item: item["score_delta"])
    notes = []
    if not all_completed:
        notes.append("Có run chưa hoàn tất; chỉ dùng số liệu hiện có và không xếp hạng.")
    if not all_same_dataset:
        notes.append("Các run dùng Dataset khác nhau; không so sánh hoặc ghép sample giữa chúng.")
    if not all_same_evaluation_set:
        notes.append("Các run dùng Evaluation Set khác nhau; không xếp hạng điểm tổng.")
    return {
        "baseline_run_id": baseline_summary["id"],
        "runs": summaries,
        "comparisons": comparisons,
        "regressions": regressions[: args.regression_limit],
        "regression_count": len(regressions),
        "comparability": {
            "all_completed": all_completed,
            "same_dataset_for_all": all_same_dataset,
            "same_evaluation_set_for_all": all_same_evaluation_set,
            "ranking_available": can_rank,
        },
        "best_completed_run_id": ranked[0]["id"] if ranked else None,
        "notes": notes,
    }


def _completed_run(context: ToolContext, run_id: str) -> dict[str, Any]:
    run = offline_eval_repo.find_detail(context.project_slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    if run.get("status") != "done":
        raise HTTPException(status_code=409, detail="Chỉ tạo insight cho run đã hoàn tất")
    return run


def _failed_rows(run: dict[str, Any]) -> list[dict[str, Any]]:
    failures = []
    for row in run.get("results") or []:
        scores = row.get("criteria_scores") or {}
        if row.get("score") is None or row.get("verdict") in {"fail", "error"}:
            failures.append(row)
        elif any(_is_failed_score(value) for value in scores.values()):
            failures.append(row)
    return failures


def _is_failed_score(value: Any) -> bool:
    if value is None:
        return True
    try:
        return float(value) < 0.75
    except (TypeError, ValueError):
        return True


def insights_proposal(context: ToolContext, args: RunIdInput) -> dict[str, Any]:
    run = _completed_run(context, args.run_id)
    if run.get("insight_summary"):
        raise HTTPException(status_code=422, detail="Run đã có cached insight; hãy dùng get_run_insights")
    failures = _failed_rows(run)
    if not failures:
        raise HTTPException(status_code=422, detail="Run không có failure để tổng hợp insight")
    approximate_calls = math.ceil(len(failures) / 20) + 1
    return {
        "title": f"Sinh insight cho run '{run.get('name') or args.run_id}'",
        "description": f"Tổng hợp reasoning của {len(failures)} failed rows thành các nguyên nhân và đề xuất.",
        "impact": "Gọi model theo map-reduce và lưu kết quả vào cache của run.",
        "confirm_label": "Sinh insight",
        "estimated_rows": len(failures),
        "estimated_model_calls": approximate_calls,
        "resource": {"type": "run", "id": args.run_id},
    }


def insights_action(context: ToolContext, args: RunIdInput) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    _completed_run(context, args.run_id)
    insight = run_eval_service.run_insights(context.project_slug, args.run_id)
    return {
        "operation": "generate_offline_run_insights",
        "run_id": args.run_id,
        "has_failures": bool(insight.get("has_failures")),
        "failed_trace_count": insight.get("failed_trace_count"),
        "finding_count": len(insight.get("findings") or []),
        "route": f"/projects/{context.project_slug}/runs/{args.run_id}",
    }


def _deletable_run(context: ToolContext, run_id: str) -> dict[str, Any]:
    run = offline_eval_repo.find_detail(context.project_slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    if run.get("status") in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="Không thể xóa run queued/running")
    return run


def delete_run_proposal(context: ToolContext, args: RunIdInput) -> dict[str, Any]:
    run = _deletable_run(context, args.run_id)
    return {
        "title": f"Xóa vĩnh viễn run '{run.get('name') or args.run_id}'",
        "description": f"Xóa metadata, {len(run.get('results') or [])} row results và cached insight của run.",
        "impact": "Không thể hoàn tác; Dataset và Evaluation Set không bị xóa.",
        "warnings": ["Báo cáo và đường dẫn lịch sử của run này sẽ không còn dùng được."],
        "confirm_label": "Xóa run",
        "resource": {"type": "run", "id": args.run_id},
    }


def delete_run_action(context: ToolContext, args: RunIdInput) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    run = _deletable_run(context, args.run_id)
    result = run_eval_service.delete_run(context.project_slug, args.run_id)
    return {
        "operation": "delete_offline_run",
        "run_id": args.run_id,
        "name": run.get("name"),
        "deleted": bool(result.get("ok")),
        "route": f"/projects/{context.project_slug}/runs",
    }


for _spec in (
    ToolSpec(
        "list_offline_runs",
        "List recent Offline Evaluation runs in the current project with status, progress and score.",
        ListRunsInput,
        list_offline_runs,
        "Đọc danh sách Offline Runs",
    ),
    ToolSpec(
        "list_offline_run_datasets",
        "List datasets available for Offline Evaluation with canonical code, columns and row count.",
        EmptyInput,
        list_offline_run_datasets,
        "Đọc dataset có thể chạy eval",
    ),
    ToolSpec(
        "list_available_judge_models",
        "List sanitized LLM models usable as Offline Evaluation judges. Never returns credentials or base URLs.",
        EmptyInput,
        list_available_judge_models,
        "Đọc judge models",
    ),
    ToolSpec(
        "recommend_offline_run_mapping",
        "Recommend exact dataset column mappings for an Offline Run and report ambiguities or unresolved Evaluation Set requirements. dataset_code and evaluation_set_id may also be exact names.",
        RunResourceInput,
        recommend_offline_run_mapping,
        "Đề xuất mapping Offline Run",
    ),
    ToolSpec(
        "inspect_offline_run_readiness",
        "Validate an exact Offline Run configuration before proposing execution: resources, mapping, evaluator fields, rows and judge model.",
        InspectRunReadinessInput,
        inspect_offline_run_readiness,
        "Kiểm tra cấu hình Offline Run",
    ),
    ToolSpec(
        "compare_offline_runs",
        "Compare 2-10 Offline Evaluation runs. The first run is the baseline. Returns score and metric deltas, matched-row regressions, and only ranks runs when all completed runs use the same Dataset and Evaluation Set.",
        CompareOfflineRunsInput,
        compare_offline_runs,
        "So sánh Offline Runs",
    ),
    ToolSpec(
        "start_offline_run",
        "Propose starting a new Offline Evaluation run from an existing Dataset, optional Evaluation Set, exact mapping and judge model. Read mapping recommendation and readiness first.",
        StartOfflineRunInput,
        start_run_action,
        "Chuẩn bị bắt đầu Offline Run",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=start_run_proposal,
    ),
    ToolSpec(
        "generate_offline_run_insights",
        "Propose generating and caching model-based failure insights for one completed Offline Run.",
        RunIdInput,
        insights_action,
        "Chuẩn bị sinh insight Offline Run",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=insights_proposal,
    ),
    ToolSpec(
        "delete_offline_run",
        "Propose permanently deleting a completed or failed Offline Run and all of its results. Never delete a queued/running run.",
        RunIdInput,
        delete_run_action,
        "Chuẩn bị xóa Offline Run",
        permission="destructive",
        requires_approval=True,
        minimum_role="Admin",
        proposal_builder=delete_run_proposal,
    ),
):
    register(_spec)
