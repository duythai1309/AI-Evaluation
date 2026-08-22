"""
Các đường dẫn dùng chung của backend + thiết lập sys.path cho evaluators.

Import module này TRƯỚC khi import eval_platform_evals (llm_score) để side-effect
sys.path có hiệu lực.
"""
from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent        # backend/app/core
ROOT_DIR = BASE_DIR.parents[1]                     # backend/
REPO_DIR = BASE_DIR.parents[2]                     # root repo
DIST_DIR = REPO_DIR / "dist"         # bản build của frontend (vite build)
SEED_SQL = REPO_DIR / "db" / "init" / "02-seed.sql"
DATASETS_DIR = ROOT_DIR / "datasets"                  # file seed datasets (JSONL/CSV)
GOLDEN_JSONL = DATASETS_DIR / "golden_dataset.jsonl"  # seed golden dataset (MongoDB)
# Specs + rubrics cho LLM-judge, sync từ S3. KHÔNG phải nguồn đọc lúc chạy —
# app đọc evaluator từ DB (services/evaluators/metric_defs.py). Folder này chỉ là
# đầu vào cho lần nạp tay: python -m backend.app.scripts.import_metrics <slug>
METRICS_DIR = ROOT_DIR / "metrics"

# Cho phép import langevals_core + eval_platform_evals (chưa cài dạng pip package), và evals
# (backend/evals) như package top-level — cần khi "app" tự nó được import ở dạng
# top-level (vd chạy pytest với cwd=backend/) thay vì backend.app (chạy qua uvicorn).
for _pkg_parent in (ROOT_DIR, ROOT_DIR / "langevals_core", ROOT_DIR / "evaluators" / "eval_platform_intern"):
    if str(_pkg_parent) not in sys.path:
        sys.path.insert(0, str(_pkg_parent))
