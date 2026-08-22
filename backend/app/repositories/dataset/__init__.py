"""Repository Dataset — collections `datasets` + `dataset_rows` trên MongoDB Atlas.

Re-export toàn bộ tên public để caller dùng `from ..repositories.dataset import <name>`.
"""
from .base import NO_ID, collections, slugify_code, to_public
from .datasets import (
    create,
    create_draft,
    delete,
    duplicate,
    find_all,
    find_one,
    import_rows,
    update_metadata,
)
from .rows import (
    add_row,
    apply_columns,
    count_rows,
    delete_row,
    find_row,
    find_rows,
    find_rows_for_run,
    update_row,
)

__all__ = [
    "NO_ID",
    "collections",
    "slugify_code",
    "to_public",
    "create",
    "create_draft",
    "delete",
    "duplicate",
    "find_all",
    "find_one",
    "import_rows",
    "update_metadata",
    "add_row",
    "apply_columns",
    "count_rows",
    "delete_row",
    "find_row",
    "find_rows",
    "find_rows_for_run",
    "update_row",
]
