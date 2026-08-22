"""Chat qua litellm giữ lịch sử theo chat_id (llm_chat / _llm_chat_locked)."""
from __future__ import annotations

from typing import Optional

from .llm_provider import (
    LLM_RETRIES,
    LLM_TIMEOUT,
    LLMModelConfig,
    LLMProviderError,
    _provider_message,
)
from .session_store import (
    MAX_MESSAGES,
    MAX_SESSIONS,
    _chat_locks,
    _histories,
    _lock_for,
    _locks_guard,
)


def llm_chat(
    chat_id: str,
    message: str,
    config: LLMModelConfig,
    system: Optional[str] = None,
) -> str:
    """Gửi 1 lượt chat tới LLM qua litellm, trả về text; tự nối lịch sử theo chat_id.

    `system` chỉ dùng khi mở phiên mới (lượt đầu của chat_id).
    """
    # Import lười: litellm nặng, chỉ nạp khi provider thực sự được gọi.
    # Dùng litellm.main.completion (BẢN GỐC) chứ KHÔNG phải litellm.completion:
    # langevals_core.litellm_patch — chạy khi một run eval import evaluator trong
    # cùng process — monkeypatch litellm.completion để nhồi mọi X_LITELLM_* từ
    # os.environ vào kwargs bằng phép GHI ĐÈ. Builder chạy trong request thread
    # nên sẽ bị run eval song song cướp mất api_key/api_base nếu dùng bản đã patch.
    try:
        from litellm.main import completion as litellm_completion
    except ImportError as e:
        raise LLMProviderError(f"Chưa cài package litellm (pip install litellm): {e}")

    with _lock_for(chat_id):
        return _llm_chat_locked(chat_id, message, config, system)


def _llm_chat_locked(
    chat_id: str, message: str, config: LLMModelConfig, system: Optional[str]
) -> str:
    """Thân của `llm_chat` — chỉ gọi khi đã giữ khoá của chat_id."""
    # Vẫn là litellm.main (bản gốc), lý do xem chú thích ở llm_chat. sys.modules
    # đã cache nên import lại không tốn gì.
    from litellm.main import completion as litellm_completion

    history = _histories.get(chat_id)
    if history is None:
        history = [{"role": "system", "content": system}] if system else []
        _histories[chat_id] = history
        while len(_histories) > MAX_SESSIONS:  # LRU: bỏ phiên cũ nhất
            evicted, _ = _histories.popitem(last=False)
            with _locks_guard:
                _chat_locks.pop(evicted, None)  # khỏi rò khoá theo thời gian
    _histories.move_to_end(chat_id)

    history.append({"role": "user", "content": message})

    try:
        resp = litellm_completion(
            model=config.model,
            messages=list(history),
            timeout=LLM_TIMEOUT,
            num_retries=LLM_RETRIES,
            # Model reasoning (o*, gpt-5) không nhận temperature/top_p tuỳ ý — thiếu
            # cờ này litellm ném UnsupportedParamsError thay vì bỏ param không hỗ trợ
            drop_params=True,
            **config.params,
        )
    except Exception as e:  # litellm ném cả họ openai.* lẫn BudgetExceededError (Exception thuần)
        history.pop()  # bỏ lượt user chưa được trả lời — retry không bị nhân đôi
        raise LLMProviderError(_provider_message(e)) from e

    reply = (resp.choices[0].message.content or "").strip()
    if not reply:
        # Hay gặp với model reasoning khi max_tokens nhỏ: token bị tiêu hết cho
        # phần reasoning, content rỗng. Không chặn ở đây thì FE hiện thông báo
        # "đã tạo file" trong khi chẳng có gì.
        history.pop()
        raise LLMProviderError(
            f"Model '{config.label or config.model}' trả về nội dung rỗng — model "
            "reasoning có thể đã tiêu hết max_tokens cho reasoning, thử tăng max_tokens."
        )
    history.append({"role": "assistant", "content": reply})

    # Cắt bớt hội thoại dài: giữ system + tin nhắn ĐẦU TIÊN + MAX_MESSAGES-1 tin cuối.
    #
    # Phải ghim tin nhắn đầu vì nó chứa brief và toàn bộ tài liệu đính kèm (file
    # người dùng chọn, nội dung tải từ link). Cách cắt cũ chỉ giữ N tin cuối nên
    # tài liệu là thứ RA ĐI ĐẦU TIÊN — các lô sinh về sau mất sạch nguồn để bám
    # mà không ai biết. Với dataset lớn (>20 lô) đây là lỗi âm thầm rất khó thấy.
    system = history[:1] if history and history[0]["role"] == "system" else []
    body = [m for m in history if m["role"] != "system"]
    history[:] = system + body[:1] + body[1:][-(MAX_MESSAGES - 1):]

    return reply
