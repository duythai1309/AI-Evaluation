"""Schema Dataset — payload cho collections `datasets` + `dataset_rows` (MongoDB)."""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str
    code: str
    rows: int = 0
    tags: list[str] = []


class DatasetImport(BaseModel):
    """Payload bước Confirm của flow Upload Dataset (3 bước, parse ở FE).

    FE parse CSV/JSONL/JSON ở browser (bước Preview & validate), Confirm gửi
    columns + rows đã hợp lệ. Dataset tạo ra ở trạng thái Draft — Publish sau.
    """

    name: str
    tags: list[str] = []
    columns: list[str] = []
    rows: list[dict[str, Any]] = []
    source_file: Optional[str] = None   # tên file gốc (hiển thị latest change)


class DatasetRowCreate(BaseModel):
    """Payload thêm 1 row vào dataset — data theo schema cột động."""

    data: dict[str, Any] = Field(default_factory=dict)


class DatasetRowUpdate(BaseModel):
    """Payload sửa nội dung 1 row đã có — thay toàn bộ `data` theo schema cột động."""

    data: dict[str, Any] = Field(default_factory=dict)


class DatasetColumnSpec(BaseModel):
    """Một cột trong payload sửa schema.

    old_key: key cũ nếu đổi tên cột (để migrate data trong rows);
    bỏ trống = cột giữ nguyên tên hoặc cột mới.
    """

    key: str
    old_key: Optional[str] = None


class DatasetColumnsUpdate(BaseModel):
    """PUT toàn bộ schema cột — cột không gửi lên sẽ bị xoá khỏi schema + rows."""

    columns: list[DatasetColumnSpec]


class DatasetMetadataUpdate(BaseModel):
    """Metadata vòng đời; code không đổi để giữ mọi tham chiếu run."""

    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    tags: Optional[list[str]] = Field(default=None, max_length=50)
    status: Optional[Literal["draft", "published"]] = None
