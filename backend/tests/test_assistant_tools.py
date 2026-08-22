import json

from backend.app.assistant.tools import (
    ToolContext,
    execute_approved_tool,
    execute_tool,
    propose_tool,
    tool_schemas,
)
from backend.app.assistant.tools import action_tools, read_tools
from backend.app.assistant.tools import data_builder_tools

CONTEXT = ToolContext(project_slug="demo", user_id="u1", role="Viewer")


def test_registry_exposes_expected_tools_without_arbitrary_dispatch():
    names = {schema["function"]["name"] for schema in tool_schemas()}
    assert names == {
        "get_project_overview",
        "diagnose_project_readiness",
        "get_run_summary",
        "get_run_failures",
        "get_run_insights",
        "get_dataset_schema",
        "sample_dataset_rows",
        "inspect_dataset_quality",
        "get_evaluator_requirements",
        "list_evaluators",
        "get_evaluator",
        "create_evaluator",
        "update_evaluator_metadata",
        "set_evaluator_status",
        "create_evaluator_version",
        "delete_evaluator",
        "get_evaluation_set_requirements",
        "list_evaluation_sets",
        "get_evaluation_set",
        "validate_evaluation_set",
        "recommend_evaluation_set",
        "recommend_evaluator_for_dataset",
        "recommend_evaluation_set_for_dataset",
        "create_evaluation_set",
        "bulk_create_evaluation_sets",
        "add_evaluators_to_evaluation_set",
        "remove_evaluators_from_evaluation_set",
        "create_evaluation_set_version",
        "delete_evaluation_set",
        "retry_failed_run_samples",
        "list_offline_runs",
        "list_offline_run_datasets",
        "list_available_judge_models",
        "recommend_offline_run_mapping",
        "inspect_offline_run_readiness",
        "compare_offline_runs",
        "start_offline_run",
        "generate_offline_run_insights",
        "list_online_eval_sessions",
        "get_online_eval_session",
        "list_online_eval_runs",
        "get_online_eval_run_summary",
        "get_online_eval_run_failures",
        "get_online_eval_run_insights",
        "delete_offline_run",
        "list_data_builder_evaluators",
        "list_data_builder_connectors",
        "inspect_data_builder_state",
        "validate_data_builder_draft",
        "inspect_data_builder_plan",
        "inspect_generated_inputs",
        "inspect_generated_outputs",
        "update_data_builder_draft",
        "suggest_data_builder_topics",
        "generate_dataset_outputs",
        "regenerate_dataset_inputs",
        "clear_data_builder_items",
        "patch_data_builder_item",
        "remove_data_builder_item",
        "save_data_builder_dataset",
        "update_dataset_metadata",
        "publish_dataset",
        "add_dataset_row",
        "update_dataset_row",
        "delete_dataset_row",
        "update_dataset_schema",
        "duplicate_dataset",
        "delete_dataset",
        "list_model_catalog",
        "list_llm_models",
        "get_llm_model",
        "create_llm_model",
        "update_llm_model",
        "test_llm_model",
        "delete_llm_model",
        "list_connectors",
        "get_connector",
        "validate_connector_config",
        "create_connector",
        "update_connector",
        "test_connector",
        "delete_connector",
        "get_dataset_import_draft",
        "inspect_dataset_import_quality",
        "recommend_dataset_import_roles",
        "create_empty_dataset",
        "commit_dataset_import",
        "discard_dataset_import",
    }


def test_unknown_tool_is_rejected_without_execution():
    result = execute_tool(CONTEXT, "run_arbitrary_sql", '{"sql":"DROP TABLE users"}')
    assert result["ok"] is False
    assert "không được hỗ trợ" in result["error"]


def test_get_run_summary_reads_only_current_project(monkeypatch):
    seen = {}

    def fake_detail(slug, run_id):
        seen.update(slug=slug, run_id=run_id)
        return {
            "id": run_id,
            "name": "Run A",
            "status": "done",
            "results": [
                {
                    "score": 0.5,
                    "criteria_scores": {"faithfulness": 0.5},
                }
            ],
        }

    monkeypatch.setattr(read_tools.offline_eval_repo, "find_detail", fake_detail)
    result = execute_tool(CONTEXT, "get_run_summary", '{"run_id":"r1"}')
    assert result["ok"] is True
    assert seen == {"slug": "demo", "run_id": "r1"}
    assert result["data"]["metrics"][0]["metric"] == "faithfulness"


def test_dataset_quality_reports_missing_and_duplicate_rows(monkeypatch):
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_one",
        lambda slug, code: {
            "code": code,
            "columns": [{"key": "input"}, {"key": "output"}],
        },
    )
    rows = [
        {"row_id": "1", "data": {"input": "a", "output": "x"}},
        {"row_id": "2", "data": {"input": "a", "output": "x"}},
        {"row_id": "3", "data": {"input": "b", "output": ""}},
    ]
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_rows",
        lambda slug, code, limit, offset: (rows, len(rows)),
    )
    result = execute_tool(
        CONTEXT,
        "inspect_dataset_quality",
        json.dumps({"dataset_code": "d1", "sample_limit": 100}),
    )
    assert result["ok"] is True
    assert result["data"]["duplicate_group_count"] == 1
    output_coverage = next(
        item for item in result["data"]["coverage"] if item["field"] == "output"
    )
    assert output_coverage["missing_count"] == 1


def test_tool_output_redacts_credential_like_fields(monkeypatch):
    monkeypatch.setattr(
        read_tools.project_repo,
        "find_brief",
        lambda *_args: {"name": "Demo", "api_key": "sk-super-secret-value"},
    )
    monkeypatch.setattr(read_tools.project_repo, "find_stats", lambda *_args: {})
    monkeypatch.setattr(read_tools.offline_eval_repo, "find_all", lambda *_args: [])
    result = execute_tool(CONTEXT, "get_project_overview", "{}")
    assert result["data"]["project"]["api_key"] == "[credential hidden]"


def test_domain_fields_containing_token_are_not_mistaken_for_credentials(monkeypatch):
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_one",
        lambda *_args: {"code": "d1", "columns": [{"key": "expected_tokens"}]},
    )
    monkeypatch.setattr(
        read_tools.dataset_repo,
        "find_rows",
        lambda *_args: (
            [{"row_id": "1", "data": {"expected_tokens": ["search", "answer"]}}],
            1,
        ),
    )
    result = execute_tool(CONTEXT, "sample_dataset_rows", '{"dataset_code":"d1"}')
    assert result["data"]["items"][0]["data"]["expected_tokens"] == [
        "search",
        "answer",
    ]


def test_action_tool_only_builds_proposal_before_approval(monkeypatch):
    monkeypatch.setattr(
        action_tools.offline_eval_repo,
        "find_detail",
        lambda slug, run_id: {
            "id": run_id,
            "name": "Run có lỗi",
            "status": "done",
            "results": [
                {"criteria_scores": {"judge": None}},
                {"criteria_scores": {"judge": 0.8}},
            ],
        },
    )
    direct = execute_tool(CONTEXT, "retry_failed_run_samples", '{"run_id":"r1"}')
    proposal = propose_tool(CONTEXT, "retry_failed_run_samples", '{"run_id":"r1"}')

    assert direct["ok"] is False
    assert "approval" in direct["error"]
    assert proposal["ok"] is True
    assert proposal["arguments"] == {"run_id": "r1"}
    assert proposal["proposal"]["estimated_rows"] == 1
    assert proposal["minimum_role"] == "Editor"


def test_action_tool_rechecks_role_and_uses_server_context(monkeypatch):
    called = []
    monkeypatch.setattr(
        action_tools,
        "retry_failed_run",
        lambda slug, run_id: called.append((slug, run_id))
        or {"ok": True, "retrying": 2},
    )

    denied = execute_approved_tool(
        CONTEXT, "retry_failed_run_samples", {"run_id": "r1"}
    )
    allowed = execute_approved_tool(
        ToolContext(project_slug="demo", user_id="u1", role="Editor"),
        "retry_failed_run_samples",
        {"run_id": "r1"},
    )

    assert denied["ok"] is False
    assert denied["status_code"] == 403
    assert called == [("demo", "r1")]
    assert allowed["data"]["retrying"] == 2


def test_data_builder_tools_only_read_bounded_ui_draft():
    context = ToolContext(
        project_slug="demo",
        user_id="u1",
        role="Viewer",
        app_context={
            "page": "data_builder",
            "ui_state": {
                "data_builder": {
                    "source": "browser_draft",
                    "step": "inputs",
                    "generated_count": 12,
                    "missing_by_field": {"output": 3},
                    "exact_duplicate_input_count": 2,
                    "sample_inputs": [
                        {"id": f"g{i}", "input": f"Câu {i}", "topic": "support"}
                        for i in range(10)
                    ],
                }
            },
        },
    )

    state = execute_tool(context, "inspect_data_builder_state", "{}")
    inputs = execute_tool(context, "inspect_generated_inputs", "{}")

    assert state["data"]["step"] == "inputs"
    assert state["data"]["missing_by_field"] == {"output": 3}
    assert len(inputs["data"]["sample_inputs"]) == 5
    assert "items" not in inputs["data"]


def test_data_builder_state_is_unavailable_outside_data_builder_page():
    result = data_builder_tools.inspect_data_builder_state(CONTEXT, object())
    assert result["available"] is False


def test_generate_outputs_snapshots_server_execution_context_before_approval(monkeypatch):
    monkeypatch.setattr(
        action_tools.connector_repo,
        "find_one",
        lambda *_args: {"id": "connector-1", "endpoint": "https://example.test/chat"},
    )
    monkeypatch.setattr(action_tools.eval_target, "find_many", lambda *_args: [{}])
    monkeypatch.setattr(action_tools.eval_target, "merge", lambda _targets: {})
    monkeypatch.setattr(
        action_tools.wizard,
        "_output_fields",
        lambda _target: [{"field": "output", "required": True}],
    )
    context = ToolContext(
        project_slug="demo",
        user_id="u1",
        role="Editor",
        action_context={
            "data_builder": {
                "evaluators": ["faithfulness"],
                "connector_id": "connector-1",
                "items": [
                    {"id": "g1", "question": "Q1", "output": ""},
                    {"id": "g2", "question": "Q2", "output": "A2"},
                ],
            }
        },
    )

    proposal = propose_tool(
        context, "generate_dataset_outputs", '{"mode":"missing"}'
    )

    assert proposal["ok"] is True
    assert proposal["proposal"]["estimated_rows"] == 1
    stored = proposal["execution_context"]["data_builder"]
    assert stored["connector_id"] == "connector-1"
    assert stored["mode"] == "missing"
    assert len(stored["items"]) == 2


def test_generate_outputs_executes_only_missing_and_merges_result(monkeypatch):
    monkeypatch.setattr(
        action_tools.connector_repo,
        "find_one",
        lambda *_args: {"id": "connector-1", "endpoint": "https://example.test/chat"},
    )
    monkeypatch.setattr(action_tools.eval_target, "find_many", lambda *_args: [{}])
    monkeypatch.setattr(action_tools.eval_target, "merge", lambda _targets: {})
    monkeypatch.setattr(
        action_tools.wizard,
        "_output_fields",
        lambda _target: [{"field": "output", "required": True}],
    )
    calls = []
    monkeypatch.setattr(
        action_tools.wizard,
        "run_connector_outputs",
        lambda slug, evaluators, connector_id, items: calls.append(
            (slug, evaluators, connector_id, items)
        )
        or {
            "items": [{**items[0], "output": "A1"}],
            "errors": [],
            "output_field": "output",
        },
    )
    context = ToolContext(
        project_slug="demo",
        user_id="u1",
        role="Editor",
        action_context={
            "data_builder": {
                "evaluators": ["faithfulness"],
                "connector_id": "connector-1",
                "mode": "missing",
                "output_field": "output",
                "items": [
                    {"id": "g1", "question": "Q1", "output": ""},
                    {"id": "g2", "question": "Q2", "output": "A2"},
                ],
            }
        },
    )

    result = execute_approved_tool(
        context, "generate_dataset_outputs", {"mode": "missing"}
    )

    assert result["ok"] is True
    assert len(calls[0][3]) == 1
    assert calls[0][3][0]["question"] == "Q1"
    assert result["data"]["updates"] == [
        {"id": "g1", "field": "output", "value": "A1"}
    ]


def test_regenerate_inputs_proposal_snapshots_plan_without_old_items(monkeypatch):
    monkeypatch.setattr(
        action_tools.eval_target,
        "find_many",
        lambda *_args: [{"code": "accuracy"}],
    )
    context = ToolContext(
        project_slug="demo",
        user_id="u1",
        role="Editor",
        action_context={
            "data_builder": {
                "evaluators": ["accuracy"],
                "items": [{"id": "old", "question": "Old"}],
                "spec": {"total": 2, "topics": [{"name": "support", "n": 2}]},
                "model": "model-1",
                "wizard": {
                    "evaluators": ["accuracy"],
                    "root_topic": "Support",
                    "docs": [],
                    "topics": [{"name": "support", "label": "Support"}],
                },
            }
        },
    )

    proposal = propose_tool(context, "regenerate_dataset_inputs", "{}")

    assert proposal["ok"] is True
    assert proposal["proposal"]["estimated_rows"] == 2
    stored = proposal["execution_context"]["data_builder"]
    assert stored["existing_count"] == 1
    assert "items" not in stored
    assert stored["model"] == "model-1"


def test_regenerate_inputs_runs_batches_until_plan_is_done(monkeypatch):
    monkeypatch.setattr(
        action_tools.eval_target,
        "find_many",
        lambda *_args: [{"code": "accuracy"}],
    )

    def fake_plan(spec, items):
        if len(items) >= 2:
            return {"done": True, "next": [], "audit": {"complete": True}}
        return {
            "done": False,
            "next": [{"topic": "support", "n": 2 - len(items)}],
            "audit": {"complete": False},
        }

    generated_calls = []
    monkeypatch.setattr(action_tools.golden, "plan_next", fake_plan)
    monkeypatch.setattr(
        action_tools.wizard,
        "generate_inputs",
        lambda slug, evaluators, wizard_context, slot, existing, model: generated_calls.append(
            (slug, evaluators, wizard_context, slot, existing, model)
        )
        or {
            "added": [
                {"id": "g1", "question": "Q1"},
                {"id": "g2", "question": "Q2"},
            ],
            "warnings": [],
        },
    )
    context = ToolContext(
        project_slug="demo",
        user_id="u1",
        role="Editor",
        action_context={
            "data_builder": {
                "evaluators": ["accuracy"],
                "existing_count": 1,
                "spec": {"total": 2},
                "model": "model-1",
                "wizard": {"evaluators": ["accuracy"], "docs": []},
            }
        },
    )

    result = execute_approved_tool(context, "regenerate_dataset_inputs", {})

    assert result["ok"] is True
    assert result["data"]["complete"] is True
    assert result["data"]["generated_count"] == 2
    assert generated_calls[0][4] == []
    assert generated_calls[0][5] == "model-1"
