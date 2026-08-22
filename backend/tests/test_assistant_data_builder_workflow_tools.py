from backend.app.assistant.tools import (
    ToolContext,
    execute_approved_tool,
    execute_tool,
    propose_tool,
)
from backend.app.assistant.tools import data_builder_action_tools as actions
from backend.app.assistant.tools import data_builder_tools as reads


TARGET = {
    "code": "accuracy",
    "name": "Accuracy",
    "description": "Chấm độ chính xác",
    "kind": "judge",
    "status": "Active",
    "version": "v1.0",
    "ready": True,
    "item_fields": [
        {"field": "question", "required": True},
        {"field": "output", "required": True},
    ],
}


def context(*, role="Editor", draft=None, summary=None, page="data_builder"):
    raw = {
        "step": "review",
        "evaluators": ["accuracy"],
        "app_description": "Trợ lý hỗ trợ khách hàng",
        "root_topic": "Hỗ trợ khách hàng",
        "purpose": "quality",
        "target_total": 2,
        "topics": [],
        "dataset_name": "Support eval",
        "connector_id": "connector-1",
        "item_count": 2,
        "items": [
            {"id": "g1", "question": "Q1", "output": "A1", "tags": {"topic": "billing"}},
            {"id": "g2", "question": "Q2", "output": "A2", "tags": {"topic": "account"}},
        ],
        "spec": {"total": 2, "topics": [{"name": "billing", "n": 2}]},
        "model": "model-1",
        "wizard": {"evaluators": ["accuracy"], "docs": [], "model": "model-1"},
    }
    if draft:
        raw.update(draft)
    return ToolContext(
        project_slug="demo",
        user_id="u1",
        role=role,
        app_context={
            "page": page,
            "ui_state": {"data_builder": summary or {"step": raw["step"]}},
        },
        action_context={"data_builder": raw},
    )


def install_target(monkeypatch):
    monkeypatch.setattr(actions.eval_target, "catalog", lambda _slug: [TARGET])
    monkeypatch.setattr(reads.eval_target, "find_many", lambda _slug, codes: [TARGET] if codes else [])
    monkeypatch.setattr(reads.eval_target, "merge", lambda targets: targets[0] if targets else None)
    monkeypatch.setattr(reads.eval_target, "required_fields", lambda target: [
        field["field"] for field in (target or {}).get("item_fields", []) if field.get("required")
    ])
    monkeypatch.setattr(reads.eval_target, "key_field", lambda _target: "question")


def test_lists_data_builder_evaluators_with_required_shape(monkeypatch):
    monkeypatch.setattr(reads.eval_target, "data_builder_catalog", lambda _slug: [TARGET])
    monkeypatch.setattr(reads.eval_target, "required_fields", lambda _target: ["question", "output"])
    monkeypatch.setattr(reads.eval_target, "key_field", lambda _target: "question")

    result = execute_tool(context(role="Viewer"), "list_data_builder_evaluators", "{}")

    assert result["ok"] is True
    assert result["data"]["items"][0]["code"] == "accuracy"
    assert result["data"]["items"][0]["required_fields"] == ["question", "output"]


def test_lists_connectors_without_endpoint_or_credentials(monkeypatch):
    monkeypatch.setattr(
        reads.connector_repo,
        "find_all",
        lambda _slug: [{
            "id": "connector-1",
            "name": "Customer app",
            "method": "POST",
            "endpoint": "https://private.example.test/chat",
            "status": "connected",
            "auth_config": {"token": "secret"},
            "output_path": "result.text",
        }],
    )

    result = execute_tool(context(role="Viewer"), "list_data_builder_connectors", "{}")

    connector = result["data"]["items"][0]
    assert connector["has_endpoint"] is True
    assert connector["output_path_configured"] is True
    assert "endpoint" not in connector
    assert "auth_config" not in connector


def test_validates_complete_data_builder_draft_and_plan(monkeypatch):
    install_target(monkeypatch)
    monkeypatch.setattr(
        reads.golden,
        "plan_next",
        lambda _spec, _items: {"done": True, "next": [], "batches": [], "audit": {"ok": True}},
    )
    monkeypatch.setattr(reads.wizard, "_output_fields", lambda _target: [{"field": "output"}])
    monkeypatch.setattr(
        reads.connector_repo,
        "find_one",
        lambda _slug, _code: {"id": "connector-1", "endpoint": "https://example.test"},
    )

    validation = execute_tool(context(role="Viewer"), "validate_data_builder_draft", "{}")
    plan = execute_tool(context(role="Viewer"), "inspect_data_builder_plan", "{}")
    outputs = execute_tool(context(role="Viewer"), "inspect_generated_outputs", "{}")

    assert validation["data"]["valid"] is True
    assert validation["data"]["readiness"]["can_save_dataset"] is True
    assert plan["data"]["done"] is True
    assert outputs["data"]["complete_count"] == 2


def test_reads_data_builder_draft_from_another_project_screen(monkeypatch):
    install_target(monkeypatch)
    monkeypatch.setattr(
        reads.golden,
        "plan_next",
        lambda _spec, _items: {"done": True, "next": [], "batches": [], "audit": {"ok": True}},
    )
    monkeypatch.setattr(reads.wizard, "_output_fields", lambda _target: [{"field": "output"}])
    monkeypatch.setattr(
        reads.connector_repo,
        "find_one",
        lambda *_args: {"endpoint": "https://example.test"},
    )

    result = execute_tool(
        context(role="Viewer", page="evaluation_sets"),
        "validate_data_builder_draft",
        "{}",
    )

    assert result["ok"] is True
    assert result["data"]["valid"] is True


def test_update_draft_requires_approval_and_blocks_defining_change_after_generation():
    editor = context()
    proposal = propose_tool(
        editor,
        "update_data_builder_draft",
        '{"dataset_name":"Support regression"}',
    )
    blocked = propose_tool(
        editor,
        "update_data_builder_draft",
        '{"root_topic":"Chủ đề khác"}',
    )

    assert proposal["ok"] is True
    assert proposal["proposal"]["changes"] == {"dsName": "Support regression"}
    assert blocked["ok"] is False
    assert "xóa các mục" in blocked["error"]


def test_can_propose_browser_draft_update_from_another_screen():
    proposal = propose_tool(
        context(page="evaluation_sets"),
        "update_data_builder_draft",
        '{"dataset_name":"Cross-screen draft"}',
    )

    assert proposal["ok"] is True
    assert proposal["proposal"]["changes"] == {"dsName": "Cross-screen draft"}


def test_update_draft_can_select_a_project_connector(monkeypatch):
    monkeypatch.setattr(
        actions.connector_repo,
        "find_one",
        lambda _slug, connector_id: {
            "id": connector_id,
            "endpoint": "https://example.test/chat",
        },
    )

    proposal = propose_tool(
        context(),
        "update_data_builder_draft",
        '{"connector_id":"connector-2"}',
    )

    assert proposal["ok"] is True
    assert proposal["proposal"]["changes"]["connectorId"] == "connector-2"


def test_suggest_topics_calls_model_only_after_editor_approval(monkeypatch):
    install_target(monkeypatch)
    calls = []
    monkeypatch.setattr(actions, "ASSISTANT_ACTIONS_ENABLED", True)
    monkeypatch.setattr(
        actions.wizard,
        "suggest_topics",
        lambda slug, evaluators, wizard_context, model: calls.append(
            (slug, evaluators, wizard_context, model)
        )
        or {
            "content_topics": [{"name": "billing", "label": "Thanh toán", "axis": "content"}],
            "failure_topics": [{"name": "hallucination", "label": "Bịa đặt", "axis": "failure"}],
        },
    )
    draft = {"items": [], "item_count": 0}

    proposal = propose_tool(context(draft=draft), "suggest_data_builder_topics", "{}")
    result = execute_approved_tool(context(draft=draft), "suggest_data_builder_topics", {})

    assert proposal["ok"] is True
    assert len(calls) == 1
    assert calls[0][0:2] == ("demo", ["accuracy"])
    assert calls[0][2]["root_topic"] == "Hỗ trợ khách hàng"
    assert calls[0][3] == "model-1"
    assert result["data"]["operation"] == "suggest_data_builder_topics"
    assert result["data"]["content_topics"][0]["name"] == "billing"


def test_clear_items_returns_browser_patch_only_after_approval(monkeypatch):
    monkeypatch.setattr(actions, "ASSISTANT_ACTIONS_ENABLED", True)
    proposal = propose_tool(context(), "clear_data_builder_items", "{}")
    result = execute_approved_tool(context(), "clear_data_builder_items", {})

    assert proposal["ok"] is True
    assert "2 item" in proposal["proposal"]["title"]
    assert result["data"] == {"operation": "clear_data_builder_items", "cleared_count": 2}


def test_patch_and_remove_one_item_use_exact_id(monkeypatch):
    install_target(monkeypatch)
    monkeypatch.setattr(actions, "ASSISTANT_ACTIONS_ENABLED", True)

    patch_proposal = propose_tool(
        context(),
        "patch_data_builder_item",
        '{"item_id":"g1","field":"question","value":"Q1 revised"}',
    )
    patched = execute_approved_tool(
        context(),
        "patch_data_builder_item",
        {"item_id": "g1", "field": "question", "value": "Q1 revised"},
    )
    removed = execute_approved_tool(
        context(), "remove_data_builder_item", {"item_id": "g2"}
    )

    assert patch_proposal["proposal"]["change"]["from"] == "Q1"
    assert patched["data"]["patch"] == {"question": "Q1 revised"}
    assert removed["data"] == {"operation": "remove_data_builder_item", "item_id": "g2"}


def test_save_dataset_validates_rows_and_uses_existing_dataset_service(monkeypatch):
    install_target(monkeypatch)
    monkeypatch.setattr(actions, "ASSISTANT_ACTIONS_ENABLED", True)
    captured = {}

    def fake_import(slug, payload):
        captured.update(slug=slug, payload=payload)
        return {"code": "support-eval", "name": payload.name}

    monkeypatch.setattr(actions.runs_service, "import_dataset", fake_import)

    proposal = propose_tool(context(), "save_data_builder_dataset", "{}")
    denied = execute_approved_tool(
        context(role="Viewer"), "save_data_builder_dataset", {}
    )
    result = execute_approved_tool(context(), "save_data_builder_dataset", {})

    assert proposal["proposal"]["estimated_rows"] == 2
    assert denied["status_code"] == 403
    assert result["data"]["dataset_code"] == "support-eval"
    assert captured["slug"] == "demo"
    assert captured["payload"].rows[0]["topic"] == "billing"
    assert captured["payload"].source_file == "data-builder-assistant"


def test_assistant_never_saves_a_truncated_large_draft(monkeypatch):
    install_target(monkeypatch)
    oversized = context(draft={"item_count": 700})

    result = propose_tool(oversized, "save_data_builder_dataset", "{}")

    assert result["ok"] is False
    assert "700 items" in result["error"]
