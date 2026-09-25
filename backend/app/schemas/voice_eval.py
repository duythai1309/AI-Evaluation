"""Pydantic contracts for Voice Eval."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class VoiceSetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class VoiceSetUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class VoiceClipUpdate(BaseModel):
    reference: str | None = None


class VoiceRunCreate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    only_annotated: bool = True


class VoiceClip(BaseModel):
    id: str
    set_id: str
    filename: str
    mime: str
    size_bytes: int
    reference: str | None = None
    annotated_at: datetime | None = None
    created_at: datetime


class VoiceRun(BaseModel):
    id: str
    set_id: str
    name: str
    status: str
    jarvis_config: dict[str, Any]
    clips_total: int
    done_count: int
    error_count: int
    wer: float | None = None
    cer: float | None = None
    wake_accuracy: float | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


class VoiceResult(BaseModel):
    clip_id: str
    filename: str
    reference: str | None = None
    hypothesis: str | None = None
    command: str | None = None
    wake_detected: bool | None = None
    wake_expected: bool | None = None
    ref_words: int
    subs: int
    dels: int
    ins: int
    wer: float | None = None
    cer: float | None = None
    alignment: list[dict[str, Any]]
    error: str | None = None
    latency_ms: int | None = None
