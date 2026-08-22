"""
Nạp evaluator từ backend/metrics/ vào DB — CHẠY TAY.

App KHÔNG còn tự quét backend/metrics/ khi hiển thị danh sách evaluator: nguồn đọc
duy nhất là bảng `evaluators` + `evaluator_versions`. Script này là đường nạp
folder metric mới (hoặc bản kéo về từ S3) vào DB.

Chỉ INSERT metric có `code` chưa tồn tại trong project — evaluator đã chỉnh sửa
trên UI không bị ghi đè.

Chạy từ root repo:
    python -m backend.app.scripts.import_metrics travel-team
    python -m backend.app.scripts.import_metrics travel-team profile-team
    python -m backend.app.scripts.import_metrics --all      # mọi project trong DB
"""
from __future__ import annotations

import argparse
import sys

from ..core.paths import METRICS_DIR
from ..db import rows
from ..repositories import evaluator as evaluatorModel
from ..services.evaluators.metrics_ingest import sync_system_metrics


def _all_slugs() -> list[str]:
    return [r["slug"] for r in rows("SELECT slug FROM projects ORDER BY slug")]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Nạp evaluator từ backend/metrics/ vào DB (chỉ thêm metric mới)"
    )
    parser.add_argument("slugs", nargs="*", help="project slug cần nạp")
    parser.add_argument("--all", action="store_true", help="nạp cho mọi project trong DB")
    args = parser.parse_args()

    if not METRICS_DIR.is_dir():
        print(f"Không thấy thư mục metric: {METRICS_DIR}", file=sys.stderr)
        return 1

    slugs = _all_slugs() if args.all else args.slugs
    if not slugs:
        parser.error("cần ít nhất 1 project slug, hoặc dùng --all")

    folders = len([p for p in METRICS_DIR.iterdir() if p.is_dir()])
    print(f"{METRICS_DIR} — {folders} folder metric")

    for slug in slugs:
        before = evaluatorModel.find_codes(slug)
        added = sync_system_metrics(slug)
        after = evaluatorModel.find_codes(slug)
        print(f"\n[{slug}] +{added} evaluator (tổng {len(after)})")
        for code in sorted(after - before):
            print(f"    + {code}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
