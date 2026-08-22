"""Hằng số phân bố cho Data Builder (golden dataset).

Text prompt (DATASET_TEMPLATE/SYSTEM_BRIEF/SYSTEM_TAIL/SUMMARY_PROMPT) đã chuyển sang
`app/prompt/golden_builder.py` (kho prompt tập trung) và được re-import ở đây để giữ
nguyên API cũ `.prompts`. File này chỉ còn giữ các hằng CONFIG (số lô, phân bố…).
"""
from __future__ import annotations

from ...prompt.golden_builder import (  # noqa: F401 — re-export giữ tương thích
    DATASET_TEMPLATE,
    SUMMARY_PROMPT,
    SYSTEM_BRIEF,
    SYSTEM_TAIL,
)

# Số item xin mỗi lượt gọi LLM. Đo thật trên google/gemini-3.5-flash-lite:
# xin 25 hoặc 50 thì model trả đủ; xin 100 thì KHÔNG trả file nào; xin 200 chỉ
# trả 4-5 item. Trần token không liên quan (model cho 65k token output, 200 item
# chỉ ~36k) — thuần là model không chịu làm ở N lớn. Nên chia lô nhỏ rồi cộng dồn.
BATCH_SIZE = 25

# Lô liên tiếp không thêm được item mới nào thì dừng, khỏi đốt tiền vô ích
MAX_EMPTY_ROUNDS = 2

# Số câu hỏi cũ nhắc lại trong prompt để model tự tránh trùng. Không cần gửi hết:
# dedup thật nằm ở code bên dưới, đây chỉ để giảm lãng phí.
AVOID_SAMPLE = 60

# --- Khung phân bố của cả bộ ------------------------------------------------
# Phân bố KHÔNG được giao cho model tự nhớ qua nhiều lô: đo thật trên 1 bộ 120 câu,
# brief ghi 50/30/20 easy/medium/hard + có negative + có multi_hop, bộ ra 30% medium
# 70% hard, 100% single_hop, 0 negative. Nên code chia ô (topic × độ khó × loại) rồi
# giao từng ô cho model; model chỉ phải làm đúng một việc nhỏ và cụ thể mỗi lượt.
DIFFICULTIES = ("easy", "medium", "hard")
QTYPES = ("single_hop", "multi_hop", "negative")
DEFAULT_DIFFICULTY_MIX = {"easy": 50, "medium": 30, "hard": 20}
DEFAULT_TYPE_MIX = {"single_hop": 70, "multi_hop": 20, "negative": 10}
DEFAULT_MUST_PASS = 60
# 20 đủ khi mỗi topic độc lập; giờ câu bẫy là TÍCH CHÉO (mảng nội dung × kiểu lỗi) nên
# trần phải rộng hơn — 8 mảng nội dung × 5 kiểu lỗi đã là 40 ô bẫy, cộng 8 ô nội dung.
MAX_TOPICS = 80
MAX_CELLS_PER_BATCH = 6  # số dòng chỉ tiêu tối đa giao cho model trong 1 lượt

# Ngưỡng BÁO (không phải ngưỡng xoá) cặp câu gần trùng. Điểm là tỉ lệ trọng số idf
# dùng chung trên tổng trọng số của câu ngắn hơn — xem `_near_duplicates`.
# Cố ý không tự xoá: đây là gợi ý để người dùng rà, không phải phán quyết.
NEAR_DUP_RATIO = 0.8
