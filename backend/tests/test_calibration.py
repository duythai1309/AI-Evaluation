"""Số kỳ vọng lấy từ ví dụ tính tay, không lấy từ chính implementation."""
from backend.app.services.judging.calibration import (
    BAND_CENTER,
    band_of,
    cohen_kappa,
    kendall_tau_b,
    score_evaluator,
    score_verdict,
    spearman,
)


def test_kendall_tau_khong_co_ties():
    # x=[1..5], y=[1,3,2,5,4]: 10 cặp, 2 cặp nghịch -> (8-2)/10 = 0.6
    assert kendall_tau_b([1, 2, 3, 4, 5], [1, 3, 2, 5, 4]) == 0.6


def test_kendall_tau_dong_thuan_va_nguoc_hoan_toan():
    assert kendall_tau_b([1, 2, 3], [10, 20, 30]) == 1.0
    assert kendall_tau_b([1, 2, 3], [30, 20, 10]) == -1.0


def test_kendall_tau_bu_ties_o_mau_so():
    # Ties làm n0-n1 nhỏ lại; tau-b vẫn ra 1.0 khi thứ tự không mâu thuẫn.
    assert kendall_tau_b([1, 1, 2, 2], [5, 5, 9, 9]) == 1.0


def test_kendall_tau_khong_xac_dinh_khi_mot_phia_bang_nhau_het():
    # Judge chấm mọi trace cùng một điểm -> không có thứ tự để so, phải trả None
    assert kendall_tau_b([1, 2, 3], [7, 7, 7]) is None


def test_spearman_dong_thuan():
    assert spearman([1, 2, 3], [0.2, 0.5, 0.9]) == 1.0


def test_cohen_kappa_vi_du_kinh_dien():
    # 50 mẫu: cùng "có" 20, cùng "không" 15, A có/B không 5, A không/B có 10
    # po=0.70, pe=0.50 -> kappa=0.40
    a = ["yes"] * 20 + ["no"] * 15 + ["yes"] * 5 + ["no"] * 10
    b = ["yes"] * 20 + ["no"] * 15 + ["no"] * 5 + ["yes"] * 10
    assert cohen_kappa(a, b) == 0.4


def test_cohen_kappa_khong_xac_dinh_khi_chi_co_mot_lop():
    # Trùng khớp 100% nhưng chỉ trên một lớp: pe=1, kappa vô nghĩa chứ không phải 0
    assert cohen_kappa(["pass"] * 5, ["pass"] * 5) is None


def test_band_of_bam_dung_nguong_nen_tang():
    assert band_of(1.0) == "A"      # cận trên phải hở để 1.00 vẫn là A
    assert band_of(0.90) == "A"
    assert band_of(0.75) == "B"     # đúng ngưỡng PASS
    assert band_of(0.749) == "C"
    assert band_of(0.50) == "C"     # đúng ngưỡng SEVERE
    assert band_of(0.49) == "D"
    assert band_of(0.0) == "E"
    assert band_of(None) is None    # chưa chấm được KHÁC điểm 0


def test_score_evaluator_judge_bam_nhan_nguoi():
    # Chấm đúng tâm từng band: A=0.950 B=0.825 C=0.625 D=0.375 E=0.125
    pairs = [("A", 0.95), ("B", 0.825), ("C", 0.625), ("D", 0.375), ("E", 0.125)]
    stats = score_evaluator(pairs)
    assert stats["n"] == 5
    assert stats["tau_b"] == 1.0
    assert stats["band_hit"] == 1.0
    assert stats["mae"] == 0.0


def test_score_evaluator_dung_band_nhung_lech_trong_band():
    # Vẫn rơi đúng band người gán, chỉ lệch so với tâm -> band_hit 1.0, mae > 0
    pairs = [("A", 0.95), ("B", 0.80), ("C", 0.60), ("D", 0.35), ("E", 0.10)]
    stats = score_evaluator(pairs)
    assert stats["band_hit"] == 1.0
    assert stats["mae"] == 0.02


def test_score_evaluator_judge_lech_deu_van_giu_thu_tu():
    # Judge chấm cao hơn người một bậc -> thứ tự vẫn đúng (tau=1) nhưng lệch lớn.
    # Đây là ca "hiệu chỉnh ngưỡng là dùng được", phải phân biệt với tau thấp.
    pairs = [("B", 0.95), ("C", 0.80), ("D", 0.60), ("E", 0.35)]
    stats = score_evaluator(pairs)
    assert stats["tau_b"] == 1.0
    assert stats["band_hit"] == 0.0
    assert stats["mae"] > 0.15


def test_score_evaluator_bo_qua_o_chua_cham_duoc():
    pairs = [("A", 0.95), ("B", None), ("C", 0.60)]
    stats = score_evaluator(pairs)
    assert stats["n"] == 2
    assert stats["skipped"] == 1


def test_score_verdict_tach_rieng_hai_loai_loi():
    pairs = [
        ("pass", "pass"),
        ("fail", "pass"),   # đạt-nhầm: judge tha cho câu trả lời sai
        ("pass", "fail"),   # trượt-nhầm
        ("fail", "fail"),
    ]
    v = score_verdict(pairs)
    assert v["n"] == 4
    assert v["agreement"] == 0.5
    assert v["false_pass"] == 1
    assert v["false_fail"] == 1
    assert v["kappa"] == 0.0  # po=0.5, pe=0.5 -> đồng thuận đúng bằng mức ngẫu nhiên


def test_band_center_nam_giua_khoang():
    assert BAND_CENTER["B"] == 0.825
    assert BAND_CENTER["E"] == 0.125


def test_compare_scores_noi_tay_deu_giu_nguyen_thu_tu():
    from backend.app.services.judging.calibration import compare_scores
    a = [0.90, 0.80, 0.60, 0.40, 0.20]
    b = [round(x + 0.15, 4) for x in a]  # judge B nới tay đều
    s = compare_scores(a, b)
    assert s["n"] == 5
    assert s["tau_b"] == 1.0        # thứ tự y hệt
    assert s["delta"] == 0.15       # nhưng lệch đều 0.15
    assert s["mae"] == 0.15
    assert s["big_gap"] == 0        # chưa cái nào lệch tới 0.25


def test_compare_scores_bat_dong_that():
    from backend.app.services.judging.calibration import compare_scores
    s = compare_scores([0.9, 0.8, 0.2, 0.1], [0.1, 0.9, 0.8, 0.3])
    assert s["tau_b"] is not None and s["tau_b"] < 0.5
    assert s["big_gap"] == 2        # 0.9 vs 0.1 và 0.2 vs 0.8


def test_compare_scores_bo_qua_o_chua_cham_duoc():
    from backend.app.services.judging.calibration import compare_scores
    s = compare_scores([0.9, None, 0.5], [0.8, 0.7, None])
    assert s["n"] == 1
