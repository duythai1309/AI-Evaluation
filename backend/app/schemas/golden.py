"""Schema Golden Dataset — payload cho golden_datasets / golden_items / golden_suites."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator

from ..repositories.golden import (
    normalize_item_metadata,
    normalize_optional_item_metadata,
)


class GoldenDatasetCreate(BaseModel):
    """Payload tạo golden dataset (lưu trên MongoDB)."""

    name: str
    code: str
    version: str = "v1"
    tags: list[str] = []


class GoldenItemCreate(BaseModel):
    """Payload tạo item golden — id bỏ trống sẽ tự sinh dạng gold-xxxxxxxx."""

    id: Optional[str] = None
    input: str
    expected_output: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None   # ISO date, ví dụ "2026-07-20"
    review_note: Optional[str] = None
    # category, difficulty, version, tags...
    metadata: dict[str, Any] = Field(default_factory=dict)

    _normalize_metadata = field_validator("metadata", mode="before")(normalize_item_metadata)


class GoldenItemUpdate(BaseModel):
    """PATCH item golden — chỉ field gửi lên mới bị thay đổi (exclude_unset)."""

    input: Optional[str] = None
    expected_output: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[str] = None
    review_note: Optional[str] = None
    metadata: Optional[dict[str, Any]] = None

    _normalize_metadata = field_validator("metadata", mode="before")(
        normalize_optional_item_metadata
    )


class GoldenSuiteCreate(BaseModel):
    """Payload tạo suite — bộ dataset gồm nhiều bộ câu (MongoDB)."""

    name: str
    code: str
    description: Optional[str] = None
    dataset_codes: list[str] = []
    tags: list[str] = []


class GoldenSuiteUpdate(BaseModel):
    """PATCH suite — chỉ field gửi lên mới bị thay đổi (exclude_unset)."""

    name: Optional[str] = None
    description: Optional[str] = None
    dataset_codes: Optional[list[str]] = None
    tags: Optional[list[str]] = None


class GoldenImportRequest(BaseModel):
    """Payload import file seed trong backend/datasets/ — idempotent (upsert theo id).

    file: tên file .jsonl hoặc .csv (chỉ tên file, không nhận đường dẫn).
        - JSONL: mỗi dòng {id, input, expected_output, reviewed_by?, ..., metadata?}
        - CSV: cột id,input,expected_output,category,difficulty,tags (tags cách nhau ';')
    """

    file: str = "golden_dataset.jsonl"
    code: str = "golden-dataset"
    name: str = "Golden Dataset"


class GoldenBulkRequest(BaseModel):
    """Ghi cả bộ câu trong MỘT lần — dùng cho Data Builder.

    Trước đây FE tạo dataset rồi POST từng item: 150 câu = 150 request, và hỏng ở
    câu thứ 87 thì để lại dataset dở dang không rollback được (bấm lại bị 409 vì
    code đã tồn tại). Đường này đi thẳng vào `upsert_import` — 1 bulk_write, upsert
    theo id nên chạy lại bao nhiêu lần cũng ra cùng kết quả.
    """

    code: str
    name: str
    tags: list[str] = []
    items: list[GoldenItemCreate]
    # False (mặc định): bộ câu đã có item thì TỪ CHỐI (409) — buộc người dùng xác nhận.
    # True: coi payload là toàn bộ nội dung, item cũ không còn trong payload bị xoá.
    # Thiếu cờ này thì lưu bộ 3 câu đè lên bộ 150 câu sẽ ra bộ lai 3 mới + 147 cũ,
    # mà API vẫn báo "total: 3" — hỏng dữ liệu trong im lặng.
    replace: bool = False
    # Nguồn gốc: golden_items vốn là "ground-truth ĐÃ review", nên dữ liệu máy sinh
    # phải phân biệt được. Không set reviewed_by (chưa ai review thật) — đánh dấu
    # ở metadata.source và review_note.
    source: Optional[str] = None


class GoldenExportRequest(BaseModel):
    """Payload xuất bộ câu sang Datasets để chạy được engine offline eval."""

    # Bỏ trống -> lấy tên bộ câu + hậu tố. Code dataset tự sinh từ tên (trùng thì -2, -3…)
    # nên xuất nhiều lần không đè lên bản cũ.
    name: Optional[str] = None
