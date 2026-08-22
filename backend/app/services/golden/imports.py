"""Golden · seed/import — nạp file .jsonl/.csv + bulk upsert vào MongoDB.

Tách từ solveDatasetController: parse seed trong backend/datasets/ và ghi cả bộ câu
trong 1 lần (idempotent).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ...repositories import golden as goldenModel
from ...schemas.golden import GoldenBulkRequest, GoldenImportRequest
from ...db import check_slug
from ...core.paths import DATASETS_DIR


# ---------------------------------------------------------------------------
# Import seed từ file .jsonl / .csv trong backend/datasets/
# ---------------------------------------------------------------------------

def _parse_jsonl(text: str) -> list[dict[str, Any]]:
    """Parse JSONL: mỗi dòng một record {id, input, expected_output, ...}."""
    records = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as e:
            raise HTTPException(status_code=400, detail=f"JSONL lỗi ở dòng {lineno}: {e}")
        if not rec.get("id"):
            raise HTTPException(status_code=400, detail=f"Dòng {lineno} thiếu field 'id'")
        records.append(rec)
    return records


def _parse_csv(text: str) -> list[dict[str, Any]]:
    """Parse CSV cột id,input,expected_output,category,difficulty,tags (tags cách ';').

    Chuyển về cùng shape với JSONL: category/difficulty/tags gom vào metadata.
    """
    records = []
    for lineno, row in enumerate(csv.DictReader(io.StringIO(text)), start=2):
        if not (row.get("id") or "").strip():
            raise HTTPException(status_code=400, detail=f"Dòng {lineno} thiếu cột 'id'")
        records.append(
            {
                "id": row["id"].strip(),
                "input": row.get("input"),
                "expected_output": row.get("expected_output"),
                "metadata": {
                    "category": (row.get("category") or "").strip() or None,
                    "difficulty": (row.get("difficulty") or "").strip() or None,
                    "tags": [t.strip() for t in (row.get("tags") or "").split(";") if t.strip()],
                },
            }
        )
    return records


def bulk_upsert_golden(slug: str, payload: GoldenBulkRequest):
    """Ghi cả bộ câu trong 1 lần — idempotent, chạy lại không tạo rác.

    Item không có id thì đánh g001, g002… theo thứ tự gửi lên (upsert cần id để
    khớp; thiếu id thì mỗi lần chạy lại sẽ đẻ ra bản sao mới).
    """
    check_slug(slug)
    if not payload.items:
        raise HTTPException(status_code=400, detail="Không có item nào để lưu")

    # `code` sinh tự động từ tên bộ câu, nên đặt trùng tên hai lần là đè lên nhau.
    # Không chặn thì bộ 3 câu ghi đè bộ 150 câu sẽ để lại 147 câu cũ lẫn vào.
    existing = goldenModel.count_dataset_items(slug, payload.code)
    if existing and not payload.replace:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Bộ câu '{payload.code}' đã có {existing} câu. Đổi tên khác, "
                "hoặc xác nhận ghi đè để thay toàn bộ."
            ),
        )

    note = f"Máy sinh bởi {payload.source} — CHƯA có người review" if payload.source else None
    records = [
        {
            "id": it.id or f"g{index + 1:03d}",
            "input": it.input,
            "expected_output": it.expected_output,
            "reviewed_by": it.reviewed_by,      # None = chưa ai review, đúng sự thật
            "reviewed_at": it.reviewed_at,
            "review_note": it.review_note or note,
            "metadata": {**it.metadata, **({"source": payload.source} if payload.source else {})},
        }
        for index, it in enumerate(payload.items)
    ]
    return goldenModel.upsert_import(
        slug, payload.code, payload.name, records, payload.tags, prune=payload.replace
    )


def import_golden(slug: str, payload: GoldenImportRequest):
    """Nạp file seed (.jsonl/.csv trong backend/datasets/) vào MongoDB — idempotent."""
    check_slug(slug)
    # Chỉ nhận tên file trong DATASETS_DIR — chặn đường dẫn ra ngoài
    if payload.file != Path(payload.file).name:
        raise HTTPException(status_code=400, detail="file chỉ nhận tên file, không nhận đường dẫn")
    seed = DATASETS_DIR / payload.file
    if seed.suffix not in (".jsonl", ".csv"):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ file .jsonl hoặc .csv")
    if not seed.exists():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy file seed: {seed}")

    text = seed.read_text(encoding="utf-8")
    records = _parse_jsonl(text) if seed.suffix == ".jsonl" else _parse_csv(text)
    if not records:
        raise HTTPException(status_code=400, detail=f"File {payload.file} không có record nào")

    code = payload.code
    default_tags = ["golden"] if "golden" in code else [seed.suffix.lstrip(".")]
    return goldenModel.upsert_import(slug, code, payload.name, records, default_tags)
