"""Chấm bằng CODE thật cho evaluator kind=heuristic (equals/contains/regex/...).

Trước bản này, MỌI evaluator (kể cả heuristic) đều bị đẩy qua LLMJudge chung —
`operation`/`reference` chỉ nằm im trong prompt cho AI tự đoán, không có phép
so khớp/khoảng cách nào chạy thật. `HeuristicJudge` giữ ĐÚNG interface
`.score(inp, output, expected, extra_contexts=None) -> (score, reason)` và
`.close()` của LLMJudge nên cắm thẳng vào chỗ `judges.items()` đang lặp ở
run_eval/engine.py và online/scoring.py, không phải sửa 2 chỗ đó.

custom_code CHƯA hỗ trợ: chạy code do người dùng nhập vào server là lỗ hổng
remote-code-execution, cần sandbox riêng (subprocess cô lập, giới hạn tài
nguyên) mới an toàn — trả lỗi rõ ràng thay vì âm thầm bỏ qua hay eval() thẳng.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any, Optional

from ...repositories import evaluator as evaluatorModel

KNOWN_OPERATIONS = {
    "equals", "contains", "icontains", "starts_with", "regex", "is_json", "length",
    "levenshtein", "bleu", "rouge", "blocklist", "language_detect", "custom_code",
}


def heuristic_kind_info(slug: str, evaluator_key: str) -> Optional[dict[str, Any]]:
    """{operation, reference, case_sensitive, threshold} của evaluator này NẾU nó là
    kind=heuristic — trả cả khi CHƯA cấu hình (operation=None), khác `heuristic_spec`
    (chỉ trả khi sẵn sàng chấm). Dùng để FE biết evaluator nào trong 1 set cần hiện
    form "ghi đè luật cho lần chạy này" (xem input_requirements()), kể cả set đó
    dùng 1 evaluator heuristic chưa từng được cấu hình operation ở đâu cả.
    """
    if evaluator_key == "judge_score":
        return None
    ev = evaluatorModel.find_criteria(slug, evaluator_key)
    if not ev:
        return None
    rubrics = ev.get("rubrics") or {}
    if rubrics.get("kind") != "heuristic":
        return None
    op = rubrics.get("operation")
    ref = str(rubrics.get("reference") or "")
    threshold = rubrics.get("threshold")
    return {
        "operation": op if op in KNOWN_OPERATIONS else None,
        "reference": "" if ref.startswith("<") else ref,
        "case_sensitive": rubrics.get("case_sensitive", True) is not False,
        "threshold": float(threshold) if isinstance(threshold, (int, float)) else 0.8,
    }


def heuristic_spec(
    slug: str, evaluator_key: str, override: Optional[dict[str, Any]] = None
) -> Optional[dict[str, Any]]:
    """{operation, reference, case_sensitive, threshold} SẴN SÀNG chấm — None nếu
    evaluator không phải heuristic, hoặc chưa có operation hợp lệ (kể cả sau khi áp
    `override`) — khi đó fallback về LLM-judge như cũ thay vì chấm sai vì thiếu luật.

    `override`: {operation?, reference?, case_sensitive?, threshold?} ghi đè RIÊNG
    cho 1 lần chạy (Offline/Online Eval), không đụng tới config gốc đã lưu của
    evaluator — key nào không truyền (None/thiếu) thì giữ nguyên giá trị đã lưu.
    """
    info = heuristic_kind_info(slug, evaluator_key)
    if info is None:
        return None
    merged = dict(info)
    for key, value in (override or {}).items():
        if key in merged and value is not None and value != "":
            merged[key] = value
    if merged.get("operation") not in KNOWN_OPERATIONS:
        return None
    threshold = merged.get("threshold")
    merged["threshold"] = float(threshold) if isinstance(threshold, (int, float)) else 0.8
    merged["reference"] = str(merged.get("reference") or "")
    merged["case_sensitive"] = merged.get("case_sensitive", True) is not False
    return merged


def _parse_length_range(reference: str) -> tuple[Optional[int], Optional[int]]:
    """"10,200" hoặc "10" (chỉ min) -> (min, max); rỗng/hỏng -> (None, None)."""
    parts = [p.strip() for p in (reference or "").split(",")]
    try:
        lo = int(parts[0]) if parts and parts[0] else None
        hi = int(parts[1]) if len(parts) > 1 and parts[1] else None
        return lo, hi
    except ValueError:
        return None, None


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]


def _ngrams(tokens: list[str], n: int) -> list[tuple[str, ...]]:
    return [tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)] if len(tokens) >= n else []


def _bleu(candidate: str, reference: str, max_n: int = 4) -> float:
    """BLEU đơn giản (1 câu/1 reference) — trung bình hình học precision n-gram 1..4
    + brevity penalty. Đủ dùng để so bản dịch trong nội bộ, không thay thế sacrebleu.
    """
    cand, ref = candidate.split(), reference.split()
    if not cand:
        return 0.0
    precisions = []
    for n in range(1, max_n + 1):
        cand_ng = Counter(_ngrams(cand, n))
        if not cand_ng:
            precisions.append(0.0)
            continue
        ref_ng = Counter(_ngrams(ref, n))
        overlap = sum(min(c, ref_ng.get(g, 0)) for g, c in cand_ng.items())
        precisions.append(overlap / sum(cand_ng.values()))
    if any(p == 0 for p in precisions):
        return 0.0
    geo_mean = math.exp(sum(math.log(p) for p in precisions) / len(precisions))
    bp = 1.0 if len(cand) > len(ref) else math.exp(1 - len(ref) / max(len(cand), 1))
    return round(geo_mean * bp, 4)


def _lcs_len(a: list[str], b: list[str]) -> int:
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, ca in enumerate(a, 1):
        for j, cb in enumerate(b, 1):
            dp[i][j] = dp[i - 1][j - 1] + 1 if ca == cb else max(dp[i - 1][j], dp[i][j - 1])
    return dp[-1][-1]


def _rouge_l(candidate: str, reference: str) -> float:
    """ROUGE-L F1 (1 câu) — tỉ lệ chuỗi con chung dài nhất theo token."""
    cand, ref = candidate.split(), reference.split()
    if not cand or not ref:
        return 0.0
    lcs = _lcs_len(cand, ref)
    if lcs == 0:
        return 0.0
    p, r = lcs / len(cand), lcs / len(ref)
    return round(2 * p * r / (p + r), 4)


# Dấu tiếng Việt — có ký tự nào trong đây thì coi là "vi". Detector NHẸ, đủ tách
# vi/en/CJK cho test nội bộ; production nên thay bằng Lingua/fastText (xem
# backend/metrics/heuristic/heuristic.config.json).
_VI_CHARS = set(
    "ăâđêôơưĂÂĐÊÔƠƯáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ"
    "ÁÀẢÃẠẤẦẨẪẬẮẰẲẴẶÉÈẺẼẸẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌỐỒỔỖỘỚỜỞỠỢÚÙỦŨỤỨỪỬỮỰÝỲỶỸỴ"
)


def _detect_language(text: str) -> str:
    if any(ch in _VI_CHARS for ch in text):
        return "vi"
    if any("一" <= ch <= "鿿" or "぀" <= ch <= "ヿ" or "가" <= ch <= "힣" for ch in text):
        return "cjk"
    if text.strip() and all(ord(ch) < 128 for ch in text):
        return "en"
    return "unknown"


def score_heuristic(response: str, spec: dict[str, Any]) -> tuple[Optional[float], str]:
    """(score 0..1 hoặc None nếu lỗi cấu hình, lý do bằng chứng cụ thể).

    Nhóm boolean trả thẳng 1.0/0.0 (đạt/không đạt) — khớp cách các evaluator
    pass/fail khác đã hoà vào thang điểm 0..1 chung của run. Nhóm similarity trả
    điểm liên tục, "đạt" hay không do PASS_THRESHOLD của run (hoặc threshold
    riêng của evaluator) quyết định ở tầng gọi, không quyết ở đây.
    """
    op = spec.get("operation")
    ref = spec.get("reference") or ""
    # icontains LUÔN bỏ qua hoa/thường theo đúng tên gọi, bất kể case_sensitive
    # cấu hình gì — case_sensitive chỉ chi phối các operation còn lại.
    case_sensitive = False if op == "icontains" else spec.get("case_sensitive", True)
    threshold = spec.get("threshold") if spec.get("threshold") is not None else 0.8
    text = response or ""
    cmp_text, cmp_ref = (text, ref) if case_sensitive else (text.lower(), ref.lower())

    if op == "equals":
        ok = cmp_text == cmp_ref
        return (1.0 if ok else 0.0), f"equals: output {'khớp' if ok else 'KHÔNG khớp'} reference"
    if op in ("contains", "icontains"):
        ok = cmp_ref in cmp_text
        return (1.0 if ok else 0.0), f'{op}: {"tìm thấy" if ok else "KHÔNG tìm thấy"} "{ref}" trong output'
    if op == "starts_with":
        ok = cmp_text.startswith(cmp_ref)
        return (1.0 if ok else 0.0), f"starts_with: output {'đúng là' if ok else 'KHÔNG'} bắt đầu bằng \"{ref}\""
    if op == "regex":
        try:
            ok = bool(re.search(ref, text, 0 if case_sensitive else re.IGNORECASE))
        except re.error as e:
            return None, f"regex lỗi cú pháp: {e}"
        return (1.0 if ok else 0.0), f'regex: output {"khớp" if ok else "KHÔNG khớp"} mẫu "{ref}"'
    if op == "is_json":
        try:
            json.loads(text)
        except (json.JSONDecodeError, TypeError):
            return 0.0, "is_json: output không phải JSON hợp lệ"
        return 1.0, "is_json: output là JSON hợp lệ" + (" (chưa kiểm schema)" if ref.strip() else "")
    if op == "length":
        lo, hi = _parse_length_range(ref)
        n = len(text)
        ok = (lo is None or n >= lo) and (hi is None or n <= hi)
        return (1.0 if ok else 0.0), f"length: {n} ký tự (khoảng cho phép {lo if lo is not None else 0}-{hi if hi is not None else '∞'})"
    if op == "levenshtein":
        dist = _levenshtein(text, ref)
        sim = round(1 - dist / max(len(text), len(ref), 1), 4)
        return sim, f"levenshtein: độ giống {sim:.2f} (ngưỡng đạt {threshold:.2f})"
    if op == "bleu":
        score = _bleu(text, ref)
        return score, f"bleu: {score:.2f} (ngưỡng đạt {threshold:.2f})"
    if op == "rouge":
        score = _rouge_l(text, ref)
        return score, f"rouge-L: {score:.2f} (ngưỡng đạt {threshold:.2f})"
    if op == "blocklist":
        words = [w.strip() for w in re.split(r"[\n,]", ref) if w.strip()]
        cmp_words = words if case_sensitive else [w.lower() for w in words]
        hits = [w for w, cw in zip(words, cmp_words) if cw in cmp_text]
        ok = not hits
        return (1.0 if ok else 0.0), (
            "blocklist: sạch, không dính từ cấm" if ok else f"blocklist: dính từ cấm {hits}"
        )
    if op == "language_detect":
        detected = _detect_language(text)
        expected = ref.strip().lower()
        ok = detected == expected
        return (1.0 if ok else 0.0), f"language_detect: phát hiện '{detected}', kỳ vọng '{expected}'"
    if op == "custom_code":
        return None, "custom_code: chưa hỗ trợ (cần sandbox riêng để chạy code an toàn) — bỏ qua evaluator này"
    return None, f"operation '{op}' không hợp lệ"


class HeuristicJudge:
    """Cùng interface `.score()`/`.close()` với LLMJudge — cắm thẳng vào `judges` dict."""

    def __init__(self, spec: dict[str, Any]):
        self._spec = spec

    def score(
        self,
        inp: str,
        output: str,
        expected: str,
        extra_contexts: Optional[list[str]] = None,
        extra_values: Optional[dict[str, Any]] = None,
    ) -> tuple[Optional[float], str]:
        return score_heuristic(output, self._spec)

    def close(self) -> None:
        pass
