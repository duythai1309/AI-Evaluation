"""Routes Setup · Connectors — danh sách, tạo mới và test call endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import connectors as connectorsController
from ...schemas.connector import ConnectorCreate, ConnectorTestRequest, ConnectorUpdate

router = APIRouter()


@router.get("/api/projects/{slug}/connectors", tags=["Setup · Connectors"])
def connectors(slug: str):
    return connectorsController.connectors(slug)


@router.post("/api/projects/{slug}/connectors", status_code=201, tags=["Setup · Connectors"])
def create_connector(slug: str, payload: ConnectorCreate):
    return connectorsController.create_connector(slug, payload)


@router.patch("/api/projects/{slug}/connectors/{connector_id}", tags=["Setup · Connectors"])
def update_connector(slug: str, connector_id: str, payload: ConnectorUpdate):
    return connectorsController.update_connector(slug, connector_id, payload)


@router.delete("/api/projects/{slug}/connectors/{connector_id}", tags=["Setup · Connectors"])
def delete_connector(slug: str, connector_id: str):
    return connectorsController.delete_connector(slug, connector_id)


@router.post("/api/projects/{slug}/connectors/{connector_id}/test", tags=["Setup · Connectors"])
def test_connector(slug: str, connector_id: str, payload: ConnectorTestRequest):
    """Test call endpoint với readiness payload tối thiểu — lưu status + last test vào DB."""
    return connectorsController.test_connector(slug, connector_id, payload)
