"""Lọc/dedup item, sửa must_contain, chuẩn hoá tags về đúng bộ nhãn kế hoạch."""
from __future__ import annotations

from typing import Any, Optional

from .dedup import _field_text, _norm_question, _norm_text, _slug_key
from .prompts import DIFFICULTIES, QTYPES


def _missing_fields(item: dict[str, Any], required: list[str]) -> list[str]:
    """Các trường bắt buộc còn thiếu. `false`/`0` vẫn tính là CÓ (expected_flagged)."""
    missing = []
    for name in required:
        value = item.get(name)
        if value is None or (isinstance(value, bool) is False and not _field_text(value)):
            missing.append(name)
    return missing


def _sanitize_items(
    raw: list[dict[str, Any]],
    seen: Optional[set[str]] = None,
    start: int = 0,
    limit: Optional[int] = None,
    required: Optional[list[str]] = None,
    key: str = "question",
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Lọc item hỏng, lọc trùng, và bỏ cụm `must_contain` không có trong đáp án.

    Cụm `must_contain` là tiêu chí chấm BẮT BUỘC. Model rất hay sinh cụm không hề
    xuất hiện trong `reference_answer` của chính nó (đo trên 1 bộ 150 câu thật:
    44 item, 29%) — nghĩa là chính đáp án chuẩn cũng trượt bài kiểm tra của nó,
    không model nào qua nổi. Bỏ cụm sai thay vì bỏ cả item: câu hỏi và đáp án
    thường vẫn dùng được, chỉ mỗi tiêu chí là sai.

    `id` đánh lại theo vị trí thật trong bộ vì model hay lặp lại g001 ở mỗi lô.
    """
    out: list[dict[str, Any]] = []
    seen = set() if seen is None else set(seen)
    required = required if required is not None else ["question", "reference_answer"]
    dropped_duplicate = dropped_invalid = fixed_must_contain = emptied = 0
    missing_counts: dict[str, int] = {}

    for item in raw:
        if not isinstance(item, dict):
            dropped_invalid += 1
            continue
        missing = _missing_fields(item, required)
        if missing:
            dropped_invalid += 1
            for name in missing:
                missing_counts[name] = missing_counts.get(name, 0) + 1
            continue
        dedup_key = _norm_question(_field_text(item.get(key)))
        if not dedup_key or dedup_key in seen:  # trùng lô trước HOẶC trùng trong lô này
            dropped_duplicate += 1
            continue
        seen.add(dedup_key)

        answer = item.get("reference_answer")
        phrases = item.get("must_contain")
        # must_contain là tiêu chí neo vào đáp án chuẩn — evaluator không có
        # reference_answer thì cụm nào cũng "không có trong đáp án", bỏ hết là sai.
        if isinstance(phrases, list) and isinstance(answer, str) and answer.strip():
            norm_answer = _norm_text(answer)
            kept = [
                p for p in phrases
                if isinstance(p, str) and p.strip() and _norm_text(p) in norm_answer
            ]
            fixed_must_contain += len(phrases) - len(kept)
            if phrases and not kept:
                emptied += 1
            item = {**item, "must_contain": kept}

        out.append({**item, "id": f"g{start + len(out) + 1:03d}"})
        if limit is not None and len(out) >= limit:
            break

    return out, {
        "dropped_duplicate": dropped_duplicate,
        "dropped_invalid": dropped_invalid,
        "fixed_must_contain": fixed_must_contain,
        "emptied_must_contain": emptied,
        # Trường nào bị thiếu, đếm theo tên — "loại 18 item" không cho biết phải sửa
        # gì, còn "18 item thiếu contexts" thì nói thẳng model đang bỏ qua trường nào.
        "missing_fields": missing_counts,
    }


def _ungrounded_context_ids(items: list[dict[str, Any]], docs: list[dict]) -> list[str]:
    """id các item có `contexts` KHÔNG khớp chuỗi con nào trong tài liệu nguồn thật.

    `contexts` phải là đoạn NGUYÊN VĂN trích từ tài liệu (VAR_FIELDS["context"] trong
    eval_target/fields.py) — prompt đã yêu cầu trích nguyên văn, nhưng đó chỉ là lời
    dặn, model vẫn có thể diễn giải/bịa dù đã có tài liệu thật. Không sửa/xoá item —
    chỉ đánh dấu để người duyệt ở bước "Sinh & duyệt đầu vào" biết mục nào cần xem lại,
    cùng tinh thần với `fixed_must_contain` ở `_sanitize_items` nhưng không thể tự sửa
    (must_contain chỉ cần bỏ cụm sai, còn thiếu context đúng thì không có gì để điền
    thay).
    """
    corpus = _norm_text(
        "\n".join(str(d.get("content") or "") for d in docs or [] if isinstance(d, dict))
    )
    if not corpus:
        return []
    flagged = []
    for item in items:
        ctxs = item.get("contexts")
        if not isinstance(ctxs, list) or not ctxs:
            continue
        if any(
            isinstance(c, str) and c.strip() and _norm_text(c) not in corpus
            for c in ctxs
        ):
            flagged.append(str(item.get("id") or ""))
    return flagged


def _canonize_tags(raw: list[dict], slot: Optional[list[dict]], spec: Optional[dict]) -> list[dict]:
    """Đưa tags của lô mới về đúng bộ nhãn trong kế hoạch.

    Model viết "Ẩm thực" / "am_thuc" / "Easy" là chuyện thường. Không nắn lại thì
    item rơi vào ô "ngoài kế hoạch", vòng sinh bù lại đòi đúng ô đó và bộ phình mãi
    không xong.

    - topic: khớp được (bỏ dấu) thì lấy đúng nhãn trong kế hoạch. Lô CHỈ CÓ 1 chủ đề
      thì gán thẳng chủ đề đó kể cả model ghi nhãn lạ — prompt đã nói rõ lô này viết
      về cái gì, sai nhãn gần như luôn là sai chữ chứ không sai nội dung.
    - difficulty/type: lô CHỈ CÓ 1 Ô (1 chủ đề × 1 độ khó × 1 loại — trường hợp của
      MỌI ô bẫy, vì mỗi ô bẫy luôn đúng 1 câu) thì ép thẳng luôn, cùng lý do với topic:
      chỉ một khả năng nên không có gì để "đoán bừa". Model ghi difficulty lệch (vd
      hạn "easy" nhưng viết "medium") thì `deficit_cells` không bao giờ thấy ô đã đủ,
      cứ đòi lại đúng lô đó mãi trong khi các ô bẫy khác — đứng SAU trong danh sách —
      không bao giờ tới lượt được yêu cầu, tới khi cạn ngân sách của cả bộ.
      Lô nhiều ô (nhiều độ khó/loại cho cùng 1 chủ đề) thì tin nhãn model viết NẾU nó
      hợp lệ; viết sai/thiếu hẳn `tags` (model bỏ trắng cả trường — gặp thật khi item
      có `tags` không nằm trong danh sách trường bắt buộc) thì đoán theo THỨ TỰ đã xin
      trong bảng chỉ tiêu — dòng 1-3 của slot là easy, 4-6 là medium... Đoán sai còn hơn
      để trống: để trống thì `deficit_cells` không bao giờ thấy ô này đủ, cứ đòi lại
      đúng chủ đề đó mãi trong khi ngân sách cả bộ (tính trên TỔNG số câu đã có, không
      phân biệt câu có tag hợp lệ hay không) bị các câu thiếu tag này ngốn hết trước khi
      tới lượt các chủ đề/ô bẫy đứng sau — bộ 31 câu ra toàn một chủ đề chính là do đây.
    """
    if not spec:
        return raw
    topics_by_key = {_slug_key(t["name"]): t["name"] for t in spec["topics"]}
    only_topic = None
    only_cell = None
    # Mở rộng slot thành 1 dòng (difficulty, type) cho MỖI câu sẽ xin, đúng thứ tự đã
    # ghi trong bảng chỉ tiêu — phao cứu vị trí khi mục thứ i không mang tags hợp lệ.
    expected_by_pos: list[tuple[str, str]] = []
    if slot:
        slot_topics = {c["topic"] for c in slot}
        only_topic = next(iter(slot_topics)) if len(slot_topics) == 1 else None
        if len(slot) == 1:
            only_cell = slot[0]
        for c in slot:
            expected_by_pos.extend([(c["difficulty"], c["type"])] * int(c.get("n") or 0))

    out = []
    for i, item in enumerate(raw):
        tags = dict(item.get("tags")) if isinstance(item.get("tags"), dict) else {}
        # Lô chỉ có 1 chủ đề thì chủ đề là CHẮC CHẮN — ưu tiên `only_topic` TRƯỚC, không
        # thử khớp nhãn model ghi. Bản trước khớp trước, chỉ rơi về `only_topic` khi
        # không khớp được gì — nhưng tên ô bẫy giờ là tích chéo (dùng chung hậu tố
        # "__kieu-loi" giữa các mảng nội dung), model lẫn giữa hai ô rất dễ TRÙNG NHÃN
        # của một ô khác có thật trong kế hoạch (không phải lỗi chính tả), nên bản trước
        # âm thầm nhận nhãn model tự nhận thay vì nhãn đúng của chính lô này.
        topic = only_topic or topics_by_key.get(_slug_key(str(tags.get("topic") or "")))
        tags["topic"] = topic or tags.get("topic") or ""
        if only_cell:
            tags["difficulty"] = only_cell["difficulty"]
            tags["type"] = only_cell["type"]
        else:
            fallback = expected_by_pos[i] if i < len(expected_by_pos) else (None, None)
            for key, allowed, guess in (
                ("difficulty", DIFFICULTIES, fallback[0]),
                ("type", QTYPES, fallback[1]),
            ):
                value = str(tags.get(key) or "").strip().lower().replace(" ", "_").replace("-", "_")
                tags[key] = value if value in allowed else (guess or tags.get(key) or "")
        out.append({**item, "tags": tags})
    return out
