"""Báo cáo run Offline Eval — số liệu và HTML dựng theo template VOTA_Evaluation."""
from datetime import datetime, timezone
from decimal import Decimal

from app.services.run_eval.report import (
    build_report_html,
    compute_stats,
    report_filename,
)


def _row(index, criteria, score, verdict="pass", **extra):
    return {
        "index": index,
        "row_id": f"row-{index}",
        "input": f"Câu hỏi {index}",
        "output": f"Trả lời {index}",
        "expected": f"Đáp án {index}",
        "golden": Decimal("0.80"),
        "judge": score,
        "criteria_scores": criteria,
        "criteria_reasons": {key: f"Lý do cho {key}" for key in criteria},
        "score": score,
        "verdict": verdict,
        "reason": "accuracy: Lý do dài " * 40,
        **extra,
    }


RESULTS = [
    _row(0, {"accuracy": Decimal("0.90"), "tone": Decimal("0.80")}, Decimal("0.85")),
    # Điểm tổng 0.80 vẫn ĐẠT ngưỡng nhưng tone 0.40 < 0.50 → "Ưu tiên", không phải "Đạt"
    _row(1, {"accuracy": Decimal("0.95"), "tone": Decimal("0.40")}, Decimal("0.80"), "pass"),
    # Trượt all-pass nhưng không metric nào < 0.50 → "Không đạt"
    _row(2, {"accuracy": Decimal("0.70"), "tone": Decimal("0.60")}, Decimal("0.65"), "fail"),
    # Ô lỗi: judge không chấm được → criteria_scores có None, score None
    _row(3, {"accuracy": None, "tone": Decimal("0.90")}, None, "error"),
]

RUN = {
    "id": "run-abc12345",
    "name": "QA quality · vòng 3",
    "dataset": "qa-quality",
    "dataset_code": "qa-quality",
    "evaluator_set": "Bộ QA (judge: gpt-4o)",
    "status": "done",
    "avg_score": Decimal("0.70"),
    "rows_total": 4,
    "created_at": datetime(2026, 8, 10, 9, 30, tzinfo=timezone.utc),
    "insight_summary": {
        "schema_version": 2,
        "has_failures": True,
        "headline": "1/4 trace đạt tiêu chí",
        "narrative": "Tone là tiêu chí yếu nhất.",
        "model": "gpt-4o",
        "failed_trace_count": 3,
        "recommendations": ["Bổ sung ví dụ few-shot cho tone"],
        "findings": [
            {
                "title": "Giọng văn cụt lủn",
                "severity": "critical",
                "metrics": ["tone"],
                "trace_ids": ["row-1", "trace-3"],
                "summary": "Câu trả lời thiếu chủ ngữ và lời chào.",
                "evidence": ["Trace 2 trả lời đúng nội dung nhưng cụt"],
                "recommendation": "Thêm rubric ví dụ cho tone.",
            }
        ],
    },
    "results": RESULTS,
}


# --- compute_stats -----------------------------------------------------------

def test_all_pass_rule_loai_trace_co_mot_metric_duoi_nguong():
    """Trace #2 có score 0.80 ≥ 0.75 nhưng tone 0.40 — không được tính là đạt."""
    stats = compute_stats(RESULTS)
    assert stats["pass_count"] == 1
    assert stats["not_passed_count"] == 3
    assert stats["pass_pct"] == 25


def test_ba_muc_verdict_tach_dung_khong_dat_va_uu_tien():
    """Bản mẫu chia 3 dải: đạt / không đạt / ưu tiên (có metric <0.50 hoặc lỗi chấm)."""
    stats = compute_stats(RESULTS)
    assert stats["pass_count"] == 1   # trace #1
    assert stats["warn_count"] == 1   # trace #3: trượt all-pass, không metric nào <0.50
    assert stats["fail_count"] == 2   # trace #2 (tone 0.40) và trace #4 (ô lỗi)
    assert stats["pass_count"] + stats["warn_count"] + stats["fail_count"] == stats["total"]


def test_dem_trace_nghiem_trong_va_trace_co_o_loi():
    stats = compute_stats(RESULTS)
    assert stats["severe_count"] == 1   # chỉ tone 0.40
    assert stats["error_count"] == 1


def test_metric_stats_bo_qua_o_null_va_sap_xep_thap_den_cao():
    stats = compute_stats(RESULTS)
    assert [m["key"] for m in stats["metric_stats"]] == ["tone", "accuracy"]
    accuracy = next(m for m in stats["metric_stats"] if m["key"] == "accuracy")
    assert accuracy["count"] == 3       # ô None của trace #4 không vào trung bình
    assert accuracy["na"] == 1          # nhưng vẫn được đếm riêng làm ô lỗi
    assert round(accuracy["avg"], 4) == round((0.90 + 0.95 + 0.70) / 3, 4)


def test_avg_score_ep_decimal_ve_float():
    """Cột NUMERIC về dạng Decimal — cộng thẳng với float là TypeError."""
    stats = compute_stats(RESULTS)
    assert isinstance(stats["avg_score"], float)
    assert stats["avg_score"] == round((0.85 + 0.80 + 0.65) / 3, 4)


def test_dem_tieu_chi_trung_binh_duoi_nguong():
    assert compute_stats(RESULTS)["below_threshold_metrics"] == 1   # tone 0.675


def test_run_rong_khong_chia_cho_khong():
    stats = compute_stats([])
    assert stats == {**stats, "total": 0, "pass_pct": 0, "avg_score": None, "metric_stats": []}


# --- Khung template ----------------------------------------------------------

def test_bao_cao_la_mot_file_html_khong_phu_thuoc_asset_ngoai():
    html = build_report_html(RUN)
    assert html.startswith("<!DOCTYPE html>")
    assert "<style>" in html and "<script>" in html
    for external in ("<link", "@import", "http://", "https://"):
        assert external not in html


def test_giu_khung_shell_va_ba_tab_cua_template():
    html = build_report_html(RUN)
    assert 'class="pageShell" id="mainDashView"' in html
    assert 'class="evalRunTabList"' in html
    for tab in ("overall", "logs", "insights"):
        assert f'id="panel-{tab}"' in html
        assert f'data-tab="{tab}"' in html
    # Chỉ Overall mở sẵn; hai tab kia ẩn cho tới khi bấm
    assert '<section id="panel-overall" role="tabpanel">' in html
    assert '<section hidden id="panel-logs" role="tabpanel">' in html


def test_overall_du_cac_khoi_cua_template():
    html = build_report_html(RUN)
    for block in ("insightScoreNum", "kpiGrid", "distBar", "rowList", "metricGrid", "heat"):
        assert block in html
    assert "Số liệu run" in html
    assert "Vấn đề &amp; cách xử lý" in html
    assert "Điểm theo tiêu chí" in html
    assert "Heatmap" in html


def test_hero_dung_headline_narrative_va_de_xuat_cua_insight():
    html = build_report_html(RUN)
    assert "1/4 trace đạt tiêu chí" in html
    assert "Tone là tiêu chí yếu nhất." in html
    assert "1) Bổ sung ví dụ few-shot cho tone" in html


def test_row_van_de_mang_severity_metric_va_fix():
    html = build_report_html(RUN)
    assert "Giọng văn cụt lủn" in html
    assert "Nghiêm trọng" in html
    assert 'class="metricChip">tone<' in html
    assert "Thêm rubric ví dụ cho tone." in html


def test_logs_dung_bang_template_va_liet_ke_toan_bo_trace():
    html = build_report_html(RUN)
    assert 'class="dsDataTable"' in html
    assert html.count('class="traceGroup"') == len(RESULTS)
    assert 'id="logsVerdictFilter"' in html and 'id="logsPageInfo"' in html
    assert "Showing 4/4 traces" in html


def test_moi_trace_co_mot_trang_chi_tiet_dinh_tuyen_bang_hash():
    html = build_report_html(RUN)
    for index in range(1, 5):
        assert f'id="detail-trace-{index}"' in html
        assert f"#detail/trace-{index}" in html
    # Trang chi tiết chứa input/output thật và reasoning từng tiêu chí
    assert "Câu hỏi 0" in html and "Trả lời 0" in html and "Đáp án 0" in html
    assert "Lý do cho accuracy" in html


def test_finding_link_toi_dung_trang_trace_theo_row_id_hoac_trace_n():
    """Insight tham chiếu trace bằng row_id HOẶC 'trace-N' — nhận cả hai."""
    html = build_report_html(RUN)
    assert 'href="#detail/trace-2"' in html   # row-1 → index 1 → trace-2
    assert 'href="#detail/trace-3"' in html


def test_heatmap_cot_la_ma_trace_o_la_diem_tung_metric():
    html = build_report_html(RUN)
    assert "điểm của từng trace theo từng metric" in html
    heat = html[html.index('<table class="heat">'):html.index('class="heatLegend"')]
    # Header: một cột cho mỗi trace, bấm được sang trang chi tiết
    for row in RESULTS:
        assert f'>{row["row_id"]}</a>' in heat
    # Ô: điểm thật của trace đó ở metric đó, ô null hiện dấu –
    assert ">0.90<" in heat and ">0.40<" in heat
    assert 'class="heatCell heatCellNa">–<' in heat


def test_heatmap_cat_thanh_trang_de_ban_in_khong_bi_cat_mat_cot():
    """Run nhiều trace: một bảng duy nhất rộng vài nghìn pixel, trên giấy sẽ mất
    phần bên phải — cắt thành trang vừa khổ A4, lật bằng nút."""
    from app.services.run_eval.report import HEATMAP_CHUNK
    rows = [_row(i, {"accuracy": Decimal("0.90")}, Decimal("0.90")) for i in range(HEATMAP_CHUNK * 2 + 3)]
    html = build_report_html({**RUN, "results": rows})
    assert html.count('<table class="heat">') == 3
    assert f"Trace 1–{HEATMAP_CHUNK} / {len(rows)}" in html
    assert f"Trace {HEATMAP_CHUNK * 2 + 1}–{len(rows)} / {len(rows)}" in html


def test_heatmap_chi_mo_trang_dau_va_co_nut_lat_trang():
    from app.services.run_eval.report import HEATMAP_CHUNK
    rows = [_row(i, {"accuracy": Decimal("0.90")}, Decimal("0.90")) for i in range(HEATMAP_CHUNK * 2)]
    html = build_report_html({**RUN, "results": rows})
    heat = html[html.index('<div id="heatPages">'):html.index('class="heatLegend"')]
    assert heat.count('<div class="heatBlock">') == 1        # trang đầu mở
    assert heat.count('<div class="heatBlock" hidden>') == 1  # trang sau ẩn
    assert 'id="heatPrev"' in html and 'id="heatNext"' in html
    assert "Trang 1 / 2" in html


def test_heatmap_mot_trang_thi_khong_hien_nut_lat_trang():
    html = build_report_html(RUN)
    assert html.count('<table class="heat">') == 1
    assert 'class="heatChunkLabel"' not in html
    assert 'id="heatNext"' not in html


def test_ban_in_mo_moi_trang_heatmap():
    """Giấy không có nút bấm — các trang heatmap đang ẩn phải hiện hết khi in."""
    assert ".heatBlock[hidden] { display:block !important; }" in build_report_html(RUN)


def test_noi_dung_nguoi_dung_duoc_escape():
    run = {**RUN, "name": '<script>alert(1)</script>', "results": [
        _row(0, {"accuracy": Decimal("0.90")}, Decimal("0.90"), input="<img onerror=x>"),
    ], "insight_summary": None}
    html = build_report_html(run)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<img onerror=x>" not in html


def test_run_khong_co_insight_va_khong_co_trace_truot_thi_khong_bao_thieu():
    clean = {**RUN, "insight_summary": None, "results": [
        _row(0, {"accuracy": Decimal("0.90"), "tone": Decimal("0.85")}, Decimal("0.88")),
    ]}
    assert "chưa có kết luận AI Insights" not in build_report_html(clean)


def test_run_co_trace_truot_ma_chua_sinh_insight_thi_noi_ro():
    assert "chưa có kết luận AI Insights" in build_report_html({**RUN, "insight_summary": None})


# --- Bản in ------------------------------------------------------------------

def test_ban_in_mo_lai_moi_thu_dang_bi_an():
    """Không ai bấm được lúc in — tab/hàng/trang chi tiết ẩn phải tự mở, nếu không
    PDF sẽ chỉ có đúng tab Overall."""
    html = build_report_html(RUN)
    assert "@page { size:A4" in html
    assert '[role="tabpanel"][hidden] { display:grid !important; }' in html
    assert ".rowDetail[hidden], .findingCaseList[hidden] { display:grid !important; }" in html
    assert "#mainDashView[hidden], #detailView[hidden], .detailPage[hidden] { display:grid !important; }" in html
    assert ".traceGroup { display:table-row-group !important; }" in html


def test_ban_in_an_dieu_khien_chi_dung_tren_man_hinh():
    html = build_report_html(RUN)
    assert ".evalRunTabList, .logsFilterRow, .catalogPagination," in html


def test_trang_thai_run_hien_bang_tieng_viet():
    assert "Hoàn tất" in build_report_html(RUN)


def test_ten_file_chi_dung_ascii():
    """Content-Disposition thuần không mang được dấu tiếng Việt."""
    name = report_filename(RUN)
    assert name == "bao-cao-qa-quality-vong-3-run-abc12345.html"
    assert name.isascii()


def test_ten_file_khong_dai_vo_han_theo_ten_run():
    name = report_filename({**RUN, "name": "Bộ câu hỏi " * 40})
    assert len(name) < 100 and name.isascii()
