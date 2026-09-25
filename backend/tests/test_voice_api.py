import json
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.routes.voice_eval import router
from backend.app.services.voice_eval import engine, handlers
from backend.app.services.voice_eval.jarvis import JarvisAdapter


class FakeVoiceRepository:
    def __init__(self):
        self.sets = {}
        self.clips = {}
        self.runs = {}
        self.results = {}

    @staticmethod
    def now():
        return datetime.now(timezone.utc)

    def create_set(self, set_id, slug, name):
        item = {"id": set_id, "project_slug": slug, "name": name, "created_at": self.now()}
        self.sets[set_id] = item
        return {key: item[key] for key in ("id", "name", "created_at")}

    def find_set(self, slug, set_id):
        item = self.sets.get(set_id)
        if not item or item["project_slug"] != slug:
            return None
        return {key: item[key] for key in ("id", "name", "created_at")}

    def update_set(self, slug, set_id, name):
        item = self.sets.get(set_id)
        if not item or item["project_slug"] != slug:
            return None
        item["name"] = name
        return self.find_set(slug, set_id)

    def delete_set(self, slug, set_id):
        if self.find_set(slug, set_id) is None:
            return None
        paths = [clip["stored_path"] for clip in self.clips.values() if clip["set_id"] == set_id]
        clip_ids = {clip_id for clip_id, clip in self.clips.items() if clip["set_id"] == set_id}
        run_ids = {run_id for run_id, run in self.runs.items() if run["set_id"] == set_id}
        self.clips = {key: value for key, value in self.clips.items() if key not in clip_ids}
        self.runs = {key: value for key, value in self.runs.items() if key not in run_ids}
        self.results = {
            key: value for key, value in self.results.items() if value["run_id"] not in run_ids
        }
        del self.sets[set_id]
        return paths

    def list_sets(self, slug):
        return [
            {
                **self.find_set(slug, item["id"]),
                "clips_total": sum(clip["set_id"] == item["id"] for clip in self.clips.values()),
                "annotated_count": sum(
                    clip["set_id"] == item["id"] and bool(clip.get("reference"))
                    for clip in self.clips.values()
                ),
                "last_run": None,
            }
            for item in self.sets.values()
            if item["project_slug"] == slug
        ]

    def create_clip(self, clip_id, set_id, slug, filename, stored_path, mime, size_bytes):
        item = {
            "id": clip_id,
            "set_id": set_id,
            "project_slug": slug,
            "filename": filename,
            "stored_path": stored_path,
            "mime": mime,
            "size_bytes": size_bytes,
            "reference": None,
            "annotated_at": None,
            "created_at": self.now(),
        }
        self.clips[clip_id] = item
        return {key: value for key, value in item.items() if key not in {"project_slug", "stored_path"}}

    def list_clips(self, slug, set_id, only_annotated=False):
        return [
            dict(clip)
            for clip in self.clips.values()
            if clip["project_slug"] == slug
            and clip["set_id"] == set_id
            and (not only_annotated or bool(clip.get("reference")))
        ]

    def find_clip(self, slug, clip_id):
        clip = self.clips.get(clip_id)
        return dict(clip) if clip and clip["project_slug"] == slug else None

    def update_clip_reference(self, slug, clip_id, reference):
        clip = self.clips.get(clip_id)
        if not clip or clip["project_slug"] != slug:
            return None
        clip["reference"] = reference
        clip["annotated_at"] = self.now() if reference else None
        return {key: value for key, value in clip.items() if key not in {"project_slug", "stored_path"}}

    def delete_clip(self, slug, clip_id):
        clip = self.clips.get(clip_id)
        if not clip or clip["project_slug"] != slug:
            return None
        del self.clips[clip_id]
        return clip["stored_path"]

    def create_run(self, run_id, set_id, slug, name, jarvis_config, clips_total):
        item = {
            "id": run_id,
            "set_id": set_id,
            "project_slug": slug,
            "name": name,
            "status": "queued",
            "jarvis_config": jarvis_config,
            "clips_total": clips_total,
            "done_count": 0,
            "error_count": 0,
            "wer": None,
            "cer": None,
            "wake_accuracy": None,
            "error": None,
            "created_at": self.now(),
            "finished_at": None,
        }
        self.runs[run_id] = item
        return {key: value for key, value in item.items() if key != "project_slug"}

    def update_run(self, run_id, **fields):
        self.runs[run_id].update(fields)

    def list_runs(self, slug, set_id=None):
        return [
            {key: value for key, value in run.items() if key != "project_slug"}
            for run in self.runs.values()
            if run["project_slug"] == slug and (set_id is None or run["set_id"] == set_id)
        ]

    def find_run(self, slug, run_id):
        run = self.runs.get(run_id)
        if not run or run["project_slug"] != slug:
            return None
        return {key: value for key, value in run.items() if key != "project_slug"}

    def delete_run(self, slug, run_id):
        if self.find_run(slug, run_id) is None:
            return False
        del self.runs[run_id]
        return True

    def save_result(self, result_id, run_id, clip_id, result):
        self.results[(run_id, clip_id)] = {
            **result,
            "id": result_id,
            "run_id": run_id,
            "clip_id": clip_id,
        }

    def list_results(self, run_id):
        output = []
        for (saved_run_id, clip_id), result in self.results.items():
            if saved_run_id != run_id:
                continue
            clip = self.clips[clip_id]
            output.append(
                {
                    **result,
                    "filename": clip["filename"],
                    "reference": clip["reference"],
                }
            )
        return output

    def find_runs(self, slug, run_ids):
        return [self.find_run(slug, run_id) for run_id in run_ids if self.find_run(slug, run_id)]


def _wait_for_done(client, run_id):
    for _ in range(100):
        response = client.get(f"/api/projects/demo/voice/runs/{run_id}")
        assert response.status_code == 200
        if response.json()["status"] in {"done", "failed"}:
            return response.json()
        time.sleep(0.01)
    raise AssertionError("voice run did not finish")


def test_voice_api_workflow_with_fake_jarvis_runner(monkeypatch, tmp_path):
    repository = FakeVoiceRepository()
    monkeypatch.setattr(handlers, "voice_repo", repository)
    monkeypatch.setattr(engine, "voice_repo", repository)
    monkeypatch.setattr(handlers, "check_slug", lambda _slug: None)
    monkeypatch.setattr(handlers, "UPLOAD_ROOT", tmp_path / "voice_uploads")

    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        if "engine-probe-missing" in command[2]:
            payload = {"ok": False, "error": "file_not_found", "message": "probe"}
            return SimpleNamespace(returncode=1, stdout=json.dumps(payload) + "\n", stderr="")
        payload = {
            "ok": True,
            "transcript": "Jarvis open Safari",
            "command": "open Safari",
            "wake_detected": True,
            "engine": "SFSpeechRecognizer",
            "on_device": False,
            "locale": "en-US",
            "duration_ms": 1200,
            "elapsed_ms": 450,
        }
        return SimpleNamespace(returncode=0, stdout=json.dumps(payload) + "\n", stderr="")

    adapter = JarvisAdapter(runner=runner)
    monkeypatch.setattr(handlers, "get_adapter", lambda: adapter)

    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    engine_response = client.get("/api/projects/demo/voice/engine")
    assert engine_response.status_code == 200
    assert engine_response.json()["available"] is True

    created_set = client.post("/api/projects/demo/voice/sets", json={"name": "Commands"})
    assert created_set.status_code == 201
    set_id = created_set.json()["id"]

    uploaded = client.post(
        f"/api/projects/demo/voice/sets/{set_id}/clips",
        files=[
            ("files", ("command.wav", b"RIFF fake audio", "audio/wav")),
            ("files", ("notes.txt", b"no", "text/plain")),
        ],
    )
    assert uploaded.status_code == 201
    body = uploaded.json()
    assert len(body["clips"]) == 1
    assert body["rejected"] == [{"filename": "notes.txt", "reason": "unsupported_file_type"}]
    clip_id = body["clips"][0]["id"]
    stored_path = Path(repository.clips[clip_id]["stored_path"])
    assert stored_path.is_file()

    annotated = client.patch(
        f"/api/projects/demo/voice/clips/{clip_id}",
        json={"reference": "Jarvis open Safari"},
    )
    assert annotated.status_code == 200
    assert annotated.json()["annotated_at"] is not None

    run_ids = []
    for name in ("Baseline", "Repeat"):
        started = client.post(
            f"/api/projects/demo/voice/sets/{set_id}/runs",
            json={"name": name, "only_annotated": True},
        )
        assert started.status_code == 201
        run_ids.append(started.json()["id"])
        detail = _wait_for_done(client, run_ids[-1])
        assert detail["status"] == "done"
        assert detail["wer"] == 0
        assert detail["wake_accuracy"] == 1
        assert detail["results"][0]["command"] == "open Safari"

    comparison = client.get(
        "/api/projects/demo/voice/compare",
        params={"runs": ",".join(run_ids)},
    )
    assert comparison.status_code == 200
    assert [run["id"] for run in comparison.json()["runs"]] == run_ids
    assert comparison.json()["clips"][0]["results"].keys() == set(run_ids)

    deleted = client.delete(f"/api/projects/demo/voice/sets/{set_id}")
    assert deleted.status_code == 200
    assert deleted.json() == {"ok": True}
    assert not stored_path.exists()
    assert any(call[1]["timeout"] == 90 for call in calls if "engine-probe-missing" not in call[0][2])


def test_run_result_keeps_reference_snapshot(monkeypatch):
    saved = []

    class Repo:
        def update_run(self, run_id, **fields):
            pass

        def save_result(self, result_id, run_id, clip_id, result):
            saved.append(result)

    class Adapter:
        def transcribe(self, path, config):
            return {"ok": True, "transcript": "jarvis open safari", "wake_detected": True}

    monkeypatch.setattr(engine, "voice_repo", Repo())
    clip = {"id": "c1", "stored_path": "/tmp/x.m4a", "reference": "Jarvis, open Safari"}
    engine.execute_run("travel", "r1", [clip], {"wake_words": ["jarvis"]}, Adapter())
    clip["reference"] = "edited later"

    assert saved[0]["reference"] == "Jarvis, open Safari"
