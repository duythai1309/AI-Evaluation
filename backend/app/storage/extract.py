"""Trích text theo định dạng — tách khỏi phần lưu trữ filesystem.

Mọi thứ phía sau chỉ tiêu thụ TEXT: file gốc giữ nguyên trên đĩa, trích lúc đọc —
muốn đối chiếu lại với bản gốc lúc nào cũng được. Module này gom mọi bộ trích text
(PDF/DOCX/HTML) và giải mã bytes; nhận thêm định dạng = viết thêm bộ trích ở đây.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

# Ngưỡng coi như "trích ra không được gì". Không đặt 0: PDF scan vẫn hay rơi ra vài ký
# tự từ metadata hoặc số trang, mà vài ký tự thì vô dụng y như rỗng.
MIN_USEFUL_CHARS = 30


class _HtmlText(HTMLParser):
    """Bóc text khỏi HTML bằng stdlib — không kéo thêm phụ thuộc chỉ để làm việc này."""

    SKIP = {"script", "style", "head", "noscript"}
    BREAK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag in self.BREAK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def decode_text(raw: bytes) -> str:
    """Bytes -> str, thử lần lượt các bảng mã hay gặp với văn bản tiếng Việt.

    `errors="replace"` thẳng tay biến file Excel xuất ra (BOM, hoặc cp1258) thành một
    bãi dấu hỏi mà không báo gì — model vẫn đọc, vẫn sinh dữ liệu, chỉ là sinh từ rác.
    Thử đúng thứ tự thì hầu hết file thật giải mã sạch.
    """
    for enc in ("utf-8-sig", "utf-8", "cp1258", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def pdf_pages(path: Path) -> list[str]:
    """Text từng trang. Chỉ đọc LỚP CHỮ có sẵn — không OCR, trang ảnh trả chuỗi rỗng."""
    from pypdf import PdfReader

    return [(page.extract_text() or "").strip() for page in PdfReader(str(path)).pages]


def _pdf_text(path: Path) -> str:
    return "\n\n".join(p for p in pdf_pages(path) if p).strip()


# Dưới tỷ lệ này thì phần đọc được không còn đại diện cho tài liệu — 2/3 là mức mà một
# tài liệu đánh máy có vài trang phụ lục scan vẫn qua, còn bản scan kèm bìa điện tử thì
# không. Không chặn (phụ lục ảnh có thể là thứ không cần đọc), nhưng phải nói ra.
PDF_PAGE_COVERAGE_WARN = 2 / 3


def pdf_coverage(path: Path) -> Optional[str]:
    """Cảnh báo nếu nhiều trang PDF không có lớp chữ — None nếu đọc được gần hết.

    Ca này ngưỡng MIN_USEFUL_CHARS không bắt được: tài liệu 50 trang mà 47 trang là ảnh
    vẫn dư 30 ký tự từ 3 trang còn lại. Không nói ra thì Data Builder sinh dữ liệu trên
    3 trang và người dùng đinh ninh đã phủ cả 50.
    """
    pages = pdf_pages(path)
    total = len(pages)
    have = sum(1 for p in pages if p)
    if not total or have >= max(1, round(total * PDF_PAGE_COVERAGE_WARN)):
        return None
    return (
        f"Chỉ đọc được chữ ở {have}/{total} trang — {total - have} trang còn lại là ảnh "
        "(bản scan). Platform chỉ đọc lớp chữ có sẵn, không chạy OCR, nên phần đó sẽ "
        "KHÔNG tới tay model. Dữ liệu sinh ra chỉ phủ phần đọc được."
    )


def _docx_text(path: Path) -> str:
    import docx

    doc = docx.Document(str(path))
    parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    # Bảng trong .docx KHÔNG nằm trong `paragraphs`. Bỏ qua là mất nguyên các bảng biểu
    # phí / hạn mức — thường lại đúng phần chứa con số cần hỏi.
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def _html_text(raw: bytes) -> str:
    parser = _HtmlText()
    parser.feed(decode_text(raw))
    text = " ".join(parser.parts).replace(" \n ", "\n").replace(" \n", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()
