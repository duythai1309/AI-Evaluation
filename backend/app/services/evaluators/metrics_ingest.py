"""Evaluators · import system metric từ METRICS_DIR vào DB — CHẠY TAY.

Mỗi folder trong backend/metrics/ là 1 metric (<code>.md + rubrics.json/config.json
+ reference.json). Chỉ INSERT metric mới, không ghi đè bản đã có trong DB.

KHÔNG còn chạy tự động khi GET danh sách evaluator: DB là nguồn đọc duy nhất
(xem metric_defs.py). Muốn nạp thêm folder mới thì gọi tay:

    python -m backend.app.scripts.import_metrics <project-slug> [<project-slug> ...]
"""
from __future__ import annotations

import json
from typing import Any, Optional

from ...repositories import evaluator as evaluatorModel
from ...core.paths import METRICS_DIR
from .normalization import (
    _md_frontmatter,
    _md_title,
    _normalize_reference,
    _normalize_rubrics,
)


def sync_system_metrics(slug: str) -> int:
    """Import các metric trong backend/metrics/ chưa có trong DB (source=system).

    Chỉ INSERT metric mới — không ghi đè bản đã import (DB là source of truth
    sau khi user chỉnh sửa/tạo version mới trên UI). Trả về số metric đã thêm.
    """
    if not METRICS_DIR.is_dir():
        return 0
    existing = evaluatorModel.find_codes(slug)
    pending: list[dict[str, Any]] = []
    for folder in sorted(METRICS_DIR.iterdir()):
        code = folder.name
        if not folder.is_dir() or code in existing:
            continue
        md_files = sorted(folder.glob("*.md"))
        if not md_files:
            continue
        skill_md = md_files[0].read_text(encoding="utf-8")
        fm = _md_frontmatter(skill_md)

        def read_json(*names: str) -> Optional[dict]:
            for n in names:
                p = folder / n
                if p.is_file():
                    try:
                        return json.loads(p.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        return None
            return None

        pending.append(
            {
                "name": fm.get("name") or _md_title(skill_md) or code,
                "code": code,
                "description": None,
                "tags": [t for t in [fm.get("kind")] if t],
                "source": "system",
                "status": "active",
                "version": "v1.0",
                "note": "Import tay từ backend/metrics",
                "skill_md": skill_md,
                # .config.json là shape của evaluator agentic/classifier/heuristic —
                # chúng KHÔNG có .rubrics.json. Thiếu tên file này thì 8/23 bộ vào DB
                # với rubrics = NULL, tức evaluator rỗng ruột mà không báo lỗi gì.
                "rubrics": _normalize_rubrics(
                    read_json(
                        f"{code}.rubrics.json", "rubrics.json",
                        f"{code}.config.json", "config.json",
                    ),
                    fm,
                ),
                "reference": _normalize_reference(
                    read_json(f"{code}.reference.json", "reference.json", "references.json")
                ),
            }
        )
    evaluatorModel.create_many(slug, pending)
    return len(pending)
