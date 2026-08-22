"""Service Workspace — thành viên và tags/labels."""
from __future__ import annotations

from fastapi import HTTPException

from ..repositories import member as memberModel, tag as tagModel
from ..schemas.member import MemberInvite, MemberUpdate
from ..schemas.tag import TagCreate, TagUpdate
from ..db import check_slug


# ---------------------------------------------------------------------------
# Thành viên
# ---------------------------------------------------------------------------

def members(slug: str):
    check_slug(slug)
    return memberModel.find_all(slug)


def invite_member(slug: str, payload: MemberInvite):
    check_slug(slug)
    member = memberModel.invite(slug, payload.name, payload.email, payload.role)
    if member is None:
        raise HTTPException(
            status_code=409, detail=f"Email '{payload.email}' đã là thành viên"
        )
    return member


def update_member(slug: str, member_id: str, payload: MemberUpdate):
    check_slug(slug)
    status, member = memberModel.update(slug, member_id, payload.name, payload.role)
    if status == "not_found":
        raise HTTPException(status_code=404, detail="Không tìm thấy thành viên")
    if status == "last_owner":
        raise HTTPException(
            status_code=409,
            detail="Project phải còn ít nhất một Owner — chuyển quyền chủ sở hữu trước.",
        )
    return member


def delete_member(slug: str, member_id: str):
    check_slug(slug)
    status = memberModel.delete(slug, member_id)
    if status == "not_found":
        raise HTTPException(status_code=404, detail="Không tìm thấy thành viên")
    if status == "last_owner":
        raise HTTPException(
            status_code=409,
            detail="Chưa thể xóa thành viên này trước khi chuyển quyền chủ sở hữu.",
        )
    return {"deleted": member_id}


# ---------------------------------------------------------------------------
# Tags & labels
# ---------------------------------------------------------------------------

def tags(slug: str):
    check_slug(slug)
    return tagModel.find_all(slug)


def create_tag(slug: str, payload: TagCreate):
    check_slug(slug)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên nhãn không được để trống")
    tag = tagModel.create(
        slug, name, payload.color, payload.kind, (payload.description or "").strip() or None
    )
    if tag is None:
        raise HTTPException(status_code=409, detail=f"Nhãn '{name}' đã tồn tại")
    return tag


def update_tag(slug: str, tag_id: str, payload: TagUpdate):
    check_slug(slug)
    status, tag = tagModel.update(
        slug,
        tag_id,
        payload.name,
        payload.color,
        payload.kind,
        payload.description,
        description_sent=payload.description is not None,
    )
    if status == "not_found":
        raise HTTPException(status_code=404, detail="Không tìm thấy nhãn")
    if status == "empty_name":
        raise HTTPException(status_code=422, detail="Tên nhãn không được để trống")
    if status == "duplicate":
        raise HTTPException(status_code=409, detail=f"Nhãn '{tag['name']}' đã tồn tại")
    return tag


def delete_tag(slug: str, tag_id: str):
    check_slug(slug)
    if not tagModel.delete(slug, tag_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy nhãn")
    return {"deleted": tag_id}
