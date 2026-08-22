"""State phiên chat LRU giữ theo chat_id + khoá theo phiên (litellm history)."""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Optional

# Sinh dataset lớn kéo dài nhiều phút và nhiều lô. Ở mức 30, người dùng thứ 31 mở
# chat sẽ đá văng phiên của người đang sinh dở — người kia nhận 409 giữa lô thứ 5.
MAX_SESSIONS = 100
MAX_MESSAGES = 40  # số message user/assistant tối đa giữ lại mỗi phiên LLM (system không tính)

# chat_id -> [{"role", "content"}] — LRU đơn giản, tối đa MAX_SESSIONS phiên
_histories: "OrderedDict[str, list[dict]]" = OrderedDict()

# 1 khoá cho mỗi chat_id. Hai request trên CÙNG phiên phải xếp hàng (nếu không sẽ
# xen kẽ nhau vào chung một list lịch sử và làm hỏng hội thoại); phiên khác nhau
# vẫn chạy song song, nên không biến server thành hàng đợi một luồng.
_locks_guard = threading.Lock()
_chat_locks: dict[str, threading.Lock] = {}


def _lock_for(chat_id: str) -> threading.Lock:
    with _locks_guard:
        return _chat_locks.setdefault(chat_id, threading.Lock())


def has_llm_session(chat_id: Optional[str]) -> bool:
    return bool(chat_id) and chat_id in _histories


def compact_last_turn(chat_id: str, user_note: str, assistant_note: str) -> None:
    """Rút gọn lượt vừa xong trong lịch sử phiên — thay bằng 2 dòng ghi chú ngắn.

    Sinh dataset lớn là hàng chục lượt, mỗi lượt để lại trong lịch sử một prompt
    kèm tới 60 câu "tránh trùng" và một mảng JSON 15-25 item. Giữ nguyên thì tới
    lô thứ 8 model phải đọc lại toàn bộ JSON do chính nó viết ở 7 lô trước — chậm
    dần, đắt dần, và chẳng để làm gì: chống trùng đã do prompt của LÔ HIỆN TẠI lo
    (danh sách câu đã có được gửi kèm mỗi lần).

    Không đụng tới message ĐẦU — nơi chứa brief và toàn bộ tài liệu đính kèm.
    """
    with _lock_for(chat_id):
        history = _histories.get(chat_id)
        if not history or len(history) < 2:
            return
        # Chỉ gộp đúng cặp user→assistant vừa xong; hình dạng khác thì bỏ qua cho an toàn
        if history[-1]["role"] != "assistant" or history[-2]["role"] != "user":
            return
        # GHIM message user đầu tiên: nó chứa brief + toàn bộ tài liệu đính kèm. Nếu
        # cặp cuối chính là lượt đầu (phiên mới, chưa có lô nào) thì rút gọn ở đây sẽ
        # xoá sạch tài liệu và các lô sau sinh lạc đề mà không ai biết vì sao.
        first_user = next(
            (i for i, m in enumerate(history) if m["role"] != "system"), len(history)
        )
        if len(history) - 2 <= first_user:
            return
        history[-2] = {"role": "user", "content": user_note}
        history[-1] = {"role": "assistant", "content": assistant_note}


def drop_llm_session(chat_id: str) -> None:
    _histories.pop(chat_id, None)
    with _locks_guard:
        _chat_locks.pop(chat_id, None)
