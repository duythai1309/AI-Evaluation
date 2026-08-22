"""Text ghép tài liệu tải từ URL vào đuôi prompt.

Dùng ở `builders/web_source.py::as_prompt_block`. `{url}` / `{text}` được điền ở call site.
"""
from __future__ import annotations

# Cùng định dạng với file đính kèm để model không phân biệt nguồn.
SOURCE_BLOCK = "\n\n[Tài liệu tải từ {url}]\n```\n{text}\n```"
