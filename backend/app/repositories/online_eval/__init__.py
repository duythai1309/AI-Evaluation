"""Repository Online Eval — online_sources, online_sessions, online_evals (PostgreSQL).

- online_sources:  kết nối Langfuse/OTLP để kéo trace production (secret không trả raw).
- online_sessions: cấu hình chấm liên tục (nguồn + lấy mẫu + judge + ngưỡng).
- online_evals:    từng lần chạy sinh ra từ phiên (trang Production · Online Eval).

Re-export toàn bộ tên public để caller dùng `from ..repositories.online_eval import <name>`.
"""
from .columns import ensure_online_columns
from .sources import (
    SOURCE_COLS,
    create_source,
    delete_source,
    find_source_host,
    find_source_secret,
    find_sources,
    save_source_test,
    touch_source_sync,
    update_source,
)
from .langfuse import (
    create_langfuse_config,
    find_langfuse_config,
    find_langfuse_configs,
    find_langfuse_logs,
    save_langfuse_error,
    touch_langfuse_sync,
    update_langfuse_config,
    upsert_langfuse_log,
)
from .sessions import (
    SESSION_COLS,
    create_session,
    delete_session,
    find_session,
    find_sessions,
    save_session_result,
    update_session,
)
from .runs import (
    create_run,
    delete_run,
    fail_run,
    find_run,
    find_runs,
    finish_run,
    save_insight,
    set_run_progress,
)
from .traces import find_run_traces, upsert_run_trace

__all__ = [
    "ensure_online_columns",
    "SOURCE_COLS",
    "create_source",
    "delete_source",
    "find_source_host",
    "find_source_secret",
    "find_sources",
    "save_source_test",
    "touch_source_sync",
    "update_source",
    "create_langfuse_config",
    "find_langfuse_config",
    "find_langfuse_configs",
    "find_langfuse_logs",
    "save_langfuse_error",
    "touch_langfuse_sync",
    "update_langfuse_config",
    "upsert_langfuse_log",
    "SESSION_COLS",
    "create_session",
    "delete_session",
    "find_session",
    "find_sessions",
    "save_session_result",
    "update_session",
    "create_run",
    "delete_run",
    "fail_run",
    "find_run",
    "find_runs",
    "finish_run",
    "save_insight",
    "set_run_progress",
    "upsert_run_trace",
    "find_run_traces",
]
