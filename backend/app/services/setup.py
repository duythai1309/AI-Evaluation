"""Service Setup · Evaluation Sets — bộ tiêu chí gồm nhiều evaluator.

Connectors nằm ở connectorsController, evaluators ở evaluatorsController.
Evaluation set versioned giống evaluator: mỗi lần "Lưu là vX.Y" tạo snapshot mới.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException

from ..repositories import evaluation_set as evaluationSetModel
from ..schemas.evaluation_set import EvaluationSetCreate, EvaluationSetUpdate
from ..db import check_slug


def _get_set(slug: str, set_id: str) -> dict[str, Any]:
    s = evaluationSetModel.find_one(slug, set_id)
    if s is None:
        raise HTTPException(status_code=404, detail=f"Evaluation set '{set_id}' không tồn tại")
    return s


def evaluation_sets(slug: str):
    """Danh sách set + version hiện tại + số evaluator (bảng danh mục)."""
    check_slug(slug)
    return evaluationSetModel.find_all(slug)


def create_evaluation_set(slug: str, payload: EvaluationSetCreate):
    """Tạo suite mới từ wizard — snapshot đầu tiên là v1.0."""
    check_slug(slug)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên evaluation suite là trường bắt buộc")
    if not payload.evaluators:
        raise HTTPException(status_code=422, detail="Chọn ít nhất 1 evaluator cho suite")
    created = evaluationSetModel.create(
        slug, name, payload.description, payload.evaluators, payload.heuristic_overrides
    )
    if created is None:
        raise HTTPException(status_code=409, detail=f"Evaluation suite '{name}' đã tồn tại")
    return created


def evaluation_set_detail(slug: str, set_id: str, version: Optional[str] = None):
    """Chi tiết set: meta + danh sách versions + nội dung version yêu cầu (mặc định mới nhất)."""
    check_slug(slug)
    s = _get_set(slug, set_id)
    versions = evaluationSetModel.find_versions(set_id)
    if not versions:
        return {**s, "versions": [], "current_version": None, "next_version": "v1.0", "content": None}
    current = versions[0]["version"]
    want = version or current
    content = evaluationSetModel.find_version_content(set_id, want)
    if content is None:
        raise HTTPException(status_code=404, detail=f"Version '{want}' không tồn tại")
    return {
        **s,
        "versions": versions,
        "current_version": current,
        "next_version": evaluationSetModel.next_version(current),
        "content": content,
    }


def update_evaluation_set(slug: str, set_id: str, payload: EvaluationSetUpdate):
    """"Lưu là vX.Y" — snapshot mới; version tự bump từ bản mới nhất (v3.0 -> v3.1)."""
    check_slug(slug)
    s = _get_set(slug, set_id)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên evaluation suite là trường bắt buộc")
    if not payload.evaluators:
        raise HTTPException(status_code=422, detail="Suite phải có ít nhất 1 evaluator")
    version = evaluationSetModel.add_version(
        set_id, name, payload.description, payload.evaluators, payload.heuristic_overrides
    )
    return {**s, "name": name, "description": payload.description, "version": version["version"]}


def delete_evaluation_set(slug: str, set_id: str):
    check_slug(slug)
    _get_set(slug, set_id)
    evaluationSetModel.delete(set_id)
    return {"ok": True, "deleted": set_id}
