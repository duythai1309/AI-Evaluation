"""Repository Evaluator — bảng evaluators + evaluator_versions (PostgreSQL).

Re-export toàn bộ tên public để caller dùng `from ..repositories.evaluator import <name>`.
"""
from .base import EVAL_COLS, next_version, slugify
from .queries import (
    find_all_with_content,
    find_all_with_rubrics,
    find_all_with_version,
    find_codes,
    find_criteria,
    find_one,
    find_version_content,
    find_versions,
)
from .writes import (
    add_version,
    create,
    create_many,
    delete,
    update,
)

__all__ = [
    "EVAL_COLS",
    "next_version",
    "slugify",
    "find_all_with_content",
    "find_all_with_rubrics",
    "find_all_with_version",
    "find_codes",
    "find_criteria",
    "find_one",
    "find_version_content",
    "find_versions",
    "add_version",
    "create",
    "create_many",
    "delete",
    "update",
]
