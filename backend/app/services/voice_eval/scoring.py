"""Pure English transcript normalization and error-rate scoring."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from typing import Any


_SMALL = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
)
_TENS = {
    20: "twenty",
    30: "thirty",
    40: "forty",
    50: "fifty",
    60: "sixty",
    70: "seventy",
    80: "eighty",
    90: "ninety",
}
_INTEGER = re.compile(r"\b\d{1,4}\b")
# Only unambiguous "'s" forms expand; possessives such as "john's" stay as-is.
_CONTRACTIONS = {
    "what's": "what is",
    "that's": "that is",
    "there's": "there is",
    "it's": "it is",
    "he's": "he is",
    "she's": "she is",
    "where's": "where is",
    "who's": "who is",
    "how's": "how is",
    "let's": "let us",
    "cannot": "can not",
    "can't": "can not",
    "won't": "will not",
    "shan't": "shall not",
}
_SUFFIXES = (
    ("n't", " not"),
    ("'m", " am"),
    ("'re", " are"),
    ("'ve", " have"),
    ("'ll", " will"),
    ("'d", " would"),
)


def _expand_contraction(word: str) -> str:
    if word in _CONTRACTIONS:
        return _CONTRACTIONS[word]
    for suffix, expansion in _SUFFIXES:
        if word.endswith(suffix) and len(word) > len(suffix):
            return word[: -len(suffix)] + expansion
    return word


def _integer_words(value: int) -> str:
    if value < 20:
        return _SMALL[value]
    if value < 100:
        tens, remainder = divmod(value, 10)
        return _TENS[tens * 10] + (f" {_SMALL[remainder]}" if remainder else "")
    if value < 1_000:
        hundreds, remainder = divmod(value, 100)
        return f"{_SMALL[hundreds]} hundred" + (f" {_integer_words(remainder)}" if remainder else "")
    thousands, remainder = divmod(value, 1_000)
    return f"{_SMALL[thousands]} thousand" + (f" {_integer_words(remainder)}" if remainder else "")


def normalize_english(text: str | None) -> str:
    """Normalize English text for word and character error-rate comparisons."""
    value = unicodedata.normalize("NFKC", text or "").lower()
    value = value.replace("’", "'").replace("%", " percent ")
    cleaned: list[str] = []
    for index, char in enumerate(value):
        if char.isalnum() or char.isspace():
            cleaned.append(char)
        elif (
            char == "'"
            and index > 0
            and index + 1 < len(value)
            and value[index - 1].isalnum()
            and value[index + 1].isalnum()
        ):
            cleaned.append(char)
        else:
            cleaned.append(" ")
    value = " ".join(_expand_contraction(word) for word in "".join(cleaned).split())
    value = _INTEGER.sub(lambda match: _integer_words(int(match.group())), value)
    value = re.sub(r"\bokay\b", "ok", value)
    return " ".join(value.split())


def _alignment(reference: Sequence[str], hypothesis: Sequence[str]) -> tuple[int, int, int, list[dict[str, Any]]]:
    rows = len(reference) + 1
    columns = len(hypothesis) + 1
    costs = [[0] * columns for _ in range(rows)]
    for row in range(rows):
        costs[row][0] = row
    for column in range(columns):
        costs[0][column] = column
    for row in range(1, rows):
        for column in range(1, columns):
            substitution = costs[row - 1][column - 1] + (reference[row - 1] != hypothesis[column - 1])
            deletion = costs[row - 1][column] + 1
            insertion = costs[row][column - 1] + 1
            costs[row][column] = min(substitution, deletion, insertion)

    row = len(reference)
    column = len(hypothesis)
    aligned: list[dict[str, Any]] = []
    substitutions = deletions = insertions = 0
    while row or column:
        if (
            row
            and column
            and reference[row - 1] == hypothesis[column - 1]
            and costs[row][column] == costs[row - 1][column - 1]
        ):
            aligned.append({"op": "eq", "ref": reference[row - 1], "hyp": hypothesis[column - 1]})
            row -= 1
            column -= 1
        elif row and column and costs[row][column] == costs[row - 1][column - 1] + 1:
            aligned.append({"op": "sub", "ref": reference[row - 1], "hyp": hypothesis[column - 1]})
            substitutions += 1
            row -= 1
            column -= 1
        elif row and costs[row][column] == costs[row - 1][column] + 1:
            aligned.append({"op": "del", "ref": reference[row - 1], "hyp": None})
            deletions += 1
            row -= 1
        else:
            aligned.append({"op": "ins", "ref": None, "hyp": hypothesis[column - 1]})
            insertions += 1
            column -= 1
    aligned.reverse()
    return substitutions, deletions, insertions, aligned


def _edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for row, reference_item in enumerate(reference, start=1):
        current = [row]
        for column, hypothesis_item in enumerate(hypothesis, start=1):
            current.append(
                min(
                    previous[column] + 1,
                    current[column - 1] + 1,
                    previous[column - 1] + (reference_item != hypothesis_item),
                )
            )
        previous = current
    return previous[-1]


def score_transcript(reference: str | None, hypothesis: str | None) -> dict[str, Any]:
    normalized_reference = normalize_english(reference)
    normalized_hypothesis = normalize_english(hypothesis)
    reference_words = normalized_reference.split()
    hypothesis_words = normalized_hypothesis.split()
    substitutions, deletions, insertions, alignment = _alignment(reference_words, hypothesis_words)
    ref_words = len(reference_words)
    edits = substitutions + deletions + insertions

    reference_chars = normalized_reference.replace(" ", "")
    hypothesis_chars = normalized_hypothesis.replace(" ", "")
    ref_chars = len(reference_chars)
    char_edits = _edit_distance(reference_chars, hypothesis_chars)
    empty_reference = ref_words == 0 and bool(hypothesis_words)
    return {
        "normalized_reference": normalized_reference,
        "normalized_hypothesis": normalized_hypothesis,
        "ref_words": ref_words,
        "subs": substitutions,
        "dels": deletions,
        "ins": insertions,
        "wer": None if empty_reference else (edits / ref_words if ref_words else 0.0),
        "alignment": alignment,
        "ref_chars": ref_chars,
        "char_edits": char_edits,
        "cer": None if empty_reference else (char_edits / ref_chars if ref_chars else 0.0),
        "error": "empty_reference" if empty_reference else None,
    }


def wake_expected(reference: str | None, wake_words: Iterable[str]) -> bool:
    reference_tokens = normalize_english(reference).split()
    for wake_word in wake_words:
        wake_tokens = normalize_english(wake_word).split()
        if not wake_tokens or len(wake_tokens) > len(reference_tokens):
            continue
        width = len(wake_tokens)
        if any(reference_tokens[index : index + width] == wake_tokens for index in range(len(reference_tokens) - width + 1)):
            return True
    return False


def aggregate_scores(scores: Iterable[dict[str, Any]]) -> dict[str, Any]:
    valid: list[dict[str, Any]] = []
    error_count = 0
    for score in scores:
        if score.get("error"):
            error_count += 1
        else:
            valid.append(score)

    ref_words = sum(int(score.get("ref_words") or 0) for score in valid)
    word_edits = sum(
        int(score.get("subs") or 0) + int(score.get("dels") or 0) + int(score.get("ins") or 0)
        for score in valid
    )
    ref_chars = sum(int(score.get("ref_chars") or 0) for score in valid)
    char_edits = sum(int(score.get("char_edits") or 0) for score in valid)
    wake_scores = [
        score.get("wake_detected") == score.get("wake_expected")
        for score in valid
        if score.get("wake_detected") is not None and score.get("wake_expected") is not None
    ]
    return {
        "wer": word_edits / ref_words if ref_words else (0.0 if word_edits == 0 else None),
        "cer": char_edits / ref_chars if ref_chars else (0.0 if char_edits == 0 else None),
        "wake_accuracy": sum(wake_scores) / len(wake_scores) if wake_scores else None,
        "error_count": error_count,
    }
