"""Prompt tĩnh cho LLM-as-a-Judge — dùng chung offline (run_eval) + online eval.

Nguồn text: trước đây ở `services/judging/prompt_builder.py` (JUDGE_PROMPT + các đoạn
instruction inline trong hàm) và vài mảnh inline ở `eval_config.py`, `judge.py`.
Các HÀM dựng prompt (render_axis_block, build_axis_prompt, build_set_prompt, các
`_*_instruction`) vẫn ở `prompt_builder.py`; ở đây chỉ giữ TEXT chúng tham chiếu.

Các chuỗi có `{...}` là template dùng với str.format(...) tại call site.
"""
from __future__ import annotations

# Header đứng ở system message của MỌI lần chấm, nên phải TRUNG LẬP với tiêu chí.
# Bản cũ hardcode "chấm mức độ ĐÚNG và ĐỦ Ý so với đáp án chuẩn" — đúng cho trục
# accuracy nhưng lái sai mọi trục khác (giọng điệu, súc tích, phạm vi), và online
# eval còn luôn truyền expected="" nên nó còn hứa một ground truth không tồn tại.
JUDGE_PROMPT = (
    "Bạn là giám khảo chấm chất lượng câu trả lời của trợ lý AI. "
    "Chấm ĐÚNG THEO tiêu chí nêu bên dưới — không tự thêm tiêu chí nào khác, "
    "không hạ điểm vì lỗi thuộc tiêu chí khác. "
    "Nếu contexts có 'Đáp án chuẩn (ground truth)' thì dùng làm căn cứ đối chiếu; "
    "không có thì chấm theo chính tiêu chí. "
    "Viết `reasoning` bằng tiếng Việt, trích nguyên văn bằng chứng từ nội dung được "
    "chấm TRƯỚC khi chốt kết luận, rồi trả `final_score` từ 0.0 đến 1.0."
)

# Nhãn ground-truth trong contexts — dùng ở judge.py (ghép ca thật) và few_shot.py
# (ghép ví dụ hiệu chuẩn). JUDGE_PROMPT ở trên tham chiếu đúng chuỗi này.
GROUND_TRUTH_LABEL = "Đáp án chuẩn (ground truth)"

# Dòng chốt "chỉ một evaluator" — dùng ở build_axis_prompt và ở eval_config khi
# không tra được tiêu chí.
ONE_EVALUATOR_ONLY = "Chỉ chấm theo MỘT evaluator dưới đây."

# --- Đuôi hướng dẫn theo kiểu đầu ra (dùng trong prompt_builder._*_instruction) ----

CHOICE_INSTRUCTION = (
    "Trả về `choice` là ĐÚNG MỘT chữ cái trong {letters}. "
    "TUYỆT ĐỐI KHÔNG tự tính điểm số — hệ thống map chữ cái sang điểm. "
    "Viết `reasoning` TRƯỚC khi chốt choice, trích nguyên văn bằng chứng từ nội dung được chấm."
)

PASS_FAIL_INSTRUCTION = (
    "Trả về `choice` là PASS hoặc FAIL. "
    "TUYỆT ĐỐI KHÔNG tự tính điểm số — hệ thống map nhãn sang điểm. "
    "Viết `reasoning` TRƯỚC khi chốt choice, trích nguyên văn bằng chứng từ nội dung được chấm."
)
PASS_FAIL_BAND_TAIL = (
    "\nĐối chiếu RATING RUBRIC ở trên: mức {passing} → PASS; "
    "mức {failing} → FAIL."
)

NUMERIC_INSTRUCTION_NO_BAND = (
    "Trả về `final_score` từ 0.0 đến 1.0 và `reasoning` nêu rõ vì sao "
    "đạt/không đạt theo evaluator này, kèm bằng chứng trích nguyên văn."
)
NUMERIC_INSTRUCTION = (
    "Chọn MỘT mức trong RATING RUBRIC khớp nhất với bằng chứng, rồi trả "
    "`final_score` ĐÚNG BẰNG điểm của mức đó — chỉ được dùng một trong: {allowed}. "
    "KHÔNG nội suy, KHÔNG trả số nằm giữa hai mức. "
    "Viết `reasoning` TRƯỚC khi chốt điểm, nêu rõ chọn mức nào và vì sao, "
    "trích nguyên văn bằng chứng từ nội dung được chấm."
)
NUMERIC_THRESHOLD_TAIL = "\nNgưỡng đạt của evaluator này: {threshold}."

# Fallback khi rubric không có band nào (build_axis_prompt nhánh else).
AXIS_NO_RUBRIC_FALLBACK = (
    "Trả về `final_score` từ 0.0 đến 1.0 và `reasoning` ngắn gọn "
    "nêu rõ vì sao đạt/không đạt theo evaluator này."
)

# Thân prompt chấm NHIỀU trục trong một lần gọi (build_set_prompt).
SET_PROMPT_BODY = (
    '\n\nChấm theo bộ tiêu chí "{set_name}" gồm {count} evaluator dưới đây. '
    "Đánh giá theo TỪNG evaluator, nêu rõ trong `reasoning` evaluator nào đạt / "
    "không đạt kèm bằng chứng trích nguyên văn, rồi mới tổng hợp thành một "
    "`final_score` từ 0.0 đến 1.0.\n\n"
)
