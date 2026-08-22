"""Model Data Source — file nguồn lưu tại backend/data_source/<project_slug>/.

Nguồn tri thức / dữ liệu thô cho Data Builder và các pipeline eval sau này.
Ở domain này "storage" là filesystem chứ không phải database.

Mọi thứ phía sau chỉ tiêu thụ TEXT: `read_text()` trả chuỗi, Data Builder nhét thẳng
vào prompt. Nên nhận thêm định dạng = viết thêm bộ trích text (xem `extract`), chứ không
phải nới danh sách đuôi file. File gốc giữ nguyên trên đĩa, trích lúc đọc — muốn đối
chiếu lại với bản gốc lúc nào cũng được.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..core.paths import ROOT_DIR
from .extract import _docx_text, _html_text, _pdf_text, decode_text

DATA_SOURCE_DIR = ROOT_DIR / "data_source"   # backend/data_source
MAX_SIZE = 10 * 1024 * 1024  # 10 MB

# Đã là text — đọc thẳng, không cần thư viện nào
TEXT_EXTS = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".xml"}
# Text nhưng đầy thẻ đánh dấu — phải bóc thẻ, không thì model đọc phải rác HTML
MARKUP_EXTS = {".html", ".htm"}
# Nhị phân — cần thư viện trích
BINARY_EXTS = {".pdf", ".docx"}

ALLOWED_EXTS = TEXT_EXTS | MARKUP_EXTS | BINARY_EXTS

# Nhóm hiển thị trên UI — FE dựng bộ lọc/nhãn từ đây thay vì hardcode lại danh sách đuôi
FORMAT_GROUPS = [
    {
        "key": "doc",
        "label": "Tài liệu",
        "desc": "Văn bản tri thức, quy định, hướng dẫn.",
        "exts": [".md", ".txt", ".pdf", ".docx", ".html", ".htm"],
    },
    {
        "key": "data",
        "label": "Dữ liệu có cấu trúc",
        "desc": "Cấu hình, bảng biểu, log.",
        "exts": [".json", ".jsonl", ".csv", ".tsv", ".yaml", ".yml", ".xml"],
    },
]


def project_dir(slug: str) -> Path:
    d = DATA_SOURCE_DIR / slug
    d.mkdir(parents=True, exist_ok=True)
    return d


def safe_name(filename: str) -> str:
    """Chỉ giữ tên file (chặn path traversal), bỏ dấu + ký tự lạ."""
    name = Path(filename).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    s = unicodedata.normalize("NFD", stem)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-.") or "file"
    return f"{s}{ext}"


def file_info(p: Path) -> dict[str, Any]:
    stat = p.stat()
    return {
        "name": p.name,
        "type": p.suffix.lstrip(".").lower(),
        "size": stat.st_size,
        "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
    }


def find_all(slug: str) -> list[dict[str, Any]]:
    d = project_dir(slug)
    files = sorted(
        (p for p in d.iterdir() if p.is_file() and p.suffix.lower() in ALLOWED_EXTS),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return [file_info(p) for p in files]


def save(slug: str, name: str, raw: bytes) -> dict[str, Any]:
    """Ghi file (trùng tên thì ghi đè) và trả metadata."""
    path = project_dir(slug) / name
    path.write_bytes(raw)
    return file_info(path)


def resolve(slug: str, name: str) -> Optional[Path]:
    """Đường dẫn file trong project — None nếu không tồn tại / sai đuôi."""
    p = project_dir(slug) / Path(name).name   # chặn path traversal
    if not p.is_file() or p.suffix.lower() not in ALLOWED_EXTS:
        return None
    return p


def extract_text(path: Path) -> str:
    """Nội dung file dưới dạng text thuần — dùng cho CẢ preview lẫn Data Builder.

    Một đường duy nhất, để thứ người dùng xem trước đúng bằng thứ model đọc. Tách hai
    đường thì sớm muộn cũng lệch, mà lệch kiểu này không ai phát hiện.
    """
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _pdf_text(path)
    if ext == ".docx":
        return _docx_text(path)
    raw = path.read_bytes()
    if ext in MARKUP_EXTS:
        return _html_text(raw)
    return decode_text(raw)


def read_text(path: Path) -> str:
    return extract_text(path)


def validate(ext: str, raw: bytes) -> Optional[str]:
    """Kiểm nội dung lúc upload — trả thông báo lỗi, None nếu hợp lệ.

    Bắt ở đây chứ không để tới lúc sinh dữ liệu: file hỏng lọt vào thì Data Builder gửi
    tài liệu rỗng cho model, model bịa từ đầu tới cuối, và bộ dữ liệu sinh ra trông vẫn
    hoàn toàn bình thường.
    """
    if ext == ".json":
        try:
            json.loads(decode_text(raw))
        except json.JSONDecodeError as e:
            return f"File JSON không hợp lệ: {e}"
    elif ext == ".jsonl":
        for i, line in enumerate(decode_text(raw).splitlines(), 1):
            if not line.strip():
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError as e:
                return f"Dòng {i} không phải JSON hợp lệ: {e}"
    elif ext in (".csv", ".tsv"):
        delim = "\t" if ext == ".tsv" else ","
        try:
            rows = list(csv.reader(io.StringIO(decode_text(raw)), delimiter=delim))
        except csv.Error as e:
            return f"File {ext} không đọc được: {e}"
        if len([r for r in rows if any(c.strip() for c in r)]) < 2:
            return f"File {ext} cần ít nhất dòng tiêu đề và 1 dòng dữ liệu"
    elif ext in (".yaml", ".yml"):
        try:
            import yaml

            yaml.safe_load(decode_text(raw))
        except Exception as e:  # yaml.YAMLError, và cả lỗi giải mã
            return f"File YAML không hợp lệ: {e}"
    return None


def delete(path: Path) -> None:
    path.unlink()
