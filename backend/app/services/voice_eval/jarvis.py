"""Adapter for the Jarvis Ear file-transcription CLI."""

from __future__ import annotations

import json
import os
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any


DEFAULT_BIN = "~/jarvis/ear/.build/Jarvis Ear.app/Contents/MacOS/jarvis-ear"
DEFAULT_CONFIG = "~/.config/jarvis/config.toml"
DEFAULTS: dict[str, Any] = {
    "locale": "en-US",
    "wake_words": ["jarvis", "javis"],
    "silence_ms": 800,
    "follow_ms": 5000,
}
Runner = Callable[..., Any]


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    config_path = Path(path or os.environ.get("JARVIS_CONFIG", DEFAULT_CONFIG)).expanduser()
    with config_path.open("rb") as handle:
        raw = tomllib.load(handle)
    wake_words = raw.get("wake_words", DEFAULTS["wake_words"])
    if not isinstance(wake_words, list) or not all(isinstance(item, str) for item in wake_words):
        raise ValueError("wake_words must be a list of strings")
    return {
        "locale": str(raw.get("locale", DEFAULTS["locale"])),
        "wake_words": wake_words,
        "silence_ms": int(raw.get("silence_ms", DEFAULTS["silence_ms"])),
        "follow_ms": int(raw.get("follow_ms", DEFAULTS["follow_ms"])),
    }


class JarvisAdapter:
    def __init__(
        self,
        *,
        runner: Runner = subprocess.run,
        bin_path: str | Path | None = None,
        config_path: str | Path | None = None,
    ) -> None:
        self.runner = runner
        self.bin_path = Path(bin_path or os.environ.get("JARVIS_EAR_BIN", DEFAULT_BIN)).expanduser()
        self.config_path = Path(config_path or os.environ.get("JARVIS_CONFIG", DEFAULT_CONFIG)).expanduser()

    def config(self) -> dict[str, Any]:
        return load_config(self.config_path)

    def command(self, audio_path: str | Path, config: dict[str, Any] | None = None) -> list[str]:
        active = config or self.config()
        return [
            str(self.bin_path),
            "--transcribe-file",
            str(Path(audio_path).resolve()),
            "--locale",
            str(active["locale"]),
            "--wake",
            ",".join(active["wake_words"]),
            "--silence-ms",
            str(active["silence_ms"]),
            "--follow-ms",
            str(active["follow_ms"]),
        ]

    @staticmethod
    def _parse_stdout(stdout: str) -> dict[str, Any]:
        lines = [line for line in stdout.splitlines() if line.strip()]
        if len(lines) != 1:
            raise ValueError(f"Expected one JSON line from jarvis-ear, received {len(lines)}")
        payload = json.loads(lines[0])
        if not isinstance(payload, dict) or not isinstance(payload.get("ok"), bool):
            raise ValueError("jarvis-ear returned an invalid JSON payload")
        return payload

    def transcribe(self, audio_path: str | Path, config: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            completed = self.runner(
                self.command(audio_path, config),
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "timeout", "message": "jarvis-ear exceeded 90 s"}
        except OSError as error:
            return {"ok": False, "error": "recognition_failed", "message": str(error)}
        try:
            payload = self._parse_stdout(completed.stdout or "")
        except (ValueError, json.JSONDecodeError) as error:
            detail = (completed.stderr or "").strip()
            message = f"Invalid jarvis-ear output: {error}"
            if detail:
                message += f"; stderr: {detail}"
            return {"ok": False, "error": "recognition_failed", "message": message}
        if completed.returncode != 0 and payload.get("ok") is not False:
            return {
                "ok": False,
                "error": "recognition_failed",
                "message": f"jarvis-ear exited with status {completed.returncode}",
            }
        return payload

    def engine_status(self) -> dict[str, Any]:
        try:
            config = self.config()
        except (OSError, ValueError, tomllib.TOMLDecodeError) as error:
            return {
                "available": False,
                "bin_path": str(self.bin_path),
                "config": dict(DEFAULTS),
                "error": f"Cannot read Jarvis config: {error}",
            }
        if not self.bin_path.is_file() or not os.access(self.bin_path, os.X_OK):
            return {
                "available": False,
                "bin_path": str(self.bin_path),
                "config": config,
                "error": "Jarvis Ear binary is missing or not executable",
            }
        probe_path = Path("/tmp/jarvis-voice-eval-engine-probe-missing")
        result = self.transcribe(probe_path, config)
        available = result.get("error") == "file_not_found"
        return {
            "available": available,
            "bin_path": str(self.bin_path),
            "config": config,
            "error": None if available else result.get("message", "Jarvis Ear probe failed"),
        }


def engine_status(*, runner: Runner = subprocess.run) -> dict[str, Any]:
    return JarvisAdapter(runner=runner).engine_status()
