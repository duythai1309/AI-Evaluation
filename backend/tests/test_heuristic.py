from app.services.judging.heuristic import score_heuristic


def test_equals_match_and_mismatch():
    score, reason = score_heuristic("Canberra", {"operation": "equals", "reference": "Canberra"})
    assert score == 1.0

    score, reason = score_heuristic("Sydney", {"operation": "equals", "reference": "Canberra"})
    assert score == 0.0


def test_contains_case_sensitive_by_default():
    spec = {"operation": "contains", "reference": "hoàn tiền"}
    score, _ = score_heuristic("Chúng tôi sẽ hoàn tiền cho bạn", spec)
    assert score == 1.0

    score, _ = score_heuristic("HOÀN TIỀN cho bạn", spec)
    assert score == 0.0


def test_icontains_ignores_case():
    spec = {"operation": "icontains", "reference": "hoàn tiền"}
    score, _ = score_heuristic("HOÀN TIỀN cho bạn", spec)
    assert score == 1.0


def test_starts_with():
    spec = {"operation": "starts_with", "reference": "Xin chào"}
    assert score_heuristic("Xin chào bạn", spec)[0] == 1.0
    assert score_heuristic("Chào bạn", spec)[0] == 0.0


def test_regex_match_and_invalid_pattern():
    spec = {"operation": "regex", "reference": r"^\d{3}-\d{4}$"}
    assert score_heuristic("123-4567", spec)[0] == 1.0
    assert score_heuristic("abc", spec)[0] == 0.0

    score, reason = score_heuristic("x", {"operation": "regex", "reference": "(("})
    assert score is None
    assert "lỗi cú pháp" in reason


def test_is_json():
    spec = {"operation": "is_json", "reference": ""}
    assert score_heuristic('{"a": 1}', spec)[0] == 1.0
    assert score_heuristic("not json", spec)[0] == 0.0


def test_length_range():
    spec = {"operation": "length", "reference": "5,10"}
    assert score_heuristic("hello", spec)[0] == 1.0
    assert score_heuristic("hi", spec)[0] == 0.0
    assert score_heuristic("this is too long", spec)[0] == 0.0


def test_levenshtein_similarity():
    spec = {"operation": "levenshtein", "reference": "hello", "threshold": 0.8}
    score, _ = score_heuristic("hello", spec)
    assert score == 1.0
    score, _ = score_heuristic("world", spec)
    assert 0.0 <= score < 1.0


def test_bleu_and_rouge_perfect_match():
    ref = "the cat sat on the mat"
    assert score_heuristic(ref, {"operation": "bleu", "reference": ref})[0] == 1.0
    assert score_heuristic(ref, {"operation": "rouge", "reference": ref})[0] == 1.0


def test_blocklist_clean_and_dirty():
    spec = {"operation": "blocklist", "reference": "đối thủ A\nđối thủ B"}
    assert score_heuristic("Sản phẩm của chúng tôi rất tốt", spec)[0] == 1.0
    score, reason = score_heuristic("Sản phẩm này tốt hơn đối thủ A", spec)
    assert score == 0.0
    assert "đối thủ A" in reason


def test_language_detect_vi_vs_en():
    spec = {"operation": "language_detect", "reference": "vi"}
    assert score_heuristic("Xin chào, tôi có thể giúp gì cho bạn?", spec)[0] == 1.0
    assert score_heuristic("Hello, how can I help you?", spec)[0] == 0.0

    spec_en = {"operation": "language_detect", "reference": "en"}
    assert score_heuristic("Hello, how can I help you?", spec_en)[0] == 1.0


def test_custom_code_not_supported():
    score, reason = score_heuristic("anything", {"operation": "custom_code", "reference": ""})
    assert score is None
    assert "chưa hỗ trợ" in reason


def test_unknown_operation():
    score, reason = score_heuristic("x", {"operation": "not_a_real_op", "reference": ""})
    assert score is None
