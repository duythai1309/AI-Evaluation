import json

from backend.app.assistant import orchestrator


def _events(chunks):
    return [
        json.loads(line.removeprefix("data: "))
        for chunk in chunks
        for line in chunk.splitlines()
        if line.startswith("data: ")
    ]


def test_stream_reply_emits_deltas_and_persists_final_answer(monkeypatch):
    saved = []
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "list_messages",
        lambda *_args, **_kwargs: [
            {
                "role": "user",
                "content": "Data Builder là gì?",
                "status": "completed",
            }
        ],
    )
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "append_message",
        lambda session_id, role, content: saved.append((session_id, role, content))
        or {"id": "m2"},
    )
    monkeypatch.setattr(
        orchestrator,
        "stream_completion",
        lambda _config, _messages, _tools: iter(
            [orchestrator.TextDelta("Data "), orchestrator.TextDelta("Builder")]
        ),
    )

    events = _events(
        orchestrator.stream_reply(
            session_id="s1",
            project_slug="demo",
            user_id="u1",
            role="Viewer",
            model_config=object(),
            user_message="Data Builder là gì?",
            app_context={"page": "offline_evaluation"},
        )
    )

    assert [event["type"] for event in events] == [
        "message.started",
        "status.changed",
        "text.delta",
        "text.delta",
        "message.completed",
    ]
    assert saved == [("s1", "assistant", "Data Builder")]
    assert [event["sequence"] for event in events] == list(range(1, 6))


def test_stream_reply_turns_provider_failure_into_sse_error(monkeypatch):
    monkeypatch.setattr(orchestrator.assistant_repo, "list_messages", lambda *_a, **_k: [])

    def fail(_config, _messages, _tools):
        raise RuntimeError("provider unavailable")
        yield  # pragma: no cover

    monkeypatch.setattr(orchestrator, "stream_completion", fail)
    events = _events(
        orchestrator.stream_reply(
            session_id="s1",
            project_slug="demo",
            user_id="u1",
            role="Viewer",
            model_config=object(),
            user_message="Xin chào",
            app_context={},
        )
    )
    assert events[-1]["type"] == "error"
    assert events[-1]["message"] == "Evalain gặp lỗi khi xử lý câu trả lời. Vui lòng thử lại."


def test_stream_reply_executes_tool_then_continues_model(monkeypatch):
    saved = []
    calls = []
    model_messages = []
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "list_messages",
        lambda *_args, **_kwargs: [
            {"role": "user", "content": "Run này thế nào?", "status": "completed"}
        ],
    )
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "append_message",
        lambda session_id, role, content: saved.append((role, content)) or {"id": "m3"},
    )
    monkeypatch.setattr(orchestrator, "tool_schemas", lambda: [{"type": "function"}])
    monkeypatch.setattr(orchestrator, "tool_label", lambda _name: "Đọc tổng quan run")
    monkeypatch.setattr(orchestrator.assistant_repo, "start_tool_call", lambda *_a, **_k: None)
    monkeypatch.setattr(orchestrator.assistant_repo, "finish_tool_call", lambda *_a, **_k: None)
    monkeypatch.setattr(
        orchestrator,
        "execute_tool",
        lambda context, name, arguments: calls.append((context, name, arguments))
        or {"ok": True, "data": {"avg_score": 0.42}},
    )

    turn = 0

    def fake_stream(_config, messages, tools):
        nonlocal turn
        model_messages.append(list(messages))
        turn += 1
        if turn == 1:
            return iter(
                [
                    orchestrator.ToolCallBatch(
                        [
                            {
                                "id": "tc1",
                                "type": "function",
                                "function": {
                                    "name": "get_run_summary",
                                    "arguments": '{"run_id":"r1"}',
                                },
                            }
                        ]
                    )
                ]
            )
        return iter([orchestrator.TextDelta("Điểm trung bình là 0.42.")])

    monkeypatch.setattr(orchestrator, "stream_completion", fake_stream)
    events = _events(
        orchestrator.stream_reply(
            session_id="s1",
            project_slug="demo",
            user_id="u1",
            role="Viewer",
            model_config=object(),
            user_message="Run này thế nào?",
            app_context={"page": "offline_evaluation", "resources": {"run_id": "r1"}},
        )
    )

    event_types = [event["type"] for event in events]
    assert "tool.started" in event_types
    assert "tool.completed" in event_types
    assert event_types[-1] == "message.completed"
    assert calls[0][0].project_slug == "demo"
    assert calls[0][1:] == ("get_run_summary", '{"run_id":"r1"}')
    assert model_messages[1][-1]["role"] == "tool"
    assert saved == [("assistant", "Điểm trung bình là 0.42.")]


def test_stream_reply_proposes_action_without_executing_it(monkeypatch):
    saved = []
    proposed = []
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "list_messages",
        lambda *_args, **_kwargs: [
            {"role": "user", "content": "Chạy lại sample lỗi", "status": "completed"}
        ],
    )
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "append_message",
        lambda _session, role, content: saved.append((role, content)) or {"id": "m4"},
    )
    monkeypatch.setattr(orchestrator, "tool_schemas", lambda: [{"type": "function"}])
    monkeypatch.setattr(orchestrator, "tool_label", lambda _name: "Chạy lại sample lỗi")
    monkeypatch.setattr(orchestrator, "tool_requires_approval", lambda _name: True)
    monkeypatch.setattr(
        orchestrator,
        "propose_tool",
        lambda *_args: {
            "ok": True,
            "arguments": {"run_id": "r1"},
            "minimum_role": "Editor",
            "proposal": {
                "title": "Chạy lại 2 sample lỗi",
                "impact": "Có thể phát sinh chi phí model.",
            },
        },
    )
    monkeypatch.setattr(
        orchestrator.assistant_repo,
        "propose_tool_call",
        lambda *args: proposed.append(args),
    )
    monkeypatch.setattr(
        orchestrator,
        "execute_tool",
        lambda *_args: (_ for _ in ()).throw(AssertionError("action đã chạy trước approval")),
    )
    monkeypatch.setattr(
        orchestrator,
        "stream_completion",
        lambda *_args: iter(
            [
                orchestrator.ToolCallBatch(
                    [
                        {
                            "id": "action-1",
                            "function": {
                                "name": "retry_failed_run_samples",
                                "arguments": '{"run_id":"r1"}',
                            },
                        }
                    ]
                )
            ]
        ),
    )

    events = _events(
        orchestrator.stream_reply(
            session_id="s1",
            project_slug="demo",
            user_id="u1",
            role="Editor",
            model_config=object(),
            user_message="Chạy lại sample lỗi",
            app_context={"resources": {"run_id": "r1"}},
        )
    )

    assert [event["type"] for event in events] == [
        "message.started",
        "status.changed",
        "tool.proposed",
        "approval.required",
        "text.delta",
        "message.completed",
    ]
    assert proposed[0][1:4] == (
        "action-1",
        "retry_failed_run_samples",
        {"run_id": "r1"},
    )
    assert events[3]["can_approve"] is True
    assert saved[0][0] == "assistant"
