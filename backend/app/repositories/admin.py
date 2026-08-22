"""Repository Admin — thao tác quản trị trên toàn bộ dữ liệu PostgreSQL."""
from __future__ import annotations

from ..db import db


def reset(seed_sql: str) -> None:
    """Xoá toàn bộ dữ liệu và nạp lại seed trong cùng một transaction."""
    with db() as conn:
        conn.execute(
            """
            TRUNCATE projects, overview, members, tags, models, connectors,
                     evaluators, evaluation_sets, offline_evals, online_evals
            CASCADE
            """
        )
        conn.execute(seed_sql)
