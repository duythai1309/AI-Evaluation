"""Loại eval mà golden dataset nhắm tới — đọc catalog evaluator, suy ra schema item.

Data Builder trước đây sinh cứng một hình dạng: question + reference_answer +
must_contain. Hình dạng đó chỉ đúng cho evaluator so đáp án chuẩn (answer-correctness).
Với 23 evaluator trong backend/metrics/ thì phần lớn cần thứ khác: `faithfulness`
cần `context`, `completeness` cần `key_points`, 4 trục agentic cần `expected_tools`,
`inference-memory` cần `conversation` nhiều lượt. Sinh sai schema thì bộ dữ liệu
trông vẫn đẹp nhưng eval không chạy được — mà không có gì báo lỗi.

Nguồn sự thật là `input_variables` trong rubric của chính evaluator (đã nằm trong DB
sau bước import backend/metrics). Module này chỉ dịch nó sang trường của golden item.
"""
from __future__ import annotations

from ...repositories import evaluator as evaluatorModel
from .catalog import (
    _criteria_pairs,
    _failure_modes,
    _kind_of,
    catalog,
    data_builder_catalog,
    describe,
    find,
    find_many,
    is_data_builder_eligible,
    merge,
)
from .fields import (
    BASE_FIELDS,
    KIND_FIELDS,
    RUNTIME_VARS,
    VAR_FIELDS,
    _as_list,
    field_specs,
    item_fields,
    key_field,
    required_fields,
)

__all__ = [
    "RUNTIME_VARS",
    "VAR_FIELDS",
    "KIND_FIELDS",
    "BASE_FIELDS",
    "_as_list",
    "_kind_of",
    "item_fields",
    "field_specs",
    "required_fields",
    "key_field",
    "_criteria_pairs",
    "_failure_modes",
    "describe",
    "catalog",
    "data_builder_catalog",
    "is_data_builder_eligible",
    "find",
    "find_many",
    "merge",
    "evaluatorModel",
]
