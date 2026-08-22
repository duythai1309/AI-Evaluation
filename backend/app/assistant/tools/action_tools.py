"""Action tools: luôn cần proposal + approval trước khi thực thi."""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field

from ...builders import eval_target, golden, wizard
from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import connector as connector_repo
from ...repositories import offline_eval as offline_eval_repo
from ...services.run_eval.handlers import retry_failed_run
from .registry import ToolContext, ToolSpec, register


class RetryFailedRunInput(BaseModel):
    run_id: str = Field(min_length=1, max_length=160)


class GenerateOutputsInput(BaseModel):
    mode: str = Field(default="missing", pattern="^(missing|all)$")


class RegenerateInputsInput(BaseModel):
    pass


def _failed_count(context: ToolContext, run_id: str) -> tuple[dict[str, Any], int]:
    run = offline_eval_repo.find_detail(context.project_slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    if run.get("status") not in ("done", "failed"):
        raise HTTPException(
            status_code=409,
            detail=f"Run đang ở trạng thái '{run.get('status')}' và chưa thể retry",
        )
    failed = sum(
        1
        for row in (run.get("results") or [])
        if any(value is None for value in (row.get("criteria_scores") or {}).values())
    )
    if failed == 0:
        raise HTTPException(
            status_code=422, detail="Run này không có sample lỗi để chạy lại"
        )
    return run, failed


def retry_proposal(context: ToolContext, args: RetryFailedRunInput) -> dict[str, Any]:
    run, failed = _failed_count(context, args.run_id)
    return {
        "title": f"Chạy lại {failed} sample lỗi",
        "description": (
            f"Retry các sample có evaluator score null trong run "
            f"'{run.get('name') or args.run_id}'."
        ),
        "impact": (
            f"Sẽ tạo lại kết quả cho {failed} sample bằng model judge đang bật; "
            "có thể phát sinh chi phí model."
        ),
        "confirm_label": "Chạy lại",
        "resource": {"type": "run", "id": args.run_id},
        "estimated_rows": failed,
    }


def retry_action(context: ToolContext, args: RetryFailedRunInput) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    # Service kiểm tra lại project, trạng thái run, failed rows và model ngay lúc chạy.
    return retry_failed_run(context.project_slug, args.run_id)


def _output_draft(context: ToolContext) -> dict[str, Any]:
    raw = (context.action_context or {}).get("data_builder")
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=409,
            detail="Data Builder draft chưa được đồng bộ; hãy mở Data Builder rồi hỏi lại",
        )
    evaluators = raw.get("evaluators")
    connector_id = raw.get("connector_id")
    items = raw.get("items")
    if not isinstance(evaluators, list) or not evaluators:
        raise HTTPException(status_code=422, detail="Chưa chọn evaluator trong Data Builder")
    if not isinstance(connector_id, str) or not connector_id.strip():
        raise HTTPException(status_code=422, detail="Chưa chọn connector sinh output")
    connector = connector_repo.find_one(context.project_slug, connector_id.strip())
    if connector is None:
        raise HTTPException(status_code=404, detail="Connector đã chọn không tồn tại trong project")
    if not connector.get("endpoint"):
        raise HTTPException(status_code=422, detail="Connector đã chọn chưa có endpoint")
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=422, detail="Data Builder chưa có input để sinh output")
    item_count = int(raw.get("item_count") or len(items))
    if item_count != len(items):
        raise HTTPException(
            status_code=422,
            detail=(
                f"Draft có {item_count} items, vượt giới hạn Evalain 500 items; "
                "hãy sinh output trực tiếp trên Data Builder"
            ),
        )
    if len(items) > 500 or any(not isinstance(item, dict) for item in items):
        raise HTTPException(status_code=422, detail="Data Builder draft không hợp lệ hoặc quá 500 items")

    target = eval_target.merge(
        eval_target.find_many(context.project_slug, [str(code) for code in evaluators])
    )
    fields = wizard._output_fields(target)
    if not fields:
        raise HTTPException(status_code=422, detail="Evaluator đã chọn không có output field")
    return {
        "evaluators": [str(code) for code in evaluators],
        "connector_id": connector_id.strip(),
        "items": items,
        "output_field": fields[0]["field"],
    }


def output_execution_context(
    context: ToolContext, args: GenerateOutputsInput
) -> dict[str, Any]:
    return {"data_builder": {**_output_draft(context), "mode": args.mode}}


def output_proposal(
    context: ToolContext, args: GenerateOutputsInput
) -> dict[str, Any]:
    draft = _output_draft(context)
    output_field = draft["output_field"]
    targets = (
        draft["items"]
        if args.mode == "all"
        else [item for item in draft["items"] if item.get(output_field) in (None, "", [], {})]
    )
    if not targets:
        raise HTTPException(status_code=422, detail="Không còn item thiếu output")
    overwrite = args.mode == "all"
    return {
        "title": (
            f"Sinh lại output cho {len(targets)} items"
            if overwrite
            else f"Sinh output còn thiếu cho {len(targets)} items"
        ),
        "description": (
            f"Gọi connector đã chọn một lần cho mỗi item và điền field '{output_field}'."
        ),
        "impact": (
            "Output hiện có sẽ bị ghi đè; các request connector có thể phát sinh chi phí."
            if overwrite
            else "Chỉ item đang thiếu output được gọi; có thể phát sinh chi phí connector."
        ),
        "confirm_label": "Sinh output",
        "estimated_rows": len(targets),
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
    }


def generate_outputs_action(
    context: ToolContext, args: GenerateOutputsInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    draft = _output_draft(context)
    mode = str(draft.get("mode") or args.mode)
    output_field = draft["output_field"]
    all_items = draft["items"]
    target_items = (
        all_items
        if mode == "all"
        else [item for item in all_items if item.get(output_field) in (None, "", [], {})]
    )
    if not target_items:
        raise HTTPException(status_code=422, detail="Không còn item thiếu output")
    generated = wizard.run_connector_outputs(
        context.project_slug,
        draft["evaluators"],
        draft["connector_id"],
        target_items,
    )
    by_id = {
        str(item.get("id")): item
        for item in (generated.get("items") or [])
        if item.get("id") is not None
    }
    updated_items = [by_id.get(str(item.get("id")), item) for item in all_items]
    return {
        "operation": "generate_outputs",
        "mode": mode,
        "output_field": generated.get("output_field") or output_field,
        "updates": [
            {
                "id": item.get("id"),
                "field": generated.get("output_field") or output_field,
                "value": item.get(generated.get("output_field") or output_field),
            }
            for item in updated_items
            if str(item.get("id")) in by_id
        ],
        "errors": generated.get("errors") or [],
        "processed_count": len(target_items),
    }


def _input_draft(context: ToolContext) -> dict[str, Any]:
    raw = (context.action_context or {}).get("data_builder")
    if not isinstance(raw, dict):
        raise HTTPException(
            status_code=409,
            detail="Data Builder draft chưa được đồng bộ; hãy mở Data Builder rồi hỏi lại",
        )
    spec = raw.get("spec")
    wizard_context = raw.get("wizard")
    items = raw.get("items") or []
    if not isinstance(spec, dict) or not isinstance(wizard_context, dict):
        raise HTTPException(
            status_code=422,
            detail="Draft chưa có kế hoạch/chủ đề để sinh lại input",
        )
    total = int(spec.get("total") or 0)
    if total < 1 or total > 500:
        raise HTTPException(status_code=422, detail="Kế hoạch phải có từ 1 đến 500 items")
    evaluators = wizard_context.get("evaluators") or raw.get("evaluators")
    if not isinstance(evaluators, list) or not evaluators:
        raise HTTPException(status_code=422, detail="Chưa chọn evaluator trong Data Builder")
    # Xác thực evaluator thuộc project trước khi tạo proposal/cost estimate.
    found = eval_target.find_many(context.project_slug, [str(code) for code in evaluators])
    if len(found) != len(set(str(code) for code in evaluators)):
        raise HTTPException(status_code=404, detail="Có evaluator không tồn tại trong project")
    item_count = int(raw.get("item_count") or len(items))
    if not isinstance(items, list) or len(items) > 500 or item_count != len(items):
        raise HTTPException(status_code=422, detail="Data Builder draft không hợp lệ")
    return {
        "spec": spec,
        "wizard": wizard_context,
        "evaluators": [str(code) for code in evaluators],
        "model": raw.get("model"),
        "existing_count": len(items),
    }


def input_execution_context(
    context: ToolContext, _args: RegenerateInputsInput
) -> dict[str, Any]:
    return {"data_builder": _input_draft(context)}


def input_proposal(
    context: ToolContext, _args: RegenerateInputsInput
) -> dict[str, Any]:
    draft = _input_draft(context)
    total = int(draft["spec"]["total"])
    existing = int(draft["existing_count"])
    return {
        "title": f"Sinh lại toàn bộ {total} inputs",
        "description": (
            f"Thay thế {existing} inputs hiện tại bằng bộ mới theo đúng kế hoạch/chủ đề đang chọn."
        ),
        "impact": (
            f"Có thể cần nhiều lượt gọi model để sinh {total} inputs. "
            "Inputs hiện tại trong browser draft sẽ chỉ bị thay khi job hoàn thành thành công."
        ),
        "confirm_label": "Sinh lại input",
        "estimated_rows": total,
        "resource": {"type": "data_builder_draft", "id": context.project_slug},
    }


def _input_text(item: dict[str, Any]) -> str:
    if isinstance(item.get("question"), str):
        return item["question"]
    if isinstance(item.get("task"), str):
        return item["task"]
    if isinstance(item.get("conversation"), list):
        return " ".join(
            str(turn.get("content") or "")
            for turn in item["conversation"]
            if isinstance(turn, dict)
        )
    return ""


def regenerate_inputs_action(
    context: ToolContext, _args: RegenerateInputsInput
) -> dict[str, Any]:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    draft = _input_draft(context)
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    for _round in range(40):
        plan = golden.plan_next(draft["spec"], items)
        if plan.get("done") or not plan.get("next"):
            break
        generated = wizard.generate_inputs(
            context.project_slug,
            draft["evaluators"],
            draft["wizard"],
            plan["next"],
            [_input_text(item) for item in items],
            draft.get("model"),
        )
        added = generated.get("added") or []
        warnings.extend(str(value) for value in (generated.get("warnings") or []))
        if not added:
            break
        items.extend(item for item in added if isinstance(item, dict))
    final = golden.plan_next(draft["spec"], items)
    if not items:
        raise HTTPException(status_code=502, detail="Model không sinh được input nào")
    return {
        "operation": "regenerate_inputs",
        "items": items,
        "audit": final.get("audit"),
        "warnings": warnings[:50],
        "generated_count": len(items),
        "target_count": int(draft["spec"]["total"]),
        "complete": bool(final.get("done")),
    }


register(
    ToolSpec(
        name="retry_failed_run_samples",
        description=(
            "Propose retrying only evaluator-error samples (null criteria scores) "
            "in an offline run. This action costs model calls and requires approval."
        ),
        input_model=RetryFailedRunInput,
        handler=retry_action,
        label="Chuẩn bị chạy lại sample lỗi",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=retry_proposal,
    )
)

register(
    ToolSpec(
        name="regenerate_dataset_inputs",
        description=(
            "Propose replacing all current Data Builder inputs with a newly generated "
            "set following the current plan, topics and documents. Requires approval "
            "and may use multiple model calls."
        ),
        input_model=RegenerateInputsInput,
        handler=regenerate_inputs_action,
        label="Chuẩn bị sinh lại input",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=input_proposal,
        execution_context_builder=input_execution_context,
    )
)

register(
    ToolSpec(
        name="generate_dataset_outputs",
        description=(
            "Propose calling the selected Data Builder connector to fill missing outputs, "
            "or regenerate all outputs when mode='all'. Requires approval and costs calls."
        ),
        input_model=GenerateOutputsInput,
        handler=generate_outputs_action,
        label="Chuẩn bị sinh output",
        permission="model_cost",
        requires_approval=True,
        minimum_role="Editor",
        proposal_builder=output_proposal,
        execution_context_builder=output_execution_context,
    )
)
