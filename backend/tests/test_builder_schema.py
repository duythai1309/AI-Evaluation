"""RunConnectorOutputsRequest từng THIẾU field `items` — FE vẫn gửi `items` lên bình
thường (Pydantic âm thầm bỏ field lạ, không báo 422), nhưng code đọc `payload.items`
thì nổ AttributeError, sập cả request 500. Bug chỉ lộ ra khi bấm nút "Sinh output"
trực tiếp trên UI — Evalain né được vì gọi thẳng hàm Python, không qua schema này.
"""
from backend.app.schemas.builder import RunConnectorOutputsRequest


def test_run_connector_outputs_request_accepts_items():
    payload = RunConnectorOutputsRequest(
        evaluators=["accuracy"],
        connector_id="connector-1",
        items=[{"id": "g001", "question": "Q1"}],
    )
    assert payload.items == [{"id": "g001", "question": "Q1"}]


def test_run_connector_outputs_request_defaults_items_to_empty_list():
    payload = RunConnectorOutputsRequest(evaluators=["accuracy"], connector_id="connector-1")
    assert payload.items == []
