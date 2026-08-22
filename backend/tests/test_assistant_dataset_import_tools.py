import json

from backend.app.assistant.tools import ToolContext, execute_approved_tool, execute_tool, propose_tool
from backend.app.assistant.tools import dataset_import_tools


VIEWER = ToolContext(project_slug="demo", user_id="u1", role="Viewer")
EDITOR = ToolContext(project_slug="demo", user_id="u1", role="Editor")


def staged(**changes):
    return {
        "token": "imp-0123456789abcdef0123456789abcdef",
        "source_file": "answers.csv",
        "columns": ["question", "output", "expected_output"],
        "row_count": 3,
        "reject_count": 1,
        "rejects": [{"line": 4, "reason": "bad row"}],
        "state": "ready",
        "dataset": None,
        "preview_rows": [{"question": "A", "output": "B", "expected_output": "C"}],
        **changes,
    }


def test_import_preview_is_bounded_and_role_recommendation_does_not_map(monkeypatch):
    token = staged()["token"]
    monkeypatch.setattr(dataset_import_tools.import_repo, "get", lambda *_args, **_kwargs: staged())

    preview = execute_tool(VIEWER, "get_dataset_import_draft", json.dumps({"import_token": token}))
    roles = execute_tool(VIEWER, "recommend_dataset_import_roles", json.dumps({"import_token": token}))

    assert preview["ok"] is True
    assert preview["data"]["preview_rows"] == staged()["preview_rows"]
    assert roles["data"]["recommendations"] == {
        "input": "question", "output": "output", "expected": "expected_output"
    }
    assert "không tự map" in roles["data"]["note"]


def test_import_quality_reports_coverage_and_duplicates(monkeypatch):
    token = staged()["token"]
    monkeypatch.setattr(
        dataset_import_tools.import_repo,
        "get_document",
        lambda *_args: {
            "state": "ready",
            "columns": ["question", "output"],
            "rows": [
                {"question": "A", "output": "B"},
                {"question": "A", "output": "B"},
                {"question": "C", "output": ""},
            ],
        },
    )

    result = execute_tool(VIEWER, "inspect_dataset_import_quality", json.dumps({"import_token": token}))

    assert result["ok"] is True
    assert result["data"]["duplicate_group_count"] == 1
    assert result["data"]["duplicate_row_count"] == 2
    output = next(item for item in result["data"]["coverage"] if item["field"] == "output")
    assert output["missing_count"] == 1


def test_commit_import_claims_snapshot_then_consumes_it(monkeypatch):
    item = staged()
    token = item["token"]
    claimed = {
        "token": token,
        "source_file": "answers.csv",
        "columns": ["question", "output"],
        "rows": [{"question": "A", "output": "B"}],
    }
    recorded = {}
    monkeypatch.setattr(dataset_import_tools.import_repo, "get", lambda *_args, **_kwargs: item)
    monkeypatch.setattr(dataset_import_tools.import_repo, "claim", lambda *_args: claimed)
    def import_dataset(_slug, payload):
        recorded["payload"] = payload
        return {"code": "answers", "name": payload.name, "rows": len(payload.rows)}

    monkeypatch.setattr(dataset_import_tools.runs_service, "import_dataset", import_dataset)
    monkeypatch.setattr(
        dataset_import_tools.import_repo,
        "finish",
        lambda *_args: recorded.setdefault("finished", True),
    )

    proposal = propose_tool(EDITOR, "commit_dataset_import", json.dumps({"import_token": token, "name": "Answers"}))
    result = execute_approved_tool(EDITOR, "commit_dataset_import", proposal["arguments"])

    assert proposal["ok"] is True
    assert result["ok"] is True
    assert result["data"]["operation"] == "commit_dataset_import"
    assert recorded["payload"].source_file == "answers.csv"
    assert recorded["finished"] is True


def test_create_empty_dataset_uses_draft_repository(monkeypatch):
    monkeypatch.setattr(
        dataset_import_tools.dataset_repo,
        "create_draft",
        lambda _slug, name, tags, columns: {"code": "empty", "name": name, "tags": tags, "columns": columns},
    )
    proposal = propose_tool(EDITOR, "create_empty_dataset", json.dumps({"name": "Empty", "columns": ["input"]}))
    result = execute_approved_tool(EDITOR, "create_empty_dataset", proposal["arguments"])

    assert proposal["ok"] is True
    assert result["data"]["dataset_code"] == "empty"
    assert result["data"]["row_count"] == 0
