"""Nhập 1 phiên Evalain ĐÃ XONG thành NHIỀU golden item — mỗi LƯỢT hỏi–đáp (kể cả tool
call ở giữa) là 1 item riêng, không phải cả phiên gộp thành 1 item.

Đọc thẳng từ DB (assistant_messages + assistant_tool_calls) — KHÔNG qua Connector/HTTP
nào, vì Evalain là app CỦA CHÍNH platform, không phải hệ thống ngoài cần gọi sống.

Cắt theo lượt (thay vì gộp cả phiên) vì 2 lý do: (1) 1 phiên chat thật thường lẫn NHIỀU
chủ đề khác nhau qua các lượt — gộp lại thì `question`/`task` (lượt đầu) không khớp với
`output` (lượt cuối); cắt theo lượt thì mỗi item tự khớp đúng câu hỏi của chính nó.
(2) 1 phiên dài cho ra nhiều dòng dataset thay vì chỉ 1 — tận dụng được nhiều hơn từ
cùng một lần chat.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ...repositories import assistant as assistantModel


def list_importable_sessions(slug: str, user_id: str) -> list[dict[str, Any]]:
    """Phiên Evalain CỦA USER hiện tại trong project — nguồn cho Data Builder chọn.

    Cùng giới hạn quyền riêng tư với chính trang Evalain (`assistant_repo.list_sessions`)
    — không lộ phiên của người dùng khác, dù cùng project.
    """
    return assistantModel.list_sessions(slug, user_id)


def _split_turns(
    messages: list[dict[str, Any]], tool_calls: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Cắt phiên thành các lượt theo đúng thời gian thật — mỗi lượt bắt đầu bằng 1 tin
    nhắn user, gồm mọi message/tool_call xảy ra SAU đó và TRƯỚC tin nhắn user kế tiếp.

    Trả `[{"user": <message>, "events": [(kind, row), ...]}, ...]`. Lượt chưa có gì xảy
    ra sau tin nhắn user (hỏi xong chưa kịp trả lời) vẫn giữ `events=[]` — lọc bỏ ở
    tầng gọi, không lọc ở đây để hàm này chỉ làm đúng 1 việc: cắt lượt.
    """
    events = [(m["created_at"], "msg", m) for m in messages]
    events += [(c["created_at"], "call", c) for c in tool_calls]
    events.sort(key=lambda e: e[0])

    turns: list[dict[str, Any]] = []
    current: Optional[dict[str, Any]] = None
    for _, kind, row in events:
        if kind == "msg" and row["role"] == "user":
            current = {"user": row, "events": []}
            turns.append(current)
        elif current is not None:
            current["events"].append((kind, row))
    return turns


def _segment_trajectory(user_msg: dict[str, Any], events: list[tuple]) -> list[dict[str, Any]]:
    """1 lượt -> mảng trajectory kiểu LangChain agentevals (đúng hình dạng 4 evaluator
    agentic đọc — xem judging/trajectory.py, judging/heuristic.py dùng chung .score())."""
    trajectory: list[dict[str, Any]] = [{"role": "user", "content": user_msg["content"] or ""}]
    for kind, row in events:
        if kind == "msg":
            trajectory.append({"role": row["role"], "content": row["content"] or ""})
        else:
            trajectory.append({
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": {
                    "name": row["name"],
                    "arguments": json.dumps(row.get("arguments") or {}, ensure_ascii=False),
                }}],
            })
            trajectory.append({
                "role": "tool",
                "content": json.dumps(row.get("result"), ensure_ascii=False),
            })
    return trajectory


def _last_assistant_text(events: list[tuple]) -> str:
    for kind, row in reversed(events):
        if kind == "msg" and row["role"] == "assistant" and (row["content"] or "").strip():
            return row["content"]
    return ""


def import_session_as_items(
    slug: str, session_id: str, user_id: str, key_field: str = "task"
) -> Optional[list[dict[str, Any]]]:
    """1 phiên -> NHIỀU golden item (1 item / lượt), sẵn để duyệt/sửa tay trong Data
    Builder trước khi lưu vào dataset. None nếu phiên không tồn tại/thuộc user khác.
    [] nếu phiên chưa có lượt nào xong (mới hỏi, chưa có phản hồi).

    `key_field` khớp đúng `eval_target.key_field(target)` của evaluator đang chọn:
    - "task" (evaluator agentic — goal-completion...): mỗi item {task, output=trajectory
      JSON CỦA RIÊNG LƯỢT ĐÓ, expected_tools}. `expected_tools` gợi ý từ CHÍNH tool call
      đã THÀNH CÔNG trong lượt (coi lượt demo là mẫu đúng) — người dùng tự sửa nếu
      không đúng ý.
    - còn lại (evaluator judge/heuristic/classifier — accuracy...): mỗi item {question,
      output=CÂU TRẢ LỜI CUỐI CÙNG của RIÊNG LƯỢT đó, tool_calls=tool THẬT đã gọi trong
      lượt này}. KHÔNG tự suy `reference_answer`: lấy chính câu Evalain trả lời làm đáp
      án chuẩn để so với chính nó là vô nghĩa (tự chấm mình luôn đúng) — để trống cho
      người dùng tự viết đáp án chuẩn thật.

      `tool_calls` không phải input_variable của evaluator nào (không tự động được judge
      đọc) — mục đích là cho NGƯỜI review thấy Evalain đã đọc dữ liệu gì trước khi trả
      lời, để chấm tay công bằng (viết `expected_verdict`/`expected_metric_bands` cho bộ
      calibration mà không bị "mù" bằng chứng như judge tự động).

    Cả 2 nhánh đều KHÔNG tự suy `success_criteria`/`key_points`: cần hiểu Ý ĐỊNH thật
    của user, để trống cho người dùng tự viết thay vì bịa ra tiêu chí sai.
    """
    session = assistantModel.find_session(session_id, slug, user_id)
    if session is None:
        return None
    messages = assistantModel.list_messages(session_id)
    tool_calls = assistantModel.list_tool_calls(session_id)
    turns = [t for t in _split_turns(messages, tool_calls) if t["events"]]

    items: list[dict[str, Any]] = []
    for i, turn in enumerate(turns):
        source = {"_source_session_id": session_id, "_source_turn": i}
        if key_field != "task":
            items.append({
                "question": turn["user"]["content"] or "",
                "output": _last_assistant_text(turn["events"]),
                "tool_calls": [
                    {
                        "name": row["name"],
                        "arguments": row.get("arguments") or {},
                        "result": row.get("result"),
                        "status": row.get("status"),
                    }
                    for kind, row in turn["events"]
                    if kind == "call"
                ],
                **source,
            })
            continue

        trajectory = _segment_trajectory(turn["user"], turn["events"])
        expected_tools = [
            {"name": row["name"], "args": row.get("arguments") or {}}
            for kind, row in turn["events"]
            if kind == "call" and row.get("status") == "succeeded"
        ]
        items.append({
            "task": turn["user"]["content"] or "",
            "output": json.dumps(trajectory, ensure_ascii=False),
            "expected_tools": expected_tools,
            **source,
        })
    return items
