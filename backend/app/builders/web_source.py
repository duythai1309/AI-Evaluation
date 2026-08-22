"""Tải nội dung tài liệu từ URL người dùng dán vào khung chat.

Trước đây system prompt bảo model hỏi "nguồn tài liệu tham chiếu", người dùng dán
link vào, và KHÔNG AI tải nó — model chỉ thấy một chuỗi ký tự rồi tự bịa nội dung
đằng sau. Hệ quả đo được trên 1 bộ 150 câu thật: toàn bộ số liệu ("5-7 ngày làm
việc", "10 ngày"…) đều do model nghĩ ra, và relevant_doc_ids là cái tên tự đặt.

Module này đóng lỗ đó. Vì backend đi gọi URL do người dùng nhập nên đây là bề mặt
SSRF điển hình — xem `_assert_public` để biết những gì bị chặn.
"""
from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from html import unescape
from typing import Optional
from urllib.parse import urlparse

import httpx

URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+")

MAX_URLS = 3            # số link xử lý trong 1 tin nhắn
MAX_BYTES = 2_000_000   # trần tải về
MAX_CHARS = 20_000      # trần đưa vào prompt (bằng mức file đính kèm)
TIMEOUT = 10            # giây cho 1 link
MAX_HOPS = 3            # số lần redirect được phép

# Chỉ nhận nội dung dạng văn bản. PDF/ảnh/binary bỏ qua — nhét vào prompt vô nghĩa.
ALLOWED_PREFIXES = ("text/", "application/json", "application/xml", "application/xhtml")

# Khai báo đúng mình là ai. Đo thật trên vi.wikipedia.org: UA trống nghĩa
# ("EvalPlatform/1.0") bị 403, UA giả trình duyệt Chrome cũng 403, chỉ UA có mô tả
# kèm đường dẫn liên hệ mới được 200 — nhiều site lớn yêu cầu đúng dạng này.
HEADERS = {
    "User-Agent": (
        "EvalPlatform-DataBuilder/1.0 "
        "(golden dataset builder; +https://github.com/Kaistory/Eval-platform)"
    ),
    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
    "Accept-Language": "vi,en;q=0.8",
}


@dataclass
class FetchedSource:
    url: str
    text: str = ""
    error: Optional[str] = None
    truncated: bool = False


def _assert_public(host: str) -> None:
    """Chặn SSRF: từ chối mọi host phân giải ra địa chỉ nội bộ.

    Chặn loopback (127.x, ::1), mạng riêng (10.x, 172.16-31.x, 192.168.x), link-local
    (169.254.x — cửa vào metadata của cloud), multicast và dải dành riêng.

    Hạn chế còn lại: giữa lúc kiểm và lúc httpx tự phân giải lại có một khe hở
    (DNS rebinding). Bịt hẳn thì phải ghim IP và tự đặt SNI — chưa đáng ở công cụ
    nội bộ này, nhưng ghi ra đây để biết mà cân nhắc khi deploy ra ngoài.
    """
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise ValueError(f"không phân giải được tên miền ({e.strerror or e})")
    for *_, sockaddr in infos:
        ip = ipaddress.ip_address(sockaddr[0])
        if (
            ip.is_private or ip.is_loopback or ip.is_link_local
            or ip.is_reserved or ip.is_multicast or ip.is_unspecified
        ):
            raise ValueError(f"địa chỉ nội bộ bị chặn ({ip})")


def _html_to_text(html: str) -> str:
    """Bóc thẻ HTML thành văn bản thô — đủ dùng, không thêm phụ thuộc.

    Bỏ hẳn script/style/noscript (nội dung của chúng là mã, không phải tài liệu),
    đổi thẻ ngắt dòng thành xuống dòng thật để đoạn văn không bị dính liền.
    """
    html = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1\s*>", " ", html)
    html = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</li>|</tr>|</h[1-6]>", "\n", html)
    text = unescape(re.sub(r"(?s)<[^>]+>", " ", html))
    # &nbsp; thành U+00A0: nhìn giống dấu cách nhưng KHÁC ký tự, để nguyên thì
    # must_contain chép từ đáp án ra sẽ không khớp nổi.
    text = re.sub(r"[ \t\r\f\v   ]+", " ", text)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()


def fetch_url(url: str) -> FetchedSource:
    """Tải 1 URL về dạng văn bản. Không bao giờ ném lỗi — hỏng thì trả `error`."""
    try:
        for _ in range(MAX_HOPS + 1):
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                return FetchedSource(url, error="chỉ hỗ trợ http/https")
            if not parsed.hostname:
                return FetchedSource(url, error="URL không hợp lệ")
            _assert_public(parsed.hostname)

            with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
                resp = client.get(url, headers=HEADERS)
            # Tự đi từng chặng redirect để kiểm SSRF LẠI ở mỗi chặng — bật
            # follow_redirects là mất kiểm soát, 302 về 127.0.0.1 sẽ lọt.
            if resp.is_redirect and resp.headers.get("location"):
                url = str(resp.next_request.url) if resp.next_request else resp.headers["location"]
                continue

            if resp.status_code >= 400:
                return FetchedSource(url, error=f"HTTP {resp.status_code}")
            ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype and not ctype.startswith(ALLOWED_PREFIXES):
                return FetchedSource(url, error=f"không phải văn bản ({ctype})")

            body = resp.content[:MAX_BYTES]
            raw = body.decode(resp.encoding or "utf-8", errors="replace")
            text = _html_to_text(raw) if "html" in ctype else raw.strip()
            if not text:
                return FetchedSource(url, error="trang không có nội dung văn bản")
            return FetchedSource(
                url, text=text[:MAX_CHARS], truncated=len(text) > MAX_CHARS
            )
        return FetchedSource(url, error=f"quá {MAX_HOPS} lần chuyển hướng")
    except ValueError as e:                       # _assert_public
        return FetchedSource(url, error=str(e))
    except httpx.HTTPError as e:
        return FetchedSource(url, error=f"{type(e).__name__}")


def fetch_sources(message: str) -> list[FetchedSource]:
    """Tải mọi URL xuất hiện trong tin nhắn (tối đa MAX_URLS, bỏ trùng)."""
    seen: list[str] = []
    for url in URL_RE.findall(message or ""):
        url = url.rstrip(".,;:")  # dấu câu cuối câu hay dính vào link
        if url not in seen:
            seen.append(url)
    return [fetch_url(u) for u in seen[:MAX_URLS]]


def as_prompt_block(sources: list[FetchedSource]) -> str:
    """Ghép các tài liệu tải được vào đuôi tin nhắn, cùng định dạng file đính kèm."""
    from ..prompt.web_source import SOURCE_BLOCK

    parts = [SOURCE_BLOCK.format(url=s.url, text=s.text) for s in sources if s.text]
    return "".join(parts)
