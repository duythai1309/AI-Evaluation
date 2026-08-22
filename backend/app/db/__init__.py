"""Data-access layer: PostgreSQL + MongoDB + Supabase.

Re-exports the flat helper surface so callers may use either
``from ..db import db, rows, mongo_db`` or the explicit submodules.
"""
from .postgres import (
    DATABASE_URL,
    check_slug,
    db,
    refresh_overview,
    row1,
    rows,
)
from .mongo import (
    MONGODB_DB,
    close_mongo,
    mongo_client,
    mongo_db,
)
from .supabase import supabase_client

__all__ = [
    "DATABASE_URL",
    "db",
    "rows",
    "row1",
    "check_slug",
    "refresh_overview",
    "MONGODB_DB",
    "mongo_client",
    "mongo_db",
    "close_mongo",
    "supabase_client",
]
