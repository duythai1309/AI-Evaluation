"""So sánh các LLM judge trên cùng dataset — nguồn dùng chung cho API và CLI.

Chỉ đọc dữ liệu run đã lưu, không gọi LLM lần nào: hai run đã chạy xong là đủ
để so. Xem `calibration.py` cho ý nghĩa từng chỉ số.
"""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Any, Optional

from fastapi import HTTPException

from ...repositories import offline_eval as offlineEvalModel
from ...repositories.dataset import rows as datasetRows
from ..run_eval.report import PASS, _slugify
from .calibration import BAND_RANK, compare_scores, score_evaluator, score_verdict


def _parse_cell(value: Any) -> Any:
    """Cột JSON của CSV nằm trong Mongo dưới dạng chuỗi — parse lại khi cần."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    return value


def _expected_by_row(slug: str, dataset_code: Optional[str]) -> dict[str, dict[str, Any]]:
    if not dataset_code:
        return {}
    labels: dict[str, dict[str, Any]] = {}
    for row in datasetRows.find_rows_for_run(slug, dataset_code, None):
        data = row.get("data") or {}
        labels[str(row.get("row_id"))] = {
            "bands": _parse_cell(data.get("expected_metric_bands")) or {},
            "verdict": str(data.get("expected_verdict") or "").strip().lower() or None,
        }
    return labels


def judge_verdict(row: dict[str, Any]) -> Optional[str]:
    """All-pass rule — cùng luật với trang Run detail và báo cáo HTML."""
    scores = (row.get("criteria_scores") or {}).values()
    values = [v for v in scores if v is not None]
    if not values or len(values) != len(list(scores)):
        return None  # còn ô chưa chấm được thì không kết luận thay judge
    return "pass" if all(float(v) >= PASS for v in values) else "fail"


def _score(row: dict[str, Any], evaluator: str) -> Optional[float]:
    raw = (row.get("criteria_scores") or {}).get(evaluator)
    return None if raw is None else float(raw)


def _evaluators(runs: list[dict[str, Any]]) -> list[str]:
    return sorted(
        {key for run in runs for r in (run.get("results") or []) for key in (r.get("criteria_scores") or {})}
    )


def _load_runs(slug: str, run_ids: list[str]) -> list[dict[str, Any]]:
    if len(run_ids) < 2:
        raise HTTPException(status_code=400, detail="Cần ít nhất 2 run để so sánh judge.")
    runs = []
    for run_id in run_ids:
        run = offlineEvalModel.find_detail(slug, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
        if run.get("status") in ("queued", "running"):
            raise HTTPException(
                status_code=409,
                detail=f"Run '{run_id}' chưa chạy xong — đợi xong rồi mới so được.",
            )
        runs.append(run)
    datasets = {run.get("dataset_code") for run in runs}
    if len(datasets) > 1:
        raise HTTPException(
            status_code=400,
            detail="Các run chạy trên dataset khác nhau — đổi cả judge lẫn dữ liệu thì không quy được chênh lệch cho judge.",
        )
    # PHẢI so `evaluation_set` (id của set) chứ KHÔNG phải `evaluator_set`:
    # cột sau là nhãn hiển thị được ghép thêm hậu tố "(judge: X)" lúc tạo run
    # (xem run_eval/handlers.py), nên nó luôn khác nhau khi đổi judge — đúng
    # trường hợp tính năng này sinh ra để so.
    sets = {run.get("evaluation_set") for run in runs}
    if len(sets) > 1:
        raise HTTPException(
            status_code=400,
            detail="Các run dùng Evaluation Set khác nhau — không so được vì tiêu chí chấm đã khác.",
        )
    return runs


_JUDGE_RE = re.compile(r"\(judge:\s*(.+?)\)\s*$")


def _judge_label(run: dict[str, Any]) -> Optional[str]:
    """Rút tên judge khỏi nhãn "…(judge: X)" — cái người dùng thực sự đang so."""
    match = _JUDGE_RE.search(str(run.get("evaluator_set") or ""))
    return match.group(1).strip() if match else None


def _set_label(run: dict[str, Any]) -> str:
    """Nhãn Evaluation Set đã bỏ hậu tố judge, để hiển thị cho gọn."""
    label = str(run.get("evaluator_set") or "")
    return _JUDGE_RE.sub("", label).replace("(không có judge)", "").strip() or "—"


def compare_judges(slug: str, run_ids: list[str]) -> dict[str, Any]:
    runs = _load_runs(slug, run_ids)
    evaluators = _evaluators(runs)
    labels = _expected_by_row(slug, runs[0].get("dataset_code"))
    has_labels = any(row["bands"] or row["verdict"] for row in labels.values())

    indexed = [{str(r.get("row_id")): r for r in (run.get("results") or [])} for run in runs]

    pairs: list[dict[str, Any]] = []
    for i in range(len(runs)):
        for j in range(i + 1, len(runs)):
            a, b = indexed[i], indexed[j]
            shared = [key for key in a if key in b]
            metrics = []
            for evaluator in evaluators:
                stats = compare_scores(
                    [_score(a[key], evaluator) for key in shared],
                    [_score(b[key], evaluator) for key in shared],
                )
                metrics.append({"evaluator": evaluator, **stats})
            agree = sum(1 for key in shared if judge_verdict(a[key]) == judge_verdict(b[key]))
            pairs.append(
                {
                    "run_a": runs[i]["id"],
                    "run_b": runs[j]["id"],
                    "shared_rows": len(shared),
                    "metrics": metrics,
                    "verdict_agreement": round(agree / len(shared), 4) if shared else None,
                    "pass_count_a": sum(1 for key in shared if judge_verdict(a[key]) == "pass"),
                    "pass_count_b": sum(1 for key in shared if judge_verdict(b[key]) == "pass"),
                }
            )

    ranking: list[dict[str, Any]] = []
    if has_labels:
        for run in runs:
            metrics = []
            for evaluator in evaluators:
                graded = []
                for row in run.get("results") or []:
                    label = labels.get(str(row.get("row_id")))
                    if not label:
                        continue
                    band = str(label["bands"].get(evaluator) or "").strip().upper()
                    if band in BAND_RANK:
                        graded.append((band, _score(row, evaluator)))
                metrics.append({"evaluator": evaluator, **score_evaluator(graded)})
            verdict_pairs = [
                (label["verdict"], judge_verdict(row))
                for row in run.get("results") or []
                if (label := labels.get(str(row.get("row_id")))) and label["verdict"]
            ]
            taus = [m["tau_b"] for m in metrics if m["tau_b"] is not None]
            ranking.append(
                {
                    "run_id": run["id"],
                    "run_name": run.get("name"),
                    "judge": _judge_label(run),
                    "metrics": metrics,
                    "verdict": score_verdict(verdict_pairs),
                    # Xếp hạng theo tau trung bình: câu hỏi đầu tiên luôn là "có
                    # xếp thứ tự giống người không", lệch tuyệt đối tính sau.
                    "mean_tau_b": round(sum(taus) / len(taus), 4) if taus else None,
                }
            )
        ranking.sort(key=lambda r: (r["mean_tau_b"] is None, -(r["mean_tau_b"] or 0)))

    # `expected_verdict` của bộ calibration là kết luận trên TOÀN BỘ tiêu chí người
    # đã gán nhãn. Nếu Evaluation Set của run thiếu tiêu chí nào trong số đó thì
    # judge bị chấm trượt vì thứ nó không hề được yêu cầu đánh giá — "đạt-nhầm"
    # phồng lên và người đọc quy oan cho judge. Phải phát hiện và nói rõ.
    labeled_evaluators = sorted({k for row in labels.values() for k in (row["bands"] or {})})
    verdict_blind_spots = [e for e in labeled_evaluators if e not in evaluators]

    judges = [_judge_label(r) for r in runs]
    return {
        "labeled_evaluators": labeled_evaluators,
        "verdict_blind_spots": verdict_blind_spots,
        "dataset_code": runs[0].get("dataset_code"),
        "evaluation_set": _set_label(runs[0]),
        "evaluators": evaluators,
        "runs": [
            {"id": r["id"], "name": r.get("name"), "judge": _judge_label(r),
             "avg_score": r.get("avg_score"), "rows_total": r.get("rows_total")}
            for r in runs
        ],
        # Cùng một judge trên mọi run thì bảng vẫn đúng, nhưng nó đang đo độ ổn
        # định của một model chứ không so hai model — UI phải nói rõ kẻo hiểu nhầm.
        "same_judge": len([j for j in judges if j]) > 1 and len(set(judges)) == 1,
        "has_human_labels": has_labels,
        "pairs": pairs,
        "ranking": ranking,
    }


def disagreement_csv(slug: str, run_ids: list[str], limit: int = 30) -> tuple[str, str]:
    """CSV các trace hai judge bất đồng nhất, chừa sẵn cột trống cho người chấm.

    Trace nào hai judge đã đồng ý thì chấm tay ở đó là phí công — chúng không
    phân biệt được model nào tốt hơn.
    """
    runs = _load_runs(slug, run_ids[:2])
    evaluators = _evaluators(runs)
    a = {str(r.get("row_id")): r for r in runs[0].get("results") or []}
    b = {str(r.get("row_id")): r for r in runs[1].get("results") or []}

    scored: list[tuple[float, str]] = []
    for key in a:
        if key not in b:
            continue
        gaps = [
            abs(x - y)
            for evaluator in evaluators
            if (x := _score(a[key], evaluator)) is not None
            and (y := _score(b[key], evaluator)) is not None
        ]
        if gaps:
            scored.append((max(gaps), key))
    scored.sort(reverse=True)

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["row_id", "max_gap", "question", "output"]
        + [f"A_{e}" for e in evaluators]
        + [f"B_{e}" for e in evaluators]
        + ["expected_verdict"]
        + [f"band_{e}" for e in evaluators]
    )
    for gap, key in scored[:limit]:
        writer.writerow(
            [key, round(gap, 4), a[key].get("input"), a[key].get("output")]
            + [_score(a[key], e) for e in evaluators]
            + [_score(b[key], e) for e in evaluators]
            + [""] * (1 + len(evaluators))
        )
    filename = f'bat-dong-{_slugify(runs[0].get("id") or "a")}-{_slugify(runs[1].get("id") or "b")}.csv'
    # BOM để Excel mở đúng tiếng Việt, cùng quy ước với bộ calibration có sẵn.
    return filename, "﻿" + buffer.getvalue()
