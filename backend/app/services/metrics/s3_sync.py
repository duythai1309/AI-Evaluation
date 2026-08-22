"""
Sync thư mục backend/metrics/ với AWS S3 (S3 là nguồn chính).

Khi server khởi động, lifespan gọi pull_metrics_safe() để kéo metrics từ S3
về local (best-effort — chưa cấu hình / lỗi mạng thì dùng bản local sẵn có).

LƯU Ý: folder này KHÔNG còn được app đọc lúc chạy — evaluator đọc từ DB
(services/evaluators/metric_defs.py). File kéo về chỉ thành dữ liệu thật sau khi
nạp tay: python -m backend.app.scripts.import_metrics <slug>

Lưu ý: pull chỉ GHI ĐÈ / TẢI THÊM, KHÔNG xoá file local vắng mặt trên S3
(tránh mất dữ liệu khi credentials sai hoặc listing lỗi). Muốn retire một
metric thì xoá tay ở cả git lẫn S3.

Env vars (root .env — 3 biến AWS_* là chuẩn boto3 tự đọc):
    AWS_ACCESS_KEY_ID=...
    AWS_SECRET_ACCESS_KEY=...
    AWS_DEFAULT_REGION=ap-southeast-1
    S3_BUCKET=ten-bucket              # bắt buộc — không có thì skip sync
    S3_METRICS_PREFIX=metrics/        # optional, mặc định "metrics/"

CLI (chạy từ root repo, dạng module — chạy trực tiếp file sẽ lỗi import):
    python -m backend.app.services.metrics.s3_sync push   # upload metrics local -> S3
    python -m backend.app.services.metrics.s3_sync pull   # tải metrics S3 -> local
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ...core.paths import METRICS_DIR
from ...core.config import APP_ENV  # noqa: F401 — side-effect: nạp .env + .env.{APP_ENV}

# Dùng logger của uvicorn để log hiện ra console (repo không config logging riêng)
logger = logging.getLogger("uvicorn.error")

S3_BUCKET = os.environ.get("S3_BUCKET", "")
_raw_prefix = os.environ.get("S3_METRICS_PREFIX", "metrics/")
# Chuẩn hoá về đúng 1 dấu "/" cuối để "metrics" và "metrics/" hành xử giống nhau
S3_METRICS_PREFIX = _raw_prefix.rstrip("/") + "/" if _raw_prefix.strip("/") else ""


def is_configured() -> bool:
    """Đã cấu hình S3 chưa (chỉ cần S3_BUCKET — credentials có thể lấy từ aws profile)."""
    return bool(S3_BUCKET)


def _client():
    """Tạo S3 client với timeout ngắn để máy offline không treo startup."""
    import boto3  # lazy import — thiếu boto3 vẫn boot được server (safe wrapper bắt lỗi)
    from botocore.config import Config

    return boto3.client(
        "s3",
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
    )


def pull_metrics(metrics_dir: Path = METRICS_DIR) -> int:
    """Tải mọi object dưới S3_METRICS_PREFIX về metrics_dir. Trả về số file đã tải."""
    client = _client()
    count = 0
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=S3_BUCKET, Prefix=S3_METRICS_PREFIX):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            rel = key[len(S3_METRICS_PREFIX):]
            if not rel or key.endswith("/"):  # bỏ qua folder placeholder
                continue
            local = metrics_dir.joinpath(*rel.split("/"))  # key "/" -> path Windows
            local.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(S3_BUCKET, key, str(local))
            count += 1
    return count


def push_metrics(metrics_dir: Path = METRICS_DIR) -> int:
    """Upload mọi file trong metrics_dir lên S3 dưới S3_METRICS_PREFIX. Trả về số file."""
    client = _client()
    count = 0
    for path in sorted(metrics_dir.rglob("*")):
        if not path.is_file():
            continue
        # .as_posix() để key dùng "/" chứ không "\" trên Windows
        key = S3_METRICS_PREFIX + path.relative_to(metrics_dir).as_posix()
        client.upload_file(str(path), S3_BUCKET, key)
        count += 1
    return count


def pull_metrics_safe() -> None:
    """Wrapper cho startup: không bao giờ raise — lỗi thì dùng bản metrics local."""
    if not is_configured():
        logger.info("Metrics: S3_BUCKET chưa cấu hình — dùng bản local backend/metrics/.")
        return
    try:
        count = pull_metrics()
        logger.info(
            "Metrics: đã tải %d file từ s3://%s/%s", count, S3_BUCKET, S3_METRICS_PREFIX
        )
    except Exception as exc:  # noqa: BLE001 — server phải boot được kể cả khi offline
        logger.warning("Metrics: S3 pull thất bại (%s) — dùng bản local.", exc)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Sync backend/metrics/ với S3 (env: S3_BUCKET, S3_METRICS_PREFIX)"
    )
    parser.add_argument("action", choices=["push", "pull"], help="push: local -> S3; pull: S3 -> local")
    args = parser.parse_args()

    if not is_configured():
        raise SystemExit("Chưa cấu hình S3_BUCKET trong .env — không sync được.")

    if args.action == "push":
        count = push_metrics()
        print(f"Đã upload {count} file lên s3://{S3_BUCKET}/{S3_METRICS_PREFIX}")
    else:
        count = pull_metrics()
        print(f"Đã tải {count} file từ s3://{S3_BUCKET}/{S3_METRICS_PREFIX} về {METRICS_DIR}")


if __name__ == "__main__":
    main()
