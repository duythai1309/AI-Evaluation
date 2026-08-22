"""is_data_builder_eligible() / data_builder_catalog() — Data Builder chỉ được dùng
evaluator NGUỒN HỆ THỐNG (source == "system"); evaluator nội bộ (người dùng tự tạo)
chỉ có xác nhận duy nhất là tác giả tự bấm Active, không qua review nào khác, nên
không đủ tin cậy làm chuẩn sinh dữ liệu — dù đã Active vẫn bị ẩn khỏi Data Builder.
Vẫn dùng bình thường ở Evaluation Set/Offline/Online Eval (không đụng tới ở đây).
"""
import importlib

from backend.app.builders.eval_target.catalog import data_builder_catalog, is_data_builder_eligible

# `eval_target/__init__.py` làm `from .catalog import catalog`, nên attribute `catalog`
# trên package eval_target bị CHE bởi hàm `catalog()` — `import ... as` (đi qua
# attribute lookup) sẽ nhặt nhầm hàm đó thay vì submodule. importlib.import_module
# đọc thẳng sys.modules, không qua attribute nên lấy đúng submodule.
catalog_module = importlib.import_module("backend.app.builders.eval_target.catalog")


def _row(**over):
    base = {"code": "accuracy", "kind": "judge", "source": "system", "input_variables": ["prompt", "response"]}
    base.update(over)
    return base


def test_system_judge_evaluator_is_eligible():
    assert is_data_builder_eligible(_row()) is True


def test_system_classifier_reading_response_is_eligible():
    row = _row(code="content-moderation", kind="classifier", input_variables=["response"])
    assert is_data_builder_eligible(row) is True


def test_system_classifier_not_reading_response_is_not_eligible():
    row = _row(code="jailbreak-detection", kind="classifier", input_variables=["prompt"])
    assert is_data_builder_eligible(row) is False


def test_internal_evaluator_is_never_eligible_even_when_active():
    row = _row(code="my-custom", source="internal", status="active")
    assert is_data_builder_eligible(row) is False


def test_internal_classifier_reading_response_is_still_not_eligible():
    row = _row(code="my-classifier", source="internal", kind="classifier", input_variables=["response"])
    assert is_data_builder_eligible(row) is False


def test_agentic_evaluators_needing_real_trajectory_are_not_eligible():
    """Connector chỉ trả về text, không có cách lấy `trajectory` thật của agent
    khách hàng — nên tạm ẩn cả 4 evaluator agentic khỏi Data Builder: 2 cái dùng
    trajectory_match (routing-accuracy/tool-call-correctness) sẽ phải bịa
    expected_tools rồi so khớp chuỗi sai toàn bộ; 2 cái dùng llm_judge
    (goal-completion/trajectory-efficiency) thì không có gì để chấm vì chính chúng
    cố tình đọc trajectory thay vì tin lời agent tự nhận đã xong."""
    for code in (
        "routing-accuracy", "tool-call-correctness", "goal-completion", "trajectory-efficiency",
    ):
        row = _row(code=code, kind="agentic", input_variables=["trajectory"])
        assert is_data_builder_eligible(row) is False


def test_data_builder_catalog_filters_out_internal_and_input_only_classifier(monkeypatch):
    rows = [
        {"code": "accuracy", "kind": "judge", "source": "system", "rubrics": {"input_variables": ["prompt", "response"]}},
        {"code": "jailbreak-detection", "kind": "classifier", "source": "system", "rubrics": {"input_variables": ["prompt"], "kind": "classifier"}},
        {"code": "fgfgfg", "kind": "judge", "source": "internal", "rubrics": {"input_variables": ["prompt", "response"]}},
    ]
    monkeypatch.setattr(catalog_module.evaluatorModel, "find_all_with_rubrics", lambda _slug: rows)

    codes = {row["code"] for row in data_builder_catalog("demo")}

    assert codes == {"accuracy"}
