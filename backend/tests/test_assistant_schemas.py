import pytest
from pydantic import ValidationError

from backend.app.schemas.assistant import (
    AssistantContext,
    AssistantMessageCreate,
    AssistantToolDecision,
)


def test_accepts_known_page_and_resource():
    context = AssistantContext(
        page="offline_evaluation", resources={"run_id": "run-123"}
    )
    assert context.resources == {"run_id": "run-123"}


def test_rejects_unknown_page_context():
    with pytest.raises(ValidationError):
        AssistantContext(page="admin_secrets")


def test_rejects_unknown_resource_key():
    with pytest.raises(ValidationError):
        AssistantContext(page="datasets", resources={"api_key": "secret"})


def test_message_must_not_be_blank():
    with pytest.raises(ValidationError):
        AssistantMessageCreate(message="   ")


def test_tool_decision_accepts_only_approve_or_skip():
    assert AssistantToolDecision(tool_call_id="call-1", decision="approve").decision == "approve"
    with pytest.raises(ValidationError):
        AssistantToolDecision(tool_call_id="call-1", decision="run-anyway")


def test_action_context_is_bounded_and_closed():
    request = AssistantMessageCreate(
        message="Sinh output",
        action_context={"data_builder": {"items": [{"id": "g1"}]}},
    )
    assert request.action_context["data_builder"]["items"][0]["id"] == "g1"
    with pytest.raises(ValidationError):
        AssistantMessageCreate(message="x", action_context={"arbitrary": {}})
