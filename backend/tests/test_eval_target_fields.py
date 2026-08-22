"""item_fields() cho evaluator agentic phải khai cả output (trajectory) LẪN ground-truth
(success_criteria/expected_tools) — trước bản fix, có expected_tools thì bỏ luôn output,
khiến Sinh output (connector_outputs.py) thành no-op cho routing-accuracy/tool-call-correctness.
"""
from backend.app.builders.eval_target.fields import item_fields
from backend.app.builders.wizard.fields import _input_fields, _output_fields


def _fields_of(rubrics: dict) -> list[str]:
    return [f["field"] for f in item_fields(rubrics, "agentic")]


def test_goal_completion_has_task_success_criteria_and_output():
    names = _fields_of({"input_variables": ["trajectory"]})
    assert {"task", "success_criteria", "output"} <= set(names)


def test_routing_accuracy_has_task_expected_tools_and_output():
    names = _fields_of({"input_variables": ["trajectory", "expected_tools"]})
    assert {"task", "expected_tools", "output"} <= set(names)


def test_output_field_not_swallowed_by_input_fields():
    fields = item_fields({"input_variables": ["trajectory", "expected_tools"]}, "agentic")
    target = {"item_fields": fields}
    assert "output" not in {f["field"] for f in _input_fields(target)}
    assert "output" in {f["field"] for f in _output_fields(target)}


def test_output_field_is_not_required_for_input_generation():
    """Sinh Input (Bước 5) không được đòi output — output sinh SAU bằng connector."""
    fields = item_fields({"input_variables": ["trajectory", "expected_tools"]}, "agentic")
    output_field = next(f for f in fields if f["field"] == "output")
    assert output_field["required"] is False


def test_answer_correctness_has_both_reference_answer_and_output():
    """Trước bản fix, có `reference_answer` thì item_fields() bỏ luôn `output` — khiến
    connector_outputs.py (lấy field ĐẦU TIÊN còn thiếu) tưởng nhầm `reference_answer` là
    chỗ cần gọi connector, ghi đè câu trả lời SỐNG của app khách hàng vào đó."""
    fields = item_fields({"input_variables": ["prompt", "reference", "response"]}, "judge")
    names = {f["field"] for f in fields}
    assert {"question", "reference_answer", "output"} <= names


def test_context_recall_has_both_reference_answer_and_output():
    fields = item_fields({"input_variables": ["prompt", "context", "reference"]}, "judge")
    names = {f["field"] for f in fields}
    assert {"question", "contexts", "reference_answer", "output"} <= names


def test_reference_answer_generated_at_input_phase_not_output_phase():
    """reference_answer là ground-truth ĐỘC LẬP với app khách hàng — phải do LLM của Eval
    Platform tự viết cùng lúc với câu hỏi (pha Sinh input), KHÔNG phải sinh output (pha đó
    gọi connector của khách hàng lấy câu trả lời THẬT, không phải đáp án chuẩn)."""
    fields = item_fields({"input_variables": ["prompt", "reference", "response"]}, "judge")
    target = {"item_fields": fields}
    assert "reference_answer" in {f["field"] for f in _input_fields(target)}
    assert "reference_answer" not in {f["field"] for f in _output_fields(target)}
    assert "output" in {f["field"] for f in _output_fields(target)}
