"""Golden · xuất sang Datasets — cầu nối duy nhất tới engine chạy eval.

Tách từ solveDatasetController: đổ golden item của bộ câu sang một dataset chạy được.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import HTTPException

from ...repositories import dataset as datasetModel, golden as goldenModel
from ...schemas.dataset import DatasetImport
from ...schemas.golden import GoldenExportRequest
from ...db import check_slug
from .crud import _check_dataset


# ---------------------------------------------------------------------------
# Xuất sang Datasets — cầu nối duy nhất tới engine chạy eval
# ---------------------------------------------------------------------------
# Engine offline (`runEvalController._execute_run`) chỉ đọc collection `dataset_rows`;
# golden item nằm ở `golden_items`. Không có cầu này thì bộ câu build xong là ngõ cụt:
# xem/sửa/tải về được, nhưng không bấm chạy được.
#
# Golden item có 3 phần: input / expected_output / metadata{...}. Metadata là nơi Data
# Builder cất các trường riêng của từng evaluator (contexts, key_points, expected_tools,
# expected_flagged…). Ở đây trải phẳng chúng thành CỘT, giữ nguyên tên trường — vì đó là
# tên mà bước kiểm tra đầu vào lúc tạo run dò tìm, và là tên engine sẽ đọc khi biết đọc
# quá 3 cột.

# Cột `response` cố ý để RỖNG: đây là câu trả lời của app đang bị đánh giá, phải chạy app
# rồi điền vào. Sinh sẵn là tự chấm bài của chính mình.
RESPONSE_COL = "response"

# Trường metadata thuần tổ chức, không phải dữ liệu eval — trải thành cột riêng cho dễ lọc
_TAG_KEYS = ("topic", "difficulty", "type")


def _flatten(value: Any) -> Any:
    """Giá trị metadata -> ô dataset. Engine `str()` mọi thứ nên phải tự chọn dạng chữ.

    List chuỗi (contexts, key_points, success_criteria) nối bằng dòng trống: judge đọc
    tự nhiên hơn hẳn JSON thô. Cấu trúc lồng (expected_tools, conversation) giữ JSON vì
    nối chuỗi sẽ mất tên tham số / vai người nói.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float, str)):
        return value
    if isinstance(value, list) and all(isinstance(x, str) for x in value):
        return "\n\n".join(value)
    return json.dumps(value, ensure_ascii=False)


def _golden_row(item: dict[str, Any]) -> dict[str, Any]:
    meta = goldenModel.normalize_item_metadata(item.get("metadata"))
    row: dict[str, Any] = {
        "id": item.get("id") or "",
        "input": item.get("input") or "",
        RESPONSE_COL: "",
        "expected_output": item.get("expected_output") or "",
        # Đi theo sang dataset chạy được: mục máy sinh chưa ai kiểm mà lẫn vào bộ chấm
        # thì điểm số đo trên một thước chưa hiệu chuẩn. Có cột này thì lọc được.
        "reviewed_by": item.get("reviewed_by") or "",
    }
    for key, value in meta.items():
        if key in ("tags", "evaluator"):
            continue
        row[key] = _flatten(value)

    # `tags` có HAI dạng và cả hai đều gặp thật: Data Builder ghi dict {topic, difficulty,
    # type}, nhưng `normalize_item_metadata` đổi nó thành category/difficulty + tags=[type]
    # trước khi lưu. Chỉ đọc dạng dict thì mất nhãn single_hop/negative — đúng cái nhãn nói
    # cho biết câu nào là câu gài bẫy.
    tags = meta.get("tags")
    if isinstance(tags, dict):
        for key in _TAG_KEYS:
            if tags.get(key) is not None:
                row[key] = _flatten(tags[key])
    elif isinstance(tags, list) and tags:
        row["tags"] = "; ".join(str(t) for t in tags)
    return row


def export_golden_to_dataset(slug: str, code: str, payload: GoldenExportRequest):
    """Đổ toàn bộ golden item của bộ câu sang một dataset chạy được."""
    check_slug(slug)
    doc = _check_dataset(slug, code)
    filt = {"project_slug": slug, "dataset_code": code}
    total = goldenModel.count_items(filt)
    if not total:
        raise HTTPException(status_code=400, detail=f"Bộ câu '{code}' chưa có mục nào")
    items, _ = goldenModel.find_items(filt, limit=total, offset=0)

    rows = [_golden_row(it) for it in items]
    # Thứ tự cột: các cột engine/mapping cần trước, phần còn lại theo alphabet cho ổn định
    head = ["id", "input", RESPONSE_COL, "expected_output", "reviewed_by"]
    rest = sorted({k for r in rows for k in r} - set(head))
    for r in rows:  # rows thưa (item này có contexts, item kia không) -> điền cho đủ cột
        for k in head + rest:
            r.setdefault(k, "")

    name = (payload.name or "").strip() or f"{doc.get('name') or code} (chạy eval)"
    created = datasetModel.import_rows(
        slug,
        DatasetImport(
            name=name,
            columns=head + rest,
            rows=rows,
            tags=sorted(set(doc.get("tags") or []) | {"golden"}),
            source_file=f"golden:{code}",
        ),
    )
    unreviewed = goldenModel.count_unreviewed(slug, code)
    no_expected = sum(1 for r in rows if not str(r.get("expected_output") or "").strip())
    return {
        "dataset": datasetModel.to_public(created),
        "rows": len(rows),
        # Nói thẳng việc còn phải làm: dataset chưa chạy được cho tới khi có câu trả lời
        "note": (
            f"Cột '{RESPONSE_COL}' đang rỗng — chạy app cần đánh giá trên từng dòng rồi "
            "điền vào, engine chấm trên cột này chứ không tự gọi app."
        ),
        "unreviewed": unreviewed,
        "no_expected": no_expected,
        # Cảnh báo về CHẤT LƯỢNG THƯỚC ĐO, khác hẳn `note` ở trên (việc còn phải làm).
        "warning": _quality_warning(len(rows), unreviewed, no_expected),
    }


def _quality_warning(total: int, unreviewed: int, no_expected: int) -> Optional[str]:
    """Bộ chưa ai duyệt thì chưa phải 'golden', dù nó nằm trong golden_datasets."""
    parts = []
    if unreviewed:
        parts.append(f"{unreviewed}/{total} mục CHƯA có người duyệt")
    if no_expected:
        parts.append(f"{no_expected}/{total} mục không có đáp án chuẩn")
    if not parts:
        return None
    return (
        " · ".join(parts)
        + ". Golden dataset là THƯỚC ĐO — thước chưa hiệu chuẩn thì mọi điểm số chấm "
        "bằng nó đều sai mà không có gì báo. Cột `reviewed_by` đã xuất kèm để lọc."
    )
