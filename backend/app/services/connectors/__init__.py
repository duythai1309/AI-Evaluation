"""Setup · Connectors service — CRUD/test endpoints + shared calling helpers.

Re-exports the public surface so callers keep importing from
``..services.connectors`` (routes, data builder, online eval).
"""
from .calling import (
    CHAT_PAGE_RE,
    _extract_output,
    _failure_reason,
    apply_connector_auth,
    render_connector_template,
    resolve_swagger_endpoint,
    sse_text,
)
from .crud import (
    connectors,
    create_connector,
    delete_connector,
    test_connector,
    update_connector,
)

__all__ = [
    "CHAT_PAGE_RE",
    "sse_text",
    "render_connector_template",
    "apply_connector_auth",
    "resolve_swagger_endpoint",
    "_extract_output",
    "_failure_reason",
    "connectors",
    "create_connector",
    "update_connector",
    "delete_connector",
    "test_connector",
]
