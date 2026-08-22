"""Test bộ chấm trajectory_match thật (routing-accuracy, tool-call-correctness)."""
import json

from backend.app.services.judging.trajectory import score_trajectory_match

TRAJ_ONE_CALL = json.dumps([
    {"role": "user", "content": "Thời tiết SF thế nào?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "get_weather", "arguments": {"city": "SF"}}}
    ]},
    {"role": "tool", "content": "80 độ."},
])

TRAJ_WRONG_ARGS = json.dumps([
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "get_weather", "arguments": "{\"city\": \"NYC\"}"}}
    ]},
])

TRAJ_WRONG_TOOL = json.dumps([
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "send_email", "arguments": {}}}
    ]},
])

TRAJ_TWO_CALLS_ONE_EXTRA = json.dumps([
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "get_weather", "arguments": {"city": "SF"}}},
        {"function": {"name": "send_email", "arguments": {"to": "x"}}},
    ]},
])

TRAJ_NO_CALLS = json.dumps([{"role": "assistant", "content": "Xin chào."}])

EXPECTED_WEATHER = [{"name": "get_weather", "args": {"city": "SF"}}]


def test_routing_accuracy_only_checks_name():
    score, detail = score_trajectory_match(TRAJ_WRONG_ARGS, EXPECTED_WEATHER, "tool_name")
    assert score == 1.0
    assert "1/1" in detail


def test_tool_call_correctness_checks_args_too():
    score, _ = score_trajectory_match(TRAJ_WRONG_ARGS, EXPECTED_WEATHER, "tool_name_args")
    assert score == 0.0


def test_exact_match_both_modes():
    for mode in ("tool_name", "tool_name_args"):
        score, _ = score_trajectory_match(TRAJ_ONE_CALL, EXPECTED_WEATHER, mode)
        assert score == 1.0


def test_wrong_tool_scores_zero():
    score, detail = score_trajectory_match(TRAJ_WRONG_TOOL, EXPECTED_WEATHER, "tool_name")
    assert score == 0.0
    assert "get_weather" in detail  # missing


def test_extra_tool_call_lowers_score():
    score, detail = score_trajectory_match(TRAJ_TWO_CALLS_ONE_EXTRA, EXPECTED_WEATHER, "tool_name")
    assert score == 0.5  # 1 đúng / 2 tool call thực hiện
    assert "send_email" in detail  # extra


def test_no_tool_calls_scores_zero_not_none():
    score, detail = score_trajectory_match(TRAJ_NO_CALLS, EXPECTED_WEATHER, "tool_name")
    assert score == 0.0
    assert "không gọi tool nào" in detail


def test_missing_expected_tools_returns_none():
    score, detail = score_trajectory_match(TRAJ_ONE_CALL, [], "tool_name")
    assert score is None
    assert "thiếu expected_tools" in detail


def test_invalid_output_json_returns_none():
    score, detail = score_trajectory_match("không phải JSON", EXPECTED_WEATHER, "tool_name")
    assert score is None
    assert "không phải JSON" in detail


def test_unordered_match_two_correct_calls():
    traj = json.dumps([
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "book_hotel", "arguments": {"hotel_id": 1}}},
        ]},
        {"role": "assistant", "content": "", "tool_calls": [
            {"function": {"name": "search_hotels", "arguments": {"city": "Da Nang"}}},
        ]},
    ])
    expected = [
        {"name": "search_hotels", "args": {"city": "Da Nang"}},
        {"name": "book_hotel", "args": {"hotel_id": 1}},
    ]
    score, _ = score_trajectory_match(traj, expected, "tool_name_args")
    assert score == 1.0
