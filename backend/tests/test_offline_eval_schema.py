from app.schemas.offline_eval import RunEvalRequest, RunMapping


def test_run_mapping_extra_defaults_to_empty_dict():
    mapping = RunMapping()
    assert mapping.extra == {}


def test_run_mapping_extra_accepts_field_to_column_pairs():
    mapping = RunMapping(
        input="question", output="output", expected="reference_answer",
        extra={"scope_spec": "scope_col", "expected_flagged": "flag_col"},
    )
    assert mapping.extra == {"scope_spec": "scope_col", "expected_flagged": "flag_col"}


def test_run_eval_request_round_trips_extra_mapping():
    payload = RunEvalRequest(
        name="Test run",
        dataset_code="ds-1",
        mapping=RunMapping(input="q", output="o", expected="e", extra={"scope_spec": "sc"}),
    )
    dumped = payload.mapping.model_dump()
    assert dumped["extra"] == {"scope_spec": "sc"}
