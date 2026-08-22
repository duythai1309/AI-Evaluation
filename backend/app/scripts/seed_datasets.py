"""
Seed datasets cho trang Runs / Offline Datasets (MongoDB).

Tạo 6 dataset chủ đề GreenFood Support (CSKH thực phẩm sạch): hội thoại
multi-turn về đơn hàng, QA hỗ trợ khách, FAQ sản phẩm organic, bench tóm tắt,
xử lý khiếu nại và 1 draft lỗi schema — rows tiếng Việt sinh từ template,
đủ đa dạng để chạy thử Offline Eval.

Idempotent: xoá dataset trùng code (kèm rows) rồi insert lại.

Chạy từ root repo:
    python -m backend.app.scripts.seed_datasets                    # greenfood-support
    python -m backend.app.scripts.seed_datasets law-ai          # project khác
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from ..db import mongo_db
from ._datasets_rows import (
    rows_bad_import,
    rows_complaint,
    rows_cskh_don_hang,
    rows_faq_organic,
    rows_ho_tro,
    rows_summ_bench,
)

NOW = datetime.now(timezone.utc)


def _iso(days_ago: float) -> str:
    return (NOW - timedelta(days=days_ago)).isoformat()


DATASETS = [
    # (code, name, builder, tags, status, latest_change, days_ago)
    ("dataset-cskh-don-hang", "multiturn_cskh_donhang", rows_cskh_don_hang,
     ["multi_turn"], "published", "raw import · chưa map role", 0.1),
    ("dataset-eval-ho-tro", "eval_ho_tro_khach_hang_v3", rows_ho_tro,
     ["golden", "single_turn"], "published", "v1 · cập nhật answer reference", 1),
    ("dataset-faq-organic", "faq_san_pham_organic", rows_faq_organic,
     ["golden", "single_turn"], "published", "v1 · bổ sung nhóm truy xuất nguồn gốc", 3),
    ("dataset-summ-bench", "ops_summary_bench", rows_summ_bench,
     ["golden"], "published", "v1 · thêm nguồn ops-email", 4),
    ("dataset-complaint-review", "complaint_handling_review", rows_complaint,
     ["golden"], "published", "v1 · thêm nhóm khiếu nại thanh toán", 6),
    ("dataset-bad-import", "Malformed upload example", rows_bad_import,
     [], "draft", "needs schema repair", 7.2),
]


def seed(slug: str) -> None:
    mdb = mongo_db()
    ds, ds_rows = mdb["datasets"], mdb["dataset_rows"]
    for code, name, builder, tags, status, change, days_ago in DATASETS:
        columns, rows = builder()
        ds.delete_many({"project_slug": slug, "code": code})
        ds_rows.delete_many({"project_slug": slug, "dataset_code": code})
        ds.insert_one({
            "project_slug": slug,
            "code": code,
            "name": name,
            "columns": [{"key": c, "role": None} for c in columns],
            "extra_cols": 0,
            "rows": len(rows),
            "version": "v1",
            "status": status,
            "generated": False,
            "latest_change": change,
            "tags": tags,
            "updated": _iso(days_ago),
        })
        ds_rows.insert_many([
            {
                "project_slug": slug,
                "dataset_code": code,
                "row_id": f"r-{uuid4().hex[:10]}",
                "order": i,
                "data": row,
                "state": "new",
            }
            for i, row in enumerate(rows)
        ])
        print(f"  + {name} ({code}): {len(rows)} rows, {len(columns)} cot, {status}")


if __name__ == "__main__":
    slug = sys.argv[1] if len(sys.argv) > 1 else "greenfood-support"
    print(f"Seed datasets cho project '{slug}'...")
    seed(slug)
    print("Xong.")
