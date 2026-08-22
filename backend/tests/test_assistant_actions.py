from backend.app.assistant import actions


def test_worker_loads_server_context_executes_and_persists(monkeypatch):
    finished = []
    messages = []
    monkeypatch.setattr(
        actions.assistant_repo,
        "find_tool_call",
        lambda *_args: {
            "id": "call-1",
            "name": "generate_dataset_outputs",
            "arguments": {"mode": "missing"},
            "status": "running",
        },
    )
    monkeypatch.setattr(
        actions.assistant_repo,
        "get_tool_execution_context",
        lambda *_args: {"data_builder": {"connector_id": "server-owned"}},
    )
    seen = []
    monkeypatch.setattr(
        actions,
        "execute_approved_tool",
        lambda context, name, arguments: seen.append((context, name, arguments))
        or {
            "ok": True,
            "data": {
                "operation": "generate_outputs",
                "processed_count": 2,
                "errors": [],
            },
        },
    )
    monkeypatch.setattr(
        actions.assistant_repo,
        "finish_tool_call",
        lambda *args: finished.append(args),
    )
    monkeypatch.setattr(
        actions.assistant_repo,
        "append_message",
        lambda *args: messages.append(args),
    )

    actions.run_approved_action(
        session_id="s1",
        tool_call_id="call-1",
        project_slug="demo",
        user_id="u1",
        role="Editor",
    )

    assert seen[0][0].action_context["data_builder"]["connector_id"] == "server-owned"
    assert seen[0][1:] == ("generate_dataset_outputs", {"mode": "missing"})
    assert finished[0][1] == "call-1"
    assert "2 items" in messages[0][2]


def test_worker_continues_plan_after_successful_action(monkeypatch):
    """Sau khi 1 hành động approve xong OK, Evalain phải tự gọi lại stream_reply
    để xem còn bước nào trong kế hoạch (vd "xóa cả 2") cần đề xuất tiếp."""
    monkeypatch.setattr(
        actions.assistant_repo,
        "find_tool_call",
        lambda *_args: {
            "id": "call-1",
            "name": "delete_evaluation_set",
            "arguments": {"set_id": "set-1"},
            "status": "running",
        },
    )
    monkeypatch.setattr(
        actions.assistant_repo, "get_tool_execution_context", lambda *_args: {}
    )
    monkeypatch.setattr(
        actions, "execute_approved_tool", lambda *_a: {"ok": True, "data": {}}
    )
    monkeypatch.setattr(actions.assistant_repo, "finish_tool_call", lambda *_a: None)
    monkeypatch.setattr(actions.assistant_repo, "append_message", lambda *_a: None)
    monkeypatch.setattr(
        actions.assistant_repo,
        "find_session",
        lambda *_a: {"model_code": "gpt-test"},
    )
    monkeypatch.setattr(actions, "_find_chat_model", lambda *_a: object())
    monkeypatch.setattr(
        actions.assistant_repo,
        "list_messages",
        lambda *_a, **_k: [
            {"role": "user", "content": "xóa cả 2", "context_snapshot": {"page": "evaluators"}},
            {"role": "assistant", "content": "Đã xóa set X"},
        ],
    )
    seen_calls = []

    def fake_stream_reply(**kwargs):
        seen_calls.append(kwargs)
        return iter(())

    monkeypatch.setattr(actions, "stream_reply", fake_stream_reply)

    actions.run_approved_action(
        session_id="s1", tool_call_id="call-1", project_slug="demo", user_id="u1", role="Editor"
    )

    assert len(seen_calls) == 1
    assert seen_calls[0]["session_id"] == "s1"
    assert seen_calls[0]["user_message"] == "xóa cả 2"
    assert seen_calls[0]["app_context"] == {"page": "evaluators"}


def test_worker_does_not_continue_plan_after_failed_action(monkeypatch):
    monkeypatch.setattr(
        actions.assistant_repo,
        "find_tool_call",
        lambda *_args: {
            "id": "call-1",
            "name": "delete_evaluation_set",
            "arguments": {"set_id": "set-1"},
            "status": "running",
        },
    )
    monkeypatch.setattr(
        actions.assistant_repo, "get_tool_execution_context", lambda *_args: {}
    )
    monkeypatch.setattr(
        actions, "execute_approved_tool", lambda *_a: {"ok": False, "error": "boom"}
    )
    monkeypatch.setattr(actions.assistant_repo, "finish_tool_call", lambda *_a: None)
    monkeypatch.setattr(actions.assistant_repo, "append_message", lambda *_a: None)
    monkeypatch.setattr(
        actions,
        "stream_reply",
        lambda **_k: (_ for _ in ()).throw(AssertionError("must not continue after failure")),
    )

    actions.run_approved_action(
        session_id="s1", tool_call_id="call-1", project_slug="demo", user_id="u1", role="Editor"
    )


def test_worker_ignores_non_running_or_missing_call(monkeypatch):
    monkeypatch.setattr(
        actions.assistant_repo,
        "find_tool_call",
        lambda *_args: {"status": "succeeded"},
    )
    monkeypatch.setattr(
        actions,
        "execute_approved_tool",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    actions.run_approved_action(
        session_id="s1",
        tool_call_id="call-1",
        project_slug="demo",
        user_id="u1",
        role="Editor",
    )


def test_offline_run_action_result_messages_include_friendly_links():
    started = actions.action_result_message({
        "ok": True,
        "data": {
            "operation": "start_offline_run",
            "name": "Assistant regression",
            "effective_rows": 12,
            "status": "queued",
            "route": "/projects/demo/runs/run-1",
        },
    })
    insights = actions.action_result_message({
        "ok": True,
        "data": {
            "operation": "generate_offline_run_insights",
            "failed_trace_count": 4,
            "finding_count": 2,
            "route": "/projects/demo/runs/run-1",
        },
    })
    deleted = actions.action_result_message({
        "ok": True,
        "data": {
            "operation": "delete_offline_run",
            "name": "Assistant regression",
            "route": "/projects/demo/runs",
        },
    })

    assert "12 rows" in started and "Theo dõi Run" in started
    assert "2 insight" in insights and "4 failed traces" in insights
    assert "xóa vĩnh viễn" in deleted and "Offline Runs" in deleted
