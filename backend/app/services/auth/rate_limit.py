"""
Chống brute-force bằng cửa sổ trượt trong RAM.

Giới hạn đã biết: state nằm trong tiến trình, KHÔNG đúng khi chạy nhiều
worker/instance. Muốn chuẩn thì đẩy sang Redis — ngoài phạm vi đợt này.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Callable

_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def reset() -> None:
    """Xoá toàn bộ bộ đếm — dùng trong test."""
    _hits.clear()


def hit(
    bucket: str,
    key: str,
    limit: int,
    window_seconds: int,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Ghi nhận một lần thử. Trả False nếu đã vượt ngưỡng trong cửa sổ."""
    now = clock()
    q = _hits[(bucket, key)]
    while q and now - q[0] > window_seconds:
        q.popleft()
    if len(q) >= limit:
        return False
    q.append(now)
    return True
