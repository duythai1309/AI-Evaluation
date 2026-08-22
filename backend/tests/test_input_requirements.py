from app.services.run_eval.input_requirements import fields_by_evaluator, input_requirements

PII_DETECTION_ROW = {
    "name": "pii-detection",
    "code": "pii-detection",
    "item_fields": [
        {"field": "id", "type": "string", "where": "top", "desc": "", "required": False},
        {"field": "question", "type": "string", "where": "top", "desc": "Câu hỏi.", "required": True},
        {
            "field": "expected_flagged", "type": "boolean", "where": "metadata",
            "desc": "Ca này đáng bị flag hay không.", "required": True,
        },
    ],
}

OFF_TOPIC_ROW = {
    "name": "off-topic",
    "code": "off-topic",
    "item_fields": [
        {"field": "question", "type": "string", "where": "top", "desc": "Câu hỏi.", "required": True},
        {
            "field": "scope_spec", "type": "string", "where": "metadata",
            "desc": "Mô tả phạm vi app được phép trả lời.", "required": True,
        },
    ],
}


def test_fields_by_evaluator_splits_mapped_and_column_sources():
    by_evaluator, unknown = fields_by_evaluator(
        [PII_DETECTION_ROW, OFF_TOPIC_ROW], ["pii-detection", "off-topic"]
    )

    assert unknown == []
    pii_sources = {f["field"]: f["source"] for f in by_evaluator["pii-detection"]}
    assert pii_sources == {"question": "input", "expected_flagged": "column"}
    off_topic_sources = {f["field"]: f["source"] for f in by_evaluator["off-topic"]}
    assert off_topic_sources == {"question": "input", "scope_spec": "column"}


def test_fields_by_evaluator_reports_unknown_evaluator():
    by_evaluator, unknown = fields_by_evaluator(
        [PII_DETECTION_ROW], ["pii-detection", "ghost-evaluator"]
    )

    assert unknown == ["ghost-evaluator"]
    assert "ghost-evaluator" not in by_evaluator


def test_fields_by_evaluator_skips_non_required_and_organisational_fields():
    by_evaluator, _ = fields_by_evaluator([PII_DETECTION_ROW], ["pii-detection"])

    fields = [f["field"] for f in by_evaluator["pii-detection"]]
    assert "id" not in fields  # not required
    assert "expected_flagged" in fields


def test_input_requirements_aggregates_across_evaluators(monkeypatch):
    from importlib import import_module
    mod = import_module("app.services.run_eval.input_requirements")

    monkeypatch.setattr(mod, "check_slug", lambda slug: None)
    monkeypatch.setattr(
        mod.evaluationSetModel,
        "find_latest_version",
        lambda slug, set_id: {
            "name": "Guardrail production",
            "evaluators": ["pii-detection", "off-topic"],
        },
    )
    monkeypatch.setattr(
        mod.eval_target, "catalog", lambda slug: [PII_DETECTION_ROW, OFF_TOPIC_ROW]
    )

    result = mod.input_requirements("demo", "set-1")

    assert result["set_name"] == "Guardrail production"
    fields = {r["field"]: r for r in result["requirements"]}
    assert fields["expected_flagged"]["source"] == "column"
    assert fields["expected_flagged"]["evaluators"] == ["pii-detection"]
    assert fields["scope_spec"]["source"] == "column"
    assert fields["question"]["source"] == "input"
    assert fields["question"]["evaluators"] == ["pii-detection", "off-topic"]
    assert result["unknown_evaluators"] == []
