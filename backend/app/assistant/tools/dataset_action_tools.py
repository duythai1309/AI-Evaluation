"""Approval actions quản lý Dataset thật; row/schema chỉ sửa khi còn Draft."""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from ...core.config import ASSISTANT_ACTIONS_ENABLED
from ...repositories import dataset as dataset_repo
from ...repositories import offline_eval as offline_eval_repo
from ...repositories.online_eval import sessions as online_session_repo
from ...schemas.dataset import DatasetColumnSpec, DatasetColumnsUpdate, DatasetMetadataUpdate, DatasetRowCreate, DatasetRowUpdate
from ...services import runs as runs_service
from .registry import ToolContext, ToolSpec, register


class DatasetRefInput(BaseModel):
    dataset_code: str = Field(min_length=1, max_length=160)


class UpdateDatasetMetadataInput(DatasetRefInput):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=50)


class DatasetRowDataInput(DatasetRefInput):
    data: dict[str, Any] = Field(
        description="Keys must exactly match the dataset's current columns — call get_dataset_schema first.",
    )

    @field_validator("data")
    @classmethod
    def bounded_data(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(value) > 100 or len(json.dumps(value, ensure_ascii=False, default=str)) > 100_000:
            raise ValueError("Row vượt giới hạn 100 fields hoặc 100 KB")
        return value


class UpdateDatasetRowInput(DatasetRefInput):
    row_id: str = Field(min_length=1, max_length=200)
    patch: dict[str, Any] = Field(
        description="Keys must exactly match the dataset's current columns — call get_dataset_schema first. Unspecified fields keep their existing value.",
    )

    @field_validator("patch")
    @classmethod
    def bounded_patch(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("patch không được rỗng")
        if len(value) > 100 or len(json.dumps(value, ensure_ascii=False, default=str)) > 100_000:
            raise ValueError("Row patch vượt giới hạn")
        return value


class DeleteDatasetRowInput(DatasetRefInput):
    row_id: str = Field(min_length=1, max_length=200)


class DatasetColumnInput(BaseModel):
    key: str = Field(min_length=1, max_length=160)
    old_key: str | None = Field(default=None, min_length=1, max_length=160)


class UpdateDatasetSchemaInput(DatasetRefInput):
    columns: list[DatasetColumnInput] = Field(min_length=1, max_length=100)


def _route(context: ToolContext, code: str) -> str:
    return f"/projects/{context.project_slug}/runs/datasets/{code}"


def _dataset(context: ToolContext, identifier: str) -> dict[str, Any]:
    wanted = identifier.strip().casefold()
    matches = [row for row in dataset_repo.find_all(context.project_slug) if wanted in {str(row.get("code") or "").casefold(), str(row.get("name") or "").casefold()}]
    if not matches:
        raise HTTPException(status_code=404, detail=f"Dataset '{identifier}' không tồn tại")
    if len(matches) > 1:
        raise HTTPException(status_code=409, detail=f"Tên dataset '{identifier}' không duy nhất; hãy dùng code")
    return matches[0]


def _draft(context: ToolContext, identifier: str) -> dict[str, Any]:
    dataset = _dataset(context, identifier)
    if str(dataset.get("status") or "published").casefold() != "draft":
        raise HTTPException(status_code=409, detail="Dataset đã Published là snapshot bất biến; hãy duplicate để tạo Draft mới")
    return dataset


def _columns(dataset: dict[str, Any]) -> list[str]:
    return [str(item.get("key") if isinstance(item, dict) else item) for item in dataset.get("columns") or []]


def _validate_fields(dataset: dict[str, Any], values: dict[str, Any]) -> None:
    unknown = sorted(set(values) - set(_columns(dataset)))
    if unknown:
        raise HTTPException(status_code=422, detail="Fields không thuộc schema: " + ", ".join(unknown))


def _enabled() -> None:
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")


def metadata_proposal(context: ToolContext, args: UpdateDatasetMetadataInput) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    changes = args.model_dump(exclude={"dataset_code"}, exclude_none=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Chưa có metadata nào cần thay đổi")
    return {"title": f"Sửa metadata dataset '{dataset['name']}'", "description": f"Cập nhật: {', '.join(changes)}.", "impact": "Code và dữ liệu rows không thay đổi.", "confirm_label": "Lưu metadata", "resource": {"type": "dataset", "id": dataset["code"]}}


def metadata_action(context: ToolContext, args: UpdateDatasetMetadataInput) -> dict[str, Any]:
    _enabled()
    dataset = _dataset(context, args.dataset_code)
    payload = DatasetMetadataUpdate(**args.model_dump(exclude={"dataset_code"}, exclude_none=True))
    updated = runs_service.update_dataset_metadata(context.project_slug, dataset["code"], payload)
    return {"operation": "update_dataset", "change": "metadata", "dataset_code": dataset["code"], "name": updated.get("name"), "route": _route(context, dataset["code"])}


def publish_proposal(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    dataset = _draft(context, args.dataset_code)
    rows = dataset_repo.count_rows(context.project_slug, dataset["code"])
    if rows < 1 or not _columns(dataset):
        raise HTTPException(status_code=422, detail="Dataset cần ít nhất 1 row và 1 cột trước khi publish")
    return {"title": f"Publish dataset '{dataset['name']}'", "description": f"Khóa snapshot v1 gồm {rows} rows và {len(_columns(dataset))} cột.", "impact": "Sau khi publish, Evalain không sửa row/schema trực tiếp; cần duplicate để chỉnh tiếp.", "confirm_label": "Publish dataset", "resource": {"type": "dataset", "id": dataset["code"]}}


def publish_action(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    _enabled()
    dataset = _draft(context, args.dataset_code)
    updated = runs_service.update_dataset_metadata(context.project_slug, dataset["code"], DatasetMetadataUpdate(status="published"))
    return {"operation": "publish_dataset", "dataset_code": dataset["code"], "status": updated.get("status"), "route": _route(context, dataset["code"])}


def add_row_proposal(context: ToolContext, args: DatasetRowDataInput) -> dict[str, Any]:
    dataset = _draft(context, args.dataset_code)
    _validate_fields(dataset, args.data)
    return {"title": f"Thêm 1 row vào '{dataset['name']}'", "description": f"Ghi {len(args.data)} fields vào cuối Draft.", "impact": "Tăng row count thêm 1.", "confirm_label": "Thêm row", "resource": {"type": "dataset", "id": dataset["code"]}}


def add_row_action(context: ToolContext, args: DatasetRowDataInput) -> dict[str, Any]:
    _enabled()
    dataset = _draft(context, args.dataset_code)
    _validate_fields(dataset, args.data)
    result = runs_service.create_dataset_row(context.project_slug, dataset["code"], DatasetRowCreate(data=args.data))
    return {"operation": "update_dataset", "change": "add_row", "dataset_code": dataset["code"], "row_id": result["row"].get("row_id"), "total": result["total"], "route": _route(context, dataset["code"])}


def _row(context: ToolContext, dataset: dict[str, Any], row_id: str) -> dict[str, Any]:
    row = dataset_repo.find_row(context.project_slug, dataset["code"], row_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Row '{row_id}' không tồn tại")
    return row


def update_row_proposal(context: ToolContext, args: UpdateDatasetRowInput) -> dict[str, Any]:
    dataset = _draft(context, args.dataset_code)
    _validate_fields(dataset, args.patch)
    _row(context, dataset, args.row_id)
    return {"title": f"Sửa row '{args.row_id}'", "description": "Patch các fields: " + ", ".join(args.patch), "impact": "Các fields không nêu trong patch được giữ nguyên.", "confirm_label": "Sửa row", "resource": {"type": "dataset_row", "id": args.row_id}}


def update_row_action(context: ToolContext, args: UpdateDatasetRowInput) -> dict[str, Any]:
    _enabled()
    dataset = _draft(context, args.dataset_code)
    _validate_fields(dataset, args.patch)
    current = _row(context, dataset, args.row_id)
    data = {**(current.get("data") or {}), **args.patch}
    runs_service.update_dataset_row(context.project_slug, dataset["code"], args.row_id, DatasetRowUpdate(data=data))
    return {"operation": "update_dataset", "change": "update_row", "dataset_code": dataset["code"], "row_id": args.row_id, "route": _route(context, dataset["code"])}


def delete_row_proposal(context: ToolContext, args: DeleteDatasetRowInput) -> dict[str, Any]:
    dataset = _draft(context, args.dataset_code)
    _row(context, dataset, args.row_id)
    return {"title": f"Xóa row '{args.row_id}'", "description": f"Xóa vĩnh viễn một row khỏi Draft '{dataset['name']}'.", "impact": "Không thể hoàn tác.", "confirm_label": "Xóa row", "resource": {"type": "dataset_row", "id": args.row_id}}


def delete_row_action(context: ToolContext, args: DeleteDatasetRowInput) -> dict[str, Any]:
    _enabled()
    dataset = _draft(context, args.dataset_code)
    _row(context, dataset, args.row_id)
    result = runs_service.delete_dataset_row(context.project_slug, dataset["code"], args.row_id)
    return {"operation": "update_dataset", "change": "delete_row", "dataset_code": dataset["code"], "row_id": args.row_id, "total": result["total"], "route": _route(context, dataset["code"])}


def schema_proposal(context: ToolContext, args: UpdateDatasetSchemaInput) -> dict[str, Any]:
    dataset = _draft(context, args.dataset_code)
    old = set(_columns(dataset))
    represented = {column.old_key or column.key for column in args.columns}
    removed = sorted(old - represented)
    return {"title": f"Thay schema của '{dataset['name']}'", "description": f"Lưu schema gồm {len(args.columns)} cột.", "impact": "Cột đổi tên sẽ migrate dữ liệu; cột bị bỏ sẽ xóa dữ liệu tương ứng trong mọi row.", "warnings": (["Cột và dữ liệu sẽ bị xóa: " + ", ".join(removed)] if removed else []), "confirm_label": "Thay schema", "resource": {"type": "dataset", "id": dataset["code"]}}


def schema_action(context: ToolContext, args: UpdateDatasetSchemaInput) -> dict[str, Any]:
    _enabled()
    dataset = _draft(context, args.dataset_code)
    updated = runs_service.update_dataset_columns(context.project_slug, dataset["code"], DatasetColumnsUpdate(columns=[DatasetColumnSpec(**column.model_dump()) for column in args.columns]))
    return {"operation": "update_dataset", "change": "schema", "dataset_code": dataset["code"], "column_count": len(updated.get("columns") or []), "route": _route(context, dataset["code"])}


def duplicate_proposal(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    rows = dataset_repo.count_rows(context.project_slug, dataset["code"])
    return {"title": f"Duplicate dataset '{dataset['name']}'", "description": f"Sao chép schema và {rows} rows thành một Draft mới.", "impact": "Dataset nguồn không thay đổi.", "confirm_label": "Duplicate dataset", "resource": {"type": "dataset", "id": dataset["code"]}}


def duplicate_action(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    _enabled()
    dataset = _dataset(context, args.dataset_code)
    copied = runs_service.duplicate_dataset(context.project_slug, dataset["code"])
    runs_service.update_dataset_metadata(context.project_slug, copied["code"], DatasetMetadataUpdate(status="draft"))
    return {"operation": "duplicate_dataset", "source_dataset_code": dataset["code"], "dataset_code": copied["code"], "copied_rows": copied.get("copied_rows"), "route": _route(context, copied["code"])}


def _delete_dependencies(context: ToolContext, dataset: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    runs = [run for run in offline_eval_repo.find_all(context.project_slug) if run.get("dataset_code") == dataset["code"]]
    active = [run for run in runs if run.get("status") in {"queued", "running"}]
    sessions = [session for session in online_session_repo.find_sessions(context.project_slug) if session.get("dataset_code") == dataset["code"]]
    return active, sessions, runs


def delete_dataset_proposal(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    dataset = _dataset(context, args.dataset_code)
    active, sessions, runs = _delete_dependencies(context, dataset)
    if active:
        raise HTTPException(status_code=409, detail="Không thể xóa dataset đang được run queued/running sử dụng")
    if sessions:
        raise HTTPException(status_code=409, detail="Không thể xóa dataset đang được Online Eval Session sử dụng: " + ", ".join(str(item.get("name")) for item in sessions))
    rows = dataset_repo.count_rows(context.project_slug, dataset["code"])
    return {"title": f"Xóa vĩnh viễn dataset '{dataset['name']}'", "description": f"Xóa metadata, schema và {rows} rows.", "impact": "Không thể hoàn tác; kết quả run lịch sử vẫn giữ snapshot kết quả nhưng link dataset sẽ mất.", "warnings": ([f"Có {len(runs)} run lịch sử tham chiếu dataset này."] if runs else []), "confirm_label": "Xóa dataset", "resource": {"type": "dataset", "id": dataset["code"]}}


def delete_dataset_action(context: ToolContext, args: DatasetRefInput) -> dict[str, Any]:
    _enabled()
    dataset = _dataset(context, args.dataset_code)
    active, sessions, _runs = _delete_dependencies(context, dataset)
    if active or sessions:
        raise HTTPException(status_code=409, detail="Dataset vừa phát sinh phụ thuộc nên không thể xóa")
    result = runs_service.delete_dataset(context.project_slug, dataset["code"])
    return {"operation": "delete_dataset", "dataset_code": dataset["code"], "name": dataset["name"], "deleted_rows": result.get("deleted_rows"), "route": f"/projects/{context.project_slug}/runs/datasets"}


for _spec in (
    ToolSpec("update_dataset_metadata", "Propose changing a dataset name or tags without changing its stable code.", UpdateDatasetMetadataInput, metadata_action, "Chuẩn bị sửa Dataset", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=metadata_proposal),
    ToolSpec("publish_dataset", "Propose publishing a non-empty Draft dataset as an immutable snapshot.", DatasetRefInput, publish_action, "Chuẩn bị publish Dataset", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=publish_proposal),
    ToolSpec("add_dataset_row", "Propose appending one schema-valid row to a Draft dataset.", DatasetRowDataInput, add_row_action, "Chuẩn bị thêm Dataset row", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=add_row_proposal),
    ToolSpec("update_dataset_row", "Propose patching selected fields of one row in a Draft dataset; unspecified fields remain unchanged.", UpdateDatasetRowInput, update_row_action, "Chuẩn bị sửa Dataset row", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=update_row_proposal),
    ToolSpec("delete_dataset_row", "Propose permanently deleting one row from a Draft dataset.", DeleteDatasetRowInput, delete_row_action, "Chuẩn bị xóa Dataset row", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=delete_row_proposal),
    ToolSpec("update_dataset_schema", "Propose replacing a Draft dataset schema, including explicit renames and irreversible removed-column data deletion.", UpdateDatasetSchemaInput, schema_action, "Chuẩn bị sửa schema Dataset", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=schema_proposal),
    ToolSpec("duplicate_dataset", "Propose copying a dataset and all rows into a new editable Draft.", DatasetRefInput, duplicate_action, "Chuẩn bị duplicate Dataset", permission="write", requires_approval=True, minimum_role="Editor", proposal_builder=duplicate_proposal),
    ToolSpec("delete_dataset", "Propose permanently deleting a dataset after checking active runs and Online Eval Session dependencies.", DatasetRefInput, delete_dataset_action, "Chuẩn bị xóa Dataset", permission="destructive", requires_approval=True, minimum_role="Admin", proposal_builder=delete_dataset_proposal),
):
    register(_spec)
