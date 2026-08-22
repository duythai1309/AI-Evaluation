"""Tách file / questions từ câu trả lời của model, đóng gói response chung."""
from __future__ import annotations

import json
from typing import Optional

from .prompts import FENCE_LINE_RE, FILE_OPEN_RE, QUESTIONS_RE


def _split_file_blocks(text: str) -> tuple[list[tuple[str, str]], str]:
    """Tách các block ```file:...``` — chịu được fence ``` lồng bên trong file.

    Nội dung 1 file chạy tới dòng ``` CUỐI CÙNG trước marker ```file: kế tiếp
    (hoặc hết text) — nhờ đó file .md chứa ví dụ ```json không bị cắt cụt.
    Trả (danh sách (tên, nội dung), phần prose ngoài các block).
    """
    parts = FILE_OPEN_RE.split(text)
    prose: list[str] = [parts[0]]
    blocks: list[tuple[str, str]] = []
    for i in range(1, len(parts), 2):
        name, seg = parts[i], parts[i + 1]
        fences = list(FENCE_LINE_RE.finditer(seg))
        if fences:
            last = fences[-1]
            blocks.append((name, seg[: last.start()].strip()))
            prose.append(seg[last.end():])
        else:  # model quên fence đóng — lấy trọn phần còn lại
            blocks.append((name, seg.strip()))
    return blocks, "\n".join(p.strip() for p in prose if p.strip())


def _classify_files(blocks: list[tuple[str, str]]) -> dict[str, str]:
    """Phân loại các block file về md / rubrics / reference."""
    files: dict[str, str] = {}
    for name, body in blocks:
        low = name.lower()
        if low.endswith(".rubrics.json"):
            files["rubrics"] = body
        elif low.endswith(".reference.json") or low.endswith("references.json"):
            files["reference"] = body
        elif low.endswith(".md"):
            files["md"] = body
    return files


def _extract_questions(text: str) -> tuple[str, Optional[dict]]:
    """Tách block ```questions``` (Quick brief) — trả (text đã bỏ block, dict hoặc None).

    JSON hỏng → giữ nguyên text để người dùng vẫn đọc được câu hỏi dạng thô.
    """
    m = QUESTIONS_RE.search(text)
    if m is None:
        return text, None
    try:
        questions = json.loads(m.group(1))
    except json.JSONDecodeError:
        return text, None
    return QUESTIONS_RE.sub("", text).strip(), questions


def _strip_blocks(text: str) -> str:
    """Bỏ mọi block file/questions — dùng làm sạch câu trả lời tóm tắt."""
    body, _ = _extract_questions(text)
    _, prose = _split_file_blocks(body)
    return prose.strip()


def _package_reply(chat_id: str, full: str, provider: str, profile: "BuilderProfile") -> dict:
    """Đóng gói response chung cho cả 2 provider: tách file, questions, reply, validate JSON."""
    body, questions = _extract_questions(full)
    blocks, prose = _split_file_blocks(body)
    files = profile.classify(blocks)
    # reply = phần text ngoài các block file/questions (gọn cho khung chat)
    reply = prose.strip()
    if not reply:
        reply = (
            "Bạn chọn giúp mình vài ý bên dưới nhé 👇"
            if questions
            else "(Đã tạo file — xem panel bên phải.)"
        )

    # Validate JSON các file (nếu model trả JSON hỏng thì vẫn hiển thị, kèm cảnh báo)
    warnings = []
    for key in profile.json_keys:
        if key in files:
            try:
                json.loads(files[key])
            except json.JSONDecodeError as e:
                warnings.append(f"File {key} không phải JSON hợp lệ: {e}")

    return {
        "chat_id": chat_id,
        "provider": provider,
        "reply": reply,
        "questions": questions,
        "files": files,
        "warnings": warnings,
        "summary": None,
    }
