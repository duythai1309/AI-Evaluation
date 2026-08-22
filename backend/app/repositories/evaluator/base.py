"""Evaluator — helper dùng chung (slug, bump version, sinh code, insert cơ bản).

Nội dung evaluator được versioned: "Save as vX.Y" tạo dòng mới trong
evaluator_versions, bản mới nhất (created_at) là current.
"""
from __future__ import annotations

import json
import re
import unicodedata
import uuid
from typing import Any, Optional

EVAL_COLS = "id, name, code, description, tags, source, status, updated_at"


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFD", name)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "evaluator"


def next_version(version: Optional[str]) -> str:
    """v2.4 -> v2.5, v2.4.1 -> v2.4.2, thiếu/lạ -> v1.1 (bump segment cuối)."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (version or "").strip())
    if not m:
        return "v1.1"
    parts = m.group(1).split(".")
    parts[-1] = str(int(parts[-1]) + 1)
    return "v" + ".".join(parts)


def _unique_code(conn, slug: str, base: str) -> str:
    code, n = base, 2
    while conn.execute(
        "SELECT 1 FROM evaluators WHERE project_slug = %s AND code = %s", (slug, code)
    ).fetchone():
        code, n = f"{base}-{n}", n + 1
    return code


def _insert(
    conn,
    slug: str,
    *,
    name: str,
    code: str,
    description: Optional[str],
    tags: list[str],
    source: str,
    status: str,
    version: str,
    note: Optional[str],
    skill_md: str,
    rubrics: Optional[dict],
    reference: Optional[dict],
) -> dict[str, Any]:
    ev = conn.execute(
        f"""
        INSERT INTO evaluators (id, project_slug, name, code, description, tags, source, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {EVAL_COLS}
        """,
        (
            f"ev-{uuid.uuid4().hex[:8]}", slug, name, code, description,
            json.dumps(tags), source, status,
        ),
    ).fetchone()
    conn.execute(
        """
        INSERT INTO evaluator_versions (id, evaluator_id, version, note, skill_md, rubrics, reference)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            f"evv-{uuid.uuid4().hex[:8]}", ev["id"], version, note, skill_md,
            json.dumps(rubrics) if rubrics is not None else None,
            json.dumps(reference) if reference is not None else None,
        ),
    )
    return ev
