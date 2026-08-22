"""Provider "connector" — chat qua app AI-SDK, giữ httpx.Client theo chat_id."""
from __future__ import annotations

import uuid
from collections import OrderedDict
from typing import Optional

import httpx
from fastapi import HTTPException

from ...db import rows
from ...services.connectors import CHAT_PAGE_RE, sse_text
from .prompts import NUDGE_PROMPT
from .reply_parsing import _package_reply, _strip_blocks
from .session_store import MAX_SESSIONS

# chat_id -> httpx.Client (giữ cookie guest) — LRU đơn giản, tối đa MAX_SESSIONS phiên
_sessions: "OrderedDict[str, httpx.Client]" = OrderedDict()
_origins: dict[str, str] = {}


def _find_chat_endpoint(slug: str) -> str:
    for c in rows(
        "SELECT endpoint FROM connectors WHERE project_slug = %s AND status = 'connected'",
        (slug,),
    ):
        if c["endpoint"] and CHAT_PAGE_RE.match(c["endpoint"]):
            return c["endpoint"]
    raise HTTPException(
        status_code=503,
        detail="Chưa có connector chat nào Healthy (dạng http://host/chat/<uuid>) — "
        "thêm và Test ở trang Setup / Connectors trước.",
    )


def _connector_send(client: httpx.Client, origin: str, chat_id: str, text: str) -> str:
    """Gửi 1 lượt chat tới app AI-SDK qua client đã giữ cookie, trả text đầy đủ."""
    body = {
        "id": chat_id,
        "message": {
            "id": str(uuid.uuid4()),
            "role": "user",
            "parts": [{"type": "text", "text": text}],
        },
        "selectedChatModel": "chat-model",
        "selectedVisibilityType": "private",
    }
    try:
        resp = client.post(f"{origin}/api/chat", json=body)
    except httpx.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Chat app lỗi: {type(e).__name__}: {e}")
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502, detail=f"Chat app trả về HTTP {resp.status_code}"
        )
    return sse_text(resp.text)


def _connector_turn(
    slug: str, chat_id: Optional[str], message: str, profile: "BuilderProfile"
) -> dict:
    """1 lượt chat qua provider connector (app AI-SDK)."""
    endpoint = _find_chat_endpoint(slug)
    origin = CHAT_PAGE_RE.match(endpoint).group("origin")

    first_turn = chat_id is None or chat_id not in _sessions
    if first_turn:
        chat_id = str(uuid.uuid4())
        client = httpx.Client(timeout=120)
        try:
            client.get(f"{origin}/api/auth/guest?redirectUrl=%2F", follow_redirects=True)
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=502,
                detail=f"Chat app connector ({origin}) không chạy — bật model LLM "
                "(kèm api_key hoặc OPENAI_API_KEY trong .env) ở Setup / LLM Models, "
                f"hoặc khởi động lại chat app. Lỗi gốc: {e}",
            )
        _sessions[chat_id] = client
        _origins[chat_id] = origin
        while len(_sessions) > MAX_SESSIONS:  # LRU: bỏ phiên cũ nhất
            old_id, old_client = _sessions.popitem(last=False)
            _origins.pop(old_id, None)
            old_client.close()
    client = _sessions[chat_id]
    _sessions.move_to_end(chat_id)

    text = profile.system + message if first_turn else message
    full = _connector_send(client, _origins.get(chat_id, origin), chat_id, text)
    result = _package_reply(chat_id, full, "connector", profile)
    # Lượt đầu mà model trả văn xuôi (hay gặp khi user chỉ chào hỏi) → nhắc đúng 1 lần
    if first_turn and not result["files"] and not result["questions"]:
        try:
            retry = _package_reply(
                chat_id,
                _connector_send(client, _origins.get(chat_id, origin), chat_id, NUDGE_PROMPT),
                "connector",
                profile,
            )
            if retry["files"] or retry["questions"]:
                result = retry
        except HTTPException:
            pass
    # Build xong file → gửi thêm 1 lượt trong cùng chat để LLM tóm tắt (lỗi thì bỏ qua)
    if result["files"]:
        try:
            result["summary"] = _strip_blocks(
                _connector_send(
                    client, _origins.get(chat_id, origin), chat_id, profile.summary_prompt
                )
            ) or None
        except HTTPException:
            pass
    return result
