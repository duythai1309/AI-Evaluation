"""Chuẩn hoá rubric evaluator (mọi shape) về một dạng chung cho renderer.

Tách từ runEvalController — dùng chung cho offline eval lẫn online eval. Trước đây
mỗi bên tự `json.dumps(rubrics)` nhét vào giữa prompt, khiến rating_rubric /
boundary_BC / out_of_scope bị nén thành một khối JSON thô mà model phải tự bóc.

Nhận CẢ BỐN shape rubric đang tồn tại trong dự án:
  - "axis"    — evaluators/<trục>/<trục>.rubrics.json: criteria phẳng ở top-level
  - "agentic" — <tên>.config.json eval_mode=llm_judge: criteria lồng trong llm_judge{}
  - "bands"   — evaluator_templates.py (builder AI sinh): criteria[].scoreBands[]
  - Pass/fail — outputFormat="Pass/fail" do evaluatorsController đặt khi hard_gate

normalize_rubric() quy mọi shape về một dạng chung để renderer chỉ viết một lần.
Rubric thiếu field nào thì phần đó vắng khỏi prompt, không chèn placeholder rỗng.
"""
from __future__ import annotations

from typing import Any, Optional

CHOICE_ORDER = ("A", "B", "C", "D", "E")

PASS_FAIL_SCORES = {"PASS": 1.0, "FAIL": 0.0}

# Field mang hướng dẫn thật nhưng KHÔNG thuộc khung chuẩn — vẫn phải vào prompt.
# Bỏ sót nhóm này là lý do trục holistic (helpfulness) mất toàn bộ phần loại trừ,
# và trục có nhánh (tone/completeness/off-topic) mất quy tắc chọn nhánh.
_EXTRA_NOTE_KEYS = (
    "relationship_note",
    "scoring_branches",
    "input_note",
    "_note_severity",
    "_holistic_note",
)


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return "; ".join(f"{k}: {_as_text(v)}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "; ".join(_as_text(v) for v in value)
    return str(value)


def _bands_to_rubric(criteria: list[dict]) -> tuple[dict[str, str], dict[str, float]]:
    """scoreBands[] (shape 'bands') -> rating_rubric{A..E} + choice_scores{A..E}.

    Gộp band của mọi criterion theo score, sắp giảm dần rồi gán A..E. Chuẩn
    evaluator_templates bắt buộc đúng 5 band nên thường khớp 1-1; nếu người dùng
    khai khác 5 thì cắt/đệm theo CHOICE_ORDER thay vì vỡ.
    """
    seen: dict[float, str] = {}
    for c in criteria:
        for band in c.get("scoreBands") or []:
            try:
                score = float(band.get("score"))
            except (TypeError, ValueError):
                continue
            label = _as_text(band.get("label"))
            desc = _as_text(band.get("description"))
            text = f"{label} — {desc}" if label and desc else (desc or label)
            seen.setdefault(score, text)

    rating: dict[str, str] = {}
    scores: dict[str, float] = {}
    for letter, score in zip(CHOICE_ORDER, sorted(seen, reverse=True)):
        rating[letter] = seen[score]
        scores[letter] = score
    return rating, scores


def to_unit_scale(scores: dict[str, float]) -> dict[str, float]:
    """Đưa choice_scores về thang chung 0.0–1.0, giữ nguyên khoảng cách tương đối.

    Toàn bộ evaluator trong `evaluators/` khai A=1.0/B=0.75/C=0.5/D=0.25/E=0.0 nên
    hàm này là no-op với chúng. Nó chặn rubric người dùng tự khai lệch thang (1–5,
    0–100): llm_score.py trả thẳng giá trị map được, còn runEvalController lại loại
    mọi score ngoài [0,1] — lệch thang khiến trục đó BIẾN MẤT khỏi điểm tổng mà
    không báo lỗi, thay vì sai lệch thấy được.
    """
    if not scores:
        return scores
    lo, hi = min(scores.values()), max(scores.values())
    if 0.0 <= lo and hi <= 1.0:
        return scores
    if hi == lo:  # rubric hỏng: mọi band cùng điểm -> không suy được thứ tự
        return {}
    return {k: round((v - lo) / (hi - lo), 4) for k, v in scores.items()}


def _score_to_choice(score: Any, choice_scores: dict[str, float]) -> Optional[str]:
    """Điểm số -> nhãn chữ, khớp CHÍNH XÁC một band.

    Chỉ nhận khớp đúng: evaluator_templates ràng buộc scoreBands đúng 5 mức
    1.00/0.75/0.50/0.25/0.00 nên ví dụ hợp lệ luôn rơi trúng band. Nếu "đoán" band
    gần nhất thì một ví dụ khai sai thang sẽ lặng lẽ dạy model nhãn sai — hỏng
    hiệu chuẩn tệ hơn hẳn so với bỏ ví dụ đó.
    """
    try:
        s = float(score)
    except (TypeError, ValueError):
        return None
    for letter, value in choice_scores.items():
        if abs(value - s) < 1e-6:
            return letter
    return None


def normalize_rubric(rubrics: Optional[dict]) -> dict[str, Any]:
    """Quy mọi shape rubric về một dạng chung cho renderer."""
    r = rubrics or {}

    # shape "agentic" (evaluators/<name>/<name>.config.json, eval_mode="llm_judge"
    # — vd trajectory-efficiency, goal-completion): criteria/rating_rubric/
    # boundary_BC/evaluation_steps nằm trong khối con `llm_judge{}`, chỉ
    # `out_of_scope` đứng NGOÀI khối đó. Không unwrap thì normalize_rubric không
    # thấy criteria ở top-level, prompt build ra gần như rỗng.
    llm_judge = r.get("llm_judge")
    if isinstance(llm_judge, dict):
        r = {**llm_judge, "out_of_scope": r.get("out_of_scope")}

    criteria_raw = r.get("criteria")
    criteria: list[tuple[str, str]] = []
    rating: dict[str, str] = {}
    scores: dict[str, float] = {}

    if isinstance(criteria_raw, dict):  # shape "axis"
        criteria = [(k, _as_text(v)) for k, v in criteria_raw.items()]
        rating = {k: _as_text(v) for k, v in (r.get("rating_rubric") or {}).items()}
        raw_scores = r.get("choice_scores") or {}
        scores = {k: float(v) for k, v in raw_scores.items() if isinstance(v, (int, float))}
    elif isinstance(criteria_raw, list):  # shape "bands"
        for c in criteria_raw:
            key = _as_text(c.get("id")) or _as_text(c.get("question")) or "criterion"
            desc = _as_text(c.get("intent")) or _as_text(c.get("question"))
            criteria.append((key, desc))
        rating, scores = _bands_to_rubric(criteria_raw)

    steps = r.get("evaluation_steps") or []
    out_of_scope = r.get("out_of_scope") or []

    extra_notes = [
        f"{k}: {_as_text(r[k])}" for k in _EXTRA_NOTE_KEYS if r.get(k)
    ]

    threshold = r.get("threshold", r.get("passThreshold"))
    mode = (r.get("output_schema") or {}).get("mode")

    # evaluatorsController._normalize_rubrics đặt outputFormat="Pass/fail" cho
    # evaluator hard_gate. Bỏ qua field này thì evaluator chỉ có hai trạng thái
    # đạt/không đạt vẫn bị ép chọn giữa 5 band sắc thái — model buộc phải bịa ra
    # mức độ mà rubric không định nghĩa.
    fmt = _as_text(r.get("outputFormat") or r.get("output_format")).lower()
    is_pass_fail = fmt.replace(" ", "").replace("-", "").replace("_", "") in (
        "pass/fail",
        "passfail",
    )

    return {
        "metric_definition": _as_text(r.get("metric_definition")),
        "criteria": criteria,
        "criteria_note": _as_text(r.get("criteria_note")),
        "rating_rubric": rating,
        "choice_scores": to_unit_scale(scores) or None,
        "boundary_BC": _as_text(r.get("boundary_BC")),
        "evaluation_steps": [_as_text(s) for s in steps if _as_text(s)],
        "out_of_scope": [_as_text(o) for o in out_of_scope if _as_text(o)],
        "extra_notes": extra_notes,
        "threshold": float(threshold) if isinstance(threshold, (int, float)) else None,
        "mode": _as_text(mode) or None,
        "gate_rule": _as_text(r.get("gate_rule")),
        "output_format": "pass_fail" if is_pass_fail else "scoring",
    }
