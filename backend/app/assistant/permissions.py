"""Policy riêng cho Assistant tools có side effect."""
from __future__ import annotations

from fastapi import HTTPException

from ..api.permissions import ROLE_RANK


def role_allows_tool(role: str, minimum_role: str) -> bool:
    return ROLE_RANK.get(role, 0) >= ROLE_RANK.get(minimum_role, 99)


def require_tool_role(role: str, minimum_role: str) -> None:
    if not role_allows_tool(role, minimum_role):
        raise HTTPException(
            status_code=403,
            detail=f"Hành động này cần quyền {minimum_role} trở lên",
        )
