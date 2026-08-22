"""SSE event helpers — một contract nhỏ dùng chung cho mọi provider."""
from __future__ import annotations

import json
from typing import Any


def sse_event(event_type: str, sequence: int, **payload: Any) -> str:
    data = {"type": event_type, "sequence": sequence, **payload}
    return (
        f"event: {event_type}\n"
        f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
    )

