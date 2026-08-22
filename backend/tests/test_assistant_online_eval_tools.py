"""Đọc Online Evaluation: cấu hình chấm liên tục (Online Session) và từng lần chạy
(Online Eval run + trace đã chấm) — mọi tool ở đây chỉ đọc, không ghi/xóa gì."""
from backend.app.assistant.tools import ToolContext, execute_tool
from backend.app.assistant.tools import online_eval_tools as tools


def context(role="Viewer"):
    return ToolContext(project_slug="demo", user_id="u1", role=role)


SESSION = {
    "id": "ses-1",
    "name": "Chăm sóc khách hàng — production",
    "status": "active",
    "source_name": "Langfuse prod",
    "dataset_code": "support-golden",
    "connector_id": "conn-1",
    "connector_name": None,
    "langfuse_config_id": "lf-1",
    "langfuse_name": "Langfuse prod",
    "eval_set": "Quality",
    "judge_model": "gpt-5-mini",
    "threshold": 0.75,
    "sample_strategy": "random",
    "sample_limit": 50,
    "time_from": None,
    "time_to": None,
    "target_pass_rate": 90,
    "alert_on_low": True,
    "last_run_at": "2026-08-17T10:00:00Z",
    "last_result": "pass 92%",
}

RUN = {
    "id": "run-1",
    "name": "run-1",
    "source": "langfuse",
    "status": "done",
    "progress": 100,
    "avg_score": 0.8,
    "insight_summary": None,
}

TRACES = [
    {
        "trace": "t1", "topic": "phí", "turn_type": "single",
        "input": "phí bao nhiêu", "output": "200k", "output_text": None,
        "score": 0.9, "verdict": "Đạt", "worst_criterion": None,
        "criteria_scores": {"accuracy": 0.9}, "criteria_reasons": {}, "reason": None,
        "event_time": "2026-08-17T09:00:00Z",
    },
    {
        "trace": "t2", "topic": "bảo hành", "turn_type": "single",
        "input": "bảo hành mấy năm", "output": "không rõ", "output_text": None,
        "score": 0.4, "verdict": "Cần sửa", "worst_criterion": "accuracy",
        "criteria_scores": {"accuracy": 0.4}, "criteria_reasons": {"accuracy": "sai số liệu"},
        "reason": "Trả lời sai thời hạn bảo hành", "event_time": "2026-08-17T09:05:00Z",
    },
    {
        "trace": "t3", "topic": "đổi trả", "turn_type": "single",
        "input": "đổi trả thế nào", "output": None, "output_text": None,
        "score": None, "verdict": "error", "worst_criterion": None,
        "criteria_scores": {}, "criteria_reasons": {}, "reason": "Lỗi gọi model",
        "event_time": "2026-08-17T09:10:00Z",
    },
]


def _noop_ensure_columns():
    pass


def test_lists_online_eval_sessions(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_sessions", lambda _slug: [SESSION])

    result = execute_tool(context(), "list_online_eval_sessions", "{}")

    assert result["ok"] is True
    item = result["data"]["items"][0]
    assert item["id"] == "ses-1"
    assert item["eval_set"] == "Quality"
    assert item["route"] == "/projects/demo/production/setup"


def test_get_online_eval_session_not_found(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_session", lambda _slug, _id: None)

    result = execute_tool(context(), "get_online_eval_session", '{"session_id": "missing"}')

    assert result["ok"] is False
    assert "missing" in result["error"]


def test_get_online_eval_session_found(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(
        tools.online_eval_repo, "find_session", lambda _slug, session_id: SESSION if session_id == "ses-1" else None
    )

    result = execute_tool(context(), "get_online_eval_session", '{"session_id": "ses-1"}')

    assert result["ok"] is True
    assert result["data"]["judge_model"] == "gpt-5-mini"
    assert result["data"]["sample_limit"] == 50


def test_lists_online_eval_runs(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "find_runs", lambda _slug: [RUN])

    result = execute_tool(context(), "list_online_eval_runs", "{}")

    assert result["ok"] is True
    item = result["data"]["items"][0]
    assert item["id"] == "run-1"
    assert item["route"] == "/projects/demo/production/evals/run-1"


def test_run_summary_aggregates_pass_fail_and_per_criterion_average(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_run", lambda _slug, _id: RUN)
    monkeypatch.setattr(tools.online_eval_repo, "find_run_traces", lambda _id: TRACES)

    result = execute_tool(context(), "get_online_eval_run_summary", '{"run_id": "run-1"}')

    assert result["ok"] is True
    data = result["data"]
    assert data["case_count"] == 3
    assert data["pass_count"] == 1
    assert data["fail_count"] == 2
    # avg_score tính trên 2 trace CÓ score (0.9, 0.4), bỏ qua trace lỗi (score None).
    assert data["avg_score"] == 0.65
    metrics = {item["metric"]: item for item in data["metrics"]}
    assert metrics["accuracy"]["avg_score"] == round((0.9 + 0.4) / 2, 4)


def test_run_summary_missing_run_returns_error(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_run", lambda _slug, _id: None)

    result = execute_tool(context(), "get_online_eval_run_summary", '{"run_id": "missing"}')

    assert result["ok"] is False


def test_run_failures_includes_low_score_and_error_traces_but_not_passed(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_run", lambda _slug, _id: RUN)
    monkeypatch.setattr(tools.online_eval_repo, "find_run_traces", lambda _id: TRACES)

    result = execute_tool(context(), "get_online_eval_run_failures", '{"run_id": "run-1"}')

    assert result["ok"] is True
    data = result["data"]
    assert data["failure_count"] == 2
    traces_returned = {item["trace"] for item in data["items"]}
    assert traces_returned == {"t2", "t3"}
    # Trace lỗi (verdict "error", score None) vẫn phải lộ ra được lý do lỗi.
    failed_trace = next(item for item in data["items"] if item["trace"] == "t3")
    assert failed_trace["reason"] == "Lỗi gọi model"


def test_run_insights_reads_cache_without_generating(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(
        tools.online_eval_repo, "find_run", lambda _slug, _id: {**RUN, "insight_summary": {"headline": "ổn"}}
    )

    result = execute_tool(context(), "get_online_eval_run_insights", '{"run_id": "run-1"}')

    assert result["ok"] is True
    assert result["data"]["available"] is True
    assert result["data"]["insight"]["headline"] == "ổn"


def test_run_insights_not_available_when_no_cache(monkeypatch):
    monkeypatch.setattr(tools.online_eval_repo, "ensure_online_columns", _noop_ensure_columns)
    monkeypatch.setattr(tools.online_eval_repo, "find_run", lambda _slug, _id: RUN)

    result = execute_tool(context(), "get_online_eval_run_insights", '{"run_id": "run-1"}')

    assert result["ok"] is True
    assert result["data"]["available"] is False
    assert result["data"]["insight"] is None
