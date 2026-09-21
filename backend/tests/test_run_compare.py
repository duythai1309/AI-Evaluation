import pytest
from fastapi import HTTPException

from backend.app.services.run_eval import compare as rc


def _run(run_id, rows, *, eval_set="set-1", created_at="2026-09-20T10:00:00", status="done"):
    """`rows` = list dict criteria_scores từng row; None trong dict = ô judge chưa chấm được."""
    return {
        "id": run_id, "name": f"Run {run_id}", "dataset": "Trip", "dataset_code": "trip",
        "evaluator_set": "Accuracy (judge: gpt-4o)", "evaluation_set": eval_set,
        "status": status, "created_at": created_at,
        "results": [
            {"row_id": f"r{i}", "index": i, "criteria_scores": scores} for i, scores in enumerate(rows)
        ],
    }


def _patch(monkeypatch, runs, *, set_order=None, names=None):
    monkeypatch.setattr(rc.offlineEvalModel, "find_detail", lambda slug, rid: runs.get(rid))
    monkeypatch.setattr(
        rc.evaluationSetModel, "find_latest_version",
        lambda slug, sid: {"evaluators": set_order} if set_order is not None else None,
    )
    monkeypatch.setattr(
        rc.evaluatorModel, "find_all_with_version",
        lambda slug: [{"code": c, "name": n} for c, n in (names or {}).items()],
    )


def test_gop_diem_trung_binh_tung_truc_va_coverage(monkeypatch):
    runs = {
        "a": _run("a", [{"accuracy": 0.8, "tone": 0.4}, {"accuracy": 0.6, "tone": 0.6}]),
        "b": _run("b", [{"accuracy": 1.0, "tone": 1.0}, {"accuracy": 0.5, "tone": None}]),
    }
    _patch(monkeypatch, runs)
    out = rc.compare_runs("demo", ["a", "b"])
    a = next(s for s in out["series"] if s["run_id"] == "a")
    b = next(s for s in out["series"] if s["run_id"] == "b")
    assert a["scores"] == {"accuracy": 0.7, "tone": 0.5}
    assert a["coverage"] == {"accuracy": 2, "tone": 2}
    assert a["overall"] == 0.6
    # ô None không góp điểm cũng không đếm vào coverage
    assert b["scores"] == {"accuracy": 0.75, "tone": 1.0}
    assert b["coverage"] == {"accuracy": 2, "tone": 1}
    assert b["overall"] == 0.875
    assert a["name"] == "Run a" and a["dataset_code"] == "trip" and a["status"] == "done"


def test_truc_thieu_o_mot_run_thi_null_va_overall_bo_qua(monkeypatch):
    runs = {
        "a": _run("a", [{"accuracy": 0.8, "tone": 0.4}]),
        "b": _run("b", [{"accuracy": 0.6}]),
    }
    _patch(monkeypatch, runs)
    out = rc.compare_runs("demo", ["a", "b"])
    assert [ax["code"] for ax in out["axes"]] == ["accuracy", "tone"]
    b = next(s for s in out["series"] if s["run_id"] == "b")
    assert b["scores"] == {"accuracy": 0.6, "tone": None}
    assert b["coverage"] == {"accuracy": 1, "tone": 0}
    assert b["overall"] == 0.6


def test_truc_xep_theo_evaluation_set_run_dau_roi_alphabet_va_nhan(monkeypatch):
    runs = {
        "a": _run("a", [{"tone": 0.5, "accuracy": 0.5}]),
        "b": _run("b", [{"zeta": 0.1, "beta": 0.2, "accuracy": 0.3}]),
    }
    _patch(monkeypatch, runs, set_order=["tone", "accuracy"], names={"tone": "Giọng điệu"})
    out = rc.compare_runs("demo", ["a", "b"])
    assert [ax["code"] for ax in out["axes"]] == ["tone", "accuracy", "beta", "zeta"]
    labels = {ax["code"]: ax["label"] for ax in out["axes"]}
    assert labels["tone"] == "Giọng điệu"          # tra bảng evaluators
    assert labels["accuracy"] == "Accuracy"        # không có thì Title Case của code
    assert labels["zeta"] == "Zeta"


def test_khong_co_set_thi_truc_theo_alphabet(monkeypatch):
    runs = {"a": _run("a", [{"tone": 0.5, "accuracy": 0.5}]), "b": _run("b", [{"tone": 0.1}])}
    _patch(monkeypatch, runs, set_order=None)
    out = rc.compare_runs("demo", ["a", "b"])
    assert [ax["code"] for ax in out["axes"]] == ["accuracy", "tone"]


def test_best_la_overall_cao_nhat(monkeypatch):
    runs = {"a": _run("a", [{"accuracy": 0.4}]), "b": _run("b", [{"accuracy": 0.9}])}
    _patch(monkeypatch, runs)
    assert rc.compare_runs("demo", ["a", "b"])["best_run_id"] == "b"


def test_best_hoa_thi_lay_run_moi_nhat(monkeypatch):
    runs = {
        "a": _run("a", [{"accuracy": 0.9}], created_at="2026-09-19T10:00:00"),
        "b": _run("b", [{"accuracy": 0.9}], created_at="2026-09-21T10:00:00"),
    }
    _patch(monkeypatch, runs)
    assert rc.compare_runs("demo", ["a", "b"])["best_run_id"] == "b"


def test_khong_run_nao_co_diem_thi_best_null(monkeypatch):
    runs = {"a": _run("a", []), "b": _run("b", [{"accuracy": None}])}
    _patch(monkeypatch, runs)
    out = rc.compare_runs("demo", ["a", "b"])
    assert out["best_run_id"] is None
    assert all(s["overall"] is None for s in out["series"])


def test_chan_khi_it_hon_2_run(monkeypatch):
    _patch(monkeypatch, {"a": _run("a", [{"accuracy": 0.5}])})
    with pytest.raises(HTTPException) as err:
        rc.compare_runs("demo", ["a"])
    assert err.value.status_code == 400


def test_chan_khi_nhieu_hon_8_run(monkeypatch):
    ids = [f"r{i}" for i in range(9)]
    _patch(monkeypatch, {i: _run(i, [{"accuracy": 0.5}]) for i in ids})
    with pytest.raises(HTTPException) as err:
        rc.compare_runs("demo", ids)
    assert err.value.status_code == 400


def test_chan_khi_run_id_khong_thuoc_project(monkeypatch):
    _patch(monkeypatch, {"a": _run("a", [{"accuracy": 0.5}])})
    with pytest.raises(HTTPException) as err:
        rc.compare_runs("demo", ["a", "la"])
    assert err.value.status_code == 400
    assert "la" in err.value.detail


def test_route_compare_khai_truoc_route_run_id():
    """`{run_id}` khai trước sẽ nuốt luôn path 'compare' và trả 404 run."""
    from backend.app.api.routes.run_eval import router

    paths = [r.path for r in router.routes]
    assert paths.index("/api/projects/{slug}/offline-evals/compare") < paths.index(
        "/api/projects/{slug}/offline-evals/{run_id}"
    )
