"""
api.main — tổng hợp các APIRouter theo domain thành một danh sách include.

Thứ tự trong `all_routers` = thứ tự include vào app, giữ nguyên như legacy
`server/routes/__init__.py` để bảo toàn hợp đồng path công khai.
"""
from __future__ import annotations

from .routes import (
    admin,
    assistant,
    auth,
    connectors,
    data_builder,
    data_source,
    evaluators,
    evaluators_builder,
    golden,
    llm_score,
    meta,
    models,
    online_setup,
    run_eval,
    runs,
    setup,
    workspace,
    voice_eval,
)

# Router auth include RIÊNG trong main.py, KHÔNG gắn dependency phân quyền —
# đăng nhập/đăng ký phải vào được khi chưa có phiên.
auth_router = auth.router

all_routers = [
    meta.router,
    assistant.router,
    workspace.router,
    models.router,
    connectors.router,
    evaluators.router,
    setup.router,
    run_eval.router,
    online_setup.router,
    data_source.router,
    evaluators_builder.router,
    data_builder.router,
    runs.router,
    golden.router,
    llm_score.router,
    admin.router,
    voice_eval.router,
]
