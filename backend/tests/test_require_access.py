"""
Kiểm chứng dependency require_access gắn ở tầng include_router.

Giả định cốt lõi của thiết kế: dependency khai báo trên router đọc được
request.path_params["slug"] (tức là nó chạy SAU khi Starlette match route).
Nếu giả định này sai thì toàn bộ cơ chế phân quyền vô hiệu.

Test dựng app tối giản, không chạm Postgres — user và role được monkeypatch.
"""
from __future__ import annotations

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from backend.app.api import deps
from backend.app.core.security import encode_access_token

USER = {"id": "u1", "email": "a@b.vn", "name": "A", "status": "active", "is_superuser": False}
SUPERUSER = {**USER, "id": "u2", "is_superuser": True}


@pytest.fixture
def client(monkeypatch):
    """App tối giản mang đúng hình dạng path của repo thật."""
    router = APIRouter()

    @router.get("/api/health")
    def health():
        return {"ok": True}

    @router.get("/api/evaluator-templates.zip")
    def evaluator_templates_zip():
        return {"zip": True}

    @router.get("/api/projects")
    def projects():
        return []

    @router.get("/api/projects/{slug}/datasets")
    def read_datasets(slug: str):
        return {"slug": slug}

    @router.post("/api/projects/{slug}/datasets")
    def write_datasets(slug: str):
        return {"slug": slug}

    @router.post("/api/projects/{slug}/members")
    def write_members(slug: str):
        return {"slug": slug}

    @router.post("/api/admin/reset")
    def admin_reset():
        return {"reset": True}

    app = FastAPI()
    app.include_router(router, dependencies=[Depends(deps.require_access)])
    return TestClient(app)


def auth(user=USER):
    return {"Authorization": f"Bearer {encode_access_token(user['id'])}"}


def patch_identity(monkeypatch, user=USER, role="Viewer"):
    monkeypatch.setattr(deps.userModel, "find_by_id", lambda _id: user)
    monkeypatch.setattr(deps.memberModel, "find_role", lambda _slug, _uid: role)


def test_health_stays_public(client):
    assert client.get("/api/health").status_code == 200


def test_evaluator_templates_zip_stays_public(client):
    """Nút "Download templates" dùng <a href download> thô, không gắn được Bearer
    token — endpoint phải công khai như /api/health, nếu không link luôn 401."""
    assert client.get("/api/evaluator-templates.zip").status_code == 200


def test_missing_token_is_401(client):
    assert client.get("/api/projects").status_code == 401


def test_expired_token_is_401_not_403(client, monkeypatch):
    """401 mới là tín hiệu để client tự refresh — 403 sẽ làm client bỏ cuộc."""
    monkeypatch.setattr(deps.userModel, "find_by_id", lambda _id: USER)
    token = encode_access_token("u1", ttl_minutes=-1)
    res = client.get("/api/projects", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401


def test_authed_user_reaches_route_without_slug(client, monkeypatch):
    patch_identity(monkeypatch)
    assert client.get("/api/projects", headers=auth()).status_code == 200


def test_non_member_gets_404_not_403(client, monkeypatch):
    """404 để không tiết lộ project có tồn tại hay không."""
    patch_identity(monkeypatch, role=None)
    assert client.get("/api/projects/travel/datasets", headers=auth()).status_code == 404


def test_viewer_can_read(client, monkeypatch):
    patch_identity(monkeypatch, role="Viewer")
    assert client.get("/api/projects/travel/datasets", headers=auth()).status_code == 200


def test_viewer_cannot_write(client, monkeypatch):
    patch_identity(monkeypatch, role="Viewer")
    res = client.post("/api/projects/travel/datasets", headers=auth())
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "forbidden_role"


def test_editor_can_write_business_data(client, monkeypatch):
    patch_identity(monkeypatch, role="Editor")
    assert client.post("/api/projects/travel/datasets", headers=auth()).status_code == 200


def test_editor_cannot_manage_members(client, monkeypatch):
    patch_identity(monkeypatch, role="Editor")
    assert client.post("/api/projects/travel/members", headers=auth()).status_code == 403


def test_admin_can_manage_members(client, monkeypatch):
    patch_identity(monkeypatch, role="Admin")
    assert client.post("/api/projects/travel/members", headers=auth()).status_code == 200


def test_admin_reset_needs_superuser(client, monkeypatch):
    patch_identity(monkeypatch, role="Owner")
    assert client.post("/api/admin/reset", headers=auth()).status_code == 403


def test_admin_reset_allowed_for_superuser(client, monkeypatch):
    patch_identity(monkeypatch, user=SUPERUSER, role="Owner")
    assert client.post("/api/admin/reset", headers=auth(SUPERUSER)).status_code == 200
