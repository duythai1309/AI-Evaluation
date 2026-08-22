import json

import pytest

from backend.app.assistant.tools import ToolContext, execute_tool, propose_tool
from backend.app.assistant.tools import setup_tools


VIEWER = ToolContext(project_slug="demo", user_id="u1", role="Viewer")
EDITOR = ToolContext(project_slug="demo", user_id="u1", role="Editor")
ADMIN = ToolContext(project_slug="demo", user_id="u1", role="Admin")


def model(**changes):
    return {
        "code": "judge", "name": "Judge", "provider": "OpenAI", "model_id": "gpt-4o-mini",
        "base_url": None, "has_api_key": True, "enabled": True, "last_test": "0.2 s",
        "last_test_at": None, "temperature": None, "max_tokens": None, "top_p": None,
        "top_k": None, "reasoning_effort": None, "stop_sequences": None, **changes,
    }


def connector(**changes):
    return {
        "id": "c-1", "name": "Customer App", "type": "http", "method": "POST",
        "endpoint": "https://api.example.com/chat", "status": "connected", "last_test": "0.3 s",
        "last_test_at": None, "auth_type": "bearer", "auth_config": {"token": "super-secret"},
        "headers": {"Authorization": "Bearer super-secret", "X-Trace": "on"},
        "body_template": '{"message":"{{input}}"}', "output_path": "$.answer", **changes,
    }


def test_get_connector_never_returns_auth_or_template_contents(monkeypatch):
    monkeypatch.setattr(setup_tools.connector_repo, "find_one", lambda *_args: connector())
    result = execute_tool(VIEWER, "get_connector", json.dumps({"connector_id": "c-1"}))
    assert result["ok"] is True
    data = result["data"]
    assert data["auth_type"] == "bearer"
    assert data["header_names"] == ["Authorization", "X-Trace"]
    assert "auth_config" not in data
    assert "body_template" not in data
    assert "super-secret" not in json.dumps(data)


def test_create_connector_rejects_query_credentials_before_proposal():
    result = propose_tool(
        EDITOR,
        "create_connector",
        json.dumps({"name": "Bad", "endpoint_url": "https://api.example.com/chat?token=secret"}),
    )
    assert result["ok"] is False
    assert "query string" in result["error"]


def test_create_model_is_disabled_and_has_no_api_key(monkeypatch):
    received = {}
    monkeypatch.setattr(setup_tools.model_service, "create_model", lambda _slug, payload: received.setdefault("payload", payload) or model(code=payload.code, name=payload.name))
    # `setdefault` returns payload, so use a normal callback to keep the assertion readable.
    def create(_slug, payload):
        received["payload"] = payload
        return model(code=payload.code, name=payload.name)
    monkeypatch.setattr(setup_tools.model_service, "create_model", create)
    args = {"name": "New judge", "code": "new-judge", "provider": "OpenAI", "model_id": "gpt-4o-mini"}
    proposal = propose_tool(EDITOR, "create_llm_model", json.dumps(args))
    assert proposal["ok"] is True
    result = setup_tools.create_model_action(EDITOR, setup_tools.CreateModelInput(**args))
    assert result["operation"] == "create_model"
    assert received["payload"].enabled is False
    assert received["payload"].api_key is None


def test_model_base_url_rejects_credentials_and_prod_http(monkeypatch):
    with pytest.raises(ValueError, match="credential"):
        setup_tools.CreateModelInput(
            name="Unsafe", code="unsafe", provider="Azure", model_id="x",
            base_url="https://user:pass@example.com/v1",
        )
    monkeypatch.setattr(setup_tools, "APP_ENV", "prod")
    with pytest.raises(ValueError, match="HTTPS"):
        setup_tools.CreateModelInput(
            name="Unsafe", code="unsafe", provider="Azure", model_id="x",
            base_url="http://example.com/v1",
        )


def test_delete_connector_blocks_online_session_dependency(monkeypatch):
    monkeypatch.setattr(setup_tools.connector_repo, "find_one", lambda *_args: connector())
    monkeypatch.setattr(
        setup_tools.online_session_repo,
        "find_sessions",
        lambda _slug: [{"id": "ses-1", "name": "Production", "status": "active", "connector_id": "c-1"}],
    )
    result = propose_tool(ADMIN, "delete_connector", json.dumps({"connector_id": "c-1"}))
    assert result["ok"] is False
    assert "Online Eval Session" in result["error"]


def test_specific_connector_intent_is_validated_without_network_call(monkeypatch):
    monkeypatch.setattr(setup_tools.connector_repo, "find_one", lambda *_args: connector(body_template="{{unknown}}"))
    result = execute_tool(VIEWER, "validate_connector_config", json.dumps({"connector_id": "c-1"}))
    assert result["ok"] is True
    assert result["data"]["ready"] is False
    assert "{{input}}" in result["data"]["problems"][0]
