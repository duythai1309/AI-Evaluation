"""
Cấu hình Swagger UI / OpenAPI cho Eval Platform API.

Tách riêng khỏi main.py để chỉnh giao diện docs (mô tả, nhóm tag,
tham số hiển thị) mà không đụng vào code routes.
"""

# Mô tả hiển thị ở đầu trang /docs
DESCRIPTION = """
API backend cho **Eval Platform** — dữ liệu lưu trên **PostgreSQL**
(`docker compose up -d`; schema + seed trong `db/init/`) + **MongoDB Atlas**
(golden dataset).

* **Meta** — health, project, overview
* **Workspace** — members, tags
* **Setup** — models, connectors, evaluators, evaluation-sets
* **Runs** — datasets, offline-evals, chạy LLM-as-a-Judge
* **Golden Dataset** — ground-truth items đã review (MongoDB)
* **Production** — online-evals
* **Admin** — reset dữ liệu về seed
"""

# Nhóm endpoint trong Swagger UI (thứ tự ở đây = thứ tự hiển thị)
TAGS_METADATA = [
    {"name": "Meta", "description": "Health check, thông tin project và thống kê overview."},
    {"name": "Workspace", "description": "Thành viên và tags/labels."},
    {"name": "Setup · LLM Models", "description": "Khai báo model chấm điểm: provider, model_id, api_key, tham số nâng cao."},
    {"name": "Setup · Connectors", "description": "Kết nối tới agent/bot cần đánh giá: endpoint, method, body template ({{input}}, {{threadId}}, {{messages}}), auth, headers + test call."},
    {"name": "Setup · Evaluators", "description": "Các evaluator (llm-judge, classifier, heuristic)."},
    {"name": "Setup · Evaluation Sets", "description": "Bộ evaluator dùng chung cho runs."},
    {"name": "Runs", "description": "Datasets và offline evaluations."},
    {"name": "Golden Dataset", "description": "Ground-truth items đã được người review, lưu trên MongoDB Atlas. Import seed từ backend/datasets/golden_dataset.jsonl (idempotent)."},
    {"name": "Production", "description": "Online evaluations (kèm counts theo status)."},
    {"name": "Admin", "description": "Thao tác quản trị dữ liệu."},
]

# Kwargs truyền thẳng vào FastAPI(...) — gom toàn bộ cấu hình docs một chỗ
FASTAPI_DOCS_KWARGS = dict(
    title="Eval Platform API",
    description=DESCRIPTION,
    version="2.0.0",
    contact={"name": "Eval Platform", "url": "https://github.com/Kaistory/Eval-platform"},
    license_info={"name": "MIT"},
    openapi_tags=TAGS_METADATA,
    docs_url="/docs",       # Swagger UI
    redoc_url="/redoc",     # ReDoc
    swagger_ui_parameters={"defaultModelsExpandDepth": -1, "docExpansion": "list"},
)
