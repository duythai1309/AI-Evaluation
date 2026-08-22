"""Kế hoạch bộ dữ liệu — chia ô (topic × độ khó × loại) rồi giao từng ô cho model."""
from __future__ import annotations

from typing import Any, Optional

from .dedup import _slug_key
from .prompts import (
    BATCH_SIZE,
    DEFAULT_DIFFICULTY_MIX,
    DEFAULT_MUST_PASS,
    DEFAULT_TYPE_MIX,
    DIFFICULTIES,
    MAX_CELLS_PER_BATCH,
    MAX_TOPICS,
    QTYPES,
)


def _largest_remainder(weights: dict, total: int) -> dict:
    """Chia `total` theo tỉ trọng; phần dư về các ô có phần lẻ lớn nhất.

    Làm tròn từng ô độc lập (round/int) là cách nhanh nhất để tổng lệch khỏi
    `total` — 120 câu chia 6 chủ đề × 9 ô ra 114 hoặc 126. Phương pháp phần dư
    lớn nhất đảm bảo tổng LUÔN đúng bằng `total`.
    """
    keys = list(weights)
    order = {k: i for i, k in enumerate(keys)}
    pool = sum(max(0.0, float(weights[k])) for k in keys)
    if total <= 0 or pool <= 0:
        return {k: 0 for k in keys}
    exact = {k: max(0.0, float(weights[k])) / pool * total for k in keys}
    out = {k: int(exact[k]) for k in keys}
    rest = total - sum(out.values())
    ranked = sorted(keys, key=lambda k: (-(exact[k] - int(exact[k])), order[k]))
    for k in ranked[:rest]:
        out[k] += 1
    return out


def _mix(raw: Any, keys: tuple[str, ...], default: dict[str, int]) -> dict[str, int]:
    """Chuẩn hoá 1 tỉ lệ phần trăm về đúng các `keys`, tổng đúng 100."""
    if isinstance(raw, dict):
        clean = {
            k: float(raw[k])
            for k in keys
            if isinstance(raw.get(k), (int, float)) and not isinstance(raw.get(k), bool) and raw[k] >= 0
        }
        if sum(clean.values()) > 0:
            return _largest_remainder({k: clean.get(k, 0.0) for k in keys}, 100)
    return dict(default)


def _norm_topics(raw: Any) -> list[dict]:
    """Chuẩn hoá danh sách chủ đề — mỗi chủ đề mang SỐ CÂU RIÊNG (`n`) và loại
    (`kind`: "content" | "trap"), không còn là tên phẳng chia đều như trước.

    `kind="trap"` là ô tích chéo (mảng nội dung × kiểu lỗi, tên dạng "content__failure")
    do FE dựng sẵn — validate ở đây chỉ là không tin dữ liệu từ client, không tự suy
    `kind` từ tên (chuỗi "__" là quy ước của FE, không phải hợp đồng phải giữ mãi).
    """
    topics: list[dict] = []
    seen: set[str] = set()
    for t in raw or []:
        if not isinstance(t, dict):
            continue
        name = str(t.get("name") or "").strip()
        n = t.get("n")
        if isinstance(n, float) and n.is_integer():
            n = int(n)
        if not name or not isinstance(n, int) or isinstance(n, bool) or n <= 0:
            continue
        key = _slug_key(name)
        if not key or key in seen:
            continue
        seen.add(key)
        topics.append({"name": name, "n": n, "kind": "trap" if t.get("kind") == "trap" else "content"})
    return topics[:MAX_TOPICS]


def normalize_spec(raw: Any) -> Optional[dict]:
    """Chuẩn hoá kế hoạch bộ dữ liệu; `None` nếu không có chủ đề nào dùng được.

    `total` KHÔNG còn nhận từ client — tự cộng lại từ `n` của từng chủ đề, để không
    bao giờ lệch giữa "tổng khai báo" và "tổng thật sự đi sinh" (trước đây 2 số này
    tách rời nên sửa tay 1 chủ đề mà quên đổi tổng là bộ nói dối ở bước Nghiệm thu).
    """
    if not isinstance(raw, dict):
        return None
    topics = _norm_topics(raw.get("topics"))
    if not topics:
        return None
    total = sum(t["n"] for t in topics)
    if total > 1000:
        return None

    ratio = raw.get("must_pass_ratio", DEFAULT_MUST_PASS)
    if not isinstance(ratio, (int, float)) or isinstance(ratio, bool):
        ratio = DEFAULT_MUST_PASS
    return {
        "total": total,
        "topics": topics,
        "difficulty": _mix(raw.get("difficulty"), DIFFICULTIES, DEFAULT_DIFFICULTY_MIX),
        "type": _mix(raw.get("type"), QTYPES, DEFAULT_TYPE_MIX),
        "must_pass_ratio": int(min(100, max(0, ratio))),
    }


# Ô "trap" luôn 100% negative — bản thân việc nó là ô bẫy đã nói lên loại câu rồi,
# không cần lấy theo tỉ lệ single/multi/negative chung của cả bộ (trước đây tỉ lệ
# này SUY RA từ số câu bên trục kiểu lỗi, giờ mỗi chủ đề tự có `kind` nên không cần
# suy ngược nữa — `spec["type"]` chỉ còn áp cho câu THƯỜNG).
_TRAP_TYPE_MIX = {"single_hop": 0.0, "multi_hop": 0.0, "negative": 100.0}


def plan_cells(spec: dict) -> list[dict]:
    """Bảng chỉ tiêu cả bộ: mỗi ô là (chủ đề, độ khó, loại) kèm số câu cần có.

    Khác bản trước ở chỗ chia THEO TỪNG CHỦ ĐỀ (dùng đúng `n` của nó), không còn
    chia đều `spec["total"]` cho mọi chủ đề trong danh sách — nên 2 chủ đề nội dung
    với số câu khác nhau (8 và 6) ra đúng 8 và 6, không bị san bằng.
    """
    cells: list[dict] = []
    for topic in spec["topics"]:
        type_mix = _TRAP_TYPE_MIX if topic["kind"] == "trap" else spec["type"]
        weights: dict[tuple[str, str], float] = {}
        for diff in DIFFICULTIES:
            for qtype in QTYPES:
                w = spec["difficulty"][diff] * type_mix[qtype]
                if w > 0:
                    weights[(diff, qtype)] = float(w)
        counts = _largest_remainder(weights, topic["n"])
        cells.extend(
            {"topic": topic["name"], "difficulty": d, "type": q, "n": n}
            for (d, q), n in counts.items()
            if n > 0
        )
    return cells


def _group_batches(cells: list[dict]) -> list[list[dict]]:
    """Gom các ô thành lô — MỖI LÔ ĐÚNG MỘT CHỦ ĐỀ, ≤ BATCH_SIZE câu, ≤ MAX_CELLS dòng.

    Không giao mỗi ô một lượt gọi: bộ 120 câu có tới 48 ô, phần lớn 1-2 câu — 48
    lượt gọi LLM cho 120 câu là quá đắt và quá chậm.

    Chặn số DÒNG chỉ tiêu mỗi lô (MAX_CELLS_PER_BATCH): nhét 9 dòng vào một lượt thì
    model bắt đầu làm tròn theo ý nó và tags trôi khỏi kế hoạch — bảng ngắn thì tỉ lệ
    làm đúng cao hơn hẳn, đổi lại vài lượt gọi nữa.

    KHÔNG TRỘN CHỦ ĐỀ trong một lô, dù còn chỗ. Bản trước cho trộn để tiết kiệm lượt
    gọi, và điều đó vô hiệu hoá chính cơ chế cứu nhãn của `_canonize_tags`: nó chỉ dám
    gán ép chủ đề khi lô có DUY NHẤT một chủ đề. Với 3 ô mỗi chủ đề và trần 6 dòng thì
    lô nào cũng trải trên 2 chủ đề, nên nhánh cứu không bao giờ chạy — model ghi nhãn
    lệch một chữ là item rơi ra "ngoài kế hoạch", ô kế hoạch không bao giờ đầy, và vòng
    sinh bù xin mãi tới khi đụng trần MAX_ROUNDS.

    Giá phải trả nhỏ hơn vẻ ngoài: 15 câu tốn thêm 2 lượt, 120 câu không đổi lượt nào.
    Đổi lại lô nào cũng nói về đúng một chủ đề, nên prompt tập trung hơn — và chủ đề
    trục kiểu lỗi được hẳn một lượt riêng thay vì lẫn với các dòng nội dung.
    """
    batches: list[list[dict]] = []
    current: list[dict] = []
    size = 0
    for cell in cells:
        n = cell["n"]
        while n > 0:
            if (
                (current and current[0]["topic"] != cell["topic"])
                or size >= BATCH_SIZE
                or len(current) >= MAX_CELLS_PER_BATCH
            ):
                batches.append(current)
                current, size = [], 0
            take = min(BATCH_SIZE - size, n)
            current.append({**cell, "n": take})
            size += take
            n -= take
    if current:
        batches.append(current)
    return batches


def _cell_of(item: dict, topics_by_key: dict[str, str]) -> Optional[tuple[str, str, str]]:
    """Ô mà 1 item đang thuộc về; `None` nếu tags không khớp kế hoạch."""
    tags = item.get("tags")
    if not isinstance(tags, dict):
        return None
    topic = topics_by_key.get(_slug_key(str(tags.get("topic") or "")))
    diff = str(tags.get("difficulty") or "").strip().lower()
    qtype = str(tags.get("type") or "").strip().lower()
    if topic is None or diff not in DIFFICULTIES or qtype not in QTYPES:
        return None
    return (topic, diff, qtype)


def _counts_by_cell(items: list[dict], spec: dict) -> dict[tuple[str, str, str], int]:
    topics_by_key = {_slug_key(t["name"]): t["name"] for t in spec["topics"]}
    counts: dict[tuple[str, str, str], int] = {}
    for item in items:
        cell = _cell_of(item, topics_by_key)
        if cell:
            counts[cell] = counts.get(cell, 0) + 1
    return counts


def deficit_cells(items: list[dict], spec: dict) -> list[dict]:
    """Các ô còn thiếu so với kế hoạch, đã chặn để không vượt tổng số câu.

    Đây là cơ chế dùng chung cho cả lượt sinh đầu tiên lẫn lượt sinh bù: cứ tính
    lại từ dữ liệu THẬT đang có, nên lô nào model trả sai tags/thiếu câu thì vòng
    sau tự đòi lại đúng phần thiếu.
    """
    have = _counts_by_cell(items, spec)
    budget = max(0, spec["total"] - len(items))
    out: list[dict] = []
    for cell in plan_cells(spec):
        if budget <= 0:
            break
        need = cell["n"] - have.get((cell["topic"], cell["difficulty"], cell["type"]), 0)
        if need <= 0:
            continue
        need = min(need, budget)
        budget -= need
        out.append({**cell, "n": need})
    return out
