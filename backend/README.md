# Eval Platform — Backend (Python / FastAPI)

Backend API cho frontend React clone. Cung cấp dữ liệu (members, models, datasets,
evaluators, offline/online evals…) và có thể serve luôn bản build tĩnh của frontend.

## Cài đặt

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r backend/requirements.txt
```

## Chạy

```bash
uvicorn backend.app.main:app --reload --port 8000
# hoặc
python -m backend.app.main
```

- API: `http://localhost:8000/api/health`
- **Swagger UI**: `http://localhost:8000/docs` — thử API trực tiếp, endpoint gom nhóm theo tag (Meta / Workspace / Setup / Runs / Production / Admin)
- **ReDoc**: `http://localhost:8000/redoc`
- OpenAPI schema: `http://localhost:8000/openapi.json`

## Chạy cùng frontend

**Cách 1 — dev song song** (frontend Vite + backend API):
```bash
# terminal 1
npm run dev                        # http://localhost:5175
# terminal 2
uvicorn backend.app.main:app --port 8000
```
CORS đã bật sẵn cho `localhost:5175`.

**Cách 2 — backend serve luôn frontend** (một cổng duy nhất):
```bash
npm run build                      # tạo thư mục dist/
uvicorn backend.app.main:app --port 8000
# mở http://localhost:8000  -> backend trả về SPA + phục vụ /api
```

## Cấu trúc code (layered)

`backend/app/` chia theo chức năng; mỗi file ≤ 200 dòng, một trách nhiệm rõ ràng:

```
main.py          # lắp ráp app: CORS, include routers, serve SPA, entrypoint
core/            # config, logging, paths, docs, middleware (CORS + request log)
db/              # postgres.py, mongo.py, supabase.py — kết nối + query helper
api/
  main.py        # gộp toàn bộ router (all_routers)
  routes/        # khai báo endpoint (path, method, tag, status) -> gọi services
    meta.py, workspace.py, models.py, connectors.py, evaluators.py, setup.py,
    run_eval.py, online_setup.py, data_source.py, evaluators_builder.py,
    data_builder.py, runs.py, golden.py, llm_score.py, admin.py
schemas/         # Pydantic request/response theo domain
repositories/    # toàn bộ truy vấn PostgreSQL/MongoDB theo domain
services/        # nghiệp vụ: validate, HTTPException, gọi litellm/httpx/eval_platform_evals
  judging/       # dùng chung: prompt builder + LLM judge + few-shot + resolve model
  run_eval/      # engine chấm offline; online/ — engine chấm online
  connectors/, evaluators/, golden/, metrics/ ...
builders/        # golden/ + evaluator/ + wizard/ + eval_target/ — chat/wizard builder
storage/         # data_source.py + extract.py — upload + trích xuất text
scripts/         # seed_datasets.py, seed_online_evals.py (chạy `python -m`)
```

Quy tắc: **routes không chứa logic, services không viết SQL, repositories không
raise HTTPException** (không tìm thấy trả `None`, nhiều kiểu lỗi trả tuple
`(mã lỗi, dữ liệu)` để service ánh xạ sang HTTP status).

## Endpoints chính

| Method | Path | Mô tả |
|--------|------|-------|
| GET | `/api/health` | Health check |
| GET | `/api/projects` | Danh sách project |
| GET | `/api/projects/{slug}/overview` | Thống kê workspace |
| GET | `/api/projects/{slug}/members` | Thành viên |
| GET | `/api/projects/{slug}/tags` | Tags & labels |
| GET | `/api/projects/{slug}/models` | LLM models |
| GET | `/api/projects/{slug}/connectors` | Connectors |
| GET | `/api/projects/{slug}/evaluators` | Evaluators |
| GET | `/api/projects/{slug}/evaluation-sets` | Evaluation sets |
| GET | `/api/projects/{slug}/datasets` | Datasets |
| GET | `/api/projects/{slug}/offline-evals` | Offline evals |
| GET | `/api/projects/{slug}/offline-evals/{run_id}/report` | Báo cáo run (HTML self-contained; `?download=1` tải về, `?print=1` mở hộp thoại in để lưu PDF) |
| GET | `/api/projects/{slug}/online-evals` | Online evals + counts theo status |
| POST | `/api/projects/{slug}/models` | Thêm model |
| POST | `/api/projects/{slug}/members` | Mời thành viên |
| POST | `/api/projects/{slug}/datasets` | Tạo dataset |
| DELETE | `/api/projects/{slug}/models/{id}` | Xoá model |
| POST | `/api/admin/reset` | Khôi phục dữ liệu seed |

Slug hiện tại: `greenfood-support`.

## Ghi chú

Dữ liệu lưu **thật** trên **PostgreSQL** (`docker compose up -d`; schema + seed ở
`db/init/01-schema.sql`, `02-seed.sql`) và **MongoDB Atlas** (datasets + golden
dataset). Cấu hình theo `APP_ENV` (dev | test | prod) — xem `backend/app/core/config.py`.
`/api/admin/reset` khôi phục dữ liệu về seed. Seed thêm dữ liệu demo bằng:

```bash
python -m backend.app.scripts.seed_datasets
python -m backend.app.scripts.seed_online_evals
```
