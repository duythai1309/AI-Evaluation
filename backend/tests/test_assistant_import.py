"""Nhập 1 phiên Evalain đã xong thành NHIỀU golden item — 1 item / lượt hỏi–đáp."""
import json

from backend.app.builders.wizard import assistant_import


def test_returns_none_when_session_not_found(monkeypatch):
    monkeypatch.setattr(assistant_import.assistantModel, "find_session", lambda *a: None)
    assert assistant_import.import_session_as_items("giang-test", "s1", "u1") is None


def test_returns_empty_list_when_no_turn_finished(monkeypatch):
    monkeypatch.setattr(assistant_import.assistantModel, "find_session", lambda *a: {"id": "s1"})
    monkeypatch.setattr(
        assistant_import.assistantModel, "list_messages",
        lambda sid: [{"role": "user", "content": "hỏi gì đó", "created_at": 1}],
    )
    monkeypatch.setattr(assistant_import.assistantModel, "list_tool_calls", lambda sid: [])
    assert assistant_import.import_session_as_items("giang-test", "s1", "u1") == []


def _two_turn_session(monkeypatch):
    """Lượt 1: hỏi + 1 tool call thành công + trả lời. Lượt 2: hỏi khác + trả lời khác
    hẳn — mô phỏng đúng ca thật (1 phiên nhiều chủ đề) buộc phải cắt theo lượt."""
    monkeypatch.setattr(assistant_import.assistantModel, "find_session", lambda *a: {"id": "s1"})
    monkeypatch.setattr(
        assistant_import.assistantModel, "list_messages",
        lambda sid: [
            {"role": "user", "content": "tạo evaluation set tên code 2", "created_at": 1},
            {"role": "assistant", "content": "Đã tạo xong.", "created_at": 3},
            {"role": "user", "content": "luật heuristic của nó là gì", "created_at": 4},
            {"role": "assistant", "content": "Luật là contains.", "created_at": 5},
        ],
    )
    monkeypatch.setattr(
        assistant_import.assistantModel, "list_tool_calls",
        lambda sid: [
            {
                "name": "create_evaluation_set", "status": "succeeded",
                "arguments": {"name": "code 2"}, "result": {"ok": True}, "created_at": 2,
            },
        ],
    )


def test_task_mode_splits_into_one_item_per_turn(monkeypatch):
    _two_turn_session(monkeypatch)
    items = assistant_import.import_session_as_items("giang-test", "s1", "u1", key_field="task")

    assert len(items) == 2
    assert items[0]["task"] == "tạo evaluation set tên code 2"
    assert items[0]["expected_tools"] == [{"name": "create_evaluation_set", "args": {"name": "code 2"}}]
    traj0 = json.loads(items[0]["output"])
    assert [m["role"] for m in traj0] == ["user", "assistant", "tool", "assistant"]

    # Lượt 2 KHÔNG lẫn tool call/trả lời của lượt 1 — đây chính là lỗi bản gộp cả
    # phiên từng mắc: output lượt 1 rò rỉ sang câu hỏi không liên quan của lượt 2.
    assert items[1]["task"] == "luật heuristic của nó là gì"
    assert items[1]["expected_tools"] == []
    traj1 = json.loads(items[1]["output"])
    assert [m["role"] for m in traj1] == ["user", "assistant"]
    assert traj1[-1]["content"] == "Luật là contains."


def test_question_mode_splits_into_one_item_per_turn(monkeypatch):
    _two_turn_session(monkeypatch)
    items = assistant_import.import_session_as_items("giang-test", "s1", "u1", key_field="question")

    assert len(items) == 2
    assert items[0] == {
        "question": "tạo evaluation set tên code 2",
        "output": "Đã tạo xong.",
        "tool_calls": [
            {
                "name": "create_evaluation_set",
                "arguments": {"name": "code 2"},
                "result": {"ok": True},
                "status": "succeeded",
            },
        ],
        "_source_session_id": "s1", "_source_turn": 0,
    }
    # Câu hỏi và câu trả lời TỰ KHỚP theo đúng lượt — không còn lệch như bản gộp cũ.
    # Lượt 2 không có tool call nên `tool_calls` rỗng, không lẫn tool của lượt 1.
    assert items[1] == {
        "question": "luật heuristic của nó là gì",
        "output": "Luật là contains.",
        "tool_calls": [],
        "_source_session_id": "s1", "_source_turn": 1,
    }


def test_turn_without_reply_yet_is_excluded(monkeypatch):
    monkeypatch.setattr(assistant_import.assistantModel, "find_session", lambda *a: {"id": "s1"})
    monkeypatch.setattr(
        assistant_import.assistantModel, "list_messages",
        lambda sid: [
            {"role": "user", "content": "câu đã trả lời", "created_at": 1},
            {"role": "assistant", "content": "Ok.", "created_at": 2},
            {"role": "user", "content": "câu chưa ai trả lời", "created_at": 3},
        ],
    )
    monkeypatch.setattr(assistant_import.assistantModel, "list_tool_calls", lambda sid: [])
    items = assistant_import.import_session_as_items("giang-test", "s1", "u1", key_field="question")
    assert len(items) == 1
    assert items[0]["question"] == "câu đã trả lời"


def test_list_importable_sessions_delegates_to_repo(monkeypatch):
    seen = {}

    def fake_list(slug, user_id):
        seen.update(slug=slug, user_id=user_id)
        return [{"id": "s1"}]

    monkeypatch.setattr(assistant_import.assistantModel, "list_sessions", fake_list)
    result = assistant_import.list_importable_sessions("giang-test", "u1")
    assert seen == {"slug": "giang-test", "user_id": "u1"}
    assert result == [{"id": "s1"}]
