"""Bước 3 — sinh chủ đề con theo hai trục (nội dung / kiểu lỗi) và tách chủ đề."""
from __future__ import annotations

import random
from typing import Any, Optional

from fastapi import HTTPException

from .. import eval_target
from ..evaluator import LLMProviderError, llm_once
from ..golden import _norm_text, target_brief
from ...prompt.wizard import SUBTOPIC_SCHEMA, TOPIC_SCHEMA  # noqa: F401 — re-export
from .blocks import _band_set, _context_block, _docs_block, _norm_band
from .prompts import SYSTEM, _model_or_422, _parse_json


def _clean_topics(items: Any, axis: str, bands: set[str], dropped: list[str]) -> list[dict]:
    out, seen = [], set()
    for it in items if isinstance(items, list) else []:
        if isinstance(it, str):
            it = {"name": it, "label": it}
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or it.get("label") or "").strip()
        if not name or name.lower() in seen:
            continue
        # Kiểu lỗi không trích được về một mức điểm CÓ THẬT của rubric thì loại thẳng.
        # Dặn trong prompt là không đủ — đã thử: `accuracy` liệt kê rõ `relevance` và
        # `faithfulness` ở out_of_scope kèm câu "TUYỆT ĐỐI không sinh câu nhắm vào các
        # thứ sau", model vẫn đẻ ra "Trả lời ngoài phạm vi" vì bị ép điền cho đủ 2 ô.
        # Ký hiệu mức là tập ĐÓNG nên kiểm được bằng máy; hàng độn không bịa nổi.
        if axis == "failure" and bands:
            band = _norm_band(it.get("band"))
            if band not in bands:
                dropped.append(f'{it.get("label") or name} (band "{it.get("band") or "—"}")')
                continue
        seen.add(name.lower())
        topic = {
            "name": name,
            "label": str(it.get("label") or name).strip(),
            "why": str(it.get("why") or "").strip(),
            "axis": axis,
        }
        if axis == "content":
            topic["source_quote"] = str(it.get("source_quote") or "").strip()
        out.append(topic)
    return out


def _unverified_content_topics(topics: list[dict], docs: list[dict]) -> list[str]:
    """Tên các content_topic KHÔNG có `source_quote` khớp chuỗi con nào trong tài liệu.

    Cùng cơ chế chống bịa với `_ungrounded_context_ids` (golden/sanitize.py) — model
    được dặn "bám sát tài liệu, đừng đề xuất mảng tài liệu không nói tới" trong prompt,
    nhưng đó chỉ là lời dặn. Ca thật: chủ đề tổng "hành chính công" + tài liệu về đăng ký
    đất đai, model vẫn tự bịa hẳn nhóm chủ đề "đăng nhập" không hề có trong tài liệu lẫn
    chủ đề tổng — chắc là trộn kiến thức nền của chính nó về cổng dịch vụ công nói chung.
    Không sửa/xoá chủ đề — chỉ đánh dấu để người dùng biết cái nào cần xem lại trước khi
    tốn công sinh cả bộ dữ liệu theo chủ đề đó.
    """
    corpus = _norm_text(
        "\n".join(str(d.get("content") or "") for d in docs or [] if isinstance(d, dict))
    )
    if not corpus:
        return []
    flagged = []
    for topic in topics:
        quote = str(topic.get("source_quote") or "").strip()
        label = topic.get("label") or topic.get("name") or "?"
        if not quote or _norm_text(quote) not in corpus:
            flagged.append(str(label))
    return flagged


def _n(payload: dict, key: str, low: int) -> int:
    raw = payload.get(key) or payload.get("count") or 8
    return max(low, min(int(raw), 15))


def _call_topics(
    config, target: Optional[dict], payload: dict, docs: str, root: str,
    n_content: int, n_failure: int, want_content: bool, want_failure: bool,
) -> tuple[list[dict], list[dict], list[str]]:
    """1 lượt gọi model cho 1 evaluator (hoặc target đã gộp) — trả (content, failure, dropped).

    `want_content`/`want_failure` quyết định trục nào THỰC SỰ cần ở lượt này — trục
    không cần vẫn phải khai trong JSON (schema cố định 2 mảng) nhưng dặn để rỗng, và
    kết quả trục đó bị bỏ dù model có lỡ điền, tránh đếm nhầm vào ngân sách trục kia.
    """
    bands = _band_set(target) if want_failure else set()
    prompt = (
        _context_block(payload)
        + docs
        + target_brief(target)
        + f'NHIỆM VỤ: đề xuất chủ đề con cho bộ dữ liệu đánh giá về "{root}".\n\n'
        + (
            f"- content_topics: {n_content} mảng NỘI DUNG cần phủ. Bám sát tài liệu tham "
            "chiếu nếu có; đừng đề xuất mảng mà tài liệu không hề nói tới — kể cả khi mảng "
            "đó nghe hợp lý với chủ đề tổng theo kiến thức chung của bạn, tài liệu KHÔNG "
            "nhắc tới thì KHÔNG được đề xuất. Nếu có tài liệu đính kèm, MỖI mảng phải kèm "
            "`source_quote` trích NGUYÊN VĂN đúng đoạn tài liệu chứng minh mảng đó có thật.\n"
            if want_content
            else "- content_topics: để mảng RỖNG — lượt này không cần trục nội dung.\n"
        )
        + (
            f"- failure_topics: TỐI ĐA {n_failure} KIỂU LỖI mà ứng dụng có thể mắc và evaluator "
            "này cần bắt được. Đây phải là các kiểu SAI cụ thể, KHÔNG phải chủ đề nội dung.\n"
            + (
                "  MỖI kiểu lỗi PHẢI lấy ra từ một mức điểm thấp CỤ THỂ của rubric ở trên — ghi "
                "đúng ký hiệu mức đó vào trường \"band\" (chỉ được dùng: "
                + ", ".join(sorted(bands))
                + "). Không mức nào mô tả kiểu lỗi bạn định đề xuất thì ĐỪNG đề xuất nó.\n"
                "  ĐỪNG ĐỘN CHO ĐỦ SỐ. Rubric chỉ mô tả một kiểu lỗi thì trả về đúng MỘT — các "
                "mức C/D/E thường là cùng một lỗi ở ba mức nặng nhẹ, không phải ba kiểu lỗi khác "
                "nhau. Độn thêm một cái nghe hợp lý nhưng thuộc trục khác là làm hỏng cả bộ.\n"
                if bands
                else "  Rubric của evaluator này không mô tả mức điểm thấp nào, nên hãy suy từ "
                "chính định nghĩa của nó; để trường \"band\" là chuỗi rỗng.\n"
            )
            if want_failure
            else "- failure_topics: để mảng RỖNG — lượt này không cần trục kiểu lỗi.\n"
        )
        + "\nTrả về ĐÚNG JSON theo schema sau, không kèm chữ nào khác:\n" + TOPIC_SCHEMA
    )
    try:
        data = _parse_json(llm_once(config, SYSTEM, prompt))
    except LLMProviderError as e:
        raise HTTPException(status_code=502, detail=f"LLM lỗi: {e}")

    dropped: list[str] = []
    content = _clean_topics(data.get("content_topics"), "content", bands, dropped) if want_content else []
    failure = _clean_topics(data.get("failure_topics"), "failure", bands, dropped) if want_failure else []
    return content, failure, dropped


def _distribute_failure_slots(targets: list[dict], n_failure: int) -> dict[str, int]:
    """Chia ô kiểu lỗi cho các evaluator đã chọn.

    MỖI evaluator được đảm bảo SÀN 1 ô, kể cả khi `n_failure` < số evaluator — trắng
    hẳn một evaluator (0 kiểu lỗi cần bắt) còn tệ hơn tổng số ô lệch vài cái so với
    ngân sách gợi ý: evaluator đó bị chọn ở Bước 1 nghĩa là người dùng CẦN nó chấm,
    im lặng bỏ qua toàn bộ trục lỗi của nó là hỏng chứ không phải tiết kiệm.

    Ô dư ra sau khi chia sàn (khi `n_failure` > số evaluator) mới random tiếp, TỪNG Ô
    một — không phải `random.choice(targets)` một lần rồi lấy hết catalog lỗi của
    đúng evaluator đó — để phần dư cũng trải đều, không dồn hết vào 1 evaluator ăn may.
    """
    counts = {t["code"]: 1 for t in targets}
    for _ in range(max(0, n_failure - len(targets))):
        counts[random.choice(targets)["code"]] += 1
    return counts


def suggest_topics(
    slug: str,
    evaluators: list[str],
    payload: dict,
    model: Optional[str] = None,
) -> dict:
    """Đề xuất chủ đề con theo HAI trục, từ chủ đề tổng + rubric của (các) evaluator.

    Hai trục là chỗ khác biệt so với việc hỏi model từ số không:
      - content_topics: mảng nội dung cần phủ (mồi từ `criteria` của evaluator)
      - failure_topics: các KIỂU LỖI cần bắt (mồi từ các mức điểm thấp của rubric)
    Bộ dữ liệu chỉ phủ nội dung mà không nhắm vào kiểu lỗi thì model nào cũng qua và
    điểm số không phân biệt được gì — đúng cảnh bộ 41 câu trước trắng 0 câu negative.

    NHIỀU evaluator (StepEvaluator.jsx chỉ cho chọn nhóm cùng khuôn item): content_topics
    xin MỘT LƯỢT theo target đã GỘP (criteria hợp từ tất cả) — chủ đề nội dung là chuyện
    của app, không riêng evaluator nào. failure_topics thì KHÔNG gộp được: `band` là tập
    ĐÓNG của TỪNG rubric, gộp band của nhiều evaluator vào một lượt gọi sẽ không biết một
    "mức C" trả về thuộc rubric nào. Nên xin RIÊNG từng evaluator — mỗi evaluator có sàn
    tối thiểu 1 ô, phần dư mới random (`_distribute_failure_slots`) — rồi gộp kết quả lại.
    """
    root = str(payload.get("root_topic") or "").strip()
    if not root:
        raise HTTPException(status_code=422, detail="Cần chủ đề tổng để đề xuất chủ đề con.")
    config = _model_or_422(slug, model)
    targets = eval_target.find_many(slug, evaluators or [])
    docs, warnings = _docs_block(payload.get("docs") or [])

    # Sàn của trục kiểu lỗi là 1, KHÔNG phải 2 — xem chú thích ở datasetPurpose.topicCounts.
    n_content, n_failure = _n(payload, "content_count", 3), _n(payload, "failure_count", 1)

    if len(targets) <= 1:
        target = targets[0] if targets else None
        content, failure, dropped = _call_topics(
            config, target, payload, docs, root, n_content, n_failure, True, True
        )
    else:
        merged = eval_target.merge(targets)
        content, _, dropped_c = _call_topics(
            config, merged, payload, docs, root, n_content, 0, True, False
        )
        slot_counts = _distribute_failure_slots(targets, n_failure)
        failure, dropped = [], list(dropped_c)
        for t in targets:
            n = slot_counts.get(t["code"], 0)
            if n <= 0:
                continue
            _, got, d = _call_topics(config, t, payload, docs, root, 0, n, False, True)
            failure += got
            dropped += d

    if dropped:
        warnings.append(
            "Đã loại " + str(len(dropped)) + " kiểu lỗi không trích được về mức điểm nào "
            "của rubric (" + "; ".join(dropped[:3]) + ") — chúng thuộc trục khác và sẽ làm "
            "nhiễu kết quả."
        )
    if not failure and any(_band_set(t) for t in targets):
        warnings.append(
            "Rubric của evaluator đã chọn không đẻ ra được kiểu lỗi nào dùng được. Bộ sẽ "
            "chỉ có câu nội dung — điểm số sẽ không phân biệt được app trung thực với app "
            "bốc phét."
        )
    unverified = _unverified_content_topics(content, payload.get("docs") or [])
    if unverified:
        shown = ", ".join(f'"{name}"' for name in unverified[:6])
        more = f" và {len(unverified) - 6} chủ đề khác" if len(unverified) > 6 else ""
        warnings.append(
            f"{len(unverified)} chủ đề nội dung không có trích dẫn khớp tài liệu bạn đã dán "
            f"({shown}{more}) — có thể model bịa/trộn kiến thức nền của nó thay vì bám tài "
            "liệu, nên bỏ chọn hoặc kiểm tra kỹ trước khi sinh dữ liệu theo chủ đề đó."
        )
    return {"content_topics": content, "failure_topics": failure, "warnings": warnings}


def suggest_subtopics(
    slug: str,
    evaluators: list[str],
    payload: dict,
    parent: dict,
    count: int = 4,
    model: Optional[str] = None,
) -> dict:
    """Tách 1 chủ đề thành các chủ đề con hẹp hơn.

    Chủ đề rộng ("chính sách bảo hành") thì model sinh 20 câu quanh vài ý dễ nhất rồi
    lặp lại — chia nhỏ trước là cách rẻ nhất để ép nó đi hết các ngóc ngách, thay vì
    sinh xong mới phát hiện trùng ý ở bước nghiệm thu.
    """
    label = str(parent.get("label") or parent.get("name") or "").strip()
    if not label:
        raise HTTPException(status_code=422, detail="Thiếu chủ đề cha để tách.")
    config = _model_or_422(slug, model)
    targets = eval_target.find_many(slug, evaluators or [])
    target = eval_target.merge(targets)
    docs, warnings = _docs_block(payload.get("docs") or [])
    axis = "failure" if parent.get("axis") == "failure" else "content"
    n = max(2, min(int(count or 4), 10))

    kind = (
        "các KIỂU LỖI CỤ THỂ hơn nằm trong kiểu lỗi đó"
        if axis == "failure"
        else "các mảng nội dung HẸP HƠN nằm trong chủ đề đó"
    )
    prompt = (
        _context_block(payload)
        + docs
        + target_brief(target)
        + f'NHIỆM VỤ: tách chủ đề "{label}" thành {n} {kind}.\n\n'
        "Mỗi chủ đề con phải hẹp hơn hẳn chủ đề cha và KHÔNG chồng lấn nhau — hai chủ "
        "đề con mà sinh ra cùng một kiểu câu hỏi thì tách làm gì. Bám tài liệu tham "
        "chiếu nếu có.\n\n"
        "Trả về ĐÚNG JSON theo schema sau, không kèm chữ nào khác:\n" + SUBTOPIC_SCHEMA
    )
    try:
        data = _parse_json(llm_once(config, SYSTEM, prompt))
    except LLMProviderError as e:
        raise HTTPException(status_code=502, detail=f"LLM lỗi: {e}")

    out, seen = [], set()
    for it in data.get("subtopics") if isinstance(data, dict) else []:
        if isinstance(it, str):
            it = {"name": it, "label": it}
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or it.get("label") or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({
            "name": name,
            "label": str(it.get("label") or name).strip(),
            "why": str(it.get("why") or "").strip(),
            "axis": axis,
            "parent": parent.get("name"),
        })
    return {"subtopics": out, "warnings": warnings}
