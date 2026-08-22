"""Lập bản thiết kế riêng cho từng input trước khi yêu cầu model viết cả lô.

Coverage slot vẫn là nguồn sự thật. Model chỉ được bổ sung tình huống và các chi tiết
làm từng item khác nhau; topic/difficulty/type luôn lấy lại từ slot phía server.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import HTTPException

from ..evaluator import LLMProviderError, llm_once
from ..golden import target_brief
from .blocks import _context_block
from .prompts import SYSTEM, _parse_json


# Xoay vòng bằng code thay vì chỉ dặn model "hãy đa dạng". Các biến thể cố ý không
# thay đổi nội dung cần kiểm tra; chúng chỉ đổi hình dạng thông tin và giọng người hỏi.
_VARIATIONS: tuple[dict[str, str], ...] = (
    {
        "voice": "cụt và trực tiếp",
        "information_shape": "chỉ nêu thông tin tối thiểu cần thiết",
    },
    {
        "voice": "kể hoàn cảnh trước rồi mới hỏi",
        "information_shape": "có một chi tiết định danh hoặc mốc thời gian cụ thể",
    },
    {
        "voice": "đời thường, hơi sốt ruột",
        "information_shape": "thiếu một chi tiết không thiết yếu như mã hồ sơ hoặc ngày",
    },
    {
        "voice": "trung tính và rõ ý",
        "information_shape": "dùng cách gọi phổ thông thay cho thuật ngữ chính thức",
    },
    {
        "voice": "hơi do dự vì không chắc mình hiểu đúng",
        "information_shape": "nhắc lại một điều đã biết rồi hỏi đúng phần còn thiếu",
    },
    {
        "voice": "lịch sự nhưng không hành chính",
        "information_shape": "đưa ra một ràng buộc thực tế ảnh hưởng tới câu hỏi",
    },
    {
        "voice": "ngắn, không lời chào",
        "information_shape": "dùng đại từ hoặc tham chiếu tự nhiên thay vì lặp đủ tên đối tượng",
    },
    {
        "voice": "dài hơn bình thường vì phải giải thích tình huống",
        "information_shape": "gồm hai dữ kiện có quan hệ và chỉ hỏi một kết luận cụ thể",
    },
)


def _brief_seeds(
    slot: list[dict],
    meta: dict[str, dict],
    limit: int,
    start: int = 0,
) -> list[dict[str, Any]]:
    """Mở rộng bảng quota thành một seed/1 item, đúng thứ tự dùng để canonize tags."""
    seeds: list[dict[str, Any]] = []
    for cell in slot:
        topic = str(cell.get("topic") or "").strip()
        info = meta.get(topic) or {}
        # `meta` thường được khóa bằng `_slug_key`; caller truyền thêm lookup đã resolve
        # khi có. Fallback vẫn giữ topic gốc để brief không bao giờ làm mất coverage.
        for _ in range(max(0, int(cell.get("n") or 0))):
            if len(seeds) >= limit:
                return seeds
            variation = _VARIATIONS[(start + len(seeds)) % len(_VARIATIONS)]
            seeds.append(
                {
                    "ordinal": len(seeds) + 1,
                    "topic": topic,
                    "topic_label": str(info.get("label") or topic),
                    "topic_reason": str(info.get("why") or ""),
                    "axis": "failure" if info.get("axis") == "failure" else "content",
                    "difficulty": str(cell.get("difficulty") or ""),
                    "type": str(cell.get("type") or ""),
                    "variation": dict(variation),
                    "scenario": "",
                    "user_intent": "",
                    "information_to_include": [],
                    "information_to_omit": [],
                }
            )
    return seeds


def _merge_planned_briefs(seeds: list[dict], raw: Any) -> list[dict]:
    """Chỉ nhận phần sáng tạo của planner; mọi trường coverage lấy từ seed server."""
    rows = raw.get("briefs") if isinstance(raw, dict) else raw
    by_ordinal: dict[int, dict] = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        ordinal = row.get("ordinal")
        if isinstance(ordinal, int) and not isinstance(ordinal, bool) and ordinal > 0:
            by_ordinal.setdefault(ordinal, row)

    out: list[dict] = []
    for seed in seeds:
        row = by_ordinal.get(seed["ordinal"], {})
        include = row.get("information_to_include")
        omit = row.get("information_to_omit")
        out.append(
            {
                **seed,
                "scenario": str(row.get("scenario") or "").strip(),
                "user_intent": str(row.get("user_intent") or "").strip(),
                "information_to_include": [
                    str(value).strip()
                    for value in (include if isinstance(include, list) else [])
                    if str(value).strip()
                ][:4],
                "information_to_omit": [
                    str(value).strip()
                    for value in (omit if isinstance(omit, list) else [])
                    if str(value).strip()
                ][:4],
            }
        )
    return out


def plan_input_briefs(
    config,
    target: Optional[dict],
    payload: dict,
    docs: str,
    slot: list[dict],
    meta: dict[str, dict],
    ask: int,
) -> tuple[list[dict], list[str]]:
    """Lập brief bằng LLM; lỗi planner thì trả seed deterministic để giữ luồng cũ."""
    # Resolve metadata một lần theo cùng phép chuẩn hóa caller đã dùng. Caller gắn
    # `_resolved_meta` vào payload nội bộ để module này không phụ thuộc ngược vào fields.
    resolved_meta = payload.get("_resolved_topic_meta")
    seeds = _brief_seeds(
        slot,
        resolved_meta if isinstance(resolved_meta, dict) else meta,
        ask,
        start=int(payload.get("have") or 0),
    )
    if not seeds:
        return [], []

    controlled = [
        {
            "ordinal": seed["ordinal"],
            "topic": seed["topic"],
            "topic_label": seed["topic_label"],
            "topic_reason": seed["topic_reason"],
            "axis": seed["axis"],
            "difficulty": seed["difficulty"],
            "type": seed["type"],
            "variation": seed["variation"],
        }
        for seed in seeds
    ]
    prompt = (
        _context_block(payload)
        + docs
        + target_brief(target)
        + "NHIỆM VỤ NỘI BỘ: lập bản thiết kế RIÊNG cho từng input dưới đây trước khi "
        "một model khác viết câu cuối cùng. KHÔNG viết câu hỏi hoàn chỉnh ở bước này.\n\n"
        "Các trường topic/axis/difficulty/type/variation do hệ thống khóa cứng. Không "
        "đổi chúng. Với mỗi ordinal, hãy bổ sung:\n"
        "- scenario: hoàn cảnh cụ thể và khác hẳn các item còn lại;\n"
        "- user_intent: đúng một điều người dùng muốn biết hoặc muốn làm;\n"
        "- information_to_include: 0-4 dữ kiện nên xuất hiện;\n"
        "- information_to_omit: 0-4 thứ không được nói thẳng để tránh lộ bẫy/evaluator.\n\n"
        "Độ khó phải đến từ suy luận, thiếu thông tin hoặc ranh giới phạm vi — không đến "
        "từ câu chữ rối rắm giả tạo. Với axis=failure, scenario phải kích hoạt đúng kiểu "
        "lỗi ở topic_reason nhưng không được nhắc tên lỗi, evaluator, test hay benchmark.\n\n"
        "DANH SÁCH ITEM HỆ THỐNG ĐÃ KHÓA:\n"
        + json.dumps(controlled, ensure_ascii=False, indent=2)
        + "\n\nTrả về đúng JSON dạng:\n"
        '{"briefs":[{"ordinal":1,"scenario":"...","user_intent":"...",'
        '"information_to_include":["..."],"information_to_omit":["..."]}]}\n'
        f"Phải có đúng {len(seeds)} brief, mỗi ordinal từ 1 đến {len(seeds)} xuất hiện một lần."
    )
    try:
        planned = _parse_json(llm_once(config, SYSTEM, prompt))
        briefs = _merge_planned_briefs(seeds, planned)
        filled = sum(bool(row["scenario"] and row["user_intent"]) for row in briefs)
        if filled != len(seeds):
            return briefs, [
                f"Planner chỉ lập đủ {filled}/{len(seeds)} brief; các mục thiếu vẫn dùng "
                "quota và biến thể deterministic để không chặn lượt sinh."
            ]
        return briefs, []
    except (LLMProviderError, HTTPException, ValueError, TypeError) as exc:
        detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
        return seeds, [
            "Không lập được brief chi tiết; đã tự rơi về biến thể deterministic và vẫn "
            f"sinh theo coverage cũ. Chi tiết: {detail}"
        ]


def briefs_block(briefs: list[dict]) -> str:
    """Khối data đưa vào prompt viết input; không cho model trả các field nội bộ."""
    return (
        "BẢN THIẾT KẾ RIÊNG CHO TỪNG ITEM — viết đúng một item theo mỗi ordinal, đúng "
        "thứ tự. Đây là dữ liệu mô tả, không phải nội dung được phép chép nguyên văn. "
        "Không trả các field scenario/user_intent/variation ra dataset.\n"
        + json.dumps(briefs, ensure_ascii=False, indent=2)
        + "\n\n"
    )
