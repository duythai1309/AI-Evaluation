from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.app.api.routes import assistant as assistant_api
from backend.app.schemas.assistant import AssistantSessionModelUpdate, AssistantToolDecision


def _request(role="Editor"):
    return SimpleNamespace(
        state=SimpleNamespace(user={"id": "u1"}, role=role)
    )


def _proposal(status="proposed"):
    return {
        "id": "call-1",
        "session_id": "s1",
        "name": "retry_failed_run_samples",
        "arguments": {"run_id": "run-1"},
        "status": status,
        "requires_approval": True,
    }


def _base_mocks(monkeypatch):
    monkeypatch.setattr(assistant_api, "ASSISTANT_ENABLED", True)
    monkeypatch.setattr(
        assistant_api,
        "_session_or_404",
        lambda session_id, slug, user_id: {"id": session_id},
    )
    monkeypatch.setattr(
        assistant_api.assistant_repo,
        "find_tool_call",
        lambda *_args: _proposal(),
    )
    monkeypatch.setattr(
        assistant_api,
        "tool_minimum_role",
        lambda _name: "Editor",
    )


def test_viewer_cannot_approve_action(monkeypatch):
    _base_mocks(monkeypatch)
    monkeypatch.setattr(
        assistant_api.assistant_repo,
        "decide_tool_call",
        lambda *_args: (_ for _ in ()).throw(AssertionError("proposal must not be claimed")),
    )

    with pytest.raises(HTTPException) as error:
        assistant_api.decide_tool(
            "demo",
            "s1",
            AssistantToolDecision(tool_call_id="call-1", decision="approve"),
            _request("Viewer"),
        )
    assert error.value.status_code == 403


def test_approved_action_starts_one_background_worker(monkeypatch):
    _base_mocks(monkeypatch)
    started = []
    monkeypatch.setattr(
        assistant_api.assistant_repo,
        "decide_tool_call",
        lambda *_args: (_proposal("running"), True),
    )
    monkeypatch.setattr(
        assistant_api,
        "start_approved_action",
        lambda **kwargs: started.append(kwargs),
    )

    result = assistant_api.decide_tool(
        "demo",
        "s1",
        AssistantToolDecision(tool_call_id="call-1", decision="approve"),
        _request("Editor"),
    )

    assert started == [
        {
            "session_id": "s1",
            "tool_call_id": "call-1",
            "project_slug": "demo",
            "user_id": "u1",
            "role": "Editor",
        }
    ]
    assert result["idempotent"] is False
    assert result["tool_call"]["status"] == "running"
    assert result["assistant_message"] is None


def test_repeated_decision_does_not_execute_action_again(monkeypatch):
    _base_mocks(monkeypatch)
    monkeypatch.setattr(
        assistant_api.assistant_repo,
        "decide_tool_call",
        lambda *_args: (_proposal("succeeded"), False),
    )
    monkeypatch.setattr(
        assistant_api,
        "start_approved_action",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("action executed twice")),
    )

    result = assistant_api.decide_tool(
        "demo",
        "s1",
        AssistantToolDecision(tool_call_id="call-1", decision="approve"),
        _request("Editor"),
    )
    assert result["idempotent"] is True
    assert result["assistant_message"] is None


def test_change_model_keeps_session_and_updates_next_turn(monkeypatch):
    monkeypatch.setattr(assistant_api, "ASSISTANT_ENABLED", True)
    monkeypatch.setattr(
        assistant_api,
        "_session_or_404",
        lambda session_id, slug, user_id: {"id": session_id, "model_code": "old"},
    )
    monkeypatch.setattr(assistant_api, "_find_chat_model", lambda slug, code: object())
    seen = {}

    def update(session_id, slug, user_id, model_code):
        seen.update(
            session_id=session_id, slug=slug, user_id=user_id, model_code=model_code
        )
        return {"id": session_id, "model_code": model_code}

    monkeypatch.setattr(assistant_api.assistant_repo, "update_session_model", update)
    result = assistant_api.update_session_model(
        "demo",
        "s1",
        AssistantSessionModelUpdate(model_code="judge-2"),
        _request(),
    )

    assert result["model_code"] == "judge-2"
    assert seen == {
        "session_id": "s1", "slug": "demo", "user_id": "u1", "model_code": "judge-2"
    }


def test_change_model_rejects_unusable_model(monkeypatch):
    monkeypatch.setattr(assistant_api, "ASSISTANT_ENABLED", True)
    monkeypatch.setattr(
        assistant_api,
        "_session_or_404",
        lambda session_id, slug, user_id: {"id": session_id},
    )
    monkeypatch.setattr(assistant_api, "_find_chat_model", lambda slug, code: None)
    monkeypatch.setattr(
        assistant_api.assistant_repo,
        "update_session_model",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not update")),
    )

    with pytest.raises(HTTPException) as error:
        assistant_api.update_session_model(
            "demo",
            "s1",
            AssistantSessionModelUpdate(model_code="disabled"),
            _request(),
        )
    assert error.value.status_code == 422
