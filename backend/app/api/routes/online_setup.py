"""Routes trang Production · Online Eval Setup — nguồn dữ liệu + phiên đánh giá online."""
from __future__ import annotations

from fastapi import APIRouter

from ...services import online as onlineSetupController
from ...schemas.online_eval import LangfuseConfigPayload, SessionPayload, SourcePayload

router = APIRouter()


@router.get("/api/projects/{slug}/online-setup", tags=["Production"])
def online_setup(slug: str):
    """Toàn bộ dữ liệu trang setup: sessions (kèm tên nguồn) + sources."""
    return onlineSetupController.online_setup(slug)


# ---------------------------------------------------------------------------
# Nguồn dữ liệu
# ---------------------------------------------------------------------------

@router.post("/api/projects/{slug}/online-sources", status_code=201, tags=["Production"])
def create_source(slug: str, payload: SourcePayload):
    return onlineSetupController.create_source(slug, payload)


@router.patch("/api/projects/{slug}/online-sources/{source_id}", tags=["Production"])
def update_source(slug: str, source_id: str, payload: SourcePayload):
    return onlineSetupController.update_source(slug, source_id, payload)


@router.delete("/api/projects/{slug}/online-sources/{source_id}", tags=["Production"])
def delete_source(slug: str, source_id: str):
    return onlineSetupController.delete_source(slug, source_id)


@router.post("/api/projects/{slug}/online-sources/{source_id}/test", tags=["Production"])
def test_source(slug: str, source_id: str):
    """Test kết nối tới host của nguồn (HEAD request, đo latency)."""
    return onlineSetupController.test_source(slug, source_id)


@router.post("/api/projects/{slug}/online-sources/{source_id}/sync", tags=["Production"])
def sync_source(slug: str, source_id: str):
    """Đồng bộ ngay — cập nhật mốc last_sync_at."""
    return onlineSetupController.sync_source(slug, source_id)


@router.post("/api/projects/{slug}/langfuse-configs", status_code=201, tags=["Production"])
def create_langfuse_config(slug: str, payload: LangfuseConfigPayload):
    return onlineSetupController.create_langfuse_config(slug, payload)


@router.patch("/api/projects/{slug}/langfuse-configs/{config_id}", tags=["Production"])
def update_langfuse_config(slug: str, config_id: str, payload: dict):
    return onlineSetupController.update_langfuse_config(slug, config_id, payload)


@router.post("/api/projects/{slug}/langfuse-configs/{config_id}/sync", tags=["Production"])
def sync_langfuse_logs(slug: str, config_id: str, limit: int = 100):
    return onlineSetupController.sync_langfuse_logs(slug, config_id, limit)


# ---------------------------------------------------------------------------
# Phiên đánh giá online
# ---------------------------------------------------------------------------

@router.post("/api/projects/{slug}/online-sessions", status_code=201, tags=["Production"])
def create_session(slug: str, payload: SessionPayload):
    return onlineSetupController.create_session(slug, payload)


@router.patch("/api/projects/{slug}/online-sessions/{session_id}", tags=["Production"])
def update_session_status(slug: str, session_id: str, payload: dict):
    """Đổi status (active/paused) từ menu ⋮."""
    return onlineSetupController.update_session_status(slug, session_id, payload)


@router.delete("/api/projects/{slug}/online-sessions/{session_id}", tags=["Production"])
def delete_session(slug: str, session_id: str):
    return onlineSetupController.delete_session(slug, session_id)


@router.post(
    "/api/projects/{slug}/online-sessions/{session_id}/run",
    status_code=201,
    tags=["Production"],
)
def run_session(slug: str, session_id: str):
    """"Chạy ngay" — tạo 1 lần chạy trong online_evals rồi mô phỏng tiến độ nền."""
    return onlineSetupController.run_session(slug, session_id)
