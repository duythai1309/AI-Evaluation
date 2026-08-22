"""Chia trường item theo pha sinh (input / output) + metadata chủ đề, câu bẫy."""
from __future__ import annotations

from typing import Optional

from ...prompt.wizard import (  # noqa: F401 — re-export
    INPUT_VOICE_RULE,
    TRAP_INPUT_RULE,
    TYPE_GLOSSARY,
)
from .. import eval_target
from ..golden import _slug_key


def _input_fields(target: Optional[dict]) -> list[dict]:
    """Trường thuộc pha SINH INPUT: đầu vào gửi cho app + ngữ cảnh/nhãn đi kèm nó.

    Tách khỏi pha output là cố ý: sinh 20 câu hỏi là việc nhẹ và model làm đa dạng
    hơn hẳn khi không phải đồng thời nghĩ đáp án; và người dùng duyệt được danh sách
    câu hỏi TRƯỚC khi đốt tiền viết đáp án cho những câu sẽ bị xoá.

    `expected_flagged`/`success_criteria`/`expected_tools`/`key_points` nằm ở ĐÂY
    chứ không phải pha output: đây là NHÃN đúng/kỳ vọng do người thiết kế test case
    quyết định TRƯỚC khi biết app trả lời gì (giống `tags`/`must_pass`), không phải
    thứ suy ra từ câu trả lời của app. Bước Sinh output (gọi connector) chỉ hợp với
    field kiểu văn bản tự do — nhét câu trả lời của app vào một field kiểu
    boolean/list là sai hình dạng dữ liệu, nên các field này không được để lọt sang
    `_output_fields`.

    `reference_answer` cũng ở pha INPUT vì cùng lý do: đây là ĐÁP ÁN CHUẨN model của
    Eval Platform tự viết dựa trên câu hỏi/tài liệu — phải độc lập với app khách hàng.
    Để nó lọt sang pha output thì `connector_outputs.py` sẽ ghi đè bằng câu trả lời
    SỐNG của app khách hàng vào đúng field này — thành ra tự chấm app so với chính nó.
    Người dùng vẫn sửa tay được ở bảng duyệt nếu AI viết chưa đúng ý.
    """
    names = {
        "question", "task", "conversation", "contexts", "scope_spec", "tone_spec",
        "expected_flagged", "success_criteria", "expected_tools", "key_points",
        "reference_answer",
    }
    fields = eval_target.field_specs(target)
    return [f for f in fields if f["field"] in names]


def _output_fields(target: Optional[dict]) -> list[dict]:
    """Trường thuộc pha SINH OUTPUT: câu trả lời thật (gọi connector) và các nhãn ground-truth."""
    inputs = {f["field"] for f in _input_fields(target)}
    base = {"id", "tags", "must_pass"}
    return [f for f in eval_target.field_specs(target) if f["field"] not in inputs | base]


# Dấu vết XUẤT XỨ, không phải dữ liệu evaluator đọc — nên đứng ngoài `item_fields()` để
# không lọt vào `required_fields()`. Có nó thì việc "đáp án này có căn cứ trong tài liệu
# không" kiểm được BẰNG MÁY, không tốn thêm lượt LLM nào; thiếu nó thì người duyệt phải
# mở tài liệu đi dò từng mục, và thực tế là sẽ không ai dò.
SOURCE_QUOTE = {
    "field": "source_quote",
    "type": "string",
    "desc": (
        "Trích NGUYÊN VĂN đoạn trong tài liệu tham chiếu làm căn cứ cho đáp án — chép "
        "đúng từng chữ, KHÔNG diễn đạt lại, KHÔNG rút gọn. Không tìm được căn cứ trong "
        "tài liệu thì để chuỗi rỗng; bịa một câu trích dẫn là lỗi nặng hơn để trống."
    ),
}


def _topic_meta(payload: dict) -> dict[str, dict]:
    """Chủ đề đang chọn, tra được theo khoá slug — vì `slot` chỉ mang mỗi tên chủ đề.

    Khoá bằng `_slug_key` cho khớp đúng cách `_canonize_tags` so nhãn, nếu không thì
    "Bịa số liệu" và "bia so lieu" thành hai chủ đề khác nhau.
    """
    out: dict[str, dict] = {}
    for t in payload.get("topics") or []:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or t.get("label") or "").strip()
        if not name:
            continue
        out[_slug_key(name)] = {
            "label": str(t.get("label") or name).strip(),
            "why": str(t.get("why") or "").strip(),
            "axis": "failure" if t.get("axis") == "failure" else "content",
        }
    return out


def _is_trap(topic: str, meta: dict[str, dict]) -> bool:
    return (meta.get(_slug_key(topic)) or {}).get("axis") == "failure"
