from fastapi import HTTPException

from backend.app.assistant.tools import (
    ToolContext,
    execute_approved_tool,
    execute_tool,
    propose_tool,
)
from backend.app.assistant.tools import offline_eval_tools as tools


DATASET = {
    "code": "assistant-regression",
    "name": "Assistant Regression",
    "status": "published",
    "version": "v1",
    "columns": [
        {"key": "question"},
        {"key": "answer"},
        {"key": "expected_answer"},
        {"key": "scope spec"},
    ],
}
EVALUATION_SET = {
    "id": "set-quality",
    "name": "Assistant Quality",
    "version": "v1.0",
    "evaluator_count": 2,
}
MODEL = {
    "id": "model-1",
    "code": "judge-1",
    "name": "Primary Judge",
    "provider": "OpenAI",
    "model_id": "gpt-5-mini",
    "enabled": True,
    "has_api_key": True,
}


def context(role="Viewer"):
    return ToolContext(project_slug="demo", user_id="u1", role=role)


def install_resources(monkeypatch):
    monkeypatch.setattr(tools.dataset_repo, "find_all", lambda _slug: [DATASET])
    monkeypatch.setattr(tools.dataset_repo, "count_rows", lambda _slug, _code: 25)
    monkeypatch.setattr(
        tools.evaluation_set_repo, "find_all", lambda _slug: [EVALUATION_SET]
    )
    monkeypatch.setattr(tools.model_repo, "find_all", lambda _slug: [MODEL])
    monkeypatch.setattr(
        tools,
        "input_requirements",
        lambda _slug, _set_id: {
            "set_name": "Assistant Quality",
            "unknown_evaluators": [],
            "requirements": [
                {"field": "question", "source": "input", "evaluators": ["helpfulness"]},
                {"field": "scope_spec", "source": "column", "evaluators": ["off-topic"]},
            ],
        },
    )
    monkeypatch.setattr(
        tools,
        "_resolve_judge",
        lambda _slug, _code: ("openai/gpt-5-mini", {"secret": "hidden"}, "Primary Judge"),
    )


def readiness_arguments(**overrides):
    payload = {
        "dataset_code": "Assistant Regression",
        "evaluation_set_id": "Assistant Quality",
        "mapping": {
            "input": "question",
            "output": "answer",
            "expected": "expected_answer",
            "extra": {"scope_spec": "scope spec"},
        },
        "sample_limit": 10,
        "model_code": "Primary Judge",
    }
    payload.update(overrides)
    return payload


def test_lists_runs_and_canonical_offline_resources(monkeypatch):
    install_resources(monkeypatch)
    monkeypatch.setattr(
        tools.offline_eval_repo,
        "find_all",
        lambda _slug: [{
            "id": "run-1",
            "name": "Assistant eval",
            "dataset": "Assistant Regression",
            "dataset_code": "assistant-regression",
            "evaluator_set": "Assistant Quality",
            "status": "done",
            "rows_total": 25,
            "done_count": 25,
            "avg_score": 0.8,
        }],
    )

    runs = execute_tool(context(), "list_offline_runs", "{}")
    datasets = execute_tool(context(), "list_offline_run_datasets", "{}")
    models = execute_tool(context(), "list_available_judge_models", "{}")

    assert runs["data"]["items"][0]["id"] == "run-1"
    assert datasets["data"]["items"][0]["row_count"] == 25
    assert models["data"]["items"][0]["judge_ready"] is True
    assert "api_key" not in models["data"]["items"][0]
    assert "base_url" not in models["data"]["items"][0]


def test_recommends_exact_mapping_without_confusing_expected_as_output(monkeypatch):
    install_resources(monkeypatch)

    result = execute_tool(
        context(),
        "recommend_offline_run_mapping",
        '{"dataset_code":"Assistant Regression","evaluation_set_id":"Assistant Quality"}',
    )

    mapping = result["data"]["recommended_mapping"]
    assert mapping["input"] == "question"
    assert mapping["output"] == "answer"
    assert mapping["expected"] == "expected_answer"
    assert mapping["extra"] == {"scope_spec": "scope spec"}
    assert result["data"]["unresolved_requirements"] == []


def test_readiness_validates_exact_configuration_and_estimates_calls(monkeypatch):
    install_resources(monkeypatch)

    result = tools.inspect_offline_run_readiness(
        context(), tools.InspectRunReadinessInput(**readiness_arguments())
    )

    assert result["ready"] is True
    assert result["dataset"]["code"] == "assistant-regression"
    assert result["evaluation_set"]["id"] == "set-quality"
    assert result["effective_rows"] == 10
    assert result["estimated_evaluator_calls_upper_bound"] == 20


def test_readiness_blocks_missing_required_mapping_and_unknown_column(monkeypatch):
    install_resources(monkeypatch)
    args = readiness_arguments(
        mapping={
            "input": "",
            "output": "missing-column",
            "expected": "",
            "extra": {},
        }
    )

    result = tools.inspect_offline_run_readiness(
        context(), tools.InspectRunReadinessInput(**args)
    )
    codes = {error["code"] for error in result["errors"]}

    assert result["ready"] is False
    assert "unknown_mapped_column" in codes
    assert "missing_evaluator_requirement" in codes


def test_start_run_is_only_called_after_editor_approval(monkeypatch):
    install_resources(monkeypatch)
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    calls = []
    monkeypatch.setattr(
        tools.run_eval_service,
        "start_run",
        lambda slug, payload: calls.append((slug, payload))
        or {"id": "run-new", "name": payload.name, "status": "queued"},
    )
    args = readiness_arguments(name="Assistant eval")

    proposal = propose_tool(context("Editor"), "start_offline_run", args)
    denied = execute_approved_tool(context("Viewer"), "start_offline_run", args)
    result = execute_approved_tool(context("Editor"), "start_offline_run", args)

    assert proposal["ok"] is True
    assert proposal["proposal"]["estimated_rows"] == 10
    assert calls[0][0] == "demo"
    assert calls[0][1].dataset_code == "assistant-regression"
    assert calls[0][1].evaluation_set_id == "set-quality"
    assert calls[0][1].mapping.output == "answer"
    assert denied["status_code"] == 403
    assert result["data"]["run_id"] == "run-new"


def test_start_run_rechecks_readiness_at_execution(monkeypatch):
    install_resources(monkeypatch)
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    args = readiness_arguments(name="Assistant eval")
    proposal = propose_tool(context("Editor"), "start_offline_run", args)
    monkeypatch.setattr(tools.dataset_repo, "count_rows", lambda *_args: 0)

    result = execute_approved_tool(context("Editor"), "start_offline_run", args)

    assert proposal["ok"] is True
    assert result["ok"] is False
    assert "empty_dataset" in result["error"]


def test_generate_insights_requires_completed_run_with_failures(monkeypatch):
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    monkeypatch.setattr(
        tools.offline_eval_repo,
        "find_detail",
        lambda *_args: {
            "id": "run-1",
            "name": "Assistant eval",
            "status": "done",
            "insight_summary": None,
            "results": [{"score": 0.5, "verdict": "fail", "criteria_scores": {"help": 0.5}}],
        },
    )
    monkeypatch.setattr(
        tools.run_eval_service,
        "run_insights",
        lambda *_args: {"has_failures": True, "failed_trace_count": 1, "findings": [{"title": "x"}]},
    )

    proposal = propose_tool(
        context("Editor"), "generate_offline_run_insights", {"run_id": "run-1"}
    )
    result = execute_approved_tool(
        context("Editor"), "generate_offline_run_insights", {"run_id": "run-1"}
    )

    assert proposal["proposal"]["estimated_rows"] == 1
    assert result["data"]["finding_count"] == 1


def test_delete_run_requires_admin_and_blocks_active_run(monkeypatch):
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    run = {
        "id": "run-1",
        "name": "Assistant eval",
        "status": "done",
        "results": [{"row_id": "r1"}],
    }
    monkeypatch.setattr(tools.offline_eval_repo, "find_detail", lambda *_args: run)
    monkeypatch.setattr(
        tools.run_eval_service, "delete_run", lambda *_args: {"ok": True, "deleted": "run-1"}
    )

    proposal = propose_tool(context("Admin"), "delete_offline_run", {"run_id": "run-1"})
    denied = execute_approved_tool(context("Editor"), "delete_offline_run", {"run_id": "run-1"})
    deleted = execute_approved_tool(context("Admin"), "delete_offline_run", {"run_id": "run-1"})
    run["status"] = "running"
    blocked = propose_tool(context("Admin"), "delete_offline_run", {"run_id": "run-1"})

    assert proposal["ok"] is True
    assert denied["status_code"] == 403
    assert deleted["data"]["deleted"] is True
    assert blocked["ok"] is False
    assert "queued/running" in blocked["error"]


def test_unavailable_judge_never_exposes_secret(monkeypatch):
    install_resources(monkeypatch)

    def unavailable(_slug, _code):
        raise HTTPException(status_code=503, detail="Không có api_key cho provider OpenAI")

    monkeypatch.setattr(tools, "_resolve_judge", unavailable)
    result = execute_tool(context(), "list_available_judge_models", "{}")

    assert result["data"]["items"][0]["judge_ready"] is False
    assert "api_key" in result["data"]["items"][0]["unavailable_reason"]
    assert "sk-" not in str(result)


def test_readiness_allows_explicit_golden_only_run(monkeypatch):
    install_resources(monkeypatch)
    monkeypatch.setattr(tools, "_resolve_judge", lambda *_args: None)

    result = tools.inspect_offline_run_readiness(
        context(), tools.InspectRunReadinessInput(**readiness_arguments())
    )

    assert result["ready"] is True
    assert {warning["code"] for warning in result["warnings"]} == {"golden_only_run"}
    assert result["estimated_evaluator_calls_upper_bound"] == 0


def test_readiness_blocks_when_no_judge_or_expected(monkeypatch):
    install_resources(monkeypatch)
    monkeypatch.setattr(tools, "_resolve_judge", lambda *_args: None)
    args = readiness_arguments(
        evaluation_set_id=None,
        mapping={"input": "question", "output": "answer", "expected": "", "extra": {}},
        model_code=None,
    )

    result = tools.inspect_offline_run_readiness(
        context(), tools.InspectRunReadinessInput(**args)
    )

    assert result["ready"] is False
    assert "missing_scoring_method" in {error["code"] for error in result["errors"]}


def test_compare_runs_reports_deltas_and_matched_row_regressions(monkeypatch):
    runs = {
        "baseline": {
            "id": "baseline", "name": "Before", "status": "done",
            "dataset": "Assistant Regression", "dataset_code": "assistant-regression",
            "evaluator_set": "Assistant Quality", "rows_total": 2,
            "results": [
                {"index": 0, "row_id": "one", "score": 0.9, "criteria_scores": {"accuracy": 0.9, "faithfulness": 0.8}},
                {"index": 1, "row_id": "two", "score": 0.8, "criteria_scores": {"accuracy": 0.7, "faithfulness": 0.8}},
            ],
        },
        "candidate": {
            "id": "candidate", "name": "After", "status": "done",
            "dataset": "Assistant Regression", "dataset_code": "assistant-regression",
            "evaluator_set": "Assistant Quality", "rows_total": 2,
            "results": [
                {"index": 0, "row_id": "one", "score": 0.6, "criteria_scores": {"accuracy": 0.5, "faithfulness": 0.8}},
                {"index": 1, "row_id": "two", "score": 0.85, "criteria_scores": {"accuracy": 0.9, "faithfulness": 0.8}},
            ],
        },
    }
    monkeypatch.setattr(tools.offline_eval_repo, "find_detail", lambda _slug, run_id: runs.get(run_id))

    result = execute_tool(
        context(), "compare_offline_runs",
        {"run_ids": ["baseline", "candidate"], "regression_limit": 5},
    )

    assert result["ok"] is True
    data = result["data"]
    assert data["comparability"]["ranking_available"] is True
    assert data["best_completed_run_id"] == "baseline"
    assert data["comparisons"][0]["overall_score"]["delta"] == -0.125
    assert data["regression_count"] == 1
    assert data["regressions"][0]["row_id"] == "one"
    assert data["regressions"][0]["metric_deltas"] == {"accuracy": -0.4}


def test_compare_runs_does_not_rank_different_configurations(monkeypatch):
    def detail(_slug, run_id):
        return {
            "id": run_id,
            "status": "done",
            "dataset_code": "dataset-a" if run_id == "a" else "dataset-b",
            "evaluator_set": "Quality",
            "results": [{"index": 0, "score": 0.9, "criteria_scores": {}}],
        }

    monkeypatch.setattr(tools.offline_eval_repo, "find_detail", detail)
    result = execute_tool(context(), "compare_offline_runs", {"run_ids": ["a", "b"]})

    assert result["ok"] is True
    assert result["data"]["best_completed_run_id"] is None
    assert result["data"]["comparability"]["ranking_available"] is False
    assert result["data"]["comparisons"][0]["row_matching"]["skipped_reason"] == "different_dataset"
