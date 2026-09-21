"""So sánh nhiều run trên bảng radar — mỗi evaluator một trục, mỗi run một đa giác.

Chỉ đọc điểm đã lưu (`criteria_scores` của từng row), không gọi LLM. Khác
`judging/judge_compare.py`: không ép cùng dataset/set — người dùng muốn thấy
run nào tốt hơn ở tiêu chí nào, trục thiếu thì để trống chứ không chặn.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import HTTPException

from ...repositories import evaluation_set as evaluationSetModel
from ...repositories import evaluator as evaluatorModel
from ...repositories import offline_eval as offlineEvalModel

MIN_RUNS = 2
MAX_RUNS = 8


def _load_runs(slug: str, run_ids: list[str]) -> list[dict[str, Any]]:
    if len(run_ids) < MIN_RUNS:
        raise HTTPException(status_code=400, detail="Cần ít nhất 2 run để so sánh.")
    if len(run_ids) > MAX_RUNS:
        raise HTTPException(status_code=400, detail=f"Chỉ so được tối đa {MAX_RUNS} run một lần.")
    runs = []
    for run_id in run_ids:
        run = offlineEvalModel.find_detail(slug, run_id)
        if run is None:
            raise HTTPException(
                status_code=400, detail=f"Run '{run_id}' không thuộc project này."
            )
        runs.append(run)
    return runs


def _axis_codes(slug: str, runs: list[dict[str, Any]]) -> list[str]:
    """Union evaluator của mọi run: thứ tự trong Evaluation Set của run đầu trước,
    phần còn lại theo alphabet — để trục radar ổn định giữa các lần chọn run."""
    present = {
        str(code)
        for run in runs
        for row in (run.get("results") or [])
        for code in (row.get("criteria_scores") or {})
    }
    ordered: list[str] = []
    set_id = runs[0].get("evaluation_set")
    version = evaluationSetModel.find_latest_version(slug, set_id) if set_id else None
    for code in (version or {}).get("evaluators") or []:
        code = str(code)
        if code in present and code not in ordered:
            ordered.append(code)
    ordered.extend(sorted(present - set(ordered)))
    return ordered


def _title_case(code: str) -> str:
    return " ".join(part.capitalize() for part in code.replace("_", "-").split("-") if part)


def _axis_labels(slug: str, codes: list[str]) -> dict[str, str]:
    names = {
        str(e.get("code")): str(e.get("name") or "").strip()
        for e in evaluatorModel.find_all_with_version(slug)
    }
    return {code: names.get(code) or _title_case(code) for code in codes}


def _mean(values: list[float]) -> Optional[float]:
    return round(sum(values) / len(values), 4) if values else None


def _series(run: dict[str, Any], codes: list[str]) -> dict[str, Any]:
    scores: dict[str, Optional[float]] = {}
    coverage: dict[str, int] = {}
    for code in codes:
        values = []
        for row in run.get("results") or []:
            raw = (row.get("criteria_scores") or {}).get(code)
            if isinstance(raw, (int, float)) and not isinstance(raw, bool):
                values.append(float(raw))
        scores[code] = _mean(values)
        coverage[code] = len(values)
    return {
        "run_id": run["id"],
        "name": run.get("name"),
        "dataset": run.get("dataset"),
        "dataset_code": run.get("dataset_code"),
        "evaluator_set": run.get("evaluator_set"),
        "status": run.get("status"),
        "created_at": run.get("created_at"),
        "scores": scores,
        "coverage": coverage,
        # Trọng số bằng nhau giữa các trục có điểm; trục thiếu không kéo tổng xuống.
        "overall": _mean([v for v in scores.values() if v is not None]),
    }


def _pick_best(series: list[dict[str, Any]]) -> Optional[str]:
    scored = [s for s in series if s["overall"] is not None]
    if not scored:
        return None
    # Hoà điểm → run mới nhất: thường là lần thử sau, người dùng đang muốn xem nó có "thắng" không.
    best = max(scored, key=lambda s: (s["overall"], str(s.get("created_at") or "")))
    return best["run_id"]


def compare_runs(slug: str, run_ids: list[str]) -> dict[str, Any]:
    runs = _load_runs(slug, run_ids)
    codes = _axis_codes(slug, runs)
    labels = _axis_labels(slug, codes)
    series = [_series(run, codes) for run in runs]
    return {
        "axes": [{"code": code, "label": labels[code]} for code in codes],
        "series": series,
        "best_run_id": _pick_best(series),
    }
