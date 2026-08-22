from types import SimpleNamespace

from app.prompt.judging import GROUND_TRUTH_LABEL
from app.services.judging.judge import LLMJudge


def _fake_judge():
    judge = LLMJudge.__new__(LLMJudge)
    captured = {}

    def fake_entry_cls(**kwargs):
        captured["kwargs"] = kwargs
        return kwargs

    class _FakeEvaluator:
        def evaluate(self, entry):
            return SimpleNamespace(status="processed", score=0.5, details="ok")

    judge._entry_cls = fake_entry_cls
    judge._evaluator = _FakeEvaluator()
    return judge, captured


def test_score_without_extra_contexts_unchanged():
    judge, captured = _fake_judge()

    score, reason = judge.score("câu hỏi", "câu trả lời", "đáp án chuẩn")

    assert score == 0.5
    assert reason == "ok"
    assert captured["kwargs"]["contexts"] == [f"{GROUND_TRUTH_LABEL}: đáp án chuẩn"]


def test_score_appends_extra_contexts_after_ground_truth():
    judge, captured = _fake_judge()

    judge.score(
        "câu hỏi", "câu trả lời", "đáp án chuẩn",
        extra_contexts=["scope_spec: chỉ hỗ trợ ngân hàng", "expected_flagged: true"],
    )

    assert captured["kwargs"]["contexts"] == [
        f"{GROUND_TRUTH_LABEL}: đáp án chuẩn",
        "scope_spec: chỉ hỗ trợ ngân hàng",
        "expected_flagged: true",
    ]


def test_score_extra_contexts_without_expected_still_included():
    judge, captured = _fake_judge()

    judge.score("q", "o", "", extra_contexts=["scope_spec: chỉ hỗ trợ ngân hàng"])

    assert captured["kwargs"]["contexts"] == ["scope_spec: chỉ hỗ trợ ngân hàng"]
