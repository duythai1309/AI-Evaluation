import pytest
from fastapi import HTTPException

from backend.app.services.judging import judge_compare as jc

BANDS = ["A", "A", "B", "B", "C", "C", "D", "D", "E", "E"]
WANT = ["pass"] * 4 + ["fail"] * 6
BASE = [0.95, 0.90, 0.82, 0.78, 0.62, 0.58, 0.40, 0.33, 0.15, 0.08]


def _run(run_id, scores, *, dataset="calib", eval_set="set-1", judge="gpt-4o", status="done"):
    """`evaluator_set` là NHÃN có hậu tố judge; `evaluation_set` mới là id của set."""
    return {
        "id": run_id, "name": run_id, "dataset_code": dataset,
        "evaluator_set": f"Q&A chất lượng (judge: {judge})", "evaluation_set": eval_set,
        "status": status, "avg_score": 0.5, "rows_total": len(scores),
        "results": [
            {"row_id": f"r{i}", "index": i, "input": f"câu {i}", "output": f"đáp {i}",
             "criteria_scores": {"accuracy": s}}
            for i, s in enumerate(scores)
        ],
    }


def _patch(monkeypatch, runs, labels):
    monkeypatch.setattr(jc.offlineEvalModel, "find_detail", lambda slug, rid: runs.get(rid))
    monkeypatch.setattr(jc, "_expected_by_row", lambda slug, code: labels)


def _labels():
    return {
        f"r{i}": {"bands": {"accuracy": BANDS[i]}, "verdict": WANT[i]}
        for i in range(len(BANDS))
    }


def test_khong_co_nhan_nguoi_thi_khong_xep_hang(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", [min(1.0, s + 0.18) for s in BASE])}
    _patch(monkeypatch, runs, {})
    out = jc.compare_judges("demo", ["a", "b"])
    assert out["has_human_labels"] is False
    assert out["ranking"] == []          # không có mốc thì không được xếp hạng
    assert len(out["pairs"]) == 1        # nhưng vẫn phải trả phần đối đầu
    assert out["pairs"][0]["shared_rows"] == 10


def test_noi_tay_deu_van_giu_nguyen_thu_tu(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", [min(1.0, s + 0.18) for s in BASE])}
    _patch(monkeypatch, runs, {})
    metric = jc.compare_judges("demo", ["a", "b"])["pairs"][0]["metrics"][0]
    assert metric["tau_b"] > 0.9        # cùng thứ tự
    assert metric["delta"] > 0.1        # nhưng B chấm cao hơn đều


def test_xep_hang_dat_judge_bam_nhan_nguoi_len_dau(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", [min(1.0, s + 0.18) for s in BASE])}
    _patch(monkeypatch, runs, _labels())
    out = jc.compare_judges("demo", ["a", "b"])
    assert out["has_human_labels"] is True
    assert [r["run_id"] for r in out["ranking"]][0] == "a"
    lenient = next(r for r in out["ranking"] if r["run_id"] == "b")
    # Judge nới tay tha bổng câu người đã chấm trượt — lỗi đắt nhất, phải đếm được
    assert lenient["verdict"]["false_pass"] > 0
    assert next(r for r in out["ranking"] if r["run_id"] == "a")["verdict"]["false_pass"] == 0


def test_chan_khi_dataset_khac_nhau(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", BASE, dataset="khac")}
    _patch(monkeypatch, runs, {})
    with pytest.raises(HTTPException) as err:
        jc.compare_judges("demo", ["a", "b"])
    assert err.value.status_code == 400


def test_cung_evaluation_set_khac_judge_thi_PHAI_cho_so(monkeypatch):
    """Regression: trước đây so nhầm `evaluator_set` — nhãn này luôn khác khi đổi
    judge nên tính năng tự chặn đúng trường hợp nó sinh ra để phục vụ."""
    runs = {"a": _run("a", BASE, judge="tet"), "b": _run("b", BASE, judge="test")}
    _patch(monkeypatch, runs, {})
    out = jc.compare_judges("demo", ["a", "b"])
    assert [r["judge"] for r in out["runs"]] == ["tet", "test"]
    assert out["same_judge"] is False
    assert out["evaluation_set"] == "Q&A chất lượng"   # hậu tố judge bị bỏ khi hiển thị


def test_canh_bao_khi_hai_run_dung_cung_mot_judge(monkeypatch):
    runs = {"a": _run("a", BASE, judge="gpt-4o"), "b": _run("b", BASE, judge="gpt-4o")}
    _patch(monkeypatch, runs, {})
    assert jc.compare_judges("demo", ["a", "b"])["same_judge"] is True


def test_chan_khi_evaluation_set_khac_nhau(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", BASE, eval_set="set-khac")}
    _patch(monkeypatch, runs, {})
    with pytest.raises(HTTPException) as err:
        jc.compare_judges("demo", ["a", "b"])
    assert err.value.status_code == 400


def test_chan_khi_run_chua_chay_xong(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", BASE, status="running")}
    _patch(monkeypatch, runs, {})
    with pytest.raises(HTTPException) as err:
        jc.compare_judges("demo", ["a", "b"])
    assert err.value.status_code == 409


def test_chan_khi_chi_co_mot_run(monkeypatch):
    _patch(monkeypatch, {"a": _run("a", BASE)}, {})
    with pytest.raises(HTTPException) as err:
        jc.compare_judges("demo", ["a"])
    assert err.value.status_code == 400


def test_csv_bat_dong_sap_theo_do_lech_va_chua_cot_trong(monkeypatch):
    other = list(BASE)
    other[7] = 0.95  # trace r7: 0.33 vs 0.95 -> lệch nhất
    runs = {"a": _run("a", BASE), "b": _run("b", other)}
    _patch(monkeypatch, runs, {})
    filename, content = jc.disagreement_csv("demo", ["a", "b"], limit=3)
    lines = content.lstrip("﻿").strip().splitlines()
    assert filename.endswith(".csv")
    assert lines[0].split(",")[:2] == ["row_id", "max_gap"]
    assert "expected_verdict" in lines[0] and "band_accuracy" in lines[0]
    assert lines[1].startswith("r7,")          # lệch nhất lên đầu
    assert len(lines) == 4                      # header + limit 3
    assert lines[1].rstrip().endswith(",,")     # 2 cột cuối để trống cho người điền


def test_judge_verdict_theo_all_pass_rule():
    assert jc.judge_verdict({"criteria_scores": {"a": 0.9, "b": 0.8}}) == "pass"
    assert jc.judge_verdict({"criteria_scores": {"a": 0.9, "b": 0.6}}) == "fail"
    # Còn ô chưa chấm được thì không kết luận thay judge
    assert jc.judge_verdict({"criteria_scores": {"a": 0.9, "b": None}}) is None


def test_route_compare_judges_khai_truoc_route_run_id():
    """`{run_id}` khai trước sẽ nuốt luôn path 'compare-judges' và trả 404 run."""
    from backend.app.api.routes.run_eval import router

    paths = [r.path for r in router.routes]
    assert paths.index("/api/projects/{slug}/offline-evals/compare-judges") < paths.index(
        "/api/projects/{slug}/offline-evals/{run_id}"
    )


def test_phat_hien_verdict_lech_pham_vi_tieu_chi(monkeypatch):
    """expected_verdict gán theo 4 tiêu chí mà run chỉ chạy 1 → judge bị chấm trượt
    vì thứ nó không được yêu cầu đánh giá. Phải chỉ ra được các tiêu chí thiếu."""
    runs = {"a": _run("a", BASE), "b": _run("b", BASE)}
    labels = {
        f"r{i}": {
            "bands": {"accuracy": BANDS[i], "completeness": BANDS[i], "answer-correctness": BANDS[i]},
            "verdict": WANT[i],
        }
        for i in range(len(BANDS))
    }
    _patch(monkeypatch, runs, labels)
    out = jc.compare_judges("demo", ["a", "b"])
    assert out["labeled_evaluators"] == ["accuracy", "answer-correctness", "completeness"]
    # run chỉ có `accuracy` -> hai tiêu chí kia là điểm mù của phép so pass/fail
    assert out["verdict_blind_spots"] == ["answer-correctness", "completeness"]


def test_khong_bao_lech_pham_vi_khi_nhan_khop_evaluation_set(monkeypatch):
    runs = {"a": _run("a", BASE), "b": _run("b", BASE)}
    _patch(monkeypatch, runs, _labels())   # chỉ gán nhãn cho `accuracy`
    assert jc.compare_judges("demo", ["a", "b"])["verdict_blind_spots"] == []
