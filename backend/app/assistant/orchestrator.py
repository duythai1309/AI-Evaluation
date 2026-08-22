"""Agent loop cho Assistant: streaming, read tools và action proposal."""
from __future__ import annotations

import logging
import json
import re
import uuid
from collections.abc import Iterator
from typing import Any

from ..core.config import ASSISTANT_MAX_HISTORY_MESSAGES, ASSISTANT_MAX_TOOL_CALLS
from ..repositories import assistant as assistant_repo
from .context import context_block
from .events import sse_event
from .knowledge import feature_for_query, knowledge_for_query
from .llm import TextDelta, ToolCallBatch, stream_completion
from .permissions import role_allows_tool
from .prompts import PROMPT_VERSION, SYSTEM_PROMPT
from .review_log import write_review_event
from ..builders.evaluator.llm_provider import LLMProviderError
from .tools import (
    ToolContext,
    execute_tool,
    propose_tool,
    tool_requires_approval,
    tool_schemas,
)
from .tools.registry import tool_label

logger = logging.getLogger("eval_platform.assistant")

_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b"),
    re.compile(r"(?i)(api[_-]?key|authorization|bearer)\s*[:=]\s*[^\s,;]+"),
)


def _public_error(exc: Exception) -> str:
    if isinstance(exc, LLMProviderError):
        message = str(exc)[:500]
        for pattern in _SECRET_PATTERNS:
            message = pattern.sub("[credential hidden]", message)
        return message
    if isinstance(exc, RuntimeError) and str(exc) == "Model không trả về nội dung":
        return str(exc)
    if isinstance(exc, RuntimeError) and str(exc).startswith("Evalain đã đạt giới hạn"):
        return str(exc)
    return "Evalain gặp lỗi khi xử lý câu trả lời. Vui lòng thử lại."


def stream_reply(
    *,
    session_id: str,
    project_slug: str,
    user_id: str,
    role: str,
    model_config: Any,
    user_message: str,
    app_context: dict[str, Any],
    action_context: dict[str, Any] | None = None,
) -> Iterator[str]:
    """Stream một assistant message và persist câu trả lời hoàn chỉnh khi xong."""
    sequence = 0
    sequence += 1
    yield sse_event("message.started", sequence, session_id=session_id)

    knowledge_feature = feature_for_query(user_message, app_context.get("page"))
    knowledge_sources = list((knowledge_feature or {}).get("verified_sources") or [])
    guide = knowledge_for_query(
        user_message, app_context.get("page"), project_slug=project_slug
    )
    system_parts = [SYSTEM_PROMPT]
    if guide:
        system_parts.append("<product_knowledge>\n" + guide + "\n</product_knowledge>")
    system_parts.append(context_block(project_slug, app_context))

    stored = assistant_repo.list_messages(
        session_id, limit=ASSISTANT_MAX_HISTORY_MESSAGES
    )
    history = [
        {"role": message["role"], "content": message["content"]}
        for message in stored
        if message["role"] in {"user", "assistant"}
        and message.get("status") == "completed"
    ]
    messages = [{"role": "system", "content": "\n\n".join(system_parts)}, *history]

    visible_chunks: list[str] = []
    review_tools: list[dict[str, Any]] = []
    tool_context = ToolContext(
        project_slug=project_slug,
        user_id=user_id,
        role=role,
        app_context=app_context,
        action_context=action_context,
    )
    schemas = tool_schemas()
    total_tool_calls = 0
    try:
        while True:
            sequence += 1
            yield sse_event(
                "status.changed", sequence, session_id=session_id, label="Đang suy nghĩ"
            )
            round_text: list[str] = []
            pending_calls: list[dict[str, Any]] = []
            for event in stream_completion(model_config, messages, schemas):
                if isinstance(event, TextDelta):
                    round_text.append(event.text)
                    visible_chunks.append(event.text)
                    sequence += 1
                    yield sse_event(
                        "text.delta", sequence, session_id=session_id, delta=event.text
                    )
                elif isinstance(event, ToolCallBatch):
                    pending_calls.extend(event.calls)

            if not pending_calls:
                break

            if total_tool_calls + len(pending_calls) > ASSISTANT_MAX_TOOL_CALLS:
                raise RuntimeError(
                    f"Evalain đã đạt giới hạn {ASSISTANT_MAX_TOOL_CALLS} tool calls cho một lượt. "
                    "Hãy chia yêu cầu thành câu hỏi nhỏ hơn."
                )
            total_tool_calls += len(pending_calls)
            normalized_calls = []
            for index, call in enumerate(pending_calls):
                function = call.get("function") or {}
                normalized_calls.append(
                    {
                        "id": call.get("id") or f"call_{uuid.uuid4().hex}_{index}",
                        "type": "function",
                        "function": {
                            "name": str(function.get("name") or ""),
                            "arguments": str(function.get("arguments") or "{}"),
                        },
                    }
                )
            messages.append(
                {
                    "role": "assistant",
                    "content": "".join(round_text) or None,
                    "tool_calls": normalized_calls,
                }
            )

            approval_pending = False
            for call in normalized_calls:
                name = call["function"]["name"]
                label = tool_label(name)
                try:
                    audit_arguments = json.loads(call["function"]["arguments"] or "{}")
                    if not isinstance(audit_arguments, dict):
                        audit_arguments = {"invalid_arguments": True}
                except (TypeError, ValueError, json.JSONDecodeError):
                    audit_arguments = {"invalid_arguments": True}
                if tool_requires_approval(name):
                    prepared = propose_tool(
                        tool_context, name, call["function"]["arguments"]
                    )
                    if prepared.get("ok"):
                        assistant_repo.propose_tool_call(
                            session_id,
                            call["id"],
                            name,
                            prepared["arguments"],
                            prepared["proposal"],
                            prepared.get("execution_context") or {},
                        )
                        approval_pending = True
                        review_tools.append(
                            {
                                "name": name,
                                "status": "proposed",
                                "tool_call_id": call["id"],
                            }
                        )
                        sequence += 1
                        yield sse_event(
                            "tool.proposed",
                            sequence,
                            session_id=session_id,
                            tool_call_id=call["id"],
                            tool_name=name,
                            label=label,
                        )
                        sequence += 1
                        yield sse_event(
                            "approval.required",
                            sequence,
                            session_id=session_id,
                            tool_call_id=call["id"],
                            tool_name=name,
                            label=label,
                            proposal=prepared["proposal"],
                            minimum_role=prepared["minimum_role"],
                            can_approve=role_allows_tool(
                                role, prepared["minimum_role"]
                            ),
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["id"],
                                "name": name,
                                "content": json.dumps(
                                    {
                                        "ok": True,
                                        "approval_pending": True,
                                        "proposal": prepared["proposal"],
                                    },
                                    ensure_ascii=False,
                                ),
                            }
                        )
                        continue

                    # Proposal không hợp lệ được ghi như tool failure để model có thể
                    # giải thích/correct arguments trong vòng tiếp theo.
                    assistant_repo.start_tool_call(
                        session_id, call["id"], name, audit_arguments
                    )
                    assistant_repo.finish_tool_call(session_id, call["id"], prepared)
                    review_tools.append(
                        {
                            "name": name,
                            "status": "failed",
                            "tool_call_id": call["id"],
                            "error": prepared.get("error"),
                        }
                    )
                    sequence += 1
                    yield sse_event(
                        "tool.completed",
                        sequence,
                        session_id=session_id,
                        tool_call_id=call["id"],
                        tool_name=name,
                        label=label,
                        success=False,
                    )
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "name": name,
                            "content": json.dumps(prepared, ensure_ascii=False),
                        }
                    )
                    continue

                assistant_repo.start_tool_call(
                    session_id, call["id"], name, audit_arguments
                )
                sequence += 1
                yield sse_event(
                    "tool.started",
                    sequence,
                    session_id=session_id,
                    tool_call_id=call["id"],
                    tool_name=name,
                    label=label,
                )
                result = execute_tool(tool_context, name, call["function"]["arguments"])
                assistant_repo.finish_tool_call(session_id, call["id"], result)
                review_tools.append(
                    {
                        "name": name,
                        "status": "succeeded" if result.get("ok") else "failed",
                        "tool_call_id": call["id"],
                        **({"error": result.get("error")} if not result.get("ok") else {}),
                    }
                )
                sequence += 1
                yield sse_event(
                    "tool.completed",
                    sequence,
                    session_id=session_id,
                    tool_call_id=call["id"],
                    tool_name=name,
                    label=label,
                    success=bool(result.get("ok")),
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "name": name,
                        "content": json.dumps(result, ensure_ascii=False, default=str),
                    }
                )

            if approval_pending:
                content = "".join(visible_chunks).strip()
                if not content:
                    content = "Mình đã chuẩn bị hành động. Hãy kiểm tra tác động và xác nhận bên dưới."
                    sequence += 1
                    yield sse_event(
                        "text.delta", sequence, session_id=session_id, delta=content
                    )
                    visible_chunks.append(content)
                saved = assistant_repo.append_message(
                    session_id, "assistant", "".join(visible_chunks).strip()
                )
                write_review_event(
                    "turn.completed",
                    session_id=session_id,
                    message_id=saved["id"],
                    project_slug=project_slug,
                    user_id=user_id,
                    page=app_context.get("page"),
                    knowledge_feature=(knowledge_feature or {}).get("id"),
                    knowledge_sources=knowledge_sources,
                    prompt_version=PROMPT_VERSION,
                    question=user_message,
                    answer="".join(visible_chunks).strip(),
                    tools=review_tools,
                    finish_reason="approval_required",
                )
                sequence += 1
                yield sse_event(
                    "message.completed",
                    sequence,
                    session_id=session_id,
                    message_id=saved["id"],
                )
                return

        content = "".join(visible_chunks).strip()
        if not content:
            raise RuntimeError("Model không trả về nội dung")
        saved = assistant_repo.append_message(session_id, "assistant", content)
        write_review_event(
            "turn.completed",
            session_id=session_id,
            message_id=saved["id"],
            project_slug=project_slug,
            user_id=user_id,
            page=app_context.get("page"),
            knowledge_feature=(knowledge_feature or {}).get("id"),
            knowledge_sources=knowledge_sources,
            prompt_version=PROMPT_VERSION,
            question=user_message,
            answer=content,
            tools=review_tools,
            finish_reason="answer",
        )
        sequence += 1
        yield sse_event(
            "message.completed",
            sequence,
            session_id=session_id,
            message_id=saved["id"],
        )
    except GeneratorExit:
        logger.info("Assistant stream canceled session=%s", session_id)
        raise
    except Exception as exc:
        logger.warning(
            "Assistant stream failed session=%s error_type=%s",
            session_id,
            type(exc).__name__,
        )
        sequence += 1
        write_review_event(
            "turn.failed",
            session_id=session_id,
            project_slug=project_slug,
            user_id=user_id,
            page=app_context.get("page"),
            knowledge_feature=(knowledge_feature or {}).get("id"),
            knowledge_sources=knowledge_sources,
            prompt_version=PROMPT_VERSION,
            question=user_message,
            tools=review_tools,
            error_type=type(exc).__name__,
            error=_public_error(exc),
        )
        yield sse_event(
            "error",
            sequence,
            session_id=session_id,
            message=_public_error(exc),
        )
