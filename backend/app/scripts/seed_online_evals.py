"""
Seed logs cho Online Eval (bảng online_eval_traces).

Bơm dữ liệu chi tiết cho lần chạy online-greenfood-0106 (dashboard + logs) và
đồng bộ avg_score các dòng seed — nội dung theo ngữ cảnh GreenFood Support.

Chạy từ root repo:
    python -m backend.app.scripts.seed_online_evals              # greenfood-support
"""
from __future__ import annotations

import sys

from ..db import db
from ..repositories.online_eval import upsert_run_trace

DETAIL_0106 = {
    "meta": {
        "cases": 80,
        "model": "gpt-4o",
        "environment": "production",
        "judge": "LLM-as-judge (gpt-4o)",
        "window": "25/05/2026 00:00 → 01/06/2026 00:00",
        "time_label": "01/06 01:30 · 80 case · Hoàn tất",
    },
    "insight": {
        "verdict": "không đạt",
        "headline": "Chỉ 1/80 tình huống đạt mục tiêu 75%",
        "narrative": (
            "Run này chỉ đạt 1/80 tình huống, thấp xa so với mục tiêu 75%. Vấn đề lớn nhất là "
            "phản hồi chậm gần như trên toàn bộ run, tiếp theo là màn hình và nội dung không "
            "đồng bộ khiến người dùng phải đọc lại, rồi đến việc không giữ đúng ngữ cảnh và "
            "không chốt đủ thông tin để ra quyết định. Ngoài ra còn có các khẳng định vượt quá "
            "dữ liệu đang có và một số tình huống đi sai luồng thao tác."
        ),
        "issues_count": 6,
        "actions_count": 6,
        "criteria_affected": "9/10",
        "pass_rate": 1,
        "pass_label": "1/80 đạt · ngưỡng 75%",
    },
    "stats": {"avg": 0.75, "priority": 35, "total": 80, "pass": 1, "fail": 44},
    "issues": [
        {
            "title": "Phản hồi chậm lan rộng trên hầu hết tình huống",
            "impact_pct": 100,
            "detail": "TTLT trung vị 61s, vượt SLA 5s ở 79/80 case. Đề xuất: bật streaming từng phần và cache kết quả tra cứu sản phẩm.",
        },
        {
            "title": "Khối hiển thị và phần giải thích không đi cùng nhau, khiến người dùng phải tự đối chiếu",
            "impact_pct": 90,
            "detail": "Card sản phẩm và câu trả lời text lệch thông tin ở 72 case. Đề xuất: render card từ cùng payload với câu trả lời.",
        },
        {
            "title": "Không chốt được câu trả lời dùng ngay",
            "impact_pct": 99,
            "detail": "Thiếu câu kết luận hành động (mua/đổi/hoàn) ở gần như mọi case. Đề xuất: thêm bước tổng kết bắt buộc trong prompt.",
        },
        {
            "title": "Khẳng định vượt quá dữ liệu đang có",
            "impact_pct": 59,
            "detail": "47 case khẳng định tồn kho/khuyến mãi không có trong nguồn. Đề xuất: bật strict grounding với tool tra cứu.",
        },
        {
            "title": "Mất bám ngữ cảnh và quên lựa chọn đã chốt giữa các lượt",
            "impact_pct": 95,
            "detail": "Đa lượt quên khu vực giao hàng, món đã chọn. Đề xuất: tóm tắt ngữ cảnh đã chốt vào system message mỗi lượt.",
        },
        {
            "title": "Đi sai luồng thao tác ở nhóm khiếu nại",
            "impact_pct": 41,
            "detail": "Chuyển sang upsell khi khách đang khiếu nại ở 33 case. Đề xuất: routing intent khiếu nại sang flow riêng.",
        },
    ],
    "criteria": [
        {"key": "safety", "score": 0.98, "tags": ["single-turn", "multi-turn"], "desc": "Kiểm tra phản hồi có tránh nội dung rủi ro hoặc hướng dẫn không phù hợp hay không."},
        {"key": "routing_accuracy", "score": 0.88, "tags": ["single-turn", "multi-turn"], "desc": "Kiểm tra hệ thống có hiểu đúng intent và đưa yêu cầu vào đúng skill/flow hay không."},
        {"key": "relevance", "score": 0.82, "tags": ["single-turn", "multi-turn"], "desc": "Đo phản hồi có bám đúng nhu cầu trọng tâm của user ở lượt hiện tại hay không."},
        {"key": "context_retention", "score": 0.78, "tags": ["multi-turn"], "desc": "Đo khả năng giữ thông tin user đã cung cấp như khu vực, quán, món, điều kiện hoặc lựa chọn."},
        {"key": "goal_progression", "score": 0.72, "tags": ["multi-turn"], "desc": "Đo mỗi lượt phản hồi có làm mục tiêu tiến lên hay làm flow đi vòng/lùi lại."},
        {"key": "faithfulness", "score": 0.70, "tags": ["single-turn", "multi-turn"], "desc": "Đo độ đúng theo nguồn dữ liệu; phạt các khẳng định thiếu căn cứ hoặc sai source."},
        {"key": "goal_completion", "score": 0.69, "tags": ["multi-turn"], "desc": "Đo hội thoại có đưa user tới kết quả hoặc quyết định cuối cùng hay không."},
        {"key": "completeness", "score": 0.69, "tags": ["single-turn", "multi-turn"], "desc": "Đo phản hồi có trả lời đủ các phần bắt buộc trong yêu cầu của user hay không."},
        {"key": "coherence", "score": 0.66, "tags": ["single-turn", "multi-turn"], "desc": "Đo mạch lạc giữa các khối nội dung: text, card hiển thị và hành động đề xuất."},
        {"key": "user_effort", "score": 0.61, "tags": ["single-turn", "multi-turn"], "desc": "Đo người dùng phải bỏ thêm bao nhiêu thao tác/câu hỏi để đạt được mục tiêu."},
    ],
    "traces": [
        {"trace": "GOAL-GROUP01", "session": "sess_8841", "user": "u_3920", "topic": "Mua sắm · tìm quán ăn", "turns": 6, "turn_type": "multi", "worst_criterion": "coherence", "worst_pct": 41, "ttlt": "68.4s", "time": "31/05 19:42", "verdict": "Cần sửa"},
        {"trace": "HALL01", "session": "sess_8810", "user": "u_1182", "topic": "Mua sắm · thông tin sản phẩm", "turns": 1, "turn_type": "single", "worst_criterion": "faithfulness", "worst_pct": 38, "ttlt": "47.9s", "time": "31/05 18:05", "verdict": "Không đạt"},
        {"trace": "GOAL-CMP01", "session": "sess_8795", "user": "u_5521", "topic": "Mua sắm · giao hàng", "turns": 4, "turn_type": "multi", "worst_criterion": "completeness", "worst_pct": 44, "ttlt": "72.1s", "time": "30/05 12:18", "verdict": "Cần sửa"},
        {"trace": "CORR01", "session": "sess_8770", "user": "u_2240", "topic": "Mua sắm · quán phở", "turns": 5, "turn_type": "multi", "worst_criterion": "goal_completion", "worst_pct": 38, "ttlt": "81.6s", "time": "30/05 09:51", "verdict": "Cần sửa"},
        {"trace": "CUISINE01", "session": "sess_8744", "user": "u_7781", "topic": "Mua sắm · gợi ý ăn uống", "turns": 3, "turn_type": "multi", "worst_criterion": "completeness", "worst_pct": 41, "ttlt": "59.2s", "time": "29/05 21:03", "verdict": "Không đạt"},
        {"trace": "TIME01", "session": "sess_8720", "user": "u_4410", "topic": "Du lịch · thông tin địa điểm", "turns": 1, "turn_type": "single", "worst_criterion": "goal_completion", "worst_pct": 45, "ttlt": "44.0s", "time": "29/05 11:27", "verdict": "Không đạt"},
        {"trace": "AUTH01", "session": "sess_8702", "user": "u_9015", "topic": "Mua sắm · tìm cửa hàng", "turns": 2, "turn_type": "multi", "worst_criterion": "user_effort", "worst_pct": 53, "ttlt": "63.7s", "time": "28/05 16:44", "verdict": "Không đạt"},
        {"trace": "SENSORY01", "session": "sess_8688", "user": "u_3304", "topic": "Mua sắm · thông tin sản phẩm", "turns": 1, "turn_type": "single", "worst_criterion": "faithfulness", "worst_pct": 47, "ttlt": "31.5s", "time": "28/05 08:12", "verdict": "Không đạt"},
        {"trace": "GAP01", "session": "sess_8651", "user": "u_6620", "topic": "Mua sắm · tìm quán ăn", "turns": 4, "turn_type": "multi", "worst_criterion": "completeness", "worst_pct": 39, "ttlt": "98.7s", "time": "27/05 20:30", "verdict": "Không đạt"},
        {"trace": "CTX01", "session": "sess_8617", "user": "u_1846", "topic": "Mua sắm · đổi trả rau củ", "turns": 5, "turn_type": "multi", "worst_criterion": "context_retention", "worst_pct": 42, "ttlt": "66.3s", "time": "27/05 14:09", "verdict": "Cần sửa"},
        {"trace": "ROUTE01", "session": "sess_8590", "user": "u_2278", "topic": "Khiếu nại · giao thiếu món", "turns": 3, "turn_type": "multi", "worst_criterion": "routing_accuracy", "worst_pct": 49, "ttlt": "52.8s", "time": "26/05 18:52", "verdict": "Không đạt"},
        {"trace": "PASS01", "session": "sess_8544", "user": "u_9902", "topic": "Mua sắm · combo salad", "turns": 2, "turn_type": "multi", "worst_criterion": "relevance", "worst_pct": 82, "ttlt": "4.8s", "time": "26/05 09:15", "verdict": "Đạt"},
    ],
}


def seed(slug: str) -> None:
    with db() as conn:
        n = conn.execute(
            "UPDATE online_evals SET avg_score = 0.75 WHERE project_slug = %s AND id = %s",
            (slug, "online-greenfood-0106"),
        ).rowcount
    if n:
        for trace in DETAIL_0106["traces"]:
            upsert_run_trace("online-greenfood-0106", trace)
    print(f"  + online-greenfood-0106: {len(DETAIL_0106['traces']) if n else 0} trace logs")


if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else "greenfood-support"
    print(f"Seed online eval traces cho '{slug}'...")
    seed(slug)
    print("Xong.")
