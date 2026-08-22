import httpx

from app.services.online.scoring import _score_trace


class FailingJudge:
    def score(self, _input, _output, _expected):
        raise RuntimeError("judge unavailable")


def test_langfuse_source_io_is_preserved_when_judge_fails():
    doc = {
        "row_id": "trace-1",
        "source_input_text": "USER: real input",
        "source_output_text": "real Langfuse output",
        # These values must not be selected through the generic fallback.
        "data": {"input": "wrong input", "output": "wrong output"},
    }

    with httpx.Client() as client:
        trace, score = _score_trace(
            client,
            None,
            {"accuracy": FailingJudge()},
            ["accuracy"],
            "project",
            "run",
            "session",
            0,
            doc,
        )

    assert score is None
    assert trace["input"] == "USER: real input"
    assert trace["output"] == "real Langfuse output"
    assert trace["output_text"] == "real Langfuse output"


def test_missing_langfuse_output_is_not_scored_as_a_success():
    doc = {
        "row_id": "trace-without-output",
        "source_input_text": "real input",
        "source_output_text": "",
        "data": {},
    }

    with httpx.Client() as client:
        trace, score = _score_trace(
            client,
            None,
            {"accuracy": FailingJudge()},
            ["accuracy"],
            "project",
            "run",
            "session",
            0,
            doc,
        )

    assert score is None
    assert trace["output"] == ""
    assert trace["output_text"] == ""
    assert "Langfuse trace không có output" in trace["reason"]
