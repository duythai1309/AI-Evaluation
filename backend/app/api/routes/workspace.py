"""Routes nhóm Workspace — thành viên và tags/labels."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import workspace as workspaceController
from ...schemas.member import MemberInvite, MemberUpdate
from ...schemas.tag import TagCreate, TagUpdate

router = APIRouter()


@router.get("/api/projects/{slug}/members", tags=["Workspace"])
def members(slug: str):
    return workspaceController.members(slug)


@router.post("/api/projects/{slug}/members", status_code=201, tags=["Workspace"])
def invite_member(slug: str, payload: MemberInvite):
    return workspaceController.invite_member(slug, payload)


@router.patch("/api/projects/{slug}/members/{member_id}", tags=["Workspace"])
def update_member(slug: str, member_id: str, payload: MemberUpdate):
    return workspaceController.update_member(slug, member_id, payload)


@router.delete("/api/projects/{slug}/members/{member_id}", tags=["Workspace"])
def delete_member(slug: str, member_id: str):
    return workspaceController.delete_member(slug, member_id)


@router.get("/api/projects/{slug}/tags", tags=["Workspace"])
def tags(slug: str):
    return workspaceController.tags(slug)


@router.post("/api/projects/{slug}/tags", status_code=201, tags=["Workspace"])
def create_tag(slug: str, payload: TagCreate):
    return workspaceController.create_tag(slug, payload)


@router.patch("/api/projects/{slug}/tags/{tag_id}", tags=["Workspace"])
def update_tag(slug: str, tag_id: str, payload: TagUpdate):
    return workspaceController.update_tag(slug, tag_id, payload)


@router.delete("/api/projects/{slug}/tags/{tag_id}", tags=["Workspace"])
def delete_tag(slug: str, tag_id: str):
    return workspaceController.delete_tag(slug, tag_id)
