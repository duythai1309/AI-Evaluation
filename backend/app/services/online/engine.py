"""Engine chạy Online Eval thật (thread nền) — chấm logs/response bằng LLM judge.

Nguồn: connector chat-app (gọi trực tiếp, lấy input từ dataset) hoặc Langfuse
(sync traces rồi chấm). Mỗi row → `_score_trace` (xem .scoring); engine cộng dồn
counters, ghi tiến độ và finish/fail run. Log từng case được lưu trong
online_eval_traces.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import HTTPException

from ...db import mongo_db
from ...repositories import connector as connectorModel
from ...repositories import evaluation_set as evaluationSetModel
from ...repositories import online_eval as onlineEvalModel
from ..judging import (
    HeuristicJudge,
    LLMJudge,
    _evaluation_keys,
    _resolve_judge,
    _single_evaluator_config,
    heuristic_spec,
)
from .detail import PASS_THRESHOLD
from .langfuse import sync_langfuse_logs
from .scoring import _score_trace

logger = logging.getLogger("eval_platform.online_eval")


def _execute_online_run(slug: str, run_id: str, session_id: str, session: dict[str, Any], source: str) -> None:
    judges: dict[str, LLMJudge] = {}
    try:
        onlineEvalModel.ensure_online_columns()
        connector = None
        dataset_code = session.get("dataset_code")
        langfuse_config_id = session.get("langfuse_config_id")
        if session.get("connector_id"):
            connector = connectorModel.find_one(slug, session.get("connector_id"))
            if connector is None:
                raise RuntimeError("Connector không tồn tại")
            if not dataset_code:
                first_dataset = mongo_db()["datasets"].find_one({"project_slug": slug}, {"_id": 0, "code": 1})
                dataset_code = first_dataset.get("code") if first_dataset else None
            if not dataset_code:
                raise RuntimeError("Phiên connector cần dataset để lấy input")
            data_rows = list(
                mongo_db()["dataset_rows"]
                .find({"project_slug": slug, "dataset_code": dataset_code}, {"_id": 0})
                .sort("order", -1 if session.get("sample_strategy") == "newest" else 1)
                .limit(int(session.get("sample_limit") or 100))
            )
        elif langfuse_config_id:
            logger.info(
                "Online eval syncing Langfuse logs before run project=%s session=%s run_id=%s config_id=%s",
                slug,
                session_id,
                run_id,
                langfuse_config_id,
            )
            sample_limit = int(session.get("sample_limit") or 100)
            sync_result = sync_langfuse_logs(slug, langfuse_config_id, sample_limit)
            logger.info(
                "Online eval Langfuse sync finished project=%s session=%s run_id=%s config_id=%s synced=%s",
                slug,
                session_id,
                run_id,
                langfuse_config_id,
                sync_result.get("synced"),
            )
            data_rows = onlineEvalModel.find_langfuse_logs(slug, langfuse_config_id, sample_limit)
            logger.info(
                "Online eval loaded Langfuse logs from DB project=%s session=%s run_id=%s config_id=%s rows=%s",
                slug,
                session_id,
                run_id,
                langfuse_config_id,
                len(data_rows),
            )
        else:
            raise RuntimeError("Phiên chưa chọn connector hoặc Langfuse")
        total = len(data_rows)
        if total == 0:
            raise RuntimeError("Nguồn chưa có logs/rows để chấm")

        requested_judge = session.get("judge_model")
        try:
            resolved = _resolve_judge(slug, requested_judge)
        except HTTPException as e:
            logger.warning(
                "Configured online judge model is not usable; falling back to auto model project=%s session=%s model=%s error=%s",
                slug,
                session_id,
                requested_judge,
                e.detail,
            )
            resolved = _resolve_judge(slug, None)
        if not resolved:
            raise RuntimeError("Phiên online cần chọn mô hình judge để chấm")
        judge_model, judge_env, judge_label = resolved
        logger.info(
            "Online eval resolved real judge model project=%s session=%s run_id=%s judge_label=%s judge_model=%s",
            slug,
            session_id,
            run_id,
            judge_label,
            judge_model,
        )
        evaluator_keys = _evaluation_keys(slug, session.get("eval_set"))
        # Luật heuristic riêng của EVALUATION SET đang chọn (không phải per-session) —
        # `eval_set` chỉ lưu TÊN, find_latest_version tra được cả theo tên (xem đó).
        set_heuristic_overrides: dict[str, dict] = {}
        if session.get("eval_set"):
            v = evaluationSetModel.find_latest_version(slug, session["eval_set"])
            set_heuristic_overrides = (v or {}).get("heuristic_overrides") or {}
        judges = {}
        for key in evaluator_keys:
            # kind=heuristic đã cấu hình operation cụ thể → chấm bằng code thật, không
            # qua LLM (xem judging/heuristic.py). Chưa cấu hình thì rơi về LLM-judge.
            spec = heuristic_spec(slug, key, override=set_heuristic_overrides.get(key))
            if spec:
                judges[key] = HeuristicJudge(spec)
                continue
            # needs_reference bỏ qua ở đây — online eval không có đáp án chuẩn (traffic
            # thật), scoring.py đã luôn truyền expected="" cho mọi evaluator.
            prompt, choice_scores, few_shot, _needs_reference = _single_evaluator_config(slug, key)
            judges[key] = LLMJudge(
                judge_model,
                judge_env,
                prompt,
                choice_scores=choice_scores,
                few_shot=few_shot,
            )
        logger.info(
            "Online eval initialized evaluator judges project=%s session=%s run_id=%s evaluator_count=%s evaluators=%s",
            slug,
            session_id,
            run_id,
            len(judges),
            list(judges),
        )

        traces: list[dict[str, Any]] = []
        pass_count = fail_count = error_count = 0
        score_sum = 0.0
        score_n = 0
        with httpx.Client(timeout=httpx.Timeout(45.0, connect=8.0)) as client:
            for i, doc in enumerate(data_rows):
                trace, score = _score_trace(
                    client, connector, judges, evaluator_keys, slug, run_id, session_id, i, doc
                )
                if score is None:
                    error_count += 1
                elif score >= PASS_THRESHOLD:
                    pass_count += 1
                    score_sum += score
                    score_n += 1
                else:
                    fail_count += 1
                    score_sum += score
                    score_n += 1
                traces.append(trace)
                onlineEvalModel.upsert_run_trace(run_id, trace)
                onlineEvalModel.set_run_progress(run_id, max(5, min(99, round(((i + 1) / total) * 100))))

        avg = round(score_sum / score_n, 4) if score_n else None
        pass_rate = round((pass_count / total) * 100) if total else 0
        onlineEvalModel.finish_run(run_id, avg)
        onlineEvalModel.save_session_result(session_id, f"pass {pass_rate}%")
    except Exception as e:  # noqa: BLE001
        logger.exception("Online eval failed project=%s run_id=%s", slug, run_id)
        onlineEvalModel.fail_run(run_id)
    finally:
        for evaluator_judge in judges.values():
            evaluator_judge.close()
