"""LiteLLM streaming adapter riêng cho Assistant, gồm native tool calls."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..builders.evaluator.llm_provider import LLMModelConfig, LLMProviderError, _provider_message


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class ToolCallBatch:
    calls: list[dict[str, Any]]


def _value(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def stream_completion(
    config: LLMModelConfig,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
) -> Iterator[TextDelta | ToolCallBatch]:
    try:
        from litellm.main import completion as litellm_completion
    except ImportError as exc:
        raise LLMProviderError(f"Chưa cài package litellm: {exc}") from exc

    try:
        kwargs: dict[str, Any] = dict(
            model=config.model,
            messages=messages,
            stream=True,
            timeout=120,
            num_retries=3,
            drop_params=True,
            **config.params,
        )
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        response = litellm_completion(**kwargs)
        accumulated: dict[int, dict[str, Any]] = {}
        for chunk in response:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta: Any = getattr(choices[0], "delta", None)
            content = _value(delta, "content") if delta is not None else None
            if content:
                yield TextDelta(str(content))
            for part in _value(delta, "tool_calls", []) or []:
                index = int(_value(part, "index", 0) or 0)
                current = accumulated.setdefault(
                    index,
                    {"id": "", "type": "function", "function": {"name": "", "arguments": ""}},
                )
                if _value(part, "id"):
                    current["id"] = str(_value(part, "id"))
                function = _value(part, "function", {}) or {}
                if _value(function, "name"):
                    current["function"]["name"] += str(_value(function, "name"))
                if _value(function, "arguments"):
                    current["function"]["arguments"] += str(_value(function, "arguments"))
        if accumulated:
            yield ToolCallBatch([accumulated[index] for index in sorted(accumulated)])
    except GeneratorExit:
        raise
    except Exception as exc:
        raise LLMProviderError(_provider_message(exc)) from exc
