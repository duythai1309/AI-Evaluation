"""Đọc và validate bản nháp Data Builder do browser đồng bộ có giới hạn."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from ...builders import eval_target, golden, wizard
from ...repositories import connector as connector_repo
from .registry import ToolContext, ToolSpec, register


class EmptyInput(BaseModel):
    pass


def _draft(context: ToolContext) -> dict[str, Any]:
    app_context = context.app_context or {}
    draft = (app_context.get("ui_state") or {}).get("data_builder")
    if not isinstance(draft, dict):
        return {
            "available": False,
            "reason": "Project này chưa có Data Builder draft trong browser storage.",
        }
    return {"available": True, "source": "browser_draft", **draft}


def _full_draft(context: ToolContext) -> dict[str, Any]:
    raw = (context.action_context or {}).get("data_builder")
    if not isinstance(raw, dict):
        return {
            "available": False,
            "reason": "Project này chưa có Data Builder action snapshot trong browser storage.",
        }
    return {"available": True, "source": "server_snapshot_of_browser_draft", **raw}


def _selected_targets(
    context: ToolContext, raw: dict[str, Any]
) -> tuple[list[str], list[dict[str, Any]], dict[str, Any] | None]:
    codes = [str(code) for code in (raw.get("evaluators") or []) if str(code).strip()]
    targets = eval_target.find_many(context.project_slug, codes)
    return codes, targets, eval_target.merge(targets)


def _snapshot_is_truncated(raw: dict[str, Any]) -> bool:
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    try:
        return int(raw.get("item_count") or len(items)) != len(items)
    except (TypeError, ValueError):
        return True


def _has_value(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (list, dict)):
        return bool(value)
    return bool(str(value).strip()) if value is not None else False


def _bounded_value(value: Any, limit: int = 500) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        text = str(value) if isinstance(value, str) else value
        return text[:limit] if isinstance(text, str) else text
    text = json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + "…"


_INPUT_PHASE_FIELDS = {
    "question", "task", "conversation", "contexts", "scope_spec", "tone_spec"
}
_ORGANISATIONAL_FIELDS = {"id", "tags", "must_pass"}


def list_data_builder_evaluators(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    rows = eval_target.data_builder_catalog(context.project_slug)
    return {
        "count": len(rows),
        "items": [
            {
                "code": row.get("code"),
                "name": row.get("name"),
                "description": row.get("description"),
                "kind": row.get("kind"),
                "status": row.get("status"),
                "version": row.get("version"),
                "ready": bool(row.get("ready")),
                "key_field": eval_target.key_field(row),
                "required_fields": eval_target.required_fields(row),
                "output_fields": wizard._output_fields(row),
            }
            for row in rows
        ],
        "combination_rule": (
            "Chỉ kết hợp evaluator cùng key_field và không evaluator nào yêu cầu "
            "ground-truth/output có cấu trúc bắt buộc."
        ),
    }


def list_data_builder_connectors(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    rows = connector_repo.find_all(context.project_slug)
    return {
        "count": len(rows),
        "items": [
            {
                "id": row.get("id"),
                "name": row.get("name"),
                "method": row.get("method"),
                "status": row.get("status"),
                "has_endpoint": bool(row.get("endpoint")),
                "output_path_configured": bool(row.get("output_path")),
                "last_test": row.get("last_test"),
                "last_test_at": row.get("last_test_at"),
            }
            for row in rows
        ],
        "security_note": "Không trả endpoint, headers, auth config hoặc credential.",
    }


def validate_data_builder_draft(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    raw = _full_draft(context)
    if not raw.get("available"):
        return raw
    codes, targets, target = _selected_targets(context, raw)
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    snapshot_truncated = _snapshot_is_truncated(raw)
    if snapshot_truncated:
        errors.append(
            {
                "code": "assistant_snapshot_truncated",
                "item_count": raw.get("item_count"),
                "sampled_item_count": len(raw.get("items") or []),
            }
        )
    if not codes:
        errors.append({"code": "missing_evaluator", "step": "evaluator"})
    missing_codes = [code for code in codes if code not in {row.get("code") for row in targets}]
    if missing_codes:
        errors.append({"code": "unknown_evaluator", "evaluators": missing_codes})
    not_ready = [row.get("code") for row in targets if not row.get("ready")]
    if not_ready:
        errors.append({"code": "evaluator_missing_rubrics", "evaluators": not_ready})
    if len(targets) > 1:
        key_fields = {eval_target.key_field(row) for row in targets}
        required_outputs = [
            row.get("code")
            for row in targets
            if any(
                field.get("required")
                and field.get("field") not in _INPUT_PHASE_FIELDS | _ORGANISATIONAL_FIELDS
                for field in (row.get("item_fields") or [])
            )
        ]
        if len(key_fields) > 1 or required_outputs:
            errors.append(
                {
                    "code": "incompatible_evaluator_combination",
                    "key_fields": sorted(key_fields),
                    "evaluators_requiring_structured_output": required_outputs,
                }
            )

    root_topic = str(raw.get("root_topic") or "").strip()
    if not root_topic:
        errors.append({"code": "missing_root_topic", "step": "context"})
    required_fields = eval_target.required_fields(target) if target else []
    wizard_context = raw.get("wizard") if isinstance(raw.get("wizard"), dict) else {}
    if "contexts" in required_fields and not (wizard_context.get("docs") or []):
        errors.append({"code": "missing_reference_document", "field": "contexts"})
    if "tone_spec" in required_fields and not str(raw.get("tone_spec") or "").strip():
        errors.append({"code": "missing_context_field", "field": "tone_spec"})
    if "scope_spec" in required_fields and not str(raw.get("scope_spec") or "").strip():
        errors.append({"code": "missing_context_field", "field": "scope_spec"})

    spec = raw.get("spec")
    plan = None
    if not isinstance(spec, dict):
        errors.append({"code": "missing_topic_plan", "step": "topics"})
    elif not snapshot_truncated:
        try:
            plan = golden.plan_next(spec, raw.get("items") or [])
        except HTTPException as exc:
            errors.append({"code": "invalid_topic_plan", "detail": str(exc.detail)})

    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    required_missing = {
        field: sum(1 for item in items if not _has_value((item or {}).get(field)))
        for field in required_fields
    }
    required_missing = {field: count for field, count in required_missing.items() if count}
    output_fields = wizard._output_fields(target)
    missing_outputs = sum(
        1
        for item in items
        if any(not _has_value(item.get(field["field"])) for field in output_fields)
    )
    connector_id = str(raw.get("connector_id") or "").strip()
    connector_ready = False
    if connector_id:
        connector = connector_repo.find_one(context.project_slug, connector_id)
        connector_ready = bool(connector and connector.get("endpoint"))
        if not connector_ready:
            errors.append({"code": "invalid_output_connector", "connector_id": connector_id})
    elif output_fields and items:
        warnings.append({"code": "missing_output_connector", "step": "outputs"})

    audit = (plan or {}).get("audit") or {}
    return {
        "available": True,
        "step": raw.get("step"),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "selected_evaluators": codes,
        "required_fields": required_fields,
        "item_count": raw.get("item_count") or len(items),
        "sampled_item_count": len(items),
        "missing_required_by_field": required_missing,
        "missing_output_count": missing_outputs,
        "plan_complete": bool((plan or {}).get("done")),
        "audit_ok": audit.get("ok"),
        "readiness": {
            "can_suggest_topics": bool(
                codes and root_topic and not missing_codes and not items
            ),
            "can_generate_inputs": bool(target and root_topic and plan and not snapshot_truncated),
            "can_generate_outputs": bool(
                items and output_fields and connector_ready and not snapshot_truncated
            ),
            "can_save_dataset": bool(
                target and items and not required_missing and not snapshot_truncated
            ),
        },
    }


def inspect_data_builder_plan(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    raw = _full_draft(context)
    if not raw.get("available"):
        return raw
    if _snapshot_is_truncated(raw):
        return {
            "available": False,
            "reason": "Draft vượt giới hạn Evalain 500 items nên không thể audit toàn bộ plan.",
            "item_count": raw.get("item_count"),
        }
    spec = raw.get("spec")
    if not isinstance(spec, dict):
        return {"available": False, "reason": "Draft chưa có topic plan hợp lệ."}
    result = golden.plan_next(spec, raw.get("items") or [])
    return {
        "available": True,
        "done": result.get("done"),
        "spec": result.get("spec"),
        "next_batch": result.get("next") or [],
        "remaining_batch_count": len(result.get("batches") or []),
        "audit": result.get("audit") or {},
    }


def inspect_generated_outputs(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    raw = _full_draft(context)
    if not raw.get("available"):
        return raw
    if _snapshot_is_truncated(raw):
        return {
            "available": False,
            "reason": "Draft vượt giới hạn Evalain 500 items nên không thể kết luận độ phủ output.",
            "item_count": raw.get("item_count"),
        }
    _codes, _targets, target = _selected_targets(context, raw)
    fields = wizard._output_fields(target)
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    field_names = [field.get("field") for field in fields if field.get("field")]
    missing = {
        field: sum(1 for item in items if not _has_value((item or {}).get(field)))
        for field in field_names
    }
    return {
        "available": True,
        "item_count": len(items),
        "output_fields": fields,
        "missing_by_field": missing,
        "complete_count": sum(
            1
            for item in items
            if field_names and all(_has_value((item or {}).get(field)) for field in field_names)
        ),
        "sample_outputs": [
            {
                "id": item.get("id"),
                **{field: _bounded_value(item.get(field)) for field in field_names},
            }
            for item in items[:5]
            if isinstance(item, dict)
        ],
        "sampling_note": "Tối đa 5 output previews; giá trị dài được cắt ở 500 ký tự.",
    }


def inspect_data_builder_state(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    draft = _draft(context)
    if not draft.get("available"):
        return draft
    return {
        key: draft.get(key)
        for key in (
            "available",
            "source",
            "step",
            "evaluators",
            "root_topic",
            "purpose",
            "target_total",
            "selected_topic_count",
            "generated_count",
            "fields",
            "missing_by_field",
            "exact_duplicate_input_count",
        )
    }


def inspect_generated_inputs(
    context: ToolContext, _args: EmptyInput
) -> dict[str, Any]:
    draft = _draft(context)
    if not draft.get("available"):
        return draft
    return {
        "available": True,
        "source": "browser_draft_bounded_sample",
        "generated_count": draft.get("generated_count", 0),
        "missing_by_field": draft.get("missing_by_field") or {},
        "exact_duplicate_input_count": draft.get("exact_duplicate_input_count", 0),
        "sample_inputs": (draft.get("sample_inputs") or [])[:5],
        "sampling_note": "Tối đa 5 input preview, mỗi input tối đa 300 ký tự.",
    }


for _spec in (
    ToolSpec(
        name="list_data_builder_evaluators",
        description=(
            "List evaluator options available to Data Builder with item shape, "
            "required fields, readiness and safe combination constraints."
        ),
        input_model=EmptyInput,
        handler=list_data_builder_evaluators,
        label="Đọc evaluator cho Data Builder",
    ),
    ToolSpec(
        name="inspect_data_builder_state",
        description=(
            "Read the current Data Builder browser draft summary: step, evaluators, "
            "target, generated count, fields, missing values and duplicate count."
        ),
        input_model=EmptyInput,
        handler=inspect_data_builder_state,
        label="Đọc trạng thái Data Builder",
    ),
    ToolSpec(
        name="list_data_builder_connectors",
        description=(
            "List connectors selectable for Data Builder outputs with readiness and "
            "last-test metadata, excluding endpoint, headers and credentials."
        ),
        input_model=EmptyInput,
        handler=list_data_builder_connectors,
        label="Đọc connector cho Data Builder",
    ),
    ToolSpec(
        name="inspect_generated_inputs",
        description=(
            "Inspect a bounded preview and quality summary of inputs currently generated "
            "in the Data Builder browser draft."
        ),
        input_model=EmptyInput,
        handler=inspect_generated_inputs,
        label="Kiểm tra input đã sinh",
    ),
    ToolSpec(
        name="validate_data_builder_draft",
        description=(
            "Validate the current Data Builder draft end to end: evaluator compatibility, "
            "required context, topic plan, required item fields, connector and readiness."
        ),
        input_model=EmptyInput,
        handler=validate_data_builder_draft,
        label="Kiểm tra cấu hình Data Builder",
    ),
    ToolSpec(
        name="inspect_data_builder_plan",
        description=(
            "Read the normalized generation plan, next missing batch and acceptance audit "
            "for the current Data Builder draft without calling a model."
        ),
        input_model=EmptyInput,
        handler=inspect_data_builder_plan,
        label="Đọc kế hoạch Data Builder",
    ),
    ToolSpec(
        name="inspect_generated_outputs",
        description=(
            "Inspect output fields, missing coverage and a bounded preview of outputs in "
            "the current Data Builder browser draft."
        ),
        input_model=EmptyInput,
        handler=inspect_generated_outputs,
        label="Kiểm tra output đã sinh",
    ),
):
    register(_spec)
