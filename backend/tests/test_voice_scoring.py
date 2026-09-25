import pytest

from app.services.voice_eval.scoring import (
    aggregate_scores,
    normalize_english,
    score_transcript,
    wake_expected,
)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("Hello, DON'T stop! It's 40% okay.", "hello do not stop it is forty percent ok"),
        ("  Multiple\tspaces\nand punctuation... ", "multiple spaces and punctuation"),
        ("0 9 10 19 20 40", "zero nine ten nineteen twenty forty"),
        ("105 999 1000 1001", "one hundred five nine hundred ninety nine one thousand one thousand one"),
        ("2026 9999", "two thousand twenty six nine thousand nine hundred ninety nine"),
        ("That’s OKAY", "that is ok"),
        ("10000", "10000"),
    ],
)
def test_normalize_english(source, expected):
    assert normalize_english(source) == expected


@pytest.mark.parametrize(
    ("reference", "hypothesis"),
    [
        ("What is the weather", "What's the weather"),
        ("it is late", "it's late"),
        ("do not stop", "don't stop"),
        ("I am here", "I'm here"),
        ("I can not go", "I can't go"),
        ("I cannot go", "I can not go"),
        ("let us go", "let's go"),
        ("they will not say they are sure", "they won't say they're sure"),
        ("we have seen you would go and I will", "we've seen you'd go and I'll"),
    ],
)
def test_contractions_expand_on_both_sides(reference, hypothesis):
    result = score_transcript(reference, hypothesis)

    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["normalized_reference"] == result["normalized_hypothesis"]


def test_possessive_s_is_not_expanded():
    assert normalize_english("John's car") == "john's car"


def test_word_error_rate_and_alignment():
    result = score_transcript("the quick fox", "the slow fox now")

    assert result["ref_words"] == 3
    assert result["subs"] == 1
    assert result["dels"] == 0
    assert result["ins"] == 1
    assert result["wer"] == pytest.approx(2 / 3)
    assert result["alignment"] == [
        {"op": "eq", "ref": "the", "hyp": "the"},
        {"op": "sub", "ref": "quick", "hyp": "slow"},
        {"op": "eq", "ref": "fox", "hyp": "fox"},
        {"op": "ins", "ref": None, "hyp": "now"},
    ]


def test_deletion_alignment():
    result = score_transcript("open the safari browser", "open safari")

    assert result["subs"] == 0
    assert result["dels"] == 2
    assert result["ins"] == 0
    assert [item["op"] for item in result["alignment"]] == ["eq", "del", "eq", "del"]


def test_cer_ignores_spaces_after_normalization():
    result = score_transcript("a b c", "a b x")

    assert result["ref_chars"] == 3
    assert result["char_edits"] == 1
    assert result["cer"] == pytest.approx(1 / 3)


def test_empty_reference_and_hypothesis_has_zero_error():
    result = score_transcript("", "")

    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["error"] is None
    assert result["alignment"] == []


def test_empty_reference_with_hypothesis_is_unscorable():
    result = score_transcript("", "hello")

    assert result["wer"] is None
    assert result["cer"] is None
    assert result["error"] == "empty_reference"
    assert result["ins"] == 1
    assert result["alignment"] == [{"op": "ins", "ref": None, "hyp": "hello"}]


def test_corpus_wer_uses_summed_edits_not_clip_average():
    long_clip = score_transcript("one two three four", "one two three")
    short_clip = score_transcript("hello", "goodbye")

    totals = aggregate_scores([long_clip, short_clip])

    assert totals["wer"] == pytest.approx(2 / 5)
    assert totals["cer"] == pytest.approx(
        (long_clip["char_edits"] + short_clip["char_edits"])
        / (long_clip["ref_chars"] + short_clip["ref_chars"])
    )


@pytest.mark.parametrize(
    ("reference", "wake_words", "expected"),
    [
        ("Jarvis, open Safari", ["jarvis", "javis"], True),
        ("hey jarvis open Safari", ["hey jarvis"], True),
        ("jar viscosity", ["jarvis"], False),
        ("open Safari", ["jarvis"], False),
    ],
)
def test_wake_expected_matches_complete_tokens(reference, wake_words, expected):
    assert wake_expected(reference, wake_words) is expected


def test_aggregate_wake_accuracy_and_skips_engine_errors():
    scores = [
        {**score_transcript("jarvis open", "jarvis open"), "wake_expected": True, "wake_detected": True},
        {**score_transcript("open", "open"), "wake_expected": False, "wake_detected": True},
        {"error": "recognition_failed", "wake_expected": True, "wake_detected": None},
    ]

    totals = aggregate_scores(scores)

    assert totals["wake_accuracy"] == pytest.approx(0.5)
    assert totals["error_count"] == 1
