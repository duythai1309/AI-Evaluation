from types import SimpleNamespace

from backend.app.assistant.llm import TextDelta, ToolCallBatch, stream_completion
from backend.app.builders.evaluator.llm_provider import LLMModelConfig


def _chunk(*, content=None, tool_calls=None):
    delta = SimpleNamespace(content=content, tool_calls=tool_calls or [])
    return SimpleNamespace(choices=[SimpleNamespace(delta=delta)])


def _tool_part(index, *, call_id=None, name=None, arguments=None):
    return SimpleNamespace(
        index=index,
        id=call_id,
        function=SimpleNamespace(name=name, arguments=arguments),
    )


def test_stream_completion_accumulates_native_tool_call_deltas(monkeypatch):
    captured = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return iter(
            [
                _chunk(
                    tool_calls=[
                        _tool_part(
                            0,
                            call_id="call-1",
                            name="get_run_",
                            arguments='{"run_',
                        )
                    ]
                ),
                _chunk(
                    tool_calls=[
                        _tool_part(
                            0,
                            name="summary",
                            arguments='id":"run-1"}',
                        )
                    ]
                ),
            ]
        )

    monkeypatch.setattr("litellm.main.completion", fake_completion)
    config = LLMModelConfig(
        model="openrouter/test-model",
        params={"api_key": "not-a-real-key", "temperature": 0.1},
    )

    events = list(
        stream_completion(
            config,
            [{"role": "user", "content": "Run này thế nào?"}],
            [{"type": "function", "function": {"name": "get_run_summary"}}],
        )
    )

    assert events == [
        ToolCallBatch(
            [
                {
                    "id": "call-1",
                    "type": "function",
                    "function": {
                        "name": "get_run_summary",
                        "arguments": '{"run_id":"run-1"}',
                    },
                }
            ]
        )
    ]
    assert captured["tool_choice"] == "auto"
    assert captured["stream"] is True
    assert captured["temperature"] == 0.1


def test_stream_completion_yields_text_and_omits_tools_when_empty(monkeypatch):
    captured = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        return iter([_chunk(content="Xin "), _chunk(content="chào")])

    monkeypatch.setattr("litellm.main.completion", fake_completion)
    config = LLMModelConfig(model="openai/test-model", params={})

    assert list(stream_completion(config, [], [])) == [
        TextDelta("Xin "),
        TextDelta("chào"),
    ]
    assert "tools" not in captured
    assert "tool_choice" not in captured
