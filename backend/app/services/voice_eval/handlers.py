"""Business logic for Voice Eval API routes."""

from __future__ import annotations

import mimetypes
import shutil
import threading
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile

from ...db import check_slug
from ...repositories import voice_eval as voice_repo
from ...schemas.voice_eval import VoiceClipUpdate, VoiceRunCreate, VoiceSetCreate, VoiceSetUpdate
from .engine import execute_run
from .jarvis import JarvisAdapter


UPLOAD_ROOT = Path(__file__).resolve().parents[3] / "voice_uploads"
ALLOWED_EXTENSIONS = {".mp3", ".mp4", ".m4a", ".wav"}
MAX_FILE_BYTES = 25 * 1024 * 1024


def get_adapter() -> JarvisAdapter:
    return JarvisAdapter()


def _set_or_404(slug: str, set_id: str) -> dict[str, Any]:
    item = voice_repo.find_set(slug, set_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Voice set '{set_id}' does not exist")
    return item


def _clip_or_404(slug: str, clip_id: str) -> dict[str, Any]:
    item = voice_repo.find_clip(slug, clip_id)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Voice clip '{clip_id}' does not exist")
    return item


def engine_status() -> dict[str, Any]:
    return get_adapter().engine_status()


def list_sets(slug: str) -> list[dict[str, Any]]:
    check_slug(slug)
    return voice_repo.list_sets(slug)


def create_set(slug: str, payload: VoiceSetCreate) -> dict[str, Any]:
    check_slug(slug)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Voice set name is required")
    return voice_repo.create_set(f"vset-{uuid.uuid4().hex[:10]}", slug, name)


def set_detail(slug: str, set_id: str) -> dict[str, Any]:
    check_slug(slug)
    item = _set_or_404(slug, set_id)
    clips = [
        {key: value for key, value in clip.items() if key != "stored_path"}
        for clip in voice_repo.list_clips(slug, set_id)
    ]
    return {**item, "clips": clips}


def update_set(slug: str, set_id: str, payload: VoiceSetUpdate) -> dict[str, Any]:
    check_slug(slug)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Voice set name is required")
    item = voice_repo.update_set(slug, set_id, name)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Voice set '{set_id}' does not exist")
    return item


def delete_set(slug: str, set_id: str) -> dict[str, bool]:
    check_slug(slug)
    stored_paths = voice_repo.delete_set(slug, set_id)
    if stored_paths is None:
        raise HTTPException(status_code=404, detail=f"Voice set '{set_id}' does not exist")
    for stored_path in stored_paths:
        Path(stored_path).unlink(missing_ok=True)
    shutil.rmtree(UPLOAD_ROOT / slug / set_id, ignore_errors=True)
    return {"ok": True}


def upload_clips(slug: str, set_id: str, files: list[UploadFile]) -> dict[str, Any]:
    check_slug(slug)
    _set_or_404(slug, set_id)
    destination_dir = UPLOAD_ROOT / slug / set_id
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for upload in files:
        filename = Path(upload.filename or "unnamed").name
        extension = Path(filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            rejected.append({"filename": filename, "reason": "unsupported_file_type"})
            continue
        content = upload.file.read(MAX_FILE_BYTES + 1)
        if len(content) > MAX_FILE_BYTES:
            rejected.append({"filename": filename, "reason": "file_too_large"})
            continue
        clip_id = f"vclip-{uuid.uuid4().hex[:10]}"
        destination_dir.mkdir(parents=True, exist_ok=True)
        stored_path = destination_dir / f"{clip_id}{extension}"
        stored_path.write_bytes(content)
        mime = upload.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        try:
            clip = voice_repo.create_clip(
                clip_id,
                set_id,
                slug,
                filename,
                str(stored_path),
                mime,
                len(content),
            )
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise
        accepted.append(clip)
    return {"clips": accepted, "rejected": rejected}


def update_clip(slug: str, clip_id: str, payload: VoiceClipUpdate) -> dict[str, Any]:
    check_slug(slug)
    reference = payload.reference.strip() if payload.reference is not None else None
    item = voice_repo.update_clip_reference(slug, clip_id, reference or None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Voice clip '{clip_id}' does not exist")
    return item


def delete_clip(slug: str, clip_id: str) -> dict[str, bool]:
    check_slug(slug)
    stored_path = voice_repo.delete_clip(slug, clip_id)
    if stored_path is None:
        raise HTTPException(status_code=404, detail=f"Voice clip '{clip_id}' does not exist")
    Path(stored_path).unlink(missing_ok=True)
    return {"ok": True}


def audio_path(slug: str, clip_id: str) -> dict[str, Any]:
    check_slug(slug)
    clip = _clip_or_404(slug, clip_id)
    path = Path(clip["stored_path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored audio file is missing")
    return {"path": path, "mime": clip["mime"], "filename": clip["filename"]}


def start_run(slug: str, set_id: str, payload: VoiceRunCreate) -> dict[str, Any]:
    check_slug(slug)
    voice_set = _set_or_404(slug, set_id)
    annotated = voice_repo.list_clips(slug, set_id, only_annotated=True)
    if not annotated:
        raise HTTPException(status_code=409, detail="Voice set has no annotated clips")
    clips = annotated if payload.only_annotated else voice_repo.list_clips(slug, set_id)
    adapter = get_adapter()
    status = adapter.engine_status()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["error"] or "Jarvis Ear is unavailable")
    config = status["config"]
    run_id = f"vrun-{uuid.uuid4().hex[:10]}"
    name = (payload.name or "").strip() or f"{voice_set['name']} run"
    run = voice_repo.create_run(run_id, set_id, slug, name, config, len(clips))
    threading.Thread(
        target=execute_run,
        args=(slug, run_id, clips, config, adapter),
        daemon=True,
    ).start()
    return run


def list_runs(slug: str, set_id: str | None = None) -> list[dict[str, Any]]:
    check_slug(slug)
    return voice_repo.list_runs(slug, set_id)


def run_detail(slug: str, run_id: str) -> dict[str, Any]:
    check_slug(slug)
    run = voice_repo.find_run(slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Voice run '{run_id}' does not exist")
    return {**run, "results": voice_repo.list_results(run_id)}


def delete_run(slug: str, run_id: str) -> dict[str, bool]:
    check_slug(slug)
    if not voice_repo.delete_run(slug, run_id):
        raise HTTPException(status_code=404, detail=f"Voice run '{run_id}' does not exist")
    return {"ok": True}


def compare_runs(slug: str, run_ids: list[str]) -> dict[str, Any]:
    check_slug(slug)
    if not 2 <= len(run_ids) <= 4 or len(set(run_ids)) != len(run_ids):
        raise HTTPException(status_code=400, detail="Compare requires 2–4 unique run ids")
    found = {run["id"]: run for run in voice_repo.find_runs(slug, run_ids)}
    if set(found) != set(run_ids):
        raise HTTPException(status_code=404, detail="One or more voice runs do not exist")
    ordered = [found[run_id] for run_id in run_ids]
    if len({run["set_id"] for run in ordered}) != 1:
        raise HTTPException(status_code=400, detail="Voice runs must belong to the same set")

    clips: dict[str, dict[str, Any]] = {}
    for run_id in run_ids:
        for result in voice_repo.list_results(run_id):
            clip = clips.setdefault(
                result["clip_id"],
                {
                    "clip_id": result["clip_id"],
                    "filename": result["filename"],
                    "reference": result["reference"],
                    "results": {},
                },
            )
            clip["results"][run_id] = result
    return {"runs": ordered, "clips": list(clips.values())}
