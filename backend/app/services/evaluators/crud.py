"""Evaluators · CRUD + version endpoints + template-serving endpoints (tách từ evaluatorsController)."""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, UploadFile
from fastapi.responses import Response

from ...repositories import evaluator as evaluatorModel
from ...schemas.evaluator import EvaluatorCreate, EvaluatorUpdate, EvaluatorVersionCreate
from ...db import check_slug
from .templates import MD_TEMPLATE, REFERENCE_TEMPLATE, RUBRICS_TEMPLATE
from .normalization import (
    _md_frontmatter,
    _md_title,
    _normalize_reference,
    _normalize_rubrics,
    _parse_json_field,
    validate_new_evaluator_template,
    validate_rubrics_contract,
)


def _get_evaluator(slug: str, code: str) -> dict[str, Any]:
    ev = evaluatorModel.find_one(slug, code)
    if ev is None:
        raise HTTPException(status_code=404, detail=f"Evaluator '{code}' không tồn tại")
    return ev


# ---------------------------------------------------------------------------
# Templates (không gắn project)
# ---------------------------------------------------------------------------

def evaluator_templates():
    """Nội dung 3 file template — FE prefill tab "Soạn từ template"."""
    return {"md": MD_TEMPLATE, "rubrics": RUBRICS_TEMPLATE, "reference": REFERENCE_TEMPLATE}


def evaluator_templates_zip():
    """Zip 3 file template — nút "Download templates" trong modal upload."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("evaluator-name.md", MD_TEMPLATE)
        zf.writestr("evaluator-name.rubrics.json", RUBRICS_TEMPLATE)
        zf.writestr("evaluator-name.reference.json", REFERENCE_TEMPLATE)
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="evaluator-templates.zip"'},
    )


# ---------------------------------------------------------------------------
# CRUD theo project
# ---------------------------------------------------------------------------

def evaluators(slug: str):
    """Danh sách evaluator + thông tin version hiện tại (Output/Version cột bảng).

    Đọc thẳng DB — không còn quét backend/metrics/ mỗi lần gọi. Nạp folder mới vào
    DB bằng `python -m backend.app.scripts.import_metrics <slug>`.
    """
    check_slug(slug)
    return evaluatorModel.find_all_with_version(slug)


def create_evaluator(slug: str, payload: EvaluatorCreate):
    """Tạo evaluator từ tab "Soạn từ template" — nguồn internal, trạng thái draft."""
    check_slug(slug)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên evaluator là trường bắt buộc")
    if not payload.skill_md.strip():
        raise HTTPException(status_code=422, detail="File .md (Skill Definition) là bắt buộc")
    rubrics = validate_new_evaluator_template(
        _parse_json_field(payload.rubrics, ".rubrics.json")
    )
    if rubrics is None:
        raise HTTPException(status_code=422, detail="File .rubrics.json là bắt buộc")
    reference = _normalize_reference(_parse_json_field(payload.reference, ".reference.json"))
    ev = evaluatorModel.create(
        slug,
        name=name,
        code_base=evaluatorModel.slugify(name),
        description=payload.description,
        tags=[],
        source="internal",
        status="draft",
        version="v1.0",
        note=None,
        skill_md=payload.skill_md,
        rubrics=_normalize_rubrics(rubrics, {}),
        reference=reference,
        reject_duplicate_name=True,
    )
    if ev is None:
        raise HTTPException(status_code=409, detail=f"Evaluator '{name}' đã tồn tại")
    return ev


async def upload_evaluator(slug: str, file: UploadFile):
    """Upload zip: [name].md (bắt buộc) + [name].rubrics.json (bắt buộc) + [name].reference.json."""
    check_slug(slug)
    raw = await file.read()
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=422, detail="File tải lên không phải zip hợp lệ")

    # Bỏ folder rác của macOS; chỉ lấy file thật
    names = [
        n for n in zf.namelist()
        if not n.endswith("/") and "__MACOSX" not in n and not Path(n).name.startswith(".")
    ]

    def pick(pred) -> Optional[str]:
        return next((n for n in names if pred(Path(n).name.lower())), None)

    md_name = pick(lambda n: n.endswith(".md"))
    rubrics_name = pick(lambda n: n.endswith(".rubrics.json") or n == "rubrics.json")
    reference_name = pick(
        lambda n: n.endswith(".reference.json") or n in ("reference.json", "references.json")
    )
    if not md_name or not rubrics_name:
        raise HTTPException(
            status_code=422,
            detail="Zip phải chứa 2 file bắt buộc: [evaluator-name].md và [evaluator-name].rubrics.json",
        )

    def read(n: str) -> str:
        return zf.read(n).decode("utf-8", errors="replace")

    skill_md = read(md_name)
    rubrics = validate_rubrics_contract(
        _parse_json_field(read(rubrics_name), Path(rubrics_name).name)
    )
    reference = _normalize_reference(
        _parse_json_field(read(reference_name), Path(reference_name).name) if reference_name else None
    )
    fm = _md_frontmatter(skill_md)
    name = fm.get("name") or _md_title(skill_md) or Path(md_name).stem
    return evaluatorModel.create(
        slug,
        name=name,
        code_base=evaluatorModel.slugify(name),
        description=None,
        tags=[],
        source="internal",
        status="draft",   # upload luôn vào Draft — chuyển Active để đưa vào run
        version="v1.0",
        note=f"Upload từ {file.filename}",
        skill_md=skill_md,
        rubrics=_normalize_rubrics(rubrics, fm),
        reference=reference,
    )


def evaluator_detail(slug: str, code: str, version: Optional[str] = None):
    """Chi tiết evaluator: meta + danh sách versions + nội dung version yêu cầu (mặc định mới nhất)."""
    check_slug(slug)
    ev = _get_evaluator(slug, code)
    versions = evaluatorModel.find_versions(ev["id"])
    if not versions:
        raise HTTPException(status_code=500, detail=f"Evaluator '{code}' không có version nào")
    current = versions[0]["version"]
    want = version or current
    content = evaluatorModel.find_version_content(ev["id"], want)
    if content is None:
        raise HTTPException(status_code=404, detail=f"Version '{want}' không tồn tại")
    return {
        **ev,
        "versions": versions,
        "current_version": current,
        "next_version": evaluatorModel.next_version(current),
        "content": content,
    }


def update_evaluator(slug: str, code: str, payload: EvaluatorUpdate):
    """Đổi status (toggle Active/Draft), tags, name, description."""
    check_slug(slug)
    ev = _get_evaluator(slug, code)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        return ev
    return evaluatorModel.update(ev["id"], data)


def save_evaluator_version(slug: str, code: str, payload: EvaluatorVersionCreate):
    """"Save as vX.Y" — snapshot mới; version tự bump từ bản mới nhất (v2.4 -> v2.5)."""
    check_slug(slug)
    ev = _get_evaluator(slug, code)
    rubrics = _normalize_rubrics(
        validate_rubrics_contract(_parse_json_field(payload.rubrics, ".rubrics.json")), {}
    )
    reference = _normalize_reference(_parse_json_field(payload.reference, ".reference.json"))
    return evaluatorModel.add_version(
        ev["id"], payload.note, payload.skill_md, rubrics, reference
    )


def delete_evaluator(slug: str, code: str):
    check_slug(slug)
    ev = _get_evaluator(slug, code)
    evaluatorModel.delete(ev["id"])
    return {"ok": True, "deleted": code}
