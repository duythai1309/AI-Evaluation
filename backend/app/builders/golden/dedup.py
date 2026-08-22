"""Chuẩn hoá text + phát hiện câu gần trùng cho golden dataset."""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

from .prompts import NEAR_DUP_RATIO

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_SPACE_RE = re.compile(r"\s+")


def _norm_question(question: str) -> str:
    """Khoá dedup của 1 câu hỏi.

    Giữ NGUYÊN dấu tiếng Việt (bỏ dấu thì "bào hành"/"bảo hành" thành một, sai),
    chỉ chuẩn hoá unicode + thường hoá + bỏ dấu câu + gộp khoảng trắng. Bắt được
    "Bảo hành bao lâu?" ≡ "bảo hành bao lâu" — mức trùng hay gặp nhất giữa các lô.
    """
    text = unicodedata.normalize("NFC", question or "").casefold()
    return _SPACE_RE.sub(" ", _PUNCT_RE.sub(" ", text)).strip()


def _norm_text(text: str) -> str:
    """Chuẩn hoá để so KHỚP CHUỖI CON — KHÔNG bỏ dấu câu.

    Khác `_norm_question` (dùng làm khoá dedup): ở đây bỏ dấu câu sẽ phá số liệu,
    "5-7 ngày" thành "5 7 ngày" rồi không khớp với đáp án nữa.
    """
    return unicodedata.normalize("NFC", text or "").casefold()


def _slug_key(text: str) -> str:
    """Khoá so khớp NHÃN (topic) — bỏ dấu, bỏ ký tự lạ.

    Ngược với `_norm_question`: ở đây BỎ dấu là đúng, vì cùng một chủ đề model lúc
    ghi "ẩm thực", lúc ghi "am thuc", lúc "Ẩm Thực". Không gộp lại thì mọi item đều
    rơi vào ô "chủ đề lạ" và hệ thống sinh bù mãi không dừng.
    """
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", text or "")
        if not unicodedata.combining(c)
    )
    return _SPACE_RE.sub(" ", _PUNCT_RE.sub(" ", stripped.replace("đ", "d").replace("Đ", "D")).casefold()).strip()


def _field_text(value: Any) -> str:
    """Nội dung 1 trường dưới dạng chuỗi để so trùng — rỗng nghĩa là thiếu.

    `conversation` là list các lượt chat nên phải gộp lại; nếu không thì bộ dữ liệu
    cho inference-memory coi như không có trường nào để chống trùng.
    """
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = []
        for turn in value:
            if isinstance(turn, dict):
                parts.append(str(turn.get("content") or turn.get("name") or ""))
            else:
                parts.append(str(turn))
        return " ".join(p for p in parts if p).strip()
    if isinstance(value, bool):
        return str(value)
    return "" if value is None else str(value).strip()


# Từ nối/từ để hỏi — bỏ đi thì phần còn lại mới là "ý" của câu hỏi
_STOPWORDS = {
    "la", "gi", "cua", "co", "o", "tai", "va", "cac", "nhung", "cho", "mot", "khi",
    "nao", "ai", "bao", "nhieu", "the", "sao", "duoc", "voi", "ve", "den", "tu",
    "trong", "ra", "nen", "thi", "ma", "nay", "do", "se", "da", "bi", "hay", "hoac",
    "can", "phai", "nhu", "toi", "ban", "minh", "khong", "de", "lam", "theo", "boi",
}


def _content_tokens(question: str) -> set[str]:
    """Các từ mang nghĩa của câu hỏi (bỏ dấu để "bảo hành"/"bao hanh" là một)."""
    return {w for w in _slug_key(question).split() if w and w not in _STOPWORDS}


def _near_duplicates(items: list[dict], limit: int = 20) -> list[dict]:
    """Các cặp câu hỏi gần trùng — CHỈ để báo cho người dùng rà, không tự xoá.

    Cân trọng số từ theo ĐỘ HIẾM trong chính bộ này (idf), không đếm từ đều nhau.
    Lý do: đếm đều thì khung câu lấn át từ mang nghĩa —
        "Điểm du lịch nổi tiếng nhất ở Paris là gì?"
        "Điểm du lịch nổi tiếng nhất ở Barcelona là gì?"
    trùng 6/7 từ nên bị chấm 0.86, trong khi đây là hai câu hoàn toàn khác nhau và
    toàn bộ khác biệt nằm ở đúng một từ. Tiếng Việt đơn âm nên khung câu chiếm rất
    nhiều token, lỗi này càng nặng.

    Với idf: `điểm/du/lịch/nổi/tiếng` xuất hiện ở gần hết bộ nên trọng số ≈ 0, còn
    `paris`/`barcelona` chỉ có ở vài câu nên trọng số cao — cặp trên rớt xuống thấp.

    GIỚI HẠN đã biết, cố ý chấp nhận: đây là so KHỚP CHỮ, không hiểu nghĩa. Cặp
    "…có gì đặc biệt?" / "Điểm độc đáo của… là gì?" nói cùng một ý nhưng hai từ phân
    biệt lại là từ hiếm nên bị chấm trọng số cao và cặp đó bị bỏ sót. Muốn bắt được
    thì phải dùng embedding. Ưu tiên ở đây là ĐỘ CHÍNH XÁC: báo nhầm 20 cặp vô nghĩa
    làm người dùng mất niềm tin vào cả phần nghiệm thu và bỏ qua luôn cảnh báo thật,
    còn bỏ sót vài cặp thì đã có dedup khoá chính xác đỡ phần trùng hoàn toàn.
    """
    docs = [(it, _content_tokens(_field_text(it.get("question") or it.get("task")))) for it in items]
    docs = [(it, toks) for it, toks in docs if len(toks) >= 3]
    total = len(docs)
    if total < 2:
        return []

    freq: dict[str, int] = {}
    for _, toks in docs:
        for tok in toks:
            freq[tok] = freq.get(tok, 0) + 1
    # log(N/df): từ có mặt ở MỌI câu -> 0 (khung câu bị triệt tiêu hẳn);
    # từ chỉ có ở 1 câu -> log(N) (tên riêng, số liệu, thuật ngữ giữ trọn trọng số)
    weight = {tok: math.log(total / df) for tok, df in freq.items()}

    pairs: list[dict] = []
    for i, (a, ta) in enumerate(docs):
        wa = sum(weight[t] for t in ta)
        if wa <= 0:  # cả câu chỉ gồm từ ai cũng dùng — không đủ căn cứ để so
            continue
        for b, tb in docs[i + 1:]:
            wb = sum(weight[t] for t in tb)
            if wb <= 0:
                continue
            shared = sum(weight[t] for t in ta & tb)
            score = shared / min(wa, wb)
            if score >= NEAR_DUP_RATIO:
                pairs.append({
                    "a": _field_text(a.get("question") or a.get("task")),
                    "b": _field_text(b.get("question") or b.get("task")),
                    "score": round(score, 2),
                })
                if len(pairs) >= limit:
                    return pairs
    return pairs
