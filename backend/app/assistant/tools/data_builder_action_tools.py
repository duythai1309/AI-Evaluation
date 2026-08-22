"""Approval actions khép kín user journey của Data Builder browser draft."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...builders import eval_target, wizard
from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import connector as connector_repo
from ...schemas.dataset import DatasetImport
from ...services import runs as runs_service
from .registry import ToolContext, ToolSpec, register


class UpdateDataBuilderDraftInput(BaseModel):
    evaluator_codes: list[str] | None = Field(default=None, max_length=20)
    app_description: str | None = Field(default=None, max_length=2_000)
    root_topic: str | None = Field(default=None, max_length=1_000)
    purpose: Literal["quality", "stress"] | None = None
    target_total: int | None = Field(default=None, ge=1, le=1_000)
    tone_spec: str | None = Field(default=None, max_length=2_000)
    scope_spec: str | None = Field(default=None, max_length=4_000)
    dataset_name: str | None = Field(default=None, max_length=160)
    connector_id: str | None = Field(default=None, max_length=160)


class SuggestDataBuilderTopicsInput(BaseModel):
    replace: bool = False


class ClearDataBuilderItemsInput(BaseModel):
    pass


class SaveDataBuilderDatasetInput(BaseModel):
    dataset_name: str | None = Field(default=None, max_length=160)


class PatchDataBuilderItemInput(BaseModel):
    item_id: str = Field(min_length=1, max_length=160)
    field: str = Field(min_length=1, max_length=120)
    # Kiểu bắt buộc phụ thuộc `field`, không cố định — gọi list_data_builder_evaluators
    # trước để đọc item_fields[].type đúng cho evaluator đang chọn (ví dụ "boolean",
    # "list[string]", "list[{role, content}]"). Gửi sai kiểu (vd chuỗi thay vì list)
    # từng bị chấp nhận ÂM THẦM — không báo lỗi, chỉ ghi đè draft bằng dữ liệu sai
    # hình dạng — nay được kiểm ở patch_item_proposal theo đúng type đó.
    value: Any = Field(
        description=(
            "Type must match this field's `type` in list_data_builder_evaluators' "
            "item_fields (e.g. boolean, string, list[string], list[{role, content}], "
            "list[{name, args}], {topic, difficulty, type}) — not free-form."
        ),
    )


class RemoveDataBuilderItemInput(BaseModel):
    item_id: str = Field(min_length=1, max_length=160)


_INPUT_PHASE_FIELDS = {
    "question", "task", "conversation", "contexts", "scope_spec", "tone_spec"
}
_ORGANISATIONAL_FIELDS = {"id", "tags", "must_pass"}


def _snapshot(context: ToolContext) -> dict[str, Any]:
    raw = (context.action_context or {}).get("data_builder")
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=409,
            detail="Project này chưa có Data Builder draft được đồng bộ từ browser",
        )
    items = raw.get("items") or []
    item_count = int(raw.get("item_count") or len(items))
    if not isinstance(items, list) or len(items) > 500 or any(
        not isinstance(item, dict) for item in items
    ):
        raise HTTPException(
            status_code=422,
            detail="Data Builder draft không hợp lệ hoặc vượt giới hạn Evalain 500 items",
        )
    if item_count != len(items):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Draft có {item_count} items, vượt giới hạn Evalain 500 items; "
                "hãy thao tác trực tiếp trên Data Builder"
            ),
        )
    return {**raw, "items": items}


def _targets(
    context: ToolContext, identifiers: list[str]
) -> tuple[list[str], list[dict[str, Any]], dict[str, Any] | None]:
    requested = [str(value).strip() for value in identifiers if str(value).strip()]
    catalog = eval_target.catalog(context.project_slug)
    index: dict[str, dict[str, Any]] = {}
    for row in catalog:
        for key in (row.get("code"), row.get("name")):
            if key:
                index.setdefault(str(key).casefold(), row)
    rows: list[dict[str, Any]] = []
    unknown: list[str] = []
    seen: set[str] = set()
    for value in requested:
        row = index.get(value.casefold())
        if row is None:
            unknown.append(value)
            continue
        code = str(row.get("code") or row.get("name"))
        if code.casefold() not in seen:
            seen.add(code.casefold())
            rows.append(row)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail="Evaluator không tồn tại trong project: " + ", ".join(unknown),
        )
    not_ready = [str(row.get("name") or row.get("code")) for row in rows if not row.get("ready")]
    if not_ready:
        raise HTTPException(
            status_code=422,
            detail="Evaluator chưa có Rubrics hợp lệ: " + ", ".join(not_ready),
        )
    if len(rows) > 1:
        key_fields = {eval_target.key_field(row) for row in rows}
        structured = [
            str(row.get("name") or row.get("code"))
            for row in rows
            if any(
                field.get("required")
                and field.get("field") not in _INPUT_PHASE_FIELDS | _ORGANISATIONAL_FIELDS
                for field in (row.get("item_fields") or [])
            )
        ]
        if len(key_fields) > 1 or structured:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Không thể kết hợp evaluator khác khuôn input hoặc cần "
                    "ground-truth/output có cấu trúc bắt buộc"
                ),
            )
    codes = [str(row.get("code") or row.get("name")) for row in rows]
    return codes, rows, eval_target.merge(rows)


def _draft_patch(
    context: ToolContext, args: UpdateDataBuilderDraftInput
) -> dict[str, Any]:
    raw = _snapshot(context)
    patch: dict[str, Any] = {}
    if args.evaluator_codes is not None:
        if not args.evaluator_codes:
            raise HTTPException(status_code=422, detail="Chọn ít nhất một evaluator")
        codes, _rows, _target = _targets(context, args.evaluator_codes)
        patch["evaluators"] = codes
    mapping = {
        "appDescription": args.app_description,
        "rootTopic": args.root_topic,
        "purpose": args.purpose,
        "targetTotal": args.target_total,
        "toneSpec": args.tone_spec,
        "scopeSpec": args.scope_spec,
        "dsName": args.dataset_name,
        "connectorId": args.connector_id,
    }
    patch.update({key: value for key, value in mapping.items() if value is not None})
    if "connectorId" in patch:
        connector = connector_repo.find_one(context.project_slug, str(patch["connectorId"]))
        if connector is None:
            raise HTTPException(status_code=422, detail="Connector không tồn tại trong project")
        if not connector.get("endpoint"):
            raise HTTPException(status_code=422, detail="Connector chưa có endpoint")
    if not patch:
        raise HTTPException(status_code=422, detail="Không có field Data Builder nào cần cập nhật")
    defining = {
        "evaluators", "appDescription", "rootTopic", "purpose", "targetTotal",
        "toneSpec", "scopeSpec",
    }
    if raw["items"] and defining & patch.keys():
        raise HTTPException(
            status_code=409,
            detail=(
                "Draft đã có inputs; hãy xóa các mục đã sinh trước khi đổi evaluator, "
                "bối cảnh, mục đích hoặc quy mô bộ"
            ),
        )
    return {"raw": raw, "patch": patch}


def update_draft_proposal(
    context: ToolContext, args: UpdateDataBuilderDraftInput
) -> dict[str, Any]:
    plan = _draft_patch(context, args)
    return {
        "title": "Cập nhật cấu hình Data Builder",
        "description": "Cập nhật: " + ", ".join(plan["patch"].keys()),
        "impact": "Chỉ thay đổi browser draft của project hiện tại; chưa gọi model hoặc lưu Dataset.",
        "confirm_label": "Cập nhật draft",
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
        "changes": plan["patch"],
    }


def update_draft_execution_context(
    context: ToolContext, _args: UpdateDataBuilderDraftInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def update_draft_action(
    context: ToolContext, args: UpdateDataBuilderDraftInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _draft_patch(context, args)
    return {"operation": "update_data_builder_draft", "patch": plan["patch"]}


def _topic_counts(total: int, purpose: str) -> tuple[int, int]:
    negative = 45 if purpose == "stress" else 15
    failure_rows = round(total * negative / 100)
    content_rows = total - failure_rows
    content = max(3, min(round(content_rows / 10), 15))
    failure = max(1, min(round(failure_rows / 4), 15))
    return content, failure


def _topic_snapshot(context: ToolContext) -> dict[str, Any]:
    raw = _snapshot(context)
    evaluators = raw.get("evaluators") or []
    codes, _rows, _target = _targets(context, evaluators)
    if not codes:
        raise HTTPException(status_code=422, detail="Chưa chọn evaluator trong Data Builder")
    if not str(raw.get("root_topic") or "").strip():
        raise HTTPException(status_code=422, detail="Chưa điền chủ đề tổng")
    if raw["items"]:
        raise HTTPException(
            status_code=409,
            detail="Draft đã có inputs; hãy xóa các mục đã sinh trước khi đổi chủ đề",
        )
    total = int(raw.get("target_total") or 0)
    if total < 1 or total > 1000:
        raise HTTPException(status_code=422, detail="Quy mô bộ phải từ 1 đến 1000 câu")
    wizard_context = raw.get("wizard") if isinstance(raw.get("wizard"), dict) else {}
    return {
        "raw": raw,
        "evaluators": codes,
        "total": total,
        "purpose": str(raw.get("purpose") or "quality"),
        "wizard": {
            **wizard_context,
            "evaluators": codes,
            "app_description": raw.get("app_description") or None,
            "root_topic": raw.get("root_topic") or None,
            "tone_spec": raw.get("tone_spec") or None,
            "scope_spec": raw.get("scope_spec") or None,
        },
    }


def suggest_topics_proposal(
    context: ToolContext, args: SuggestDataBuilderTopicsInput
) -> dict[str, Any]:
    plan = _topic_snapshot(context)
    content, failure = _topic_counts(plan["total"], plan["purpose"])
    existing = len(plan["raw"].get("topics") or [])
    return {
        "title": "Sinh lại toàn bộ chủ đề" if args.replace else "Gợi ý thêm chủ đề",
        "description": (
            f"Xin khoảng {content} mảng nội dung và {failure} kiểu lỗi cho "
            f"bộ {plan['total']} câu."
        ),
        "impact": (
            "Danh sách chủ đề hiện tại sẽ bị thay thế; có thể phát sinh nhiều lượt gọi model."
            if args.replace
            else "Giữ chủ đề hiện tại, chỉ gộp thêm chủ đề mới; có thể phát sinh chi phí model."
        ),
        "warnings": ([f"Sẽ thay thế {existing} topic entries hiện tại."] if args.replace and existing else []),
        "confirm_label": "Sinh chủ đề",
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
    }


def suggest_topics_execution_context(
    context: ToolContext, _args: SuggestDataBuilderTopicsInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def suggest_topics_action(
    context: ToolContext, args: SuggestDataBuilderTopicsInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _topic_snapshot(context)
    content, failure = _topic_counts(plan["total"], plan["purpose"])
    result = wizard.suggest_topics(
        context.project_slug,
        plan["evaluators"],
        {
            **plan["wizard"],
            "content_count": content,
            "failure_count": failure,
        },
        plan["wizard"].get("model") or plan["raw"].get("model"),
    )
    return {
        "operation": "suggest_data_builder_topics",
        "replace": args.replace,
        "content_topics": result.get("content_topics") or [],
        "failure_topics": result.get("failure_topics") or [],
        "warnings": result.get("warnings") or [],
    }


def clear_items_proposal(
    context: ToolContext, _args: ClearDataBuilderItemsInput
) -> dict[str, Any]:
    raw = _snapshot(context)
    count = len(raw["items"])
    if not count:
        raise HTTPException(status_code=422, detail="Data Builder không có item để xóa")
    return {
        "title": f"Xóa {count} item khỏi Data Builder draft",
        "description": "Xóa inputs, outputs và audit hiện tại để có thể cấu hình lại wizard.",
        "impact": "Browser draft bị thay đổi và không thể hoàn tác tự động; Dataset đã lưu trước đó không bị ảnh hưởng.",
        "warnings": ["Toàn bộ dữ liệu chưa lưu trong bảng Data Builder sẽ bị mất."],
        "confirm_label": "Xóa các item",
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
    }


def clear_items_execution_context(
    context: ToolContext, _args: ClearDataBuilderItemsInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def clear_items_action(
    context: ToolContext, _args: ClearDataBuilderItemsInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    raw = _snapshot(context)
    return {"operation": "clear_data_builder_items", "cleared_count": len(raw["items"])}


def _item_plan(
    context: ToolContext, item_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    raw = _snapshot(context)
    item = next(
        (row for row in raw["items"] if str(row.get("id")) == str(item_id)),
        None,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Item không tồn tại trong Data Builder draft")
    _codes, _rows, target = _targets(context, raw.get("evaluators") or [])
    return raw, item, target


def _value_type_error(field_type: str, value: Any) -> str | None:
    """Đối chiếu value với item_fields()[].type (fields.py) — trả lý do lỗi hoặc None
    nếu khớp. Trước khi có hàm này, sai kiểu (vd chuỗi thay cho list) bị chấp nhận
    ÂM THẦM ở patch_item_proposal — không lỗi, chỉ ghi đè draft bằng dữ liệu sai hình
    dạng, phát hiện muộn hơn nhiều lúc sinh output hoặc lưu Dataset."""
    if field_type == "boolean":
        return None if isinstance(value, bool) else "phải là boolean (true/false)"
    if field_type == "string":
        return None if isinstance(value, str) else "phải là chuỗi"
    if field_type == "list[string]":
        if isinstance(value, list) and all(isinstance(v, str) for v in value):
            return None
        return "phải là list các chuỗi"
    if field_type == "list[{role, content}]":
        if isinstance(value, list) and all(
            isinstance(v, dict) and "role" in v and "content" in v for v in value
        ):
            return None
        return "phải là list các object có role và content"
    if field_type == "list[{name, args}]":
        if isinstance(value, list) and all(
            isinstance(v, dict) and "name" in v and "args" in v for v in value
        ):
            return None
        return "phải là list các object có name và args"
    if field_type == "{topic, difficulty, type}":
        return None if isinstance(value, dict) else "phải là object {topic, difficulty, type}"
    return None  # type lạ chưa biết trong fields.py -> không chặn, tránh false positive


def patch_item_proposal(
    context: ToolContext, args: PatchDataBuilderItemInput
) -> dict[str, Any]:
    _raw, item, target = _item_plan(context, args.item_id)
    specs = eval_target.field_specs(target)
    allowed = {
        str(field.get("field")): str(field.get("type") or "")
        for field in specs
        if field.get("field") not in {"id", "tags", "must_pass"}
    }
    if args.field not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Field '{args.field}' không thuộc khuôn item của evaluator đang chọn",
        )
    type_error = _value_type_error(allowed[args.field], args.value)
    if type_error:
        raise HTTPException(
            status_code=422,
            detail=f"Field '{args.field}' {type_error} (nhận kiểu {type(args.value).__name__})",
        )
    if len(str(args.value)) > 10_000:
        raise HTTPException(status_code=422, detail="Giá trị item vượt giới hạn 10.000 ký tự")
    return {
        "title": f"Sửa field '{args.field}' của item {args.item_id}",
        "description": "Cập nhật một field trong browser draft.",
        "impact": "Chỉ thay đổi item chưa lưu; Dataset đã tạo trước đó không bị ảnh hưởng.",
        "confirm_label": "Cập nhật item",
        "resource": {"type": "data_builder_item", "id": args.item_id},
        "change": {"field": args.field, "from": item.get(args.field), "to": args.value},
    }


def patch_item_execution_context(
    context: ToolContext, _args: PatchDataBuilderItemInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def patch_item_action(
    context: ToolContext, args: PatchDataBuilderItemInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    patch_item_proposal(context, args)
    return {
        "operation": "patch_data_builder_item",
        "item_id": args.item_id,
        "patch": {args.field: args.value},
    }


def remove_item_proposal(
    context: ToolContext, args: RemoveDataBuilderItemInput
) -> dict[str, Any]:
    _raw, _item, _target = _item_plan(context, args.item_id)
    return {
        "title": f"Xóa item {args.item_id} khỏi Data Builder draft",
        "description": "Xóa một input cùng output và nhãn đi kèm.",
        "impact": "Item chưa lưu sẽ bị mất; Dataset đã tạo trước đó không bị ảnh hưởng.",
        "warnings": ["Thao tác browser draft này không thể hoàn tác tự động."],
        "confirm_label": "Xóa item",
        "resource": {"type": "data_builder_item", "id": args.item_id},
    }


def remove_item_execution_context(
    context: ToolContext, _args: RemoveDataBuilderItemInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def remove_item_action(
    context: ToolContext, args: RemoveDataBuilderItemInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    _item_plan(context, args.item_id)
    return {"operation": "remove_data_builder_item", "item_id": args.item_id}


def _has_value(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, (list, dict)):
        return bool(value)
    return bool(str(value).strip()) if value is not None else False


def _save_plan(
    context: ToolContext, args: SaveDataBuilderDatasetInput
) -> dict[str, Any]:
    raw = _snapshot(context)
    codes, _rows, target = _targets(context, raw.get("evaluators") or [])
    if not codes or target is None:
        raise HTTPException(status_code=422, detail="Chưa chọn evaluator hợp lệ")
    items = raw["items"]
    if not items:
        raise HTTPException(status_code=422, detail="Data Builder chưa có item để lưu")
    required = eval_target.required_fields(target)
    missing = {
        field: sum(1 for item in items if not _has_value(item.get(field)))
        for field in required
    }
    missing = {field: count for field, count in missing.items() if count}
    if missing:
        detail = ", ".join(f"{field}: {count}" for field, count in missing.items())
        raise HTTPException(
            status_code=422,
            detail="Chưa thể lưu Dataset vì còn thiếu field bắt buộc — " + detail,
        )
    name = str(args.dataset_name or raw.get("dataset_name") or "").strip()
    if not name:
        name = f"Dataset — {target.get('name') or 'Data Builder'}"
    rows = []
    for index, item in enumerate(items):
        row = {
            "id": item.get("id") or f"g{index + 1:03d}",
            **{key: value for key, value in item.items() if key not in {"id", "tags"}},
            "topic": (item.get("tags") or {}).get("topic", ""),
            "difficulty": (item.get("tags") or {}).get("difficulty", ""),
            "type": (item.get("tags") or {}).get("type", ""),
        }
        rows.append(row)
    columns = list(dict.fromkeys(key for row in rows for key in row))
    tags = list(dict.fromkeys(
        str((item.get("tags") or {}).get("topic"))
        for item in items
        if (item.get("tags") or {}).get("topic")
    ))
    return {"raw": raw, "name": name, "rows": rows, "columns": columns, "tags": tags}


def save_dataset_proposal(
    context: ToolContext, args: SaveDataBuilderDatasetInput
) -> dict[str, Any]:
    plan = _save_plan(context, args)
    return {
        "title": f"Lưu Dataset '{plan['name']}'",
        "description": f"Tạo một Draft Dataset gồm {len(plan['rows'])} rows và {len(plan['columns'])} columns.",
        "impact": "Ghi Dataset mới vào project; browser draft hiện tại được giữ nguyên.",
        "confirm_label": "Lưu Dataset",
        "estimated_rows": len(plan["rows"]),
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
    }


def save_dataset_execution_context(
    context: ToolContext, _args: SaveDataBuilderDatasetInput
) -> dict[str, Any]:
    return {"data_builder": _snapshot(context)}


def save_dataset_action(
    context: ToolContext, args: SaveDataBuilderDatasetInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    plan = _save_plan(context, args)
    created = runs_service.import_dataset(
        context.project_slug,
        DatasetImport(
            name=plan["name"],
            tags=plan["tags"],
            columns=plan["columns"],
            rows=plan["rows"],
            source_file="data-builder-assistant",
        ),
    )
    return {
        "operation": "save_data_builder_dataset",
        "dataset_code": created["code"],
        "name": created["name"],
        "row_count": len(plan["rows"]),
        "route": f"/projects/{context.project_slug}/runs/datasets/{created['code']}",
    }


for _spec in (
    ToolSpec(
        "update_data_builder_draft",
        "Propose updating Data Builder evaluator selection, context, purpose, target size or dataset name. Do not use when generated items exist unless only changing dataset_name.",
        UpdateDataBuilderDraftInput,
        update_draft_action,
        "Chuẩn bị cập nhật Data Builder",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=update_draft_proposal,
        execution_context_builder=update_draft_execution_context,
    ),
    ToolSpec(
        "suggest_data_builder_topics",
        "Propose using the configured model and evaluator rubrics to suggest Data Builder content and failure topics. Set replace=true only when the user explicitly asks to regenerate all topics.",
        SuggestDataBuilderTopicsInput,
        suggest_topics_action,
        "Chuẩn bị sinh chủ đề",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=suggest_topics_proposal,
        execution_context_builder=suggest_topics_execution_context,
    ),
    ToolSpec(
        "clear_data_builder_items",
        "Propose clearing all generated input/output items from the Data Builder browser draft so generation-defining configuration can be changed.",
        ClearDataBuilderItemsInput,
        clear_items_action,
        "Chuẩn bị xóa item Data Builder",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=clear_items_proposal,
        execution_context_builder=clear_items_execution_context,
    ),
    ToolSpec(
        "patch_data_builder_item",
        "Propose editing one evaluator-defined field on one generated Data Builder item. Use the exact item ID from inspect tools; never alter id, tags or must_pass.",
        PatchDataBuilderItemInput,
        patch_item_action,
        "Chuẩn bị sửa item Data Builder",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=patch_item_proposal,
        execution_context_builder=patch_item_execution_context,
    ),
    ToolSpec(
        "remove_data_builder_item",
        "Propose removing one generated input/output item from the current Data Builder browser draft by exact item ID.",
        RemoveDataBuilderItemInput,
        remove_item_action,
        "Chuẩn bị xóa một item Data Builder",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=remove_item_proposal,
        execution_context_builder=remove_item_execution_context,
    ),
    ToolSpec(
        "save_data_builder_dataset",
        "Propose saving the current complete Data Builder items as a new Draft Dataset. Validate every evaluator-required field first.",
        SaveDataBuilderDatasetInput,
        save_dataset_action,
        "Chuẩn bị lưu Dataset",
        permission="write",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=save_dataset_proposal,
        execution_context_builder=save_dataset_execution_context,
    ),
):
    register(_spec)
