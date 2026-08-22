from fastapi import HTTPException

from backend.app.assistant.tools import ToolContext, execute_tool
from backend.app.assistant.tools import read_tools
from backend.app.assistant.tools import evaluation_set_tools


def context():
    return ToolContext(project_slug="demo", user_id="u1", role="Viewer")


def install_ready_project(monkeypatch):
    monkeypatch.setattr(
        read_tools.model_repo,
        "find_all",
        lambda _slug: [{"code": "judge", "name": "Judge", "enabled": True, "has_api_key": True}],
    )
    monkeypatch.setattr(read_tools, "_resolve_judge", lambda *_args: ("openai/judge", {}, "Judge"))
    monkeypatch.setattr(read_tools.connector_repo, "find_all", lambda _slug: [{"id": "c1", "name": "App", "status": "connected"}])
    monkeypatch.setattr(
        read_tools.eval_target,
        "catalog",
        lambda _slug: [{"code": "accuracy", "name": "Accuracy", "ready": True, "status": "active"}],
    )
    monkeypatch.setattr(
        read_tools.evaluation_set_repo,
        "find_all",
        lambda _slug: [{"id": "set-1", "name": "Quality"}],
    )
    monkeypatch.setattr(
        evaluation_set_tools,
        "validate_evaluation_set",
        lambda *_args: {"valid": True, "errors": [], "warnings": []},
    )
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_all",
        lambda _slug: [{"code": "support", "name": "Support", "status": "published", "columns": [{"key": "input"}]}],
    )
    monkeypatch.setattr(read_tools.dataset_repo, "count_rows", lambda *_args: 20)
    monkeypatch.setattr(read_tools.offline_eval_repo, "find_all", lambda _slug: [{"id": "run-1", "name": "Done", "status": "done"}])


def test_diagnose_project_readiness_reports_ready_project(monkeypatch):
    install_ready_project(monkeypatch)

    result = execute_tool(context(), "diagnose_project_readiness", "{}")

    assert result["ok"] is True
    assert result["data"]["status"] == "ready"
    assert result["data"]["summary"]["issue_count"] == 0
    assert result["data"]["readiness"]["models"]["judge_ready"] == 1


def test_diagnose_project_readiness_prioritizes_blockers_and_hides_raw_errors(monkeypatch):
    install_ready_project(monkeypatch)
    monkeypatch.setattr(
        read_tools.model_repo,
        "find_all",
        lambda _slug: [{"code": "judge", "name": "Judge", "enabled": True, "has_api_key": False}],
    )
    monkeypatch.setattr(
        read_tools,
        "_resolve_judge",
        lambda *_args: (_ for _ in ()).throw(HTTPException(status_code=503, detail="sk-secret-value")),
    )
    monkeypatch.setattr(read_tools.connector_repo, "find_all", lambda _slug: [{"id": "c1", "name": "App", "status": "error"}])
    monkeypatch.setattr(
        evaluation_set_tools,
        "validate_evaluation_set",
        lambda *_args: {"valid": False, "errors": [{"code": "missing_evaluator"}], "warnings": []},
    )
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_all",
        lambda _slug: [{"code": "empty", "name": "Empty", "columns": [], "status": "draft"}],
    )
    monkeypatch.setattr(read_tools.dataset_repo, "count_rows", lambda *_args: 0)
    monkeypatch.setattr(read_tools.offline_eval_repo, "find_all", lambda _slug: [{"id": "bad", "name": "Bad run", "status": "failed"}])

    result = execute_tool(context(), "diagnose_project_readiness", {"issue_limit": 20})

    assert result["ok"] is True
    data = result["data"]
    assert data["status"] == "blocked"
    assert data["summary"]["blocker_count"] == 3
    codes = {issue["code"] for issue in data["issues"]}
    assert {"evaluation_set_missing_evaluator", "dataset_missing_schema", "dataset_empty"} <= codes
    assert "sk-secret-value" not in str(data)
