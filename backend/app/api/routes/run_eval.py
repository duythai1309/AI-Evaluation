"""Routes chạy Offline Eval run (evaluator-only) — tạo run, xem tiến độ, xoá run."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, PlainTextResponse

from ...services import run_eval as runEvalController
from ...services.judging import judge_compare as judgeCompareController
from ...services.run_eval import compare as runCompareController
from ...schemas.offline_eval import RunEvalRequest

router = APIRouter()


def _run_ids(runs: str) -> list[str]:
    ids = [r.strip() for r in runs.split(",") if r.strip()]
    # Chọn nhầm cùng một run hai lần thì mọi chỉ số ra "trùng khớp tuyệt đối",
    # trông như hai judge giống hệt nhau — chặn ở đây cho khỏi đọc nhầm.
    if len(set(ids)) != len(ids):
        raise HTTPException(status_code=400, detail="Danh sách run bị trùng id.")
    return ids


@router.post("/api/projects/{slug}/offline-evals/run", status_code=201, tags=["Runs"])
def start_run(slug: str, payload: RunEvalRequest):
    """Tạo run queued + chạy nền. FE poll GET /offline-evals/{id} để theo tiến độ."""
    return runEvalController.start_run(slug, payload)


@router.get(
    "/api/projects/{slug}/evaluation-sets/{set_id}/input-requirements", tags=["Runs"]
)
def input_requirements(slug: str, set_id: str):
    """Set này đòi những trường nào — FE chặn tạo run khi dataset chưa có.

    Đặt ở đây chứ không ở setupRoute vì câu hỏi thuộc về việc CHẠY: engine chỉ
    chuyển 3 trường sang judge, thiếu phần còn lại thì điểm vẫn ra nhưng vô căn cứ.
    """
    return runEvalController.input_requirements(slug, set_id)


@router.get("/api/projects/{slug}/offline-evals/compare-judges", tags=["Runs"])
def compare_judges(
    slug: str,
    runs: str = Query(..., description="Danh sách run id cách nhau bằng dấu phẩy"),
):
    """So các run chỉ khác nhau LLM judge — judge nào bám nhãn người sát nhất.

    Không gọi LLM: đọc lại điểm đã lưu của từng run. Có cột nhãn người trong
    dataset (`expected_metric_bands`/`expected_verdict`) thì trả thêm bảng xếp
    hạng; không có thì chỉ trả phần đối đầu, và `has_human_labels=false` để UI
    nói rõ là chưa kết luận được ai đúng hơn.
    """
    return judgeCompareController.compare_judges(slug, _run_ids(runs))


@router.get(
    "/api/projects/{slug}/offline-evals/compare-judges/disagreements",
    tags=["Runs"],
    response_class=PlainTextResponse,
)
def judge_disagreements(
    slug: str,
    runs: str = Query(..., description="Đúng 2 run id cách nhau bằng dấu phẩy"),
    limit: int = Query(30, ge=1, le=500),
):
    """CSV các trace hai judge bất đồng nhất, chừa cột trống cho người chấm tay."""
    filename, content = judgeCompareController.disagreement_csv(slug, _run_ids(runs), limit)
    return PlainTextResponse(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/api/projects/{slug}/offline-evals/compare", tags=["Runs"])
def compare_runs(
    slug: str,
    runs: str = Query(..., description="2–8 run id cách nhau bằng dấu phẩy"),
):
    """Bảng radar so nhiều run: mỗi evaluator một trục, điểm = trung bình các row.

    Không gọi LLM. Không ép cùng dataset/set như compare-judges — trục run này
    thiếu thì để null, UI bỏ đỉnh đó. Route tĩnh phải đứng TRƯỚC `/{run_id}`.
    """
    return runCompareController.compare_runs(slug, _run_ids(runs))


@router.get("/api/projects/{slug}/offline-evals/{run_id}", tags=["Runs"])
def run_detail(slug: str, run_id: str):
    """Chi tiết run + results từng row từ offline_eval_results."""
    return runEvalController.run_detail(slug, run_id)


@router.post("/api/projects/{slug}/offline-evals/{run_id}/insights", tags=["Runs"])
def run_insights(slug: str, run_id: str):
    """Map-reduce reasoning của các metric fail và cache kết luận vào run."""
    return runEvalController.run_insights(slug, run_id)


@router.get(
    "/api/projects/{slug}/offline-evals/{run_id}/report",
    tags=["Runs"],
    response_class=HTMLResponse,
    responses={200: {"content": {"text/html": {}}, "description": "Báo cáo HTML self-contained"}},
)
def run_report(
    slug: str,
    run_id: str,
    download: bool = Query(False, description="Trả Content-Disposition attachment thay vì mở inline"),
):
    """Báo cáo Overall + Logs + Insight của run — một file HTML self-contained.

    `download=1` để tải về, không có thì mở inline. Nội dung y hệt nhau.
    Frontend không mở URL này trực tiếp (điều hướng thẳng thiếu Bearer token → 401):
    nó fetch có auth rồi dựng blob URL.
    """
    filename, content = runEvalController.run_report(slug, run_id)
    # filename luôn ASCII (xem report._slugify) nên không cần dạng filename* RFC 5987.
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'} if download else {}
    return HTMLResponse(content=content, headers=headers)


@router.post("/api/projects/{slug}/offline-evals/{run_id}/retry-failed", tags=["Runs"])
def retry_failed_run(slug: str, run_id: str):
    """Chấm lại CHỈ các ô bị lỗi (điểm null do timeout/rớt kết nối) của run đã chạy."""
    return runEvalController.retry_failed_run(slug, run_id)


@router.delete("/api/projects/{slug}/offline-evals/{run_id}", tags=["Runs"])
def delete_run(slug: str, run_id: str):
    return runEvalController.delete_run(slug, run_id)
