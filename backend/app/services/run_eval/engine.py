"""Engine chạy Offline Eval run (thread nền) — chấm cột output có sẵn của dataset.

load rows từ MongoDB, chấm từng row bằng 2 evaluator: Golden-match (per-row,
heuristic token-F1) + LLM-judge (generic, CustomLLMScoreEvaluator). Nếu run chọn
evaluation set: prompt judge ghép thêm tiêu chí của set (skill_md + rubrics từng
evaluator, version mới nhất).

Score row = trung bình các metric có được; pass khi score >= 0.75.
"""
from __future__ import annotations

from typing import Any, Optional

from ...repositories import dataset as datasetModel
from ...repositories import evaluation_set as evaluationSetModel
from ...repositories import evaluator as evaluatorModel
from ...repositories import offline_eval as offlineEvalModel
from ...builders import eval_target
from .input_requirements import fields_by_evaluator
from ..judging import (
    JUDGE_PROMPT,
    HeuristicJudge,
    LLMJudge,
    TrajectoryJudge,
    _evaluation_keys,
    _single_evaluator_config,
    build_set_prompt,
    golden_match,
    heuristic_spec,
    render_axis_block,
    trajectory_spec,
)

PASS_THRESHOLD = 0.75


def _eval_set_prompt(slug: str, set_id: Optional[str]) -> str:
    """JUDGE_PROMPT + tiêu chí của evaluation set (version mới nhất) nếu có chọn set.

    evaluation_set_versions.evaluators là mảng TÊN evaluator — tra ngược bảng
    evaluators (theo name/code) lấy skill_md + rubrics của version mới nhất đưa
    vào prompt. Evaluator không có trong DB (metric hệ thống chưa sync) → chỉ
    liệt kê tên làm tiêu chí.
    """
    if not set_id:
        return JUDGE_PROMPT
    v = evaluationSetModel.find_latest_version(slug, set_id)
    if v is None or not v["evaluators"]:
        return JUDGE_PROMPT

    sections: list[str] = []
    for name in v["evaluators"]:
        ev = evaluatorModel.find_criteria(slug, name)
        if ev:
            # show_band_scores=True: prompt của set trả `final_score` dạng số nên
            # model phải thấy band ứng với điểm nào mới neo được vào rubric.
            sections.append(
                render_axis_block(name, ev["skill_md"] or "", ev["rubrics"], show_band_scores=True)
            )
        else:
            sections.append(f"### {name}")

    return build_set_prompt(v["name"], sections, JUDGE_PROMPT)


def _row_extra_contexts(
    fields: list[dict[str, Any]], mapping_extra: dict[str, str], data: dict[str, Any]
) -> list[str]:
    """"field: value" cho field 'column'-source evaluator này cần — bỏ field chưa map/thiếu.

    Chưa map tường minh trong mapping.extra thì thử cột trùng tên field, giống hệt
    quy tắc `isNeedSatisfied` bên FE (columns.includes || mapping.extra) — lệch quy
    tắc là tái diễn đúng lỗi tính năng này sinh ra để chặn: FE báo đã thoả (nhờ cột
    trùng tên) nhưng BE lại bỏ field vì không tra theo tên đó.

    `False`/`0` là giá trị hợp lệ (vd expected_flagged) — chỉ bỏ khi cột chưa map
    (Mongo trả None) hoặc value rỗng/toàn khoảng trắng sau strip.
    """
    out: list[str] = []
    for f in fields:
        if f.get("source") != "column":
            continue
        column = mapping_extra.get(f["field"]) or f["field"]
        value = data.get(column)
        value = "" if value is None else str(value).strip()
        if value:
            out.append(f"{f['field']}: {value}")
    return out


def _row_extra_values(
    fields: list[dict[str, Any]], mapping_extra: dict[str, str], data: dict[str, Any]
) -> dict[str, Any]:
    """Giá trị THÔ (không stringify) của field 'column' — TrajectoryJudge cần đọc
    `expected_tools` như dữ liệu có cấu trúc (list[{name, args}]), không phải chữ
    nhét vào prompt LLM như `_row_extra_contexts`.
    """
    out: dict[str, Any] = {}
    for f in fields:
        if f.get("source") != "column":
            continue
        column = mapping_extra.get(f["field"]) or f["field"]
        out[f["field"]] = data.get(column)
    return out


def _execute_run(
    slug: str, run_id: str, dataset_code: str, mapping: dict[str, Any],
    sample_limit: Optional[int], judge_model: Optional[str], judge_env: dict[str, str],
    evaluation_set_id: Optional[str],
) -> None:
    judges: dict[str, LLMJudge] = {}
    # Evaluator nào THỰC SỰ khai cần `reference` (answer-correctness, context-recall...)
    # mới được thấy đáp án chuẩn trong context — evaluator không khai (accuracy,
    # completeness...) thì KHÔNG, dù dataset có cột reference_answer. Thấy sờ sờ một
    # field dán nhãn "ground truth" thì model tự so văn phong với nó, đè lên chính
    # out_of_scope của rubric (xem _needs_reference trong judging/eval_config.py).
    needs_reference: dict[str, bool] = {}
    # Luật heuristic riêng của EVALUATION SET đang chọn (không phải per-run) — snapshot
    # theo version, mọi run dùng set này tự áp dụng đúng luật (xem evaluation_set.py).
    set_heuristic_overrides: dict[str, dict] = {}
    if evaluation_set_id:
        v = evaluationSetModel.find_latest_version(slug, evaluation_set_id)
        set_heuristic_overrides = (v or {}).get("heuristic_overrides") or {}
    try:
        data_rows = datasetModel.find_rows_for_run(slug, dataset_code, sample_limit)
        total = len(data_rows)
        offlineEvalModel.update_run(run_id, status="running", rows_total=total)

        if judge_model:
            for key in _evaluation_keys(slug, evaluation_set_id):
                try:
                    # kind=heuristic đã chọn operation cụ thể → chấm bằng code thật
                    # (equals/contains/regex/...), không qua LLM. Chưa cấu hình (vẫn
                    # placeholder) thì heuristic_spec trả None, rơi về LLM-judge như cũ.
                    spec = heuristic_spec(slug, key, override=set_heuristic_overrides.get(key))
                    if spec:
                        judges[key] = HeuristicJudge(spec)
                        continue
                    # kind=agentic, eval_mode=trajectory_match (routing-accuracy,
                    # tool-call-correctness) → so khớp tool_name/tool_name_args bằng code
                    # thật thay vì để LLM đoán (xem judging/trajectory.py).
                    traj = trajectory_spec(slug, key)
                    if traj:
                        judges[key] = TrajectoryJudge(traj)
                        continue
                    prompt, choice_scores, few_shot, needs_ref = _single_evaluator_config(slug, key)
                    judges[key] = LLMJudge(
                        judge_model,
                        judge_env,
                        prompt,
                        choice_scores=choice_scores,
                        few_shot=few_shot,
                    )
                    needs_reference[key] = needs_ref
                except Exception:
                    continue

        fields_by_key, _ = fields_by_evaluator(eval_target.catalog(slug), list(judges.keys()))
        mapping_extra = mapping.get("extra", {})

        pass_count = fail_count = 0
        score_sum, score_n = 0.0, 0
        for i, doc in enumerate(data_rows):
            data = doc.get("data", {})
            inp = str(data.get(mapping.get("input", ""), "") or "")
            output = str(data.get(mapping.get("output", ""), "") or "")
            expected = str(data.get(mapping.get("expected", ""), "") or "")

            golden = golden_match(output, expected)
            criteria_scores: dict[str, Optional[float]] = {}
            criteria_reasons: dict[str, str] = {}
            for key, evaluator_judge in judges.items():
                axis_expected = expected if needs_reference.get(key) else ""
                row_fields = fields_by_key.get(key, [])
                extra_contexts = _row_extra_contexts(row_fields, mapping_extra, data)
                extra_values = _row_extra_values(row_fields, mapping_extra, data)
                evaluator_score, evaluator_reason = evaluator_judge.score(
                    inp, output, axis_expected, extra_contexts=extra_contexts, extra_values=extra_values
                )
                criteria_scores[key] = evaluator_score
                criteria_reasons[key] = evaluator_reason

            judge_scores = [s for s in criteria_scores.values() if s is not None]
            judge_score = round(sum(judge_scores) / len(judge_scores), 4) if judge_scores else None
            reason = "\n".join(
                f"{key}: {criteria_reasons.get(key) or 'Không có lý do'}"
                for key in criteria_scores
            )

            metric_scores = [s for s in [golden, *judge_scores] if s is not None]
            score = round(sum(metric_scores) / len(metric_scores), 4) if metric_scores else None
            verdict = "pass" if score is not None and score >= PASS_THRESHOLD else "fail"
            if score is None:
                verdict = "error"
                fail_count += 1
            elif verdict == "pass":
                pass_count += 1
                score_sum, score_n = score_sum + score, score_n + 1
            else:
                fail_count += 1
                score_sum, score_n = score_sum + score, score_n + 1

            result = {
                "index": i,
                "row_id": doc.get("row_id"),
                "input": inp,
                "output": output,
                "expected": expected,
                "golden": golden,
                "judge": judge_score,
                "criteria_scores": criteria_scores,
                "criteria_reasons": criteria_reasons,
                "score": score,
                "verdict": verdict,
                "reason": reason,
            }
            offlineEvalModel.upsert_result(run_id, result)
            # Cập nhật tiến độ mỗi 3 row để FE poll thấy progress
            if (i + 1) % 3 == 0 or i + 1 == total:
                offlineEvalModel.update_run(
                    run_id, done_count=i + 1, pass_count=pass_count, fail_count=fail_count
                )

        avg = round(score_sum / score_n, 4) if score_n else None
        offlineEvalModel.update_run(
            run_id, status="done", avg_score=avg, done_count=total,
            pass_count=pass_count, fail_count=fail_count,
        )
    except Exception as e:  # noqa: BLE001 — run hỏng thì ghi failed, không crash server
        offlineEvalModel.update_run(run_id, status="failed", error=f"{type(e).__name__}: {e}")
    finally:
        for evaluator_judge in judges.values():
            evaluator_judge.close()


def _execute_retry(
    slug: str, run_id: str, judge_model: Optional[str], judge_env: dict[str, str],
    evaluation_set_id: Optional[str],
) -> None:
    """Chấm lại CHỈ các Ô bị lỗi (criteria_scores = null) của một run đã chạy.

    Lỗi mạng thoáng qua (timeout, rớt kết nối — xem llm_score.py) làm vài ô bị bỏ
    trắng dù input/output/expected của dòng đó vẫn tốt. Chạy lại cả run để vá đúng
    vài ô đó vừa tốn tiền vừa tốn thời gian oan cho phần đã chấm đúng — nên chỉ động
    tới đúng (dòng, trục) đang null, giữ nguyên mọi ô đã có điểm.
    """
    judges: dict[str, LLMJudge] = {}
    needs_reference: dict[str, bool] = {}
    set_heuristic_overrides: dict[str, dict] = {}
    if evaluation_set_id:
        v = evaluationSetModel.find_latest_version(slug, evaluation_set_id)
        set_heuristic_overrides = (v or {}).get("heuristic_overrides") or {}
    try:
        results = offlineEvalModel.find_results(run_id)
        to_retry = [
            r for r in results
            if any(v is None for v in (r.get("criteria_scores") or {}).values())
        ]
        if not to_retry:
            return
        # error=None: xoá lỗi của lần chạy TRƯỚC — không thì retry thành công vẫn còn
        # message lỗi cũ treo trong DB (không lộ ra FE lúc này vì FE chỉ hiện `error`
        # khi status="failed", nhưng để lại thì lần fail SAU dễ lẫn với lỗi của lần này).
        offlineEvalModel.update_run(run_id, status="running", error=None)

        if judge_model:
            for key in _evaluation_keys(slug, evaluation_set_id):
                try:
                    spec = heuristic_spec(slug, key, override=set_heuristic_overrides.get(key))
                    if spec:
                        judges[key] = HeuristicJudge(spec)
                        continue
                    # kind=agentic, eval_mode=trajectory_match (routing-accuracy,
                    # tool-call-correctness) → so khớp tool_name/tool_name_args bằng code
                    # thật thay vì để LLM đoán (xem judging/trajectory.py).
                    traj = trajectory_spec(slug, key)
                    if traj:
                        judges[key] = TrajectoryJudge(traj)
                        continue
                    prompt, choice_scores, few_shot, needs_ref = _single_evaluator_config(slug, key)
                    judges[key] = LLMJudge(
                        judge_model, judge_env, prompt,
                        choice_scores=choice_scores, few_shot=few_shot,
                    )
                    needs_reference[key] = needs_ref
                except Exception:
                    continue

        for row in to_retry:
            criteria_scores = dict(row.get("criteria_scores") or {})
            criteria_reasons = dict(row.get("criteria_reasons") or {})
            inp = row.get("input") or ""
            output = row.get("output") or ""
            expected = row.get("expected") or ""
            for key, evaluator_judge in judges.items():
                if criteria_scores.get(key) is not None:
                    continue  # đã chấm được từ trước — không đụng vào, không tốn thêm lượt gọi
                axis_expected = expected if needs_reference.get(key) else ""
                score, reason = evaluator_judge.score(inp, output, axis_expected)
                criteria_scores[key] = score
                criteria_reasons[key] = reason

            judge_scores = [s for s in criteria_scores.values() if s is not None]
            judge_score = round(sum(judge_scores) / len(judge_scores), 4) if judge_scores else None
            # `golden` đọc lại từ cột NUMERIC nên về dưới dạng Decimal — cộng thẳng với
            # judge_scores (float) là TypeError. find_results() trả Decimal cho mọi cột
            # numeric, không riêng golden.
            golden = row.get("golden")
            golden = float(golden) if golden is not None else None
            metric_scores = [s for s in [golden, *judge_scores] if s is not None]
            score = round(sum(metric_scores) / len(metric_scores), 4) if metric_scores else None
            verdict = "pass" if score is not None and score >= PASS_THRESHOLD else "fail"
            if score is None:
                verdict = "error"
            reason = "\n".join(
                f"{key}: {criteria_reasons.get(key) or 'Không có lý do'}" for key in criteria_scores
            )
            offlineEvalModel.upsert_result(run_id, {
                "index": row["index"], "row_id": row.get("row_id"),
                "input": inp, "output": output, "expected": expected,
                "golden": golden, "judge": judge_score,
                "criteria_scores": criteria_scores, "criteria_reasons": criteria_reasons,
                "score": score, "verdict": verdict, "reason": reason,
            })

        # Tính lại số liệu TOÀN RUN từ mọi kết quả — không chỉ phần vừa retry — vì
        # pass/fail/avg là con số của cả bộ, không phải riêng phần vừa chấm lại.
        all_results = offlineEvalModel.find_results(run_id)
        pass_count = sum(1 for r in all_results if r.get("verdict") == "pass")
        fail_count = len(all_results) - pass_count
        scored = [r["score"] for r in all_results if r.get("score") is not None]
        avg = round(sum(scored) / len(scored), 4) if scored else None
        offlineEvalModel.update_run(
            run_id, status="done", avg_score=avg,
            pass_count=pass_count, fail_count=fail_count,
        )
    except Exception as e:  # noqa: BLE001 — retry hỏng thì ghi failed, không crash server
        offlineEvalModel.update_run(run_id, status="failed", error=f"{type(e).__name__}: {e}")
    finally:
        for evaluator_judge in judges.values():
            evaluator_judge.close()
