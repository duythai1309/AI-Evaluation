from app.services.online.detail import _langfuse_trace_text


def test_uses_root_observation_and_preserves_conversation_roles():
    trace = {
        "input": "stale trace input",
        "output": "stale trace output",
        "observations": [
            {
                "id": "child",
                "parentObservationId": "root",
                "startTime": "2026-08-10T10:00:01Z",
                "input": "internal prompt",
                "output": "internal output",
            },
            {
                "id": "root",
                "parentObservationId": None,
                "startTime": "2026-08-10T10:00:00Z",
                "input": {
                    "messages": [
                        {"role": "user", "content": "Xin chào"},
                        {"role": "assistant", "content": "Chào bạn"},
                        {"role": "user", "content": "Bạn giúp gì được?"},
                    ]
                },
                "output": {"role": "assistant", "content": "Mình có thể hỗ trợ."},
            },
        ],
    }

    conversation, response = _langfuse_trace_text(trace)

    assert conversation == "USER: Xin chào\nASSISTANT: Chào bạn\nUSER: Bạn giúp gì được?"
    assert response == "Mình có thể hỗ trợ."


def test_parses_openai_response_json_string():
    trace = {
        "input": '[{"role":"user","content":"Hello"}]',
        "output": '{"choices":[{"message":{"role":"assistant","content":"Hi"}}]}',
    }

    assert _langfuse_trace_text(trace) == ("USER: Hello", "Hi")
