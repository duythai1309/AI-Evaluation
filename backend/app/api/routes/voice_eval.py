"""REST API for Voice Eval."""

from __future__ import annotations

from fastapi import APIRouter, File, Query, UploadFile
from fastapi.responses import FileResponse

from ...schemas.voice_eval import VoiceClipUpdate, VoiceRunCreate, VoiceSetCreate, VoiceSetUpdate
from ...services.voice_eval import handlers


router = APIRouter(prefix="/api/projects/{slug}/voice", tags=["Voice Eval"])


@router.get("/engine")
def engine_status(slug: str):
    return handlers.engine_status()


@router.get("/sets")
def list_sets(slug: str):
    return handlers.list_sets(slug)


@router.post("/sets", status_code=201)
def create_set(slug: str, payload: VoiceSetCreate):
    return handlers.create_set(slug, payload)


@router.get("/sets/{set_id}")
def set_detail(slug: str, set_id: str):
    return handlers.set_detail(slug, set_id)


@router.patch("/sets/{set_id}")
def update_set(slug: str, set_id: str, payload: VoiceSetUpdate):
    return handlers.update_set(slug, set_id, payload)


@router.delete("/sets/{set_id}")
def delete_set(slug: str, set_id: str):
    return handlers.delete_set(slug, set_id)


@router.post("/sets/{set_id}/clips", status_code=201)
def upload_clips(slug: str, set_id: str, files: list[UploadFile] = File(..., alias="files[]")):
    return handlers.upload_clips(slug, set_id, files)


@router.patch("/clips/{clip_id}")
def update_clip(slug: str, clip_id: str, payload: VoiceClipUpdate):
    return handlers.update_clip(slug, clip_id, payload)


@router.delete("/clips/{clip_id}")
def delete_clip(slug: str, clip_id: str):
    return handlers.delete_clip(slug, clip_id)


@router.get("/clips/{clip_id}/audio")
def clip_audio(slug: str, clip_id: str):
    audio = handlers.audio_path(slug, clip_id)
    return FileResponse(audio["path"], media_type=audio["mime"], filename=audio["filename"])


@router.post("/sets/{set_id}/runs", status_code=201)
def start_run(slug: str, set_id: str, payload: VoiceRunCreate):
    return handlers.start_run(slug, set_id, payload)


@router.get("/runs")
def list_runs(slug: str, set_id: str | None = None):
    return handlers.list_runs(slug, set_id)


@router.get("/compare")
def compare_runs(slug: str, runs: str = Query(...)):
    run_ids = [item.strip() for item in runs.split(",") if item.strip()]
    return handlers.compare_runs(slug, run_ids)


@router.get("/runs/{run_id}")
def run_detail(slug: str, run_id: str):
    return handlers.run_detail(slug, run_id)


@router.delete("/runs/{run_id}")
def delete_run(slug: str, run_id: str):
    return handlers.delete_run(slug, run_id)
