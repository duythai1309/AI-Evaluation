"""Service Data · Data Source — upload tài liệu nguồn cho Data Builder.

File lưu tại backend/data_source/<project_slug>/ trên máy chủ. Dùng làm nguồn
tri thức / dữ liệu thô cho Data Builder và các pipeline eval sau này.

Nhận .md .txt .pdf .docx .html .json .jsonl .csv .tsv .yaml .xml — xem
dataSourceModel.ALLOWED_EXTS. Mọi định dạng đều được quy về text ngay lúc upload để
kiểm, vì thứ Data Builder đọc là text chứ không phải file.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile

from ..storage import data_source as dataSourceModel
from ..storage.data_source import ALLOWED_EXTS, MAX_SIZE
from ..storage.extract import MIN_USEFUL_CHARS, pdf_coverage
from ..db import check_slug

# Định dạng nào không trích được text thì gợi ý đúng cách xử lý, thay vì chỉ báo lỗi
_EXTRACT_HINT = {
    ".pdf": (
        "PDF này gần như chắc chắn là bản SCAN (ảnh chụp trang giấy) — không có lớp chữ "
        "nào để đọc. Platform chỉ đọc lớp chữ có sẵn, không chạy OCR. Cần tự OCR file "
        "trước khi upload, hoặc xin bản PDF gốc xuất từ máy."
    ),
    ".docx": "File .docx rỗng hoặc chỉ chứa ảnh — không có đoạn văn nào đọc được.",
}


def list_files(slug: str):
    check_slug(slug)
    return dataSourceModel.find_all(slug)


def formats(slug: str):
    """Danh sách định dạng nhận được, đã nhóm sẵn — FE dựng nhãn/bộ lọc từ đây."""
    check_slug(slug)
    return {
        "groups": dataSourceModel.FORMAT_GROUPS,
        "extensions": sorted(ALLOWED_EXTS),
        "max_size": MAX_SIZE,
    }


async def upload_file(slug: str, file: UploadFile):
    """Upload 1 file nguồn — trùng tên thì ghi đè (cập nhật bản mới)."""
    check_slug(slug)
    name = dataSourceModel.safe_name(file.filename or "")
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Chưa nhận định dạng '{ext or '?'}'. Đang nhận: "
                f"{', '.join(sorted(ALLOWED_EXTS))}"
            ),
        )
    raw = await file.read()
    if len(raw) > MAX_SIZE:
        raise HTTPException(status_code=422, detail="File vượt giới hạn 10 MB")

    error = dataSourceModel.validate(ext, raw)
    if error:
        raise HTTPException(status_code=422, detail=error)

    # Trích thử TRƯỚC khi ghi. File lọt vào mà không trích được chữ nào thì Data Builder
    # gửi tài liệu rỗng cho model, model bịa sạch từ đầu tới cuối, và bộ dữ liệu sinh ra
    # trông vẫn bình thường — không có gì báo sai. Chặn ngay lúc người dùng còn đang
    # nhìn màn hình upload và còn xử lý được.
    text, warning = _probe(ext, raw)
    if len(text.strip()) < MIN_USEFUL_CHARS:
        raise HTTPException(
            status_code=422,
            detail=_EXTRACT_HINT.get(
                ext, f"Không trích được nội dung từ file này (chỉ đọc được {len(text.strip())} ký tự)."
            ),
        )
    saved = dataSourceModel.save(slug, name, raw)
    # Cảnh báo đi kèm file vừa lưu, không phải lỗi: file vẫn dùng được, chỉ là dùng
    # được ít hơn người upload tưởng.
    return {**saved, "warning": warning} if warning else saved


def _probe(ext: str, raw: bytes) -> tuple[str, Optional[str]]:
    """Trích text từ bytes chưa ghi đĩa + cảnh báo nếu đọc thiếu.

    pypdf/python-docx chỉ nhận đường dẫn nên phải ghi tạm; làm luôn ở đây để chỉ tốn
    một lần đọc file cho cả việc kiểm lẫn việc đo độ phủ trang.
    """
    if ext not in dataSourceModel.BINARY_EXTS:
        text = (
            dataSourceModel._html_text(raw)
            if ext in dataSourceModel.MARKUP_EXTS
            else dataSourceModel.decode_text(raw)
        )
        return text, None

    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)
    try:
        text = dataSourceModel.extract_text(tmp_path)
        warning = pdf_coverage(tmp_path) if ext == ".pdf" else None
        return text, warning
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Không đọc được file {ext}: {e}")
    finally:
        tmp_path.unlink(missing_ok=True)


def _resolve(slug: str, name: str) -> Path:
    p = dataSourceModel.resolve(slug, name)
    if p is None:
        raise HTTPException(status_code=404, detail=f"File '{name}' không tồn tại")
    return p


def file_content(slug: str, name: str):
    """Nội dung file (text) — dùng cho preview trên UI."""
    check_slug(slug)
    return dataSourceModel.read_text(_resolve(slug, name))


def delete_file(slug: str, name: str):
    check_slug(slug)
    dataSourceModel.delete(_resolve(slug, name))
    return {"ok": True, "deleted": name}
