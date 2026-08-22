import json

from backend.app.assistant import review_log


def test_review_log_writes_jsonl_and_redacts_credentials(tmp_path, monkeypatch):
    path = tmp_path / "assistant-review.jsonl"
    monkeypatch.setattr(review_log, "ASSISTANT_REVIEW_LOG_ENABLED", True)
    monkeypatch.setattr(review_log, "ASSISTANT_REVIEW_LOG_PATH", path)

    review_log.write_review_event(
        "turn.completed",
        session_id="session-1",
        question="Dùng key sk-abcdefghijklmnopqrstuvwxyz để test",
        answer="Đã kiểm tra",
        metadata={"token": "private-token", "safe": "kept"},
    )

    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["event"] == "turn.completed"
    assert records[0]["session_id"] == "session-1"
    assert records[0]["question"] == "Dùng key [credential hidden] để test"
    assert records[0]["answer"] == "Đã kiểm tra"
    assert records[0]["metadata"] == {
        "token": "[credential hidden]",
        "safe": "kept",
    }


def test_review_log_disabled_does_not_create_file(tmp_path, monkeypatch):
    path = tmp_path / "assistant-review.jsonl"
    monkeypatch.setattr(review_log, "ASSISTANT_REVIEW_LOG_ENABLED", False)
    monkeypatch.setattr(review_log, "ASSISTANT_REVIEW_LOG_PATH", path)

    review_log.write_review_event("turn.started", question="hello")

    assert not path.exists()
