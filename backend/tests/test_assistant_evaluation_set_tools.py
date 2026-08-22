import json

from fastapi import HTTPException

from backend.app.assistant import actions
from backend.app.assistant.tools import (
    ToolContext,
    execute_approved_tool,
    execute_tool,
    propose_tool,
)
from backend.app.assistant.tools import evaluation_set_tools as tools


VIEWER = ToolContext(project_slug="demo", user_id="u1", role="Viewer")
EDITOR = ToolContext(project_slug="demo", user_id="u1", role="Editor")
ADMIN = ToolContext(project_slug="demo", user_id="u1", role="Admin")


def _catalog():
    return [
        {
            "code": "faithfulness",
            "name": "Faithfulness",
            "description": "Kiểm tra câu trả lời có bám sát context không",
            "kind": "judge",
            "status": "Active",
            "version": "v1.2",
            "ready": True,
            "input_variables": ["question", "output", "context"],
            "item_fields": [
                {"field": "question", "type": "string", "required": True},
                {"field": "context", "type": "string", "required": True},
            ],
            "criteria": [
                {"id": "grounded", "description": "Không bịa ngoài context"}
            ],
        },
        {
            "code": "answer-relevance",
            "name": "Answer Relevance",
            "description": "Kiểm tra câu trả lời có liên quan câu hỏi",
            "kind": "judge",
            "status": "Draft",
            "version": "v1.0",
            "ready": True,
            "input_variables": ["question", "output"],
            "item_fields": [
                {"field": "question", "type": "conversation", "required": True}
            ],
            "criteria": [
                {"id": "relevance", "description": "Trả lời đúng trọng tâm"}
            ],
        },
        {
            "code": "no-rubrics",
            "name": "No Rubrics",
            "status": "Draft",
            "ready": False,
            "item_fields": [],
            "criteria": [],
        },
        {
            "code": "heuristic",
            "name": "heuristic",
            "description": "Chấm bằng luật code cố định",
            "kind": "heuristic",
            "status": "Active",
            "version": "v1.0",
            "ready": True,
            "input_variables": ["output"],
            "item_fields": [
                {"field": "output", "type": "string", "required": True}
            ],
            "criteria": [
                {"id": "operation", "description": "Luật kiểm tra"}
            ],
        },
    ]


def _install_catalog(monkeypatch):
    monkeypatch.setattr(tools.eval_target, "catalog", lambda _slug: _catalog())


def _install_set(
    monkeypatch,
    *,
    set_id="set-1",
    name="Safety Set",
    description="Đánh giá grounding",
    evaluators=None,
    heuristic_overrides=None,
    version="v1.0",
):
    values = evaluators or ["Faithfulness"]
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_one",
        lambda slug, requested_id: (
            {
                "id": set_id,
                "name": name,
                "description": description,
                "tags": [],
            }
            if slug == "demo" and requested_id == set_id
            else None
        ),
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_versions",
        lambda requested_id: (
            [{"version": version, "created_at": "2026-08-12"}]
            if requested_id == set_id
            else []
        ),
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_version_content",
        lambda requested_id, requested_version: (
            {
                "version": version,
                "name": name,
                "description": description,
                "evaluators": values,
                "heuristic_overrides": heuristic_overrides or {},
            }
            if requested_id == set_id and requested_version == version
            else None
        ),
    )


def test_list_and_get_evaluation_sets_use_current_project(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(monkeypatch)
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_all",
        lambda slug: [
            {
                "id": "set-1",
                "name": "Safety Set",
                "description": "Đánh giá grounding",
                "version": "v1.0",
                "evaluator_count": 1,
            }
        ]
        if slug == "demo"
        else [],
    )

    listed = execute_tool(VIEWER, "list_evaluation_sets", "{}")
    detail = execute_tool(
        VIEWER, "get_evaluation_set", '{"evaluation_set_id":"set-1"}'
    )

    assert listed["ok"] is True
    assert listed["data"]["items"][0]["route"].endswith("/set-1")
    assert detail["data"]["current_version"] == "v1.0"
    assert detail["data"]["next_version"] == "v1.1"
    assert detail["data"]["evaluators"][0]["code"] == "faithfulness"


def test_get_evaluation_set_rejects_resource_outside_project(monkeypatch):
    monkeypatch.setattr(tools.evaluation_set_repo, "find_one", lambda *_args: None)

    result = execute_tool(
        VIEWER, "get_evaluation_set", '{"evaluation_set_id":"set-private"}'
    )

    assert result["ok"] is False
    assert "không tồn tại" in result["error"]


def test_get_evaluation_set_reports_exact_unconfigured_heuristic_screen_state(
    monkeypatch,
):
    _install_catalog(monkeypatch)
    _install_set(
        monkeypatch,
        name="code 2",
        description=None,
        evaluators=["heuristic"],
        heuristic_overrides={},
    )

    result = execute_tool(
        VIEWER, "get_evaluation_set", '{"evaluation_set_id":"set-1"}'
    )

    assert result["ok"] is True
    assert result["data"]["screen_facts"] == {
        "description": "Chưa có mô tả.",
        "metric_count": 1,
        "has_unconfigured_heuristic_rule": True,
    }
    assert result["data"]["heuristic_rules"] == [
        {
            "evaluator": "heuristic",
            "configured": False,
            "status": "not_configured",
            "operation": None,
            "reference": "",
            "case_sensitive": True,
            "threshold": 0.8,
            "source": "evaluation_set_version",
        }
    ]


def test_get_evaluation_set_reads_the_version_displayed_by_the_ui(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_one",
        lambda slug, set_id: {"id": set_id, "name": "Current name"},
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_versions",
        lambda _set_id: [{"version": "v1.1"}, {"version": "v1.0"}],
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_version_content",
        lambda _set_id, version: {
            "version": version,
            "name": "Old name" if version == "v1.0" else "Current name",
            "description": None,
            "evaluators": ["Faithfulness"],
            "heuristic_overrides": {},
        },
    )

    result = execute_tool(
        VIEWER,
        "get_evaluation_set",
        json.dumps({"evaluation_set_id": "set-1", "version": "v1.0"}),
    )

    assert result["data"]["current_version"] == "v1.1"
    assert result["data"]["displayed_version"] == "v1.0"
    assert result["data"]["is_current_version"] is False
    assert result["data"]["name"] == "Old name"


def test_validate_reports_missing_draft_and_field_conflict(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(
        monkeypatch,
        evaluators=["Faithfulness", "Answer Relevance", "Deleted Evaluator"],
    )
    monkeypatch.setattr(
        tools,
        "input_requirements",
        lambda slug, set_id: {
            "requirements": [
                {
                    "field": "context",
                    "source": "column",
                    "evaluators": ["Faithfulness"],
                }
            ],
            "heuristics": {},
        },
    )

    result = execute_tool(
        VIEWER, "validate_evaluation_set", '{"evaluation_set_id":"set-1"}'
    )

    assert result["data"]["valid"] is False
    assert {item["code"] for item in result["data"]["errors"]} == {
        "missing_evaluator"
    }
    assert {item["code"] for item in result["data"]["warnings"]} == {
        "evaluator_not_active",
        "field_type_conflict",
    }
    assert result["data"]["requirements"][0]["field"] == "context"


def test_recommend_ranks_existing_sets_without_claiming_high_confidence(monkeypatch):
    _install_catalog(monkeypatch)
    states = {
        "set-grounding": {
            "name": "Grounding",
            "description": "Đánh giá câu trả lời bám context",
            "evaluators": ["Faithfulness"],
        },
        "set-relevance": {
            "name": "Relevance",
            "description": "Đúng trọng tâm câu hỏi",
            "evaluators": ["Answer Relevance"],
        },
    }
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_all",
        lambda _slug: [
            {"id": set_id, "name": state["name"]}
            for set_id, state in states.items()
        ],
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_one",
        lambda slug, set_id: {"id": set_id, **states[set_id]},
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_versions",
        lambda _set_id: [{"version": "v1.0"}],
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_version_content",
        lambda set_id, _version: {
            "name": states[set_id]["name"],
            "description": states[set_id]["description"],
            "evaluators": states[set_id]["evaluators"],
        },
    )

    result = execute_tool(
        VIEWER,
        "recommend_evaluation_set",
        json.dumps({"goal": "kiểm tra output bịa ngoài context"}),
    )

    assert result["ok"] is True
    assert result["data"]["candidates"][0]["id"] == "set-grounding"
    assert result["data"]["confidence"] in {"low", "medium"}


def test_create_only_proposes_then_editor_can_execute(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.evaluation_set_repo, "find_all", lambda _slug: [])
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    created_payloads = []
    monkeypatch.setattr(
        tools.setup_service,
        "create_evaluation_set",
        lambda slug, payload: created_payloads.append((slug, payload))
        or {
            "id": "set-new",
            "name": payload.name,
            "version": "v1.0",
            "evaluator_count": len(payload.evaluators),
        },
    )
    arguments = {
        "name": "Grounding Set",
        "description": "Kiểm tra grounding",
        "evaluator_codes": ["faithfulness", "answer-relevance"],
    }

    direct = execute_tool(VIEWER, "create_evaluation_set", json.dumps(arguments))
    proposal = propose_tool(VIEWER, "create_evaluation_set", json.dumps(arguments))
    denied = execute_approved_tool(VIEWER, "create_evaluation_set", arguments)
    allowed = execute_approved_tool(EDITOR, "create_evaluation_set", arguments)

    assert direct["ok"] is False
    assert proposal["ok"] is True
    assert "v1.0" in proposal["proposal"]["description"]
    assert proposal["proposal"]["warnings"] == [
        "Evaluator chưa Active: Answer Relevance"
    ]
    assert denied["status_code"] == 403
    assert len(created_payloads) == 1
    assert created_payloads[0][1].evaluators == [
        "Faithfulness",
        "Answer Relevance",
    ]
    assert allowed["data"]["evaluation_set_id"] == "set-new"


def test_bulk_create_uses_one_approval_and_reports_each_created_set(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.evaluation_set_repo, "find_all", lambda _slug: [])
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    created = []

    def create(_slug, payload):
        created.append(payload)
        return {
            "id": f"set-{len(created)}",
            "name": payload.name,
            "version": "v1.0",
            "evaluator_count": len(payload.evaluators),
        }

    monkeypatch.setattr(tools.setup_service, "create_evaluation_set", create)
    arguments = {
        "evaluation_sets": [
            {"name": "Grounding", "evaluator_codes": ["faithfulness"]},
            {
                "name": "Relevance",
                "evaluator_codes": ["answer-relevance"],
            },
        ]
    }

    proposal = propose_tool(EDITOR, "bulk_create_evaluation_sets", json.dumps(arguments))
    result = execute_approved_tool(
        EDITOR, "bulk_create_evaluation_sets", proposal["arguments"]
    )

    assert proposal["ok"] is True
    assert proposal["proposal"]["confirm_label"] == "Tạo 2 Evaluation Sets"
    assert [item["name"] for item in proposal["proposal"]["batch_items"]] == [
        "Grounding", "Relevance"
    ]
    assert result["ok"] is True
    assert result["data"]["created_count"] == 2
    assert result["data"]["failed_count"] == 0
    assert [payload.name for payload in created] == ["Grounding", "Relevance"]


def test_bulk_create_rejects_duplicate_name_before_any_write(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.evaluation_set_repo, "find_all", lambda _slug: [])
    called = []
    monkeypatch.setattr(
        tools.setup_service,
        "create_evaluation_set",
        lambda *_args: called.append(True),
    )
    result = propose_tool(
        EDITOR,
        "bulk_create_evaluation_sets",
        json.dumps(
            {
                "evaluation_sets": [
                    {"name": "Quality", "evaluator_codes": ["faithfulness"]},
                    {"name": "quality", "evaluator_codes": ["faithfulness"]},
                ]
            }
        ),
    )

    assert result["ok"] is False
    assert "trùng trong batch" in result["error"]
    assert called == []


def test_create_rejects_evaluator_without_rubrics(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.evaluation_set_repo, "find_all", lambda _slug: [])

    result = propose_tool(
        EDITOR,
        "create_evaluation_set",
        json.dumps(
            {
                "name": "Invalid",
                "evaluator_codes": ["no-rubrics"],
            }
        ),
    )

    assert result["ok"] is False
    assert "Rubrics" in result["error"]


def test_create_heuristic_requires_rule_and_persists_it_in_snapshot(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.evaluation_set_repo, "find_all", lambda _slug: [])
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    created_payloads = []
    monkeypatch.setattr(
        tools.setup_service,
        "create_evaluation_set",
        lambda slug, payload: created_payloads.append(payload)
        or {
            "id": "set-heuristic",
            "name": payload.name,
            "version": "v1.0",
            "evaluator_count": 1,
        },
    )
    base = {"name": "Rule Set", "evaluator_codes": ["heuristic"]}

    missing = propose_tool(
        EDITOR, "create_evaluation_set", json.dumps(base)
    )
    configured_args = {
        **base,
        "heuristic_rules": {
            "heuristic": {
                "operation": "contains",
                "reference": "approved",
                "case_sensitive": False,
            }
        },
    }
    proposal = propose_tool(
        EDITOR, "create_evaluation_set", json.dumps(configured_args)
    )
    result = execute_approved_tool(
        EDITOR, "create_evaluation_set", configured_args
    )

    assert missing["ok"] is False
    assert "chưa có operation" in missing["error"]
    assert proposal["proposal"]["heuristic_rules"]["heuristic"]["operation"] == "contains"
    assert result["ok"] is True
    assert created_payloads[0].heuristic_overrides == {
        "heuristic": {
            "operation": "contains",
            "reference": "approved",
            "case_sensitive": False,
            "threshold": 0.8,
        }
    }


def test_add_evaluator_creates_next_version_and_rechecks_state(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(monkeypatch)
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    saved = []
    monkeypatch.setattr(
        tools.setup_service,
        "update_evaluation_set",
        lambda slug, set_id, payload: saved.append((slug, set_id, payload))
        or {"name": payload.name, "version": "v1.1"},
    )
    arguments = {
        "evaluation_set_id": "set-1",
        "evaluator_codes": ["answer-relevance"],
    }

    proposal = propose_tool(
        EDITOR, "add_evaluators_to_evaluation_set", json.dumps(arguments)
    )
    result = execute_approved_tool(
        EDITOR, "add_evaluators_to_evaluation_set", arguments
    )

    assert "v1.1" in proposal["proposal"]["description"]
    assert proposal["proposal"]["warnings"] == [
        "Evaluator chưa Active: Answer Relevance"
    ]
    assert saved[0][2].evaluators == ["Faithfulness", "Answer Relevance"]
    assert result["data"]["change"] == "add_evaluators"
    assert result["data"]["version"] == "v1.1"


def test_remove_evaluator_creates_version_but_cannot_empty_set(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(
        monkeypatch, evaluators=["Faithfulness", "Answer Relevance"]
    )
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    saved = []
    monkeypatch.setattr(
        tools.setup_service,
        "update_evaluation_set",
        lambda slug, set_id, payload: saved.append(payload)
        or {"name": payload.name, "version": "v1.1"},
    )

    result = execute_approved_tool(
        EDITOR,
        "remove_evaluators_from_evaluation_set",
        {
            "evaluation_set_id": "set-1",
            "evaluator_codes": ["answer-relevance"],
        },
    )
    blocked = propose_tool(
        EDITOR,
        "remove_evaluators_from_evaluation_set",
        json.dumps(
            {
                "evaluation_set_id": "set-1",
                "evaluator_codes": ["faithfulness", "answer-relevance"],
            }
        ),
    )

    assert result["ok"] is True
    assert saved[0].evaluators == ["Faithfulness"]
    assert blocked["ok"] is False
    assert "ít nhất một" in blocked["error"]


def test_membership_change_preserves_existing_heuristic_snapshot_rule(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(
        monkeypatch,
        evaluators=["heuristic", "Faithfulness"],
        heuristic_overrides={
            "heuristic": {
                "operation": "equals",
                "reference": "OK",
                "case_sensitive": True,
                "threshold": 0.8,
            }
        },
    )
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    saved = []
    monkeypatch.setattr(
        tools.setup_service,
        "update_evaluation_set",
        lambda slug, set_id, payload: saved.append(payload)
        or {"name": payload.name, "version": "v1.1"},
    )

    result = execute_approved_tool(
        EDITOR,
        "remove_evaluators_from_evaluation_set",
        {
            "evaluation_set_id": "set-1",
            "evaluator_codes": ["faithfulness"],
        },
    )

    assert result["ok"] is True
    assert saved[0].heuristic_overrides["heuristic"]["operation"] == "equals"


def test_create_complete_version_can_rename_and_replace_members(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(monkeypatch)
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_all",
        lambda _slug: [{"id": "set-1", "name": "Safety Set"}],
    )
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    saved = []
    monkeypatch.setattr(
        tools.setup_service,
        "update_evaluation_set",
        lambda slug, set_id, payload: saved.append(payload)
        or {"name": payload.name, "version": "v1.1"},
    )

    arguments = {
        "evaluation_set_id": "set-1",
        "name": "Quality Set",
        "description": "Version thay thế",
        "evaluator_codes": ["answer-relevance"],
    }
    proposal = propose_tool(
        EDITOR, "create_evaluation_set_version", json.dumps(arguments)
    )
    result = execute_approved_tool(
        EDITOR,
        "create_evaluation_set_version",
        arguments,
    )

    assert proposal["proposal"]["warnings"] == [
        "Evaluator chưa Active: Answer Relevance"
    ]
    assert result["ok"] is True
    assert saved[0].name == "Quality Set"
    assert saved[0].evaluators == ["Answer Relevance"]
    assert result["data"]["change"] == "create_version"


def test_action_result_messages_include_version_and_safe_deep_link():
    created = actions.action_result_message(
        {
            "ok": True,
            "data": {
                "operation": "create_evaluation_set",
                "name": "Grounding Set",
                "version": "v1.0",
                "evaluator_count": 2,
                "route": "/projects/demo/setup/evaluators/set-new",
            },
        }
    )
    updated = actions.action_result_message(
        {
            "ok": True,
            "data": {
                "operation": "update_evaluation_set",
                "change": "add_evaluators",
                "name": "Grounding Set",
                "version": "v1.1",
                "evaluator_count": 3,
                "added": ["Answer Relevance"],
            },
        }
    )

    assert "v1.0" in created
    assert "[Mở Evaluation Set]" in created
    assert "Answer Relevance" in updated
    assert "v1.1" in updated


def test_delete_requires_admin_approval_and_rechecks_dependencies(monkeypatch):
    _install_catalog(monkeypatch)
    _install_set(monkeypatch)
    monkeypatch.setattr(tools, "ASSISTANT_ACTIONS_ENABLED", True)
    monkeypatch.setattr(
        tools.offline_eval_repo,
        "find_by_evaluation_set",
        lambda slug, set_id: [
            {"id": "run-old", "name": "Old run", "status": "done"}
        ],
    )
    monkeypatch.setattr(
        tools.online_session_repo,
        "find_by_eval_set_names",
        lambda slug, names: [],
    )
    deleted = []
    monkeypatch.setattr(
        tools.setup_service,
        "delete_evaluation_set",
        lambda slug, set_id: deleted.append((slug, set_id)) or {"ok": True},
    )
    arguments = {"evaluation_set_id": "set-1"}

    proposal = propose_tool(
        EDITOR, "delete_evaluation_set", json.dumps(arguments)
    )
    denied = execute_approved_tool(EDITOR, "delete_evaluation_set", arguments)
    allowed = execute_approved_tool(ADMIN, "delete_evaluation_set", arguments)

    assert proposal["ok"] is True
    assert proposal["minimum_role"] == "Admin"
    assert "Không thể khôi phục" in proposal["proposal"]["warnings"][0]
    assert "1 Offline Run" in proposal["proposal"]["warnings"][1]
    assert denied["status_code"] == 403
    assert deleted == [("demo", "set-1")]
    assert allowed["data"]["operation"] == "delete_evaluation_set"
    assert allowed["data"]["historical_run_count"] == 1


def test_delete_is_blocked_by_active_offline_run(monkeypatch):
    _install_set(monkeypatch)
    monkeypatch.setattr(
        tools.offline_eval_repo,
        "find_by_evaluation_set",
        lambda slug, set_id: [
            {"id": "run-live", "name": "Running", "status": "running"}
        ],
    )
    monkeypatch.setattr(
        tools.online_session_repo,
        "find_by_eval_set_names",
        lambda slug, names: [],
    )

    result = propose_tool(
        ADMIN,
        "delete_evaluation_set",
        '{"evaluation_set_id":"set-1"}',
    )

    assert result["ok"] is False
    assert "Offline Run đang chờ/chạy" in result["error"]


def test_delete_is_blocked_by_online_session_using_any_snapshot_name(monkeypatch):
    _install_set(monkeypatch, name="Renamed Set")
    monkeypatch.setattr(
        tools.offline_eval_repo,
        "find_by_evaluation_set",
        lambda slug, set_id: [],
    )
    seen_names = []
    monkeypatch.setattr(
        tools.online_session_repo,
        "find_by_eval_set_names",
        lambda slug, names: seen_names.extend(names)
        or [{"id": "session-1", "status": "draft", "eval_set": "Renamed Set"}],
    )

    result = propose_tool(
        ADMIN,
        "delete_evaluation_set",
        '{"evaluation_set_id":"set-1"}',
    )

    assert "Renamed Set" in seen_names
    assert result["ok"] is False
    assert "Online Session đang tham chiếu" in result["error"]


def test_delete_action_result_names_deleted_versions_and_history():
    message = actions.action_result_message(
        {
            "ok": True,
            "data": {
                "operation": "delete_evaluation_set",
                "name": "Safety Set",
                "deleted_version_count": 3,
                "historical_run_count": 2,
                "route": "/projects/demo/setup/evaluators",
            },
        }
    )

    assert "3 version" in message
    assert "2 Offline Run" in message
    assert "[Mở danh sách Evaluation Sets]" in message


def test_recommend_evaluator_for_dataset_ranks_by_column_coverage(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(
        tools.dataset_repo,
        "find_one",
        lambda slug, code: {
            "code": code,
            "name": "Support QA",
            "columns": [{"key": "question"}, {"key": "context"}],
        },
    )

    result = execute_tool(
        VIEWER,
        "recommend_evaluator_for_dataset",
        json.dumps({"dataset_code": "support-qa"}),
    )

    assert result["ok"] is True
    candidates = result["data"]["candidates"]
    codes = [c["code"] for c in candidates]
    # no-rubrics không ready -> bị loại hẳn, không xuất hiện trong candidates
    assert "no-rubrics" not in codes
    # faithfulness và answer-relevance đều đủ cột (question, context/question) -> 1.0,
    # nhưng faithfulness Active nên đứng trước answer-relevance Draft khi hoà điểm
    assert codes[0] == "faithfulness"
    assert codes[1] == "answer-relevance"
    faithfulness = next(c for c in candidates if c["code"] == "faithfulness")
    assert faithfulness["match_score"] == 1.0
    assert faithfulness["missing_fields"] == []
    # heuristic cần cột "output" mà dataset không có -> điểm thấp nhất, đứng cuối
    heuristic = next(c for c in candidates if c["code"] == "heuristic")
    assert heuristic["match_score"] == 0.0
    assert heuristic["missing_fields"] == ["output"]
    assert codes[-1] == "heuristic"


def test_recommend_evaluator_for_dataset_rejects_unknown_dataset(monkeypatch):
    _install_catalog(monkeypatch)
    monkeypatch.setattr(tools.dataset_repo, "find_one", lambda slug, code: None)

    result = execute_tool(
        VIEWER,
        "recommend_evaluator_for_dataset",
        json.dumps({"dataset_code": "missing"}),
    )

    assert result["ok"] is False
    assert "không tồn tại" in result["error"]


def test_recommend_evaluation_set_for_dataset_ranks_all_sets_in_one_call(monkeypatch):
    # Dataset chỉ có cột "question" (câu hỏi đơn), KHÔNG có "conversation"
    # (hội thoại nhiều lượt) — 2 hình dạng input khác nhau, dù cùng nguồn "input".
    monkeypatch.setattr(
        tools.dataset_repo,
        "find_one",
        lambda slug, code: {
            "code": code,
            "name": "Support QA",
            "columns": [{"key": "question"}, {"key": "contexts"}],
        },
    )
    monkeypatch.setattr(
        tools.evaluation_set_repo,
        "find_all",
        lambda _slug: [
            {"id": "set-grounded", "name": "Grounded"},
            {"id": "set-correctness", "name": "Correctness"},
            {"id": "set-question", "name": "Question shaped"},
            {"id": "set-conversation", "name": "Conversation shaped"},
            {"id": "set-broken", "name": "Broken"},
        ],
    )

    def fake_requirements(_slug, set_id):
        if set_id == "set-grounded":
            return {
                "set_name": "Grounded",
                "requirements": [{"field": "contexts", "source": "column", "evaluators": ["faithfulness"]}],
                "unknown_evaluators": [],
            }
        if set_id == "set-correctness":
            return {
                "set_name": "Correctness",
                "requirements": [
                    {"field": "reference_answer", "source": "column", "evaluators": ["answer-correctness"]},
                ],
                "unknown_evaluators": [],
            }
        if set_id == "set-question":
            return {
                "set_name": "Question shaped",
                "requirements": [{"field": "question", "source": "input", "evaluators": ["accuracy"]}],
                "unknown_evaluators": [],
            }
        if set_id == "set-conversation":
            return {
                "set_name": "Conversation shaped",
                "requirements": [
                    {"field": "conversation", "source": "input", "evaluators": ["inference-memory"]},
                ],
                "unknown_evaluators": [],
            }
        raise HTTPException(status_code=404, detail="gone")

    monkeypatch.setattr(tools, "input_requirements", fake_requirements)

    result = execute_tool(
        VIEWER,
        "recommend_evaluation_set_for_dataset",
        json.dumps({"dataset_code": "support-qa"}),
    )

    assert result["ok"] is True
    candidates = result["data"]["candidates"]
    ids = [c["id"] for c in candidates]
    # set-broken raise HTTPException -> bị loại hẳn, không xuất hiện
    assert "set-broken" not in ids
    grounded = next(c for c in candidates if c["id"] == "set-grounded")
    assert grounded["match_score"] == 1.0
    assert grounded["missing_fields"] == []
    # "question" (source=input) khớp đúng tên cột dataset đang có -> vẫn tính là thoả
    question_shaped = next(c for c in candidates if c["id"] == "set-question")
    assert question_shaped["match_score"] == 1.0
    correctness = next(c for c in candidates if c["id"] == "set-correctness")
    assert correctness["match_score"] == 0.0
    assert correctness["missing_fields"] == ["reference_answer"]
    # "conversation" (cũng source=input) KHÔNG khớp cột nào — dataset chỉ có
    # "question", không phải hội thoại nhiều lượt -> phải bị tính là thiếu, dù
    # input luôn map tay được về mặt kỹ thuật. Đây là điểm khác biệt cốt lõi so
    # với việc coi mọi field nguồn input là "luôn thoả được".
    conversation_shaped = next(c for c in candidates if c["id"] == "set-conversation")
    assert conversation_shaped["match_score"] == 0.0
    assert conversation_shaped["missing_fields"] == ["conversation"]
    assert set(ids[-2:]) == {"set-correctness", "set-conversation"}
