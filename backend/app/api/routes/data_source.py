"""Routes trang Data · Data Source — upload tài liệu nguồn cho Data Builder."""
from __future__ import annotations

from fastapi import APIRouter, UploadFile
from fastapi.responses import PlainTextResponse

from ...services import data_source as dataSourceController

router = APIRouter()


@router.get("/api/projects/{slug}/data-source/files", tags=["Data"])
def list_files(slug: str):
    return dataSourceController.list_files(slug)


@router.get("/api/projects/{slug}/data-source/formats", tags=["Data"])
def formats(slug: str):
    """Định dạng đang nhận, đã nhóm sẵn — FE dựng nhãn/bộ lọc từ đây."""
    return dataSourceController.formats(slug)


@router.post("/api/projects/{slug}/data-source/upload", status_code=201, tags=["Data"])
async def upload_file(slug: str, file: UploadFile):
    """Upload 1 file nguồn — trùng tên thì ghi đè (cập nhật bản mới).

    422 nếu sai định dạng, quá 10 MB, nội dung hỏng, hoặc không trích được chữ nào
    (PDF scan chẳng hạn) — thà chặn còn hơn để model sinh dữ liệu từ tài liệu rỗng.
    """
    return await dataSourceController.upload_file(slug, file)


@router.get(
    "/api/projects/{slug}/data-source/files/{name}",
    response_class=PlainTextResponse,
    tags=["Data"],
)
def file_content(slug: str, name: str):
    """Nội dung file đã quy về TEXT — đúng bằng thứ Data Builder gửi cho model."""
    return dataSourceController.file_content(slug, name)


@router.delete("/api/projects/{slug}/data-source/files/{name}", tags=["Data"])
def delete_file(slug: str, name: str):
    return dataSourceController.delete_file(slug, name)
