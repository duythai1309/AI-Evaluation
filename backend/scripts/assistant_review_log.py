"""Xem nhanh local Assistant review log.

Usage:
    PYTHONPATH=. .venv/bin/python backend/scripts/assistant_review_log.py --limit 20
"""
from __future__ import annotations

import argparse
import json

from backend.app.core.config import ASSISTANT_REVIEW_LOG_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description="Đọc Assistant review JSONL")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--session", default=None)
    args = parser.parse_args()
    path = ASSISTANT_REVIEW_LOG_PATH
    if not path.exists():
        print(f"Chưa có review log: {path}")
        return
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if args.session and record.get("session_id") != args.session:
            continue
        records.append(record)
    for record in records[-max(1, args.limit):]:
        print(json.dumps(record, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
