"""Retrieval nhẹ cho Product Guide MVP, chưa cần vector database."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

KNOWLEDGE_DIR = Path(__file__).with_name("knowledge")
CATALOG_PATH = KNOWLEDGE_DIR / "catalog.yaml"
GUIDE_PATH = KNOWLEDGE_DIR / "product_guide.md"
_HEADING_RE = re.compile(r"^#\s+.+?\s+\{#([a-z0-9_]+)\}\s*$", re.MULTILINE)
_NAVIGATION_TERMS = (
    "đi đến",
    "đi tới",
    "mở trang",
    "ở đâu",
    "đường dẫn",
    "link",
    "navigate",
    "open page",
)


def _normalized(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())
    return "".join(c for c in value if not unicodedata.combining(c))


@lru_cache(maxsize=1)
def load_catalog() -> list[dict[str, Any]]:
    raw = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    return list(raw.get("features") or [])


@lru_cache(maxsize=1)
def load_sections() -> dict[str, str]:
    text = GUIDE_PATH.read_text(encoding="utf-8")
    matches = list(_HEADING_RE.finditer(text))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[match.group(1)] = text[match.start():end].strip()
    return sections


def feature_for_query(query: str, page: str | None = None) -> dict[str, Any] | None:
    haystack = _normalized(query)
    best: tuple[int, dict[str, Any]] | None = None
    for feature in load_catalog():
        terms = [feature.get("id", ""), feature.get("name", "")]
        terms.extend(feature.get("aliases") or [])
        score = max(
            (len(_normalized(term)) for term in terms if _normalized(term) in haystack),
            default=0,
        )
        if score and (best is None or score > best[0]):
            best = (score, feature)
    if best:
        return best[1]
    if page:
        return next((f for f in load_catalog() if f.get("id") == page), None)
    return None


def knowledge_for_query(
    query: str,
    page: str | None = None,
    project_slug: str | None = None,
) -> str:
    feature = feature_for_query(query, page)
    if feature is None:
        return ""
    section = load_sections().get(str(feature.get("knowledge_section")), "")
    normalized_query = _normalized(query)
    wants_navigation = any(
        _normalized(term) in normalized_query for term in _NAVIGATION_TERMS
    )
    if not wants_navigation or not project_slug:
        return section
    route = str(feature.get("route") or "").replace("{slug}", project_slug)
    label = str(feature.get("name") or "feature")
    return (
        f"{section}\n\n"
        f"Nếu cần điều hướng, chỉ dùng link có nhãn này: [Mở {label}]({route}). "
        "Không in pathname riêng ra câu trả lời."
    ).strip()
