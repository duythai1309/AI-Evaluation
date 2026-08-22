"""Golden Dataset service — ground-truth items đã review (MongoDB).

Re-export toàn bộ endpoint để routes import từ ``..services.golden`` như module cũ
solveDatasetController.
"""
from .crud import (
    create_golden_dataset,
    create_golden_item,
    delete_golden_dataset,
    delete_golden_item,
    get_golden_item,
    golden_datasets,
    golden_items,
    update_golden_item,
)
from .export import export_golden_to_dataset
from .imports import bulk_upsert_golden, import_golden
from .suites import (
    create_golden_suite,
    delete_golden_suite,
    golden_suite_items,
    golden_suites,
    update_golden_suite,
)

__all__ = [
    "golden_datasets",
    "create_golden_dataset",
    "delete_golden_dataset",
    "export_golden_to_dataset",
    "bulk_upsert_golden",
    "import_golden",
    "golden_items",
    "get_golden_item",
    "create_golden_item",
    "update_golden_item",
    "delete_golden_item",
    "golden_suites",
    "create_golden_suite",
    "update_golden_suite",
    "delete_golden_suite",
    "golden_suite_items",
]
