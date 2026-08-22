"""Tạo Dataset Draft rỗng và commit import staging snapshot của Evalain."""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import dataset as dataset_repo
from ...repositories import dataset_import as import_repo
from ...services import runs as runs_service
from ...schemas.dataset import DatasetImport
from .registry import ToolContext, ToolSpec, register


class EmptyDatasetInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    columns: list[str] = Field(default_factory=list, max_length=100)
    tags: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("columns")
    @classmethod
    def valid_columns(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value]
        if any(not item or len(item) > 160 for item in cleaned) or len(set(cleaned)) != len(cleaned):
            raise ValueError("Columns phải không rỗng, không trùng và dài tối đa 160 ký tự")
        return cleaned


class ImportTokenInput(BaseModel):
    import_token: str = Field(min_length=12, max_length=100, pattern=r"^imp-[a-f0-9]+$")


class CommitImportInput(ImportTokenInput):
    name: str = Field(min_length=1, max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=50)


def _enabled() -> None:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")


def _route(context: ToolContext, code: str | None = None) -> str:
    base = f"/projects/{context.project_slug}/runs/datasets"
    return f"{base}/{code}" if code else base


def _draft(context: ToolContext, token: str, *, include_rows: bool = False) -> dict[str, Any]:
    item = import_repo.get(context.project_slug, context.user_id, token, include_rows=include_rows)
    if item is None:
        raise HTTPException(status_code=404, detail="Import draft không tồn tại, đã hết hạn hoặc không thuộc bạn")
    return item


def _quality(rows: list[dict[str, Any]], columns: list[str]) -> dict[str, Any]:
    total = len(rows)
    missing = {column: sum(row.get(column) in (None, "", [], {}) for row in rows) for column in columns}
    fingerprints = Counter(json.dumps(row, sort_keys=True, ensure_ascii=False, default=str) for row in rows)
    return {
        "row_count": total,
        "coverage": [{"field": column, "missing_count": missing[column], "present_rate": round((total - missing[column]) / total, 4) if total else None} for column in columns],
        "duplicate_group_count": sum(count > 1 for count in fingerprints.values()),
        "duplicate_row_count": sum(count for count in fingerprints.values() if count > 1),
    }


def _role_candidates(columns: list[str]) -> dict[str, list[str]]:
    aliases = {
        "input": {"input", "prompt", "question", "query", "message"},
        "output": {"output", "response", "actual_output", "model_output", "generated_output", "answer_current", "reply", "prediction"},
        "expected": {"expected", "expected_output", "reference", "reference_answer", "answer_reference", "ground_truth", "summary_ref"},
    }
    lower = {column.casefold(): column for column in columns}
    return {role: [lower[name] for name in names if name in lower] for role, names in aliases.items()}


def create_empty_dataset_proposal(_context: ToolContext, args: EmptyDatasetInput) -> dict[str, Any]:
    return {"title": f"Tạo Draft Dataset '{args.name.strip()}'", "description": f"Schema ban đầu: {len(args.columns)} cột, chưa có rows.", "impact": "Dataset ở Draft; có thể thêm row/schema trước khi publish.", "confirm_label": "Tạo Dataset", "resource": {"type": "dataset", "id": "new"}}


def create_empty_dataset_action(context: ToolContext, args: EmptyDatasetInput) -> dict[str, Any]:
    _enabled()
    created = dataset_repo.create_draft(context.project_slug, args.name.strip(), args.tags, args.columns)
    return {"operation": "create_empty_dataset", "dataset_code": created["code"], "name": created["name"], "row_count": 0, "route": _route(context, created["code"])}


def get_dataset_import_draft(context: ToolContext, args: ImportTokenInput) -> dict[str, Any]:
    return {**_draft(context, args.import_token, include_rows=True), "route": _route(context)}


def inspect_dataset_import_quality(context: ToolContext, args: ImportTokenInput) -> dict[str, Any]:
    doc = import_repo.get_document(context.project_slug, context.user_id, args.import_token)
    if doc is None:
        raise HTTPException(status_code=404, detail="Import draft không tồn tại, đã hết hạn hoặc không thuộc bạn")
    if doc.get("state") != "ready":
        raise HTTPException(status_code=409, detail=f"Import draft đang ở trạng thái {doc.get('state')}")
    return {"import_token": args.import_token, **_quality(doc.get("rows") or [], doc.get("columns") or []), "route": _route(context)}


def recommend_dataset_import_roles(context: ToolContext, args: ImportTokenInput) -> dict[str, Any]:
    draft = _draft(context, args.import_token)
    candidates = _role_candidates(draft.get("columns") or [])
    recommendations = {role: options[0] if len(options) == 1 else None for role, options in candidates.items()}
    return {"import_token": args.import_token, "candidates": candidates, "recommendations": recommendations, "unresolved": [role for role, value in recommendations.items() if value is None], "note": "Đây chỉ là gợi ý role; import giữ schema generic và không tự map role.", "route": _route(context)}


def commit_import_proposal(context: ToolContext, args: CommitImportInput) -> dict[str, Any]:
    draft = _draft(context, args.import_token)
    if draft.get("state") != "ready":
        raise HTTPException(status_code=409, detail=f"Import draft đang ở trạng thái {draft.get('state')}")
    return {"title": f"Import '{draft.get('source_file')}' thành Dataset", "description": f"Tạo Draft Dataset '{args.name.strip()}' từ {draft.get('row_count')} rows và {len(draft.get('columns') or [])} cột.", "impact": f"{draft.get('reject_count', 0)} rows reject sẽ không được import. Snapshot import sẽ bị consume.", "confirm_label": "Import Dataset", "resource": {"type": "dataset_import", "id": args.import_token}}


def commit_import_action(context: ToolContext, args: CommitImportInput) -> dict[str, Any]:
    _enabled()
    doc = import_repo.claim(context.project_slug, context.user_id, args.import_token)
    if doc is None:
        previous = import_repo.get(context.project_slug, context.user_id, args.import_token)
        if previous and previous.get("state") == "committed" and previous.get("dataset"):
            dataset = previous["dataset"]
            return {"operation": "commit_dataset_import", "idempotent": True, "dataset_code": dataset.get("code"), "name": dataset.get("name"), "row_count": dataset.get("rows"), "route": _route(context, dataset.get("code"))}
        raise HTTPException(status_code=409, detail="Import draft không còn sẵn sàng để commit")
    try:
        dataset = runs_service.import_dataset(context.project_slug, DatasetImport(name=args.name.strip(), tags=args.tags, columns=doc["columns"], rows=doc["rows"], source_file=doc.get("source_file")))
    except Exception:
        import_repo.release(context.project_slug, context.user_id, args.import_token)
        raise
    import_repo.finish(context.project_slug, context.user_id, args.import_token, dataset)
    return {"operation": "commit_dataset_import", "dataset_code": dataset["code"], "name": dataset["name"], "row_count": dataset["rows"], "route": _route(context, dataset["code"])}


def discard_import_proposal(context: ToolContext, args: ImportTokenInput) -> dict[str, Any]:
    draft = _draft(context, args.import_token)
    if draft.get("state") != "ready":
        raise HTTPException(status_code=409, detail="Chỉ có thể bỏ import draft chưa commit")
    return {"title": f"Bỏ import draft '{draft.get('source_file')}'", "description": f"Xóa snapshot tạm gồm {draft.get('row_count')} rows.", "impact": "Không tạo Dataset và không thể khôi phục snapshot này.", "confirm_label": "Bỏ import", "resource": {"type": "dataset_import", "id": args.import_token}}


def discard_import_action(context: ToolContext, args: ImportTokenInput) -> dict[str, Any]:
    _enabled()
    if not import_repo.discard(context.project_slug, context.user_id, args.import_token):
        raise HTTPException(status_code=409, detail="Import draft không còn sẵn sàng để bỏ")
    return {"operation": "discard_dataset_import", "import_token": args.import_token, "route": _route(context)}


for _spec in (
    ToolSpec("get_dataset_import_draft", "Read a staged Dataset Import summary and preview without rows entering chat history.", ImportTokenInput, get_dataset_import_draft, "Đọc import draft"),
    ToolSpec("inspect_dataset_import_quality", "Inspect missing values and duplicates in a staged Dataset Import.", ImportTokenInput, inspect_dataset_import_quality, "Kiểm tra chất lượng import"),
    ToolSpec("recommend_dataset_import_roles", "Recommend exact input/output/expected column candidates for a staged import.", ImportTokenInput, recommend_dataset_import_roles, "Gợi ý role cột import"),
    ToolSpec("create_empty_dataset", "Propose creating an empty Draft Dataset with optional schema.", EmptyDatasetInput, create_empty_dataset_action, "Chuẩn bị tạo Draft Dataset", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=create_empty_dataset_proposal),
    ToolSpec("commit_dataset_import", "Propose importing a staged snapshot into a new Draft Dataset.", CommitImportInput, commit_import_action, "Chuẩn bị import Dataset", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=commit_import_proposal),
    ToolSpec("discard_dataset_import", "Propose discarding a staged Dataset Import snapshot.", ImportTokenInput, discard_import_action, "Chuẩn bị bỏ import", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=discard_import_proposal),
):
    register(_spec)
