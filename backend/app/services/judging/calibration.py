"""Chấm giám khảo — đo xem judge nào bám nhãn người sát nhất.

Điểm của judge không tự nó nói lên đúng hay sai: ba model cho ba con số khác
nhau thì vẫn không biết tin ai. Chỉ so được khi có mốc do NGƯỜI gán — ở dự án
này là các cột `expected_metric_bands` (band A–E cho từng evaluator) và
`expected_verdict` trong bộ calibration.

Cách dùng: chạy cùng một dataset + cùng một Evaluation Set nhiều lần, mỗi lần
đổi judge model, rồi đưa các run đó vào đây. Module này thuần tính toán, không
đụng DB, để test được bằng số liệu tay.

Bốn con số cho mỗi cặp (judge × evaluator), mỗi con số trả lời một câu khác:

- `tau_b`   — Kendall tau-b: judge có XẾP THỨ TỰ giống người không? Chọn tau-b
              chứ không phải Pearson vì band A–E là thang thứ bậc (khoảng cách
              A→B không chắc bằng B→C) và bộ calibration có rất nhiều ties.
- `band_hit`— điểm judge có RƠI ĐÚNG khoảng của band người gán không? Đo mức
              hiệu chỉnh tuyệt đối mà không cần bịa ra "điểm đại diện" cho band.
- `mae`     — lệch trung bình so với tâm band. tau cao + mae cao = judge chấm
              đúng thứ tự nhưng lệch đều, hiệu chỉnh ngưỡng là dùng được.
- `kappa`   — Cohen's kappa trên pass/fail. Không dùng accuracy trần: bộ lệch
              lớp thì judge luôn nói "fail" cũng đạt accuracy cao.

Kèm `false_pass`/`false_fail` tách riêng, vì hai lỗi này KHÔNG cùng giá:
judge nói "đạt" cho câu trả lời sai làm ta tin nhầm cả hệ thống, còn nói
"không đạt" cho câu đúng thì chỉ tốn công review lại.
"""
from __future__ import annotations

import math
from typing import Any, Iterable, Optional

# Ngưỡng band bám đúng hai mốc mà cả nền tảng đang dùng (PASS 0.75, SEVERE 0.50)
# nên "band B trở lên" đọc được là "đạt" mà không phải quy đổi trong đầu.
BAND_RANGES: dict[str, tuple[float, float]] = {
    "A": (0.90, 1.01),  # cận trên hở để 1.00 vẫn thuộc A
    "B": (0.75, 0.90),
    "C": (0.50, 0.75),
    "D": (0.25, 0.50),
    "E": (0.00, 0.25),
}
BAND_RANK = {"E": 1, "D": 2, "C": 3, "B": 4, "A": 5}
BAND_CENTER = {band: round((lo + min(hi, 1.0)) / 2, 4) for band, (lo, hi) in BAND_RANGES.items()}


def band_of(score: Optional[float]) -> Optional[str]:
    """Điểm số → band. None (judge chưa chấm được) không phải band E."""
    if score is None:
        return None
    for band, (low, high) in BAND_RANGES.items():
        if low <= score < high:
            return band
    return None


def _ranks(values: list[float]) -> list[float]:
    """Hạng trung bình cho các giá trị bằng nhau — Spearman cần ties chia đều."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        shared = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = shared
        i = j + 1
    return ranks


def kendall_tau_b(xs: list[float], ys: list[float]) -> Optional[float]:
    """tau-b = (C − D) / sqrt((n0 − n1)(n0 − n2)) — mẫu số hiệu chỉnh cho ties."""
    n = len(xs)
    if n < 2 or len(ys) != n:
        return None
    concordant = discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx, dy = xs[i] - xs[j], ys[i] - ys[j]
            product = dx * dy
            if product > 0:
                concordant += 1
            elif product < 0:
                discordant += 1
    n0 = n * (n - 1) / 2
    n1 = sum(t * (t - 1) / 2 for t in _tie_groups(xs))
    n2 = sum(t * (t - 1) / 2 for t in _tie_groups(ys))
    denominator = math.sqrt((n0 - n1) * (n0 - n2))
    if denominator == 0:
        return None  # một trong hai phía chỉ có đúng một giá trị — không xếp hạng được
    return round((concordant - discordant) / denominator, 4)


def _tie_groups(values: Iterable[float]) -> list[int]:
    counts: dict[float, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return [c for c in counts.values() if c > 1]


def spearman(xs: list[float], ys: list[float]) -> Optional[float]:
    n = len(xs)
    if n < 2 or len(ys) != n:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = math.sqrt(sum((a - mx) ** 2 for a in rx))
    vy = math.sqrt(sum((b - my) ** 2 for b in ry))
    if vx == 0 or vy == 0:
        return None
    return round(cov / (vx * vy), 4)


def cohen_kappa(a: list[str], b: list[str]) -> Optional[float]:
    """(po − pe) / (1 − pe). None khi hai bên đồng ý tuyệt đối trên một lớp duy
    nhất — lúc đó pe = 1, kappa không xác định chứ không phải bằng 0."""
    n = len(a)
    if n == 0 or len(b) != n:
        return None
    labels = sorted(set(a) | set(b))
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    pe = sum((a.count(label) / n) * (b.count(label) / n) for label in labels)
    if pe >= 1:
        return None
    return round((po - pe) / (1 - pe), 4)


def score_evaluator(pairs: list[tuple[str, Optional[float]]]) -> dict[str, Any]:
    """pairs = [(band người gán, điểm judge)] của MỘT evaluator trong MỘT run."""
    graded = [(band, score) for band, score in pairs if score is not None and band in BAND_RANK]
    skipped = len(pairs) - len(graded)
    if not graded:
        return {"n": 0, "skipped": skipped, "tau_b": None, "spearman": None,
                "band_hit": None, "mae": None}
    expected_rank = [float(BAND_RANK[band]) for band, _ in graded]
    judge_score = [float(score) for _, score in graded]
    hits = sum(1 for band, score in graded if band_of(score) == band)
    mae = sum(abs(score - BAND_CENTER[band]) for band, score in graded) / len(graded)
    return {
        "n": len(graded),
        "skipped": skipped,  # ô judge chưa chấm được — không tính là chấm sai
        "tau_b": kendall_tau_b(expected_rank, judge_score),
        "spearman": spearman(expected_rank, judge_score),
        "band_hit": round(hits / len(graded), 4),
        "mae": round(mae, 4),
    }


def compare_scores(
    a: list[Optional[float]], b: list[Optional[float]], gap: float = 0.25
) -> dict[str, Any]:
    """Đối đầu hai judge trên cùng một tập trace, KHÔNG cần nhãn người.

    Không kết luận được ai đúng — chỉ đo hai judge lệch nhau bao nhiêu và có
    cùng thứ tự không. `tau_b` cao mà `delta` lớn = hai judge xếp hạng giống
    nhau nhưng một bên nới tay đều; lúc đó chỉ cần chỉnh ngưỡng, không cần đổi
    model. `tau_b` thấp = hai bên bất đồng về CHÍNH câu nào tốt câu nào tệ, bắt
    buộc phải có người phân xử.
    """
    paired = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if not paired:
        return {"n": 0, "mean_a": None, "mean_b": None, "delta": None,
                "tau_b": None, "mae": None, "big_gap": 0}
    xs = [float(x) for x, _ in paired]
    ys = [float(y) for _, y in paired]
    mean_a, mean_b = sum(xs) / len(xs), sum(ys) / len(ys)
    return {
        "n": len(paired),
        "mean_a": round(mean_a, 4),
        "mean_b": round(mean_b, 4),
        "delta": round(mean_b - mean_a, 4),
        "tau_b": kendall_tau_b(xs, ys),
        "mae": round(sum(abs(x - y) for x, y in zip(xs, ys)) / len(paired), 4),
        "big_gap": sum(1 for x, y in zip(xs, ys) if abs(x - y) >= gap),
    }


def score_verdict(pairs: list[tuple[str, Optional[str]]]) -> dict[str, Any]:
    """pairs = [(verdict người kỳ vọng, verdict judge)], mỗi cái là 'pass'|'fail'."""
    graded = [(want, got) for want, got in pairs if got is not None and want in {"pass", "fail"}]
    if not graded:
        return {"n": 0, "kappa": None, "agreement": None, "false_pass": 0, "false_fail": 0}
    want = [w for w, _ in graded]
    got = [g for _, g in graded]
    return {
        "n": len(graded),
        "kappa": cohen_kappa(want, got),
        "agreement": round(sum(1 for w, g in graded if w == g) / len(graded), 4),
        # Judge nói đạt trong khi người nói không đạt — lỗi đắt nhất.
        "false_pass": sum(1 for w, g in graded if w == "fail" and g == "pass"),
        "false_fail": sum(1 for w, g in graded if w == "pass" and g == "fail"),
    }
