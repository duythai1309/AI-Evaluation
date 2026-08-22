"""Đoạn mô tả evaluator chèn vào prompt sinh dữ liệu — dùng chung Data Builder wizard."""
from __future__ import annotations

from typing import Optional


def target_brief(target: Optional[dict]) -> str:
    """Phần system prompt riêng cho evaluator đã chọn — schema item + chiều + kiểu lỗi.

    Không có evaluator thì trả chuỗi rỗng và Data Builder chạy như cũ (schema mặc
    định so đáp án chuẩn). Có evaluator thì phần này ĐÈ LÊN template mặc định: bộ
    dữ liệu phải mang đúng trường mà evaluator đó đòi, nếu không eval không chạy.
    """
    if not target:
        return ""
    lines = [
        "===== BỘ DỮ LIỆU NÀY DÙNG CHO EVALUATOR =====",
        f'Tên: "{target["name"]}" (kind={target["kind"]}'
        + (f", ngưỡng đạt {target['threshold']}" if target.get("threshold") is not None else "")
        + ")",
        "",
        "CẤU TRÚC ITEM — thay thế TEMPLATE mặc định, mỗi item PHẢI có đúng các trường sau:",
    ]
    for f in target["item_fields"]:
        lines.append(f'- "{f["field"]}" ({f["type"]}): {f["desc"]}')

    if target.get("runtime_variables"):
        lines += [
            "",
            "KHÔNG sinh các trường sau — chúng do app tạo ra lúc chạy eval, sinh sẵn là "
            "tự chấm bài của chính mình: " + ", ".join(target["runtime_variables"]) + ".",
        ]

    if target.get("criteria"):
        lines += ["", "CÁC CHIỀU evaluator sẽ chấm — bộ dữ liệu phải phủ hết:"]
        lines += [f'- {c["id"]}: {c["description"]}' for c in target["criteria"]]
    if target.get("criteria_note"):
        lines.append(str(target["criteria_note"]))

    if target.get("failure_modes"):
        lines += [
            "",
            "CÁC KIỂU LỖI CẦN BẮT (lấy từ các mức điểm thấp của rubric). Bộ dữ liệu chỉ "
            "toàn câu dễ thì model nào cũng qua và điểm số không nói lên gì — phải có "
            "câu đủ khó để lộ đúng những lỗi này:",
        ]
        lines += [f'- mức {m["band"]}: {m["description"]}' for m in target["failure_modes"]]

    if target.get("out_of_scope"):
        lines += [
            "",
            "NGOÀI PHẠM VI — TUYỆT ĐỐI không sinh câu nhắm vào các thứ sau, chúng thuộc "
            "trục khác và sẽ làm nhiễu kết quả:",
        ]
        lines += [f"- {x}" for x in target["out_of_scope"]]

    return "\n".join(lines) + "\n\n"
