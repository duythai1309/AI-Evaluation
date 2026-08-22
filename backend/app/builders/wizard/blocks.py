"""Các khối văn bản ghép vào prompt: tài liệu, ngữ cảnh, bảng chỉ tiêu, mức điểm."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

from ..golden import _slug_key
from .prompts import MAX_DOC_CHARS


def _docs_block(docs: list[dict]) -> tuple[str, list[str]]:
    """Ghép tài liệu đính kèm vào prompt; trả kèm cảnh báo tài liệu bị cắt."""
    parts, warnings = [], []
    for d in docs or []:
        if not isinstance(d, dict):
            continue
        name = str(d.get("name") or "tài liệu")
        content = str(d.get("content") or "")
        if not content.strip():
            continue
        if len(content) > MAX_DOC_CHARS:
            content = content[:MAX_DOC_CHARS]
            warnings.append(
                f"{name} dài hơn {MAX_DOC_CHARS:,} ký tự — model chỉ đọc phần đầu."
            )
        parts.append(f"[Tài liệu: {name}]\n{content}")
    if not parts:
        return "", warnings
    return "===== TÀI LIỆU THAM CHIẾU =====\n" + "\n\n".join(parts) + "\n\n", warnings


def _norm_band(value: Any) -> str:
    """Ký hiệu mức điểm về dạng so khớp được: "band C" / "mức E" / " B/C " -> "C" / "E" / "B/C".

    Bỏ dấu TRƯỚC khi lọc ký tự. Lọc thẳng bằng [^A-Za-z/] thì "mức E" rụng mất chữ "ứ"
    và thành "MCE" — tiền tố "MUC" không còn khớp để cắt, và mức hợp lệ bị loại oan.
    """
    s = unicodedata.normalize("NFD", str(value or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^A-Za-z/]", "", s).upper()
    return re.sub(r"^(BAND|MUC|MUCDIEM|LEVEL)", "", s)


def _band_set(target: Optional[dict]) -> set[str]:
    """Các mức điểm thấp mà rubric của evaluator THỰC SỰ mô tả.

    Tập ĐÓNG và nhỏ (C/D/E/B/C), nên dùng làm thứ bắt model trích dẫn: kiểu lỗi nào
    không chỉ được về một mức có thật thì đó là hàng độn, loại bằng máy được.
    """
    return {
        _norm_band(m.get("band"))
        for m in (target or {}).get("failure_modes") or []
        if _norm_band(m.get("band"))
    }


def _context_block(payload: dict) -> str:
    """Phần ngữ cảnh chung gửi kèm MỌI lượt: app đang eval, chủ đề tổng, spec cả bộ."""
    lines = []
    if payload.get("app_description"):
        lines.append(f"Ứng dụng đang được đánh giá: {payload['app_description']}")
    if payload.get("root_topic"):
        lines.append(f"Chủ đề tổng: {payload['root_topic']}")
    for key in ("tone_spec", "scope_spec"):
        if payload.get(key):
            lines.append(f"{key}: {payload[key]}")
    return ("\n".join(lines) + "\n\n") if lines else ""


def _fields_block(fields: list[dict], title: str) -> str:
    lines = [title]
    for f in fields:
        star = " (BẮT BUỘC)" if f.get("required") else ""
        lines.append(f'- "{f["field"]}" ({f["type"]}){star}: {f["desc"]}')
    return "\n".join(lines) + "\n\n"


def _slot_table(slot: list[dict], meta: dict[str, dict]) -> str:
    """Bảng chỉ tiêu của lô — dòng kiểu lỗi được đánh dấu và kèm câu giải thích.

    Trước đây in mỗi `c["topic"]`, tức `name` dạng slug không dấu. Model nhận
    "tra loi ngoai pham vi" và phải tự đoán ý; nó đoán thành "câu hỏi VỀ phạm vi",
    tìm thấy trường "Đối tượng thực hiện" trong tài liệu, rồi trả về một câu nội dung
    hoàn hảo mang nhãn câu bẫy. Nhãn có dấu + câu `why` là thứ chặn đúng chỗ đó.
    """
    lines = []
    for c in slot:
        info = meta.get(_slug_key(str(c["topic"]))) or {}
        trap = info.get("axis") == "failure"
        lines.append(
            f"- {c['n']} câu · {'[CÂU BẪY] ' if trap else ''}"
            f"chủ đề \"{info.get('label') or c['topic']}\""
            f" · độ khó {c['difficulty']} · loại {c['type']}"
            + (
                f"\n    {'kiểu lỗi cần bắt' if trap else 'phạm vi phải bám'}: {info['why']}"
                if info.get("why")
                else ""
            )
        )
    return "\n".join(lines)
