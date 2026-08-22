import json

from backend.app.assistant.tools import ToolContext, execute_approved_tool, propose_tool
from backend.app.assistant.tools import dataset_action_tools


EDITOR = ToolContext(project_slug="demo", user_id="u1", role="Editor")
ADMIN = ToolContext(project_slug="demo", user_id="u1", role="Admin")


def dataset(**changes):
    return {"code": "support", "name": "Support", "status": "draft", "columns": [{"key": "input"}, {"key": "output"}], "tags": [], **changes}


def setup_dataset(monkeypatch, value=None):
    monkeypatch.setattr(dataset_action_tools.dataset_repo, "find_all", lambda _slug: [value or dataset()])


def test_published_dataset_cannot_mutate_rows(monkeypatch):
    setup_dataset(monkeypatch, dataset(status="published"))
    result = propose_tool(EDITOR, "add_dataset_row", json.dumps({"dataset_code": "support", "data": {"input": "hello"}}))
    assert result["ok"] is False
    assert "Published" in result["error"]


def test_update_row_is_patch_not_replacement(monkeypatch):
    setup_dataset(monkeypatch)
    monkeypatch.setattr(dataset_action_tools.dataset_repo, "find_row", lambda *_args: {"row_id": "r1", "data": {"input": "old", "output": "keep"}})
    saved = {}

    def update(_slug, _code, _row_id, payload):
        saved.update(payload.data)
        return {"row": {"row_id": "r1", "data": payload.data}}

    monkeypatch.setattr(dataset_action_tools.runs_service, "update_dataset_row", update)
    arguments = {"dataset_code": "support", "row_id": "r1", "patch": {"input": "new"}}
    assert propose_tool(EDITOR, "update_dataset_row", json.dumps(arguments))["ok"] is True
    result = execute_approved_tool(EDITOR, "update_dataset_row", arguments)
    assert result["ok"] is True
    assert saved == {"input": "new", "output": "keep"}


def test_unknown_row_field_is_rejected(monkeypatch):
    setup_dataset(monkeypatch)
    result = propose_tool(EDITOR, "add_dataset_row", json.dumps({"dataset_code": "support", "data": {"unknown": "x"}}))
    assert result["ok"] is False
    assert "schema" in result["error"]


def test_delete_dataset_checks_online_session(monkeypatch):
    setup_dataset(monkeypatch)
    monkeypatch.setattr(dataset_action_tools.offline_eval_repo, "find_all", lambda _slug: [])
    monkeypatch.setattr(dataset_action_tools.online_session_repo, "find_sessions", lambda _slug: [{"name": "Production", "dataset_code": "support"}])
    result = propose_tool(ADMIN, "delete_dataset", '{"dataset_code":"support"}')
    assert result["ok"] is False
    assert "Online Eval Session" in result["error"]


def test_publish_requires_nonempty_schema_and_rows(monkeypatch):
    setup_dataset(monkeypatch)
    monkeypatch.setattr(dataset_action_tools.dataset_repo, "count_rows", lambda *_args: 0)
    result = propose_tool(EDITOR, "publish_dataset", '{"dataset_code":"support"}')
    assert result["ok"] is False
    assert "ít nhất 1 row" in result["error"]
