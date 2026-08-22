"""API cho Assistant toàn cục: session persistence và SSE chat."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from ...assistant.actions import start_approved_action
from ...assistant.orchestrator import stream_reply
from ...assistant.permissions import role_allows_tool
from ...assistant.review_log import write_review_event
from ...assistant.tools import tool_minimum_role
from ...builders.evaluator.llm_provider import _find_chat_model
from ...core.config import ASSISTANT_ACTIONS_ENABLED, ASSISTANT_ENABLED
from ...repositories import assistant as assistant_repo
from ...repositories import dataset_import as dataset_import_repo
from ...schemas.assistant import (
    AssistantMessageCreate,
    AssistantSessionCreate,
    AssistantSessionModelUpdate,
    AssistantToolDecision,
    AssistantDatasetImportStage,
)

router = APIRouter()


def _enabled() -> None:
    if not ASSISTANT_ENABLED:
        raise HTTPException(status_code=404, detail="Assistant chưa được bật")


def _user_id(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if not user:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return str(user["id"])


def _session_or_404(session_id: str, slug: str, user_id: str) -> dict:
    session = assistant_repo.find_session(session_id, slug, user_id)
    if session is None:
        # 404 để không lộ session thuộc user/project khác.
        raise HTTPException(status_code=404, detail="Cuộc trò chuyện không tồn tại")
    return session


@router.post("/api/projects/{slug}/assistant/dataset-imports", tags=["Assistant"])
def stage_dataset_import(slug: str, payload: AssistantDatasetImportStage, request: Request):
    """Lưu snapshot file đã parse, không đưa rows vào message/tool-call history."""
    _enabled()
    if not ASSISTANT_ACTIONS_ENABLED:
        raise HTTPException(status_code=503, detail="Hành động của Evalain chưa được bật")
    user_id = _user_id(request)
    role = str(getattr(request.state, "role", "Viewer"))
    if not role_allows_tool(role, "Editor"):
        raise HTTPException(status_code=403, detail="Import Dataset cần quyền Editor trở lên")
    try:
        return dataset_import_repo.stage(
            slug, user_id, payload.source_file, payload.columns, payload.rows, payload.rejects
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/api/projects/{slug}/assistant/sessions", tags=["Assistant"])
def create_session(slug: str, payload: AssistantSessionCreate, request: Request):
    _enabled()
    return assistant_repo.create_session(slug, _user_id(request), payload.model_code)


@router.get("/api/projects/{slug}/assistant/sessions", tags=["Assistant"])
def list_sessions(slug: str, request: Request):
    _enabled()
    return assistant_repo.list_sessions(slug, _user_id(request))


@router.get(
    "/api/projects/{slug}/assistant/sessions/{session_id}", tags=["Assistant"]
)
def get_session(slug: str, session_id: str, request: Request):
    _enabled()
    user_id = _user_id(request)
    session = _session_or_404(session_id, slug, user_id)
    role = str(getattr(request.state, "role", "Viewer"))
    tool_calls = assistant_repo.list_tool_calls(session_id)
    for call in tool_calls:
        minimum_role = tool_minimum_role(call["name"])
        call["minimum_role"] = minimum_role
        call["can_approve"] = bool(
            minimum_role and role_allows_tool(role, minimum_role)
        )
    return {
        **session,
        "messages": assistant_repo.list_messages(session_id),
        "tool_calls": tool_calls,
    }


@router.patch(
    "/api/projects/{slug}/assistant/sessions/{session_id}/model",
    tags=["Assistant"],
)
def update_session_model(
    slug: str,
    session_id: str,
    payload: AssistantSessionModelUpdate,
    request: Request,
):
    """Đổi model cho tin nhắn tiếp theo mà không tạo lại cuộc trò chuyện."""
    _enabled()
    user_id = _user_id(request)
    _session_or_404(session_id, slug, user_id)
    if _find_chat_model(slug, payload.model_code) is None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Model chưa bật, không hỗ trợ chat hoặc chưa có API key. "
                "Hãy kiểm tra tại Setup / LLM Models."
            ),
        )
    updated = assistant_repo.update_session_model(
        session_id, slug, user_id, payload.model_code
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Cuộc trò chuyện không tồn tại")
    return updated


@router.delete(
    "/api/projects/{slug}/assistant/sessions/{session_id}", tags=["Assistant"]
)
def delete_session(slug: str, session_id: str, request: Request):
    _enabled()
    if not assistant_repo.delete_session(session_id, slug, _user_id(request)):
        raise HTTPException(status_code=404, detail="Cuộc trò chuyện không tồn tại")
    return {"deleted": session_id}


@router.post(
    "/api/projects/{slug}/assistant/sessions/{session_id}/messages",
    tags=["Assistant"],
)
def send_message(
    slug: str,
    session_id: str,
    payload: AssistantMessageCreate,
    request: Request,
):
    _enabled()
    session = _session_or_404(session_id, slug, _user_id(request))
    model_config = _find_chat_model(slug, session.get("model_code"))
    if model_config is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Chưa có LLM Model đang bật và có API key. "
                "Hãy cấu hình tại Setup / LLM Models."
            ),
        )

    context = payload.context.model_dump(exclude_none=True)
    user_message = assistant_repo.append_message(
        session_id,
        "user",
        payload.message,
        context_snapshot=context,
    )
    write_review_event(
        "turn.started",
        session_id=session_id,
        message_id=user_message["id"],
        project_slug=slug,
        user_id=_user_id(request),
        model=(
            session.get("model_code")
            or getattr(model_config, "label", None)
            or getattr(model_config, "model", None)
        ),
        page=context.get("page"),
        resources=context.get("resources") or {},
        question=payload.message,
    )
    stream = stream_reply(
        session_id=session_id,
        project_slug=slug,
        user_id=_user_id(request),
        role=str(getattr(request.state, "role", "Viewer")),
        model_config=model_config,
        user_message=payload.message,
        app_context=context,
        action_context=payload.action_context,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/api/projects/{slug}/assistant/sessions/{session_id}/tool-decisions",
    tags=["Assistant"],
)
def decide_tool(
    slug: str,
    session_id: str,
    payload: AssistantToolDecision,
    request: Request,
):
    """Approve/skip đúng proposal đã lưu; không nhận lại arguments từ frontend."""
    _enabled()
    user_id = _user_id(request)
    _session_or_404(session_id, slug, user_id)
    current = assistant_repo.find_tool_call(session_id, payload.tool_call_id)
    if current is None or not current.get("requires_approval"):
        raise HTTPException(status_code=404, detail="Đề nghị hành động không tồn tại")

    role = str(getattr(request.state, "role", "Viewer"))
    minimum_role = tool_minimum_role(current["name"])
    if payload.decision == "approve" and (
        minimum_role is None or not role_allows_tool(role, minimum_role)
    ):
        raise HTTPException(
            status_code=403,
            detail=f"Hành động này cần quyền {minimum_role or 'Editor'} trở lên",
        )

    tool_call, claimed = assistant_repo.decide_tool_call(
        session_id, payload.tool_call_id, payload.decision, user_id
    )
    if tool_call is None:
        raise HTTPException(status_code=404, detail="Đề nghị hành động không tồn tại")
    if not claimed:
        return {"tool_call": tool_call, "idempotent": True, "assistant_message": None}

    if payload.decision == "skip":
        write_review_event(
            "tool.decision",
            session_id=session_id,
            project_slug=slug,
            user_id=user_id,
            tool_call_id=payload.tool_call_id,
            tool_name=tool_call["name"],
            decision="skip",
            idempotent=False,
        )
        message = assistant_repo.append_message(
            session_id,
            "assistant",
            "Đã bỏ qua hành động theo yêu cầu của bạn. Không có dữ liệu nào bị thay đổi.",
        )
        return {"tool_call": tool_call, "idempotent": False, "assistant_message": message}

    write_review_event(
        "tool.decision",
        session_id=session_id,
        project_slug=slug,
        user_id=user_id,
        tool_call_id=payload.tool_call_id,
        tool_name=tool_call["name"],
        decision="approve",
        idempotent=False,
    )
    start_approved_action(
        session_id=session_id,
        tool_call_id=payload.tool_call_id,
        project_slug=slug,
        user_id=user_id,
        role=role,
    )
    return {"tool_call": tool_call, "idempotent": False, "assistant_message": None}
