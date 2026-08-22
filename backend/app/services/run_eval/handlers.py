"""HTTP endpoints cho Offline Eval run — tạo run queued + poll chi tiết/xoá."""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from ...builders import eval_target
from ...db import check_slug
from ...repositories import dataset as datasetModel
from ...repositories import evaluation_set as evaluationSetModel
from ...repositories import offline_eval as offlineEvalModel
from ...schemas.offline_eval import RunEvalRequest
from ..judging import _resolve_judge
from .engine import _execute_retry, _execute_run
from .input_requirements import fields_by_evaluator
from .insights import summarize_run


def _needs_expected(slug: str, evaluation_set_id: str | None) -> bool:
    """Set đang chọn có evaluator nào THỰC SỰ đọc `reference` không (answer-correctness,
    context-recall...) — chỉ khi đó mới bắt buộc map Expected. Không chọn set (mặc định
    Golden-match/LLM-judge generic) hoặc set không có evaluator nào cần thì KHÔNG ép,
    Golden-match tự trả "không tính được" cho dòng thiếu chứ không chặn cả run — khớp
    đúng validation đã nới ở FE (NewRunDrawer.jsx `needsExpected`), tránh 2 nơi lệch
    nhau: BE chặn cứng trong khi FE đã cho qua.
    """
    if not evaluation_set_id:
        return False
    v = evaluationSetModel.find_latest_version(slug, evaluation_set_id)
    if not v or not v.get("evaluators"):
        return False
    by_evaluator, _ = fields_by_evaluator(eval_target.catalog(slug), v["evaluators"])
    return any(f["source"] == "expected" for fields in by_evaluator.values() for f in fields)


def start_run(slug: str, payload: RunEvalRequest):
    """Tạo run queued + chạy nền. FE poll GET /offline-evals/{id} để theo tiến độ."""
    check_slug(slug)
    offlineEvalModel.ensure_results_table()
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Tên run là trường bắt buộc")
    ds = datasetModel.find_one(slug, payload.dataset_code)
    if ds is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{payload.dataset_code}' không tồn tại")

    mapping = payload.mapping
    if not mapping.output.strip():
        raise HTTPException(status_code=422, detail="Dataset chưa được map cột output thật để chấm")
    if _needs_expected(slug, payload.evaluation_set_id) and not mapping.expected.strip():
        raise HTTPException(status_code=422, detail="Dataset chưa được map cột expected output")
    if mapping.expected and mapping.output == mapping.expected:
        raise HTTPException(
            status_code=422,
            detail="Output và Expected phải là hai cột khác nhau; không được dùng expected làm output",
        )
    columns = {
        str(c.get("key") if isinstance(c, dict) else c)
        for c in (ds.get("columns") or [])
    }
    missing = [c for c in (mapping.output, mapping.expected) if c and c not in columns]
    if missing:
        raise HTTPException(
            status_code=422,
            detail="Dataset không có cột đã map: " + ", ".join(missing),
        )

    # Evaluation set (mô tả evaluators) — optional
    eval_set_label = "Golden-match · LLM-judge"
    if payload.evaluation_set_id:
        s = evaluationSetModel.find_name(slug, payload.evaluation_set_id)
        if s:
            eval_set_label = s["name"]

    # LLM-judge = CustomLLMScoreEvaluator với model từ bảng models
    resolved = _resolve_judge(slug, payload.model_code)
    judge_model, judge_env, judge_label = resolved if resolved else (None, {}, None)

    run_id = f"run-{uuid.uuid4().hex[:8]}"
    run = offlineEvalModel.create_run(
        run_id,
        slug,
        name,
        ds["name"],
        payload.dataset_code,
        eval_set_label + (f" (judge: {judge_label})" if judge_model else " (không có judge)"),
        payload.evaluation_set_id,
        datetime.now(timezone.utc),
    )

    threading.Thread(
        target=_execute_run,
        args=(slug, run_id, payload.dataset_code, payload.mapping.model_dump(),
              payload.sample_limit, judge_model, judge_env, payload.evaluation_set_id),
        daemon=True,
    ).start()
    return run


def retry_failed_run(slug: str, run_id: str):
    """Chấm lại CHỈ các ô bị lỗi (điểm null do timeout/rớt kết nối) của run đã chạy.

    Không cho retry khi run đang chạy dở — tránh 2 luồng cùng ghi đè một run_id.
    """
    check_slug(slug)
    run = offlineEvalModel.find_detail(slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    if run["status"] not in ("done", "failed"):
        raise HTTPException(
            status_code=409, detail=f"Run đang ở trạng thái '{run['status']}' — đợi chạy xong rồi mới retry được."
        )
    failed_rows = [
        r for r in run["results"]
        if any(v is None for v in (r.get("criteria_scores") or {}).values())
    ]
    if not failed_rows:
        raise HTTPException(status_code=422, detail="Run này không có ô nào bị lỗi để chạy lại.")

    resolved = _resolve_judge(slug, None)
    judge_model, judge_env, judge_label = resolved if resolved else (None, {}, None)
    if not judge_model:
        raise HTTPException(
            status_code=503, detail="Chưa có model LLM nào dùng được để chấm lại — thêm ở Setup / LLM Models."
        )

    threading.Thread(
        target=_execute_retry,
        args=(slug, run_id, judge_model, judge_env, run.get("evaluation_set")),
        daemon=True,
    ).start()
    return {"ok": True, "retrying": len(failed_rows)}


def run_detail(slug: str, run_id: str):
    """Chi tiết run + results từng row (trang run detail poll khi running)."""
    check_slug(slug)
    run = offlineEvalModel.find_detail(slug, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    return run


def run_insights(slug: str, run_id: str):
    """Sinh một lần rồi đọc cache JSONB cho các lần mở trang sau."""
    check_slug(slug)
    return summarize_run(slug, run_id)


def delete_run(slug: str, run_id: str):
    check_slug(slug)
    if not offlineEvalModel.delete(slug, run_id):
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' không tồn tại")
    return {"ok": True, "deleted": run_id}
