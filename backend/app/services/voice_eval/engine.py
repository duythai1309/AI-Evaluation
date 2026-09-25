"""Sequential background execution for Voice Eval runs."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from ...repositories import voice_eval as voice_repo
from .jarvis import JarvisAdapter
from .scoring import aggregate_scores, score_transcript, wake_expected


def execute_run(
    slug: str,
    run_id: str,
    clips: list[dict[str, Any]],
    config: dict[str, Any],
    adapter: JarvisAdapter,
) -> None:
    score_rows: list[dict[str, Any]] = []
    done_count = 0
    error_count = 0
    voice_repo.update_run(run_id, status="running")
    try:
        for clip in clips:
            response = adapter.transcribe(clip["stored_path"], config)
            expected_wake = wake_expected(clip.get("reference"), config["wake_words"])
            reference = clip.get("reference")
            if response.get("ok"):
                hypothesis = response.get("transcript") or ""
                score = score_transcript(clip.get("reference"), hypothesis)
                result = {
                    **score,
                    "hypothesis": hypothesis,
                    "command": response.get("command"),
                    "wake_detected": response.get("wake_detected"),
                    "wake_expected": expected_wake,
                    "latency_ms": response.get("elapsed_ms"),
                    "engine_meta": {
                        key: response.get(key)
                        for key in ("engine", "on_device", "locale", "duration_ms", "elapsed_ms")
                        if key in response
                    },
                }
            else:
                result = {
                    "hypothesis": None,
                    "command": None,
                    "wake_detected": None,
                    "wake_expected": expected_wake,
                    "ref_words": 0,
                    "subs": 0,
                    "dels": 0,
                    "ins": 0,
                    "wer": None,
                    "cer": None,
                    "alignment": [],
                    "ref_chars": 0,
                    "char_edits": 0,
                    "engine_meta": {"message": response.get("message")},
                    "error": response.get("error") or "recognition_failed",
                    "latency_ms": None,
                }
            result["reference"] = reference  # snapshot: sửa nhãn sau này không làm lệch kết quả cũ
            voice_repo.save_result(f"vresult-{uuid.uuid4().hex[:10]}", run_id, clip["id"], result)
            score_rows.append(result)
            done_count += 1
            if result.get("error"):
                error_count += 1
            voice_repo.update_run(run_id, done_count=done_count, error_count=error_count)

        totals = aggregate_scores(score_rows)
        voice_repo.update_run(
            run_id,
            status="done",
            done_count=done_count,
            error_count=error_count,
            wer=totals["wer"],
            cer=totals["cer"],
            wake_accuracy=totals["wake_accuracy"],
            finished_at=datetime.now(timezone.utc),
        )
    except Exception as error:
        voice_repo.update_run(
            run_id,
            status="failed",
            done_count=done_count,
            error_count=error_count,
            error=str(error),
            finished_at=datetime.now(timezone.utc),
        )
