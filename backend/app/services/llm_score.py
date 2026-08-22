"""Service chạy LLM-as-a-Judge (CustomLLMScoreEvaluator) trên các cặp input/output."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from typing import Any

from fastapi import HTTPException

from ..repositories import model as modelModel, offline_eval as offlineEvalModel
from ..repositories.model import PROVIDER_PREFIX
from ..schemas.offline_eval import LLMScoreRunRequest
from ..db import check_slug


def run_llm_score(slug: str, payload: LLMScoreRunRequest):
    """Chạy LLM-as-a-Judge (CustomLLMScoreEvaluator) trên các cặp input/output.

    Gọi LLM thật qua litellm — API key lấy từ PostgreSQL (bảng models):
    key riêng của `model_code`, hoặc key của model cùng provider đang bật.
    Metadata run lưu trong offline_evals; kết quả từng row lưu trong
    offline_eval_results (PostgreSQL).
    """
    check_slug(slug)
    offlineEvalModel.ensure_results_table()

    # --- Resolve model: ưu tiên model_code trỏ vào DB models ---
    model_str = payload.model
    env: dict[str, str] = dict(payload.env or {})
    model_label = payload.model
    if payload.model_code:
        m = modelModel.find_raw_by_code_or_id(slug, payload.model_code)
        if m is None:
            raise HTTPException(
                status_code=404,
                detail=f"Model '{payload.model_code}' không có trong DB (xem GET .../models)",
            )
        if not m["enabled"]:
            raise HTTPException(
                status_code=400, detail=f"Model '{payload.model_code}' đang bị tắt (enabled=false)"
            )
        prefix = PROVIDER_PREFIX.get(m["provider"], "openai")
        model_str = f"{prefix}/{m['model_id']}"
        model_label = f"{m['name']} ({model_str})"
        if m.get("base_url"):  # base_url tuỳ chỉnh/self-host → trỏ base qua litellm
            env.setdefault("X_LITELLM_api_base", m["base_url"])
        if m.get("api_key"):  # key riêng của model trong DB
            env.setdefault("X_LITELLM_api_key", m["api_key"])
        # Tham số nâng cao (litellm_patch convert type từ env X_LITELLM_*)
        for col in ("temperature", "max_tokens", "top_p", "top_k", "reasoning_effort"):
            if m.get(col) is not None:
                env.setdefault(f"X_LITELLM_{col}", str(m[col]))
        if m.get("stop_sequences"):
            env.setdefault("X_LITELLM_stop", json.dumps(m["stop_sequences"]))

    # API key LUÔN lấy từ PostgreSQL (bảng models), không dùng .env:
    # - model_code có api_key riêng -> đã vào env ở trên
    # - còn lại -> lấy api_key của model CÙNG PROVIDER đang bật
    #   (vd model "openai/..." -> key của model provider OpenAI)
    if "X_LITELLM_api_key" not in env:
        prefix = model_str.split("/", 1)[0]
        providers = [p for p, pre in PROVIDER_PREFIX.items() if pre == prefix] or ["OpenAI"]
        api_key = modelModel.borrow_api_key_for_providers(slug, providers)
        if api_key is None:
            raise HTTPException(
                status_code=503,
                detail=f"Bảng models chưa có model {providers} nào (enabled) kèm api_key. "
                'Thêm key qua PATCH .../models/{code} với body {"api_key": "sk-..."}',
            )
        env["X_LITELLM_api_key"] = api_key

    # Import lười: dspy/litellm nặng, chỉ nạp khi endpoint được gọi lần đầu
    # (sys.path cho eval_platform_evals đã được thiết lập ở paths.py)
    try:
        from eval_platform_evals.llm_score import (
            CustomLLMScoreEntry,
            CustomLLMScoreEvaluator,
            CustomLLMScoreSettings,
        )
    except ImportError as e:
        raise HTTPException(
            status_code=503,
            detail=f"Chưa cài dependencies cho evaluator (litellm, dspy): {e}",
        )

    # evaluator ghi env tuỳ chỉnh vào os.environ (toàn process) ngay từ __init__
    # (set_model_envs) — backup TRƯỚC khi khởi tạo để trả lại nguyên trạng sau run
    env_backup = {k: os.environ.get(k) for k in env}

    evaluator = CustomLLMScoreEvaluator(
        settings=CustomLLMScoreSettings(model=model_str, prompt=payload.prompt),
        env=env or None,
    )

    results: list[dict[str, Any]] = []
    try:
        for i, item in enumerate(payload.items):
            row: dict[str, Any] = {
                "index": i,
                "input": item.input,
                "output": item.output,
                "status": "error",
                "score": None,
                "details": None,
                "cost_usd": None,
            }
            try:
                r = evaluator.evaluate(
                    CustomLLMScoreEntry(
                        input=item.input, output=item.output, contexts=item.contexts
                    )
                )
                row.update(
                    status=r.status,
                    score=getattr(r, "score", None),
                    details=r.details,
                    cost_usd=r.cost.amount if getattr(r, "cost", None) else None,
                )
            except Exception as e:  # lỗi provider (sai key, hết quota...) → không crash cả run
                row["details"] = f"{type(e).__name__}: {e}"
            results.append(row)
    finally:
        for k, v in env_backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    processed = [x for x in results if x["status"] == "processed"]
    avg_score = (
        round(sum(x["score"] for x in processed) / len(processed), 4)
        if processed
        else None
    )

    run = offlineEvalModel.create_adhoc_run(
        f"run-{uuid.uuid4().hex[:8]}",
        slug,
        payload.name or f"LLM score run — {model_label}",
        avg_score,
        "done" if processed else "failed",
        datetime.now(),
    )
    for row in results:
        row["verdict"] = (
            "pass" if row.get("status") == "processed" and row.get("score") is not None
            and row["score"] >= 0.75 else "fail" if row.get("score") is not None else "error"
        )
        row["reason"] = row.get("details")
        offlineEvalModel.upsert_result(run["id"], row)
    offlineEvalModel.update_run(
        run["id"],
        rows_total=len(results),
        done_count=len(results),
        pass_count=sum(1 for row in results if row["verdict"] == "pass"),
        fail_count=sum(1 for row in results if row["verdict"] != "pass"),
    )

    return {"run": run, "model": model_str, "results": results}
