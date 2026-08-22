# Sơ đồ thực thể – liên kết (ERD) — Eval Platform

Dựng theo [init/01-schema.sql](init/01-schema.sql) — 22 bảng. Mở file này trong
VS Code (có sẵn preview Mermaid) hoặc trên GitHub để xem sơ đồ được render.

Datasets **không** nằm trong Postgres: golden dataset + dataset rows lưu trên
MongoDB Atlas (`evaldb.datasets`, `evaldb.dataset_rows`). Các cột `dataset_code`
ở đây là tham chiếu mềm sang đó.

## Auth

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : "phiên refresh còn sống"
    USERS ||--o{ AUTH_TOKENS : "token dùng một lần"
    USERS |o--o{ MEMBERS : "tài khoản đăng nhập (nullable)"

    USERS {
        text id PK
        text email UK "luôn lowercase"
        text name
        text password_hash "argon2id"
        timestamptz email_verified_at "NULL = chưa xác thực"
        text status "active | disabled"
        boolean is_superuser "chỉ cấp bằng CLI create_user"
        timestamptz created_at
        timestamptz last_login_at
    }
    AUTH_SESSIONS {
        text id PK
        text user_id FK
        text refresh_hash UK "sha256, không lưu token thô"
        timestamptz issued_at
        timestamptz expires_at
        timestamptz revoked_at
        text rotated_from "id phiên tiền nhiệm, phát hiện dùng lại"
        text user_agent
        text ip
    }
    AUTH_TOKENS {
        text id PK
        text user_id FK
        text kind "verify_email | reset_password"
        text token_hash UK
        timestamptz expires_at
        timestamptz used_at
    }
    MEMBERS {
        text id PK
        text project_slug FK
        text name
        text email
        text role "Owner | Admin | Editor | Viewer"
        text status "active | invited"
        text user_id FK "NULL = mời nhưng chưa có tài khoản"
    }
```

## Workspace & Setup

```mermaid
erDiagram
    PROJECTS ||--|| OVERVIEW : "1-1 thống kê"
    PROJECTS ||--o{ MEMBERS : "có"
    PROJECTS ||--o{ TAGS : "có"
    PROJECTS ||--o{ MODELS : "có"
    PROJECTS ||--o{ CONNECTORS : "có"
    PROJECTS ||--o{ EVALUATORS : "có"
    PROJECTS ||--o{ EVALUATION_SETS : "có"
    PROJECTS ||--o{ BUILDER_FEEDBACK : "có"
    EVALUATORS ||--o{ EVALUATOR_VERSIONS : "mỗi lần Save as vX.Y"
    EVALUATION_SETS ||--o{ EVALUATION_SET_VERSIONS : "mỗi lần Lưu là vX.Y"

    PROJECTS {
        text slug PK
        text name
        boolean active
        text description
        text owner_team
        timestamptz updated_at
    }
    OVERVIEW {
        text project_slug PK "FK, ON DELETE CASCADE"
        int members
        int models
        int datasets
        numeric average_score
    }
    MEMBERS {
        text id PK
        text project_slug FK
        text email UK "unique theo (project_slug, email)"
        text role
        text status
        text user_id FK
    }
    TAGS {
        text id PK
        text project_slug FK
        text name
        text color
        text kind "dataset | run | evaluator"
        text description
        timestamptz created_at
    }
    MODELS {
        text id PK
        text project_slug FK
        text name
        text code UK "unique theo (project_slug, code)"
        text provider
        text model_id
        text base_url
        text api_key "không trả raw qua API"
        numeric temperature
        int max_tokens
        numeric top_p
        int top_k
        text reasoning_effort "minimal | low | medium | high"
        jsonb stop_sequences
        boolean enabled
        text last_test
        date last_test_at
    }
    CONNECTORS {
        text id PK
        text project_slug FK
        text name
        text type
        text endpoint
        text status
        text method "GET | POST | PUT | PATCH | DELETE"
        text body_template "hỗ trợ {{input}}, {{threadId}}, {{messages}}"
        text auth_type "none | bearer | api_key | basic"
        jsonb auth_config
        jsonb headers
        text last_test
        timestamptz last_test_at
        text output_path "JSONPath lấy câu trả lời text"
    }
    EVALUATORS {
        text id PK
        text project_slug FK
        text name
        text code UK "unique theo (project_slug, code)"
        text description
        jsonb tags
        text source "system | internal"
        text status "active | draft"
        timestamptz updated_at
    }
    EVALUATOR_VERSIONS {
        text id PK
        text evaluator_id FK
        text version UK "unique theo (evaluator_id, version)"
        text note
        text skill_md "Skill Definition"
        jsonb rubrics
        jsonb reference "few-shot calibration"
        timestamptz created_at
    }
    EVALUATION_SETS {
        text id PK
        text project_slug FK
        text name
        text description
        jsonb tags
        timestamptz updated_at
    }
    EVALUATION_SET_VERSIONS {
        text id PK
        text set_id FK
        text version UK "unique theo (set_id, version)"
        text name "snapshot tên lúc lưu"
        text description
        jsonb evaluators "mảng tên metric trong bộ"
        timestamptz created_at
    }
    BUILDER_FEEDBACK {
        text project_slug PK "FK, khoá chính gộp"
        text chat_id PK
        int message_index PK
        text rating "like | dislike"
        text content
        timestamptz created_at
    }
```

## Runs — Offline & Online

```mermaid
erDiagram
    PROJECTS ||--o{ OFFLINE_EVALS : "có"
    PROJECTS ||--o{ ONLINE_EVALS : "có"
    PROJECTS ||--o{ ONLINE_SOURCES : "có"
    PROJECTS ||--o{ ONLINE_LANGFUSE_CONFIGS : "có"
    PROJECTS ||--o{ ONLINE_LANGFUSE_LOGS : "có"
    PROJECTS ||--o{ ONLINE_SESSIONS : "có"
    OFFLINE_EVALS ||--o{ OFFLINE_EVAL_RESULTS : "một dòng dataset một kết quả"
    ONLINE_EVALS ||--o{ ONLINE_EVAL_TRACES : "một production trace được chấm"
    ONLINE_SOURCES |o--o{ ONLINE_SESSIONS : "source_id (ON DELETE SET NULL)"
    ONLINE_LANGFUSE_CONFIGS ||--o{ ONLINE_LANGFUSE_LOGS : "config_id"
    ONLINE_LANGFUSE_CONFIGS ||..o{ ONLINE_SESSIONS : "langfuse_config_id (liên kết mềm)"
    CONNECTORS ||..o{ ONLINE_SESSIONS : "connector_id (liên kết mềm)"
    EVALUATION_SETS ||..o{ OFFLINE_EVALS : "evaluation_set (liên kết mềm)"

    OFFLINE_EVALS {
        text id PK
        text project_slug FK
        text name
        text dataset "tên hiển thị"
        text dataset_code "code dataset trên MongoDB"
        text evaluator_set
        text evaluation_set "id evaluation set đã chọn"
        numeric avg_score
        text status "done | running | queued | failed"
        int rows_total
        int done_count
        int pass_count "score >= 0.75"
        int fail_count
        text error
        timestamptz created_at
    }
    OFFLINE_EVAL_RESULTS {
        bigserial id PK
        text offline_eval_id FK
        int row_index UK "unique theo (offline_eval_id, row_index)"
        text row_id
        text input
        text output
        text expected
        numeric golden
        numeric judge
        jsonb criteria_scores
        jsonb criteria_reasons
        numeric score
        text verdict
        text reason
        timestamptz created_at
    }
    ONLINE_EVALS {
        text id PK
        text project_slug FK
        text name
        text source
        numeric avg_score
        text status "done | running | pending | failed"
        int progress
        jsonb insight_summary
        timestamptz started_at
        timestamptz created_at
    }
    ONLINE_EVAL_TRACES {
        bigserial id PK
        text online_eval_id FK
        text trace UK "unique theo (online_eval_id, trace)"
        text session
        text user "cột SQL viết trong ngoặc kép"
        text topic
        int turns
        text turn_type "single | multi"
        text worst_criterion
        numeric worst_pct
        text ttlt
        timestamptz event_time
        text verdict
        numeric score
        numeric judge
        text reason
        text input
        text output
        text output_text
        jsonb criteria_scores
        jsonb criteria_reasons
        timestamptz created_at
    }
    ONLINE_SOURCES {
        text id PK
        text project_slug FK
        text name
        text kind "langfuse | otlp | custom"
        text environment
        text host
        text public_key
        text secret_key "không trả raw qua API"
        text sync_schedule "daily-0130 | hourly | manual"
        boolean auto_pause
        boolean enabled
        int trace_count
        text trace_window
        timestamptz last_sync_at
        text last_test
    }
    ONLINE_LANGFUSE_CONFIGS {
        text id PK
        text project_slug FK
        text name
        text host
        text public_key
        text secret_key
        text environment
        boolean enabled
        timestamptz last_sync_at
        text last_error
        timestamptz created_at
    }
    ONLINE_LANGFUSE_LOGS {
        text id PK
        text project_slug FK
        text config_id FK
        text trace_id UK "unique theo (project_slug, config_id, trace_id)"
        text session_id
        text user_id
        text input_text
        text output_text
        jsonb metadata
        timestamptz started_at
        timestamptz created_at
    }
    ONLINE_SESSIONS {
        text id PK
        text project_slug FK
        text name
        text source_id FK
        text dataset_code "MongoDB"
        text connector_id "liên kết mềm"
        text langfuse_config_id "liên kết mềm"
        text eval_set
        text judge_model
        numeric threshold
        text sample_strategy "newest | random | failed-first"
        int sample_limit
        timestamptz time_from
        timestamptz time_to
        int target_pass_rate
        boolean alert_on_low
        text status "active | paused | draft"
        timestamptz last_run_at
        text last_result
    }
```

## Ký hiệu

| Ký hiệu | Ý nghĩa |
|---------|---------|
| `\|\|--\|\|` | Một–một (1:1) |
| `\|\|--o{` | Một–nhiều (1:N), phía `o{` là "nhiều" |
| `\|o--o{` | Không-hoặc-một – nhiều (phía cha nullable) |
| `\|\|..o{` | Liên kết mềm (tham chiếu qua giá trị, không có FK cứng) |
| **PK** | Khóa chính · **FK** khóa ngoại · **UK** unique |

## Diễn giải quan hệ

- **PROJECTS** là trung tâm: mọi bảng workspace thuộc về một project qua
  `project_slug` (FK, `ON DELETE CASCADE`). Xoá project là xoá sạch dữ liệu con.
- **USERS** là trục thứ hai, tách khỏi PROJECTS. Phân quyền nằm ở
  `members.role`, và `members.user_id` là cầu nối user ↔ project —
  `require_access` (xem `backend/app/api/deps.py`) hỏi đúng cột này. Member có
  `user_id = NULL` là người được mời nhưng chưa có tài khoản: chưa vào được.
- **PROJECTS không có cột `role`**. Cột này từng tồn tại nhưng là hằng `'Owner'`
  cho mọi project nên sai nghĩa ngay khi có đăng nhập thật.
- **Versioning**: EVALUATORS và EVALUATION_SETS chỉ giữ metadata; nội dung thật
  (skill md, rubrics, danh sách evaluator) nằm ở bảng `*_versions`, bản
  `created_at` mới nhất là current.
- **DATASETS không nằm trong Postgres** — lưu trên MongoDB Atlas. Các cột
  `dataset_code` (`offline_evals`, `online_sessions`) là tham chiếu mềm sang đó.
- **Liên kết mềm** (tham chiếu bằng giá trị, không FK cứng):
  `online_sessions.connector_id`, `online_sessions.langfuse_config_id`,
  `offline_evals.evaluation_set`. Cho phép NULL và cho phép đối tượng đích biến
  mất mà không kéo theo xoá dây chuyền.
- Quan hệ nhiều-nhiều lưu denormalized bằng JSONB:
  `evaluation_set_versions.evaluators`, `evaluators.tags`, `evaluation_sets.tags`.
