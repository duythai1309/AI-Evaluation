-- =====================================================================
-- Eval Platform — PostgreSQL schema
-- Ánh xạ từ backend/seed.json. Chạy tự động khi container init lần đầu.
-- =====================================================================

-- ---------- Projects ----------
-- Không có cột role: vai trò của người dùng trong project nằm ở members.role,
-- lấy ra bằng join. Cột role cũ ở đây là hằng 'Owner' cho mọi project nên sai
-- nghĩa ngay khi có đăng nhập thật.
CREATE TABLE projects (
    slug         TEXT PRIMARY KEY,
    name         TEXT        NOT NULL,
    active       BOOLEAN     NOT NULL DEFAULT TRUE,
    description  TEXT,
    owner_team   TEXT,                -- team vận hành project (form Create project)
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Thống kê overview (1-1 với project). average_score tính runtime,
-- ở đây lưu snapshot cho tiện hiển thị.
CREATE TABLE overview (
    project_slug   TEXT PRIMARY KEY REFERENCES projects(slug) ON DELETE CASCADE,
    members        INTEGER NOT NULL DEFAULT 0,
    models         INTEGER NOT NULL DEFAULT 0,
    datasets       INTEGER NOT NULL DEFAULT 0,
    average_score  NUMERIC(5,2) NOT NULL DEFAULT 0
);

-- ---------- Auth ----------
CREATE TABLE users (
    id                TEXT PRIMARY KEY,
    email             TEXT NOT NULL UNIQUE,             -- luôn lưu lowercase
    name              TEXT NOT NULL,
    password_hash     TEXT NOT NULL,                    -- argon2id
    email_verified_at TIMESTAMPTZ,                      -- NULL = chưa xác thực
    status            TEXT NOT NULL DEFAULT 'active',   -- active | disabled
    is_superuser      BOOLEAN NOT NULL DEFAULT FALSE,   -- chỉ cấp bằng CLI create_user
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login_at     TIMESTAMPTZ
);

-- Một dòng = một refresh token còn sống. Lưu sha256, KHÔNG lưu token thô.
CREATE TABLE auth_sessions (
    id           TEXT PRIMARY KEY,
    user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    refresh_hash TEXT NOT NULL UNIQUE,
    issued_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    revoked_at   TIMESTAMPTZ,
    rotated_from TEXT,                    -- id phiên tiền nhiệm, để phát hiện dùng lại
    user_agent   TEXT,
    ip           TEXT
);

-- Token dùng một lần: xác thực email và đặt lại mật khẩu.
CREATE TABLE auth_tokens (
    id         TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT NOT NULL CHECK (kind IN ('verify_email', 'reset_password')),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    used_at    TIMESTAMPTZ
);

-- Assistant toàn cục — session thuộc đồng thời user và project; message được
-- persist để tiếp tục sau refresh/restart thay vì giữ history trong RAM.
CREATE TABLE assistant_sessions (
    id             TEXT PRIMARY KEY,
    project_slug   TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    user_id        TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title          TEXT NOT NULL DEFAULT 'Cuộc trò chuyện mới',
    status         TEXT NOT NULL DEFAULT 'active'
                   CHECK (status IN ('active', 'archived')),
    model_code     TEXT,
    prompt_version TEXT NOT NULL DEFAULT 'v3',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE assistant_messages (
    id               TEXT PRIMARY KEY,
    session_id       TEXT NOT NULL REFERENCES assistant_sessions(id) ON DELETE CASCADE,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'tool')),
    content          TEXT NOT NULL,
    context_snapshot JSONB,
    status           TEXT NOT NULL DEFAULT 'completed'
                     CHECK (status IN ('streaming', 'completed', 'failed', 'canceled')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE assistant_tool_calls (
    id                TEXT PRIMARY KEY,
    session_id        TEXT NOT NULL REFERENCES assistant_sessions(id) ON DELETE CASCADE,
    name              TEXT NOT NULL,
    arguments         JSONB NOT NULL DEFAULT '{}'::jsonb,
    execution_context JSONB,
    result            JSONB,
    status            TEXT NOT NULL DEFAULT 'running'
                      CHECK (status IN ('proposed', 'approved', 'running', 'succeeded', 'failed', 'skipped')),
    requires_approval BOOLEAN NOT NULL DEFAULT FALSE,
    approved_by       TEXT REFERENCES users(id) ON DELETE SET NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at       TIMESTAMPTZ
);

CREATE INDEX idx_assistant_sessions_owner
    ON assistant_sessions(project_slug, user_id, updated_at DESC);
CREATE INDEX idx_assistant_messages_session
    ON assistant_messages(session_id, created_at, id);
CREATE INDEX idx_assistant_tool_calls_session
    ON assistant_tool_calls(session_id, created_at, id);

-- ---------- Workspace ----------
-- members là bảng phân quyền thật: user_id link tới tài khoản đăng nhập, role
-- quyết định được làm gì trong project.
CREATE TABLE members (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'Viewer',
    status        TEXT NOT NULL DEFAULT 'invited',
    user_id       TEXT REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE (project_slug, email)
);

CREATE TABLE tags (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    color         TEXT,
    kind          TEXT NOT NULL DEFAULT 'dataset',  -- dataset | run | evaluator
    description   TEXT,                             -- tuỳ chọn, hiện khi hover nhãn
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- Setup ----------
CREATE TABLE models (
    id               TEXT PRIMARY KEY,
    project_slug     TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name             TEXT NOT NULL,
    code             TEXT NOT NULL,
    provider         TEXT NOT NULL DEFAULT 'OpenAI',
    model_id         TEXT NOT NULL,
    base_url         TEXT,                -- tuỳ chọn, NULL = endpoint mặc định của provider
    api_key          TEXT,                -- API key riêng của model (không trả raw qua API)
    -- Tham số nâng cao (NULL = dùng default của provider)
    temperature      NUMERIC(3,2) CHECK (temperature BETWEEN 0 AND 2),
    max_tokens       INTEGER      CHECK (max_tokens > 0),
    top_p            NUMERIC(3,2) CHECK (top_p BETWEEN 0 AND 1),
    top_k            INTEGER      CHECK (top_k > 0),
    reasoning_effort TEXT         CHECK (reasoning_effort IN ('minimal', 'low', 'medium', 'high')),
    stop_sequences   JSONB,               -- mảng chuỗi, vd '["\n\n", "END"]'
    enabled          BOOLEAN NOT NULL DEFAULT FALSE,
    last_test        TEXT DEFAULT '-',
    last_test_at     DATE,
    UNIQUE (project_slug, code)
);

CREATE TABLE connectors (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    type          TEXT NOT NULL DEFAULT 'http',
    endpoint      TEXT,
    status        TEXT NOT NULL DEFAULT 'disconnected',
    -- Các field phục vụ form "New endpoint" + test call
    method        TEXT NOT NULL DEFAULT 'POST',   -- GET | POST | PUT | PATCH | DELETE
    body_template TEXT,                           -- template JSON/text, hỗ trợ {{input}}, {{threadId}}, {{messages}}
    auth_type     TEXT NOT NULL DEFAULT 'none',   -- none | bearer | api_key | basic
    auth_config   JSONB NOT NULL DEFAULT '{}',    -- config auth (client nên mask giá trị nhạy cảm)
    headers       JSONB NOT NULL DEFAULT '{}',    -- HTTP headers bổ sung khi gọi endpoint
    last_test     TEXT DEFAULT '-',               -- "1.2 s" khi Healthy | lý do lỗi khi Unhealthy
    last_test_at  TIMESTAMPTZ,                    -- thời điểm test gần nhất
    output_path   TEXT                            -- JSONPath lấy câu trả lời text, vd $.choices[0].message.content
);

-- Evaluator library (trang Setup / Evaluators)
-- source: 'system' = nạp tay từ backend/metrics (scripts/import_metrics.py) hoặc seed,
--         'internal' = upload zip / soạn từ template trên UI.
-- App ĐỌC evaluator từ hai bảng này, không quét backend/metrics/ lúc chạy.
-- Nội dung (skill md, rubrics, reference) versioned ở bảng evaluator_versions.
CREATE TABLE evaluators (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    code          TEXT NOT NULL,
    description   TEXT,
    tags          JSONB NOT NULL DEFAULT '[]',   -- nhãn hiển thị/lọc, vd ["metric","grounding"]
    source        TEXT NOT NULL DEFAULT 'internal',  -- system | internal
    status        TEXT NOT NULL DEFAULT 'draft',     -- active | draft (chỉ active vào run setup)
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (project_slug, code)
);

-- Mỗi lần "Save as vX.Y" tạo 1 dòng mới — bản mới nhất (created_at) là current.
CREATE TABLE evaluator_versions (
    id            TEXT PRIMARY KEY,
    evaluator_id  TEXT NOT NULL REFERENCES evaluators(id) ON DELETE CASCADE,
    version       TEXT NOT NULL,                 -- v1.0, v2.4, v2.4.1...
    note          TEXT,                          -- ghi chú thay đổi của version
    skill_md      TEXT NOT NULL DEFAULT '',      -- [name].md — Skill Definition
    rubrics       JSONB,                         -- {outputFormat, passThreshold, errorLocalization, criteria}
    reference     JSONB,                         -- {examples: [...]} few-shot calibration (optional)
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (evaluator_id, version)
);
CREATE INDEX idx_evaluator_versions ON evaluator_versions(evaluator_id, created_at DESC);

-- Evaluation Set (trang Setup / Evaluation Set) — bộ tiêu chí gồm nhiều evaluator.
-- Nội dung versioned ở evaluation_set_versions — "Lưu là vX.Y" tạo snapshot mới.
CREATE TABLE evaluation_sets (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    description   TEXT,
    tags          JSONB NOT NULL DEFAULT '[]',
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE evaluation_set_versions (
    id            TEXT PRIMARY KEY,
    set_id        TEXT NOT NULL REFERENCES evaluation_sets(id) ON DELETE CASCADE,
    version       TEXT NOT NULL,                 -- v1.0, v3.1...
    name          TEXT NOT NULL,                 -- snapshot tên tại thời điểm lưu
    description   TEXT,
    evaluators    JSONB NOT NULL DEFAULT '[]',   -- mảng tên metric/evaluator trong bộ
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (set_id, version)
);
CREATE INDEX idx_evalset_versions ON evaluation_set_versions(set_id, created_at DESC);

-- ---------- Runs ----------
-- Datasets lưu trên MongoDB Atlas (evaldb.datasets + evaldb.dataset_rows),
-- không còn bảng datasets trong Postgres.
CREATE TABLE offline_evals (
    id             TEXT PRIMARY KEY,
    project_slug   TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name           TEXT NOT NULL,
    dataset        TEXT,                 -- tên dataset hiển thị
    dataset_code   TEXT,                 -- code dataset (MongoDB)
    evaluator_set  TEXT,                 -- mô tả evaluators của run
    evaluation_set TEXT,                 -- id evaluation set đã chọn (nếu có)
    avg_score      NUMERIC(4,3),
    status         TEXT NOT NULL DEFAULT 'queued',    -- done | running | queued | failed
    rows_total     INTEGER,
    done_count     INTEGER DEFAULT 0,    -- tiến độ khi running
    pass_count     INTEGER DEFAULT 0,    -- score >= 0.75
    fail_count     INTEGER DEFAULT 0,
    error          TEXT,
    created_at     TIMESTAMPTZ
);

CREATE TABLE offline_eval_results (
    id               BIGSERIAL PRIMARY KEY,
    offline_eval_id  TEXT NOT NULL REFERENCES offline_evals(id) ON DELETE CASCADE,
    row_index        INTEGER NOT NULL,
    row_id           TEXT,
    input            TEXT,
    output           TEXT,
    expected         TEXT,
    golden           NUMERIC(8,6),
    judge            NUMERIC(8,6),
    criteria_scores  JSONB NOT NULL DEFAULT '{}'::jsonb,
    criteria_reasons JSONB NOT NULL DEFAULT '{}'::jsonb,
    score            NUMERIC(8,6),
    verdict          TEXT,
    reason           TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (offline_eval_id, row_index)
);
CREATE INDEX idx_offline_eval_results_run ON offline_eval_results(offline_eval_id, row_index);
CREATE INDEX idx_offline_eval_results_verdict ON offline_eval_results(offline_eval_id, verdict);

-- ---------- Production ----------
CREATE TABLE online_evals (
    id             TEXT PRIMARY KEY,

    project_slug   TEXT NOT NULL
        REFERENCES projects(slug)
        ON DELETE CASCADE,

    name           TEXT NOT NULL,

    source         TEXT,

    avg_score      NUMERIC(4,3),

    status         TEXT NOT NULL DEFAULT 'pending',
    -- done | running | pending | failed

    progress       INTEGER,

    insight_summary JSONB,

    started_at     TIMESTAMPTZ,

    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);


-- ---------- Online Eval Trace ----------
-- Một row = một production trace được LLM Judge chấm.
--
-- Quan hệ:
--
-- online_evals 1 -------- N online_eval_traces

CREATE TABLE online_eval_traces (
    id                  BIGSERIAL PRIMARY KEY,

    -- ---------- Relationship ----------
    online_eval_id      TEXT NOT NULL
        REFERENCES online_evals(id)
        ON DELETE CASCADE,

    -- ---------- Trace information ----------
    trace               TEXT NOT NULL,
    session             TEXT,

    "user"              TEXT,

    topic               TEXT,

    turns               INTEGER NOT NULL DEFAULT 1,

    turn_type           TEXT,
    -- single | multi

    -- ---------- Worst criterion ----------
    worst_criterion     TEXT,

    worst_pct           NUMERIC(5,2),

    -- ---------- Performance ----------
    ttlt                TEXT,

    event_time          TIMESTAMPTZ,

    -- ---------- Evaluation result ----------
    verdict             TEXT,

    score               NUMERIC(6,4),

    -- Điểm judge tổng nếu backend có giá trị riêng
    judge               NUMERIC(6,4),

    reason              TEXT,

    -- ---------- Model interaction ----------
    input               TEXT,

    output              TEXT,

    output_text         TEXT,

    -- ---------- LLM Judge result ----------
    --
    -- Ví dụ:
    -- {
    --   "accuracy": 0.9,
    --   "relevance": 0.8,
    --   "completeness": 0.7
    -- }
    criteria_scores     JSONB,

    -- Ví dụ:
    -- {
    --   "accuracy": "Thông tin chính xác.",
    --   "relevance": "Trả lời đúng trọng tâm."
    -- }
    criteria_reasons    JSONB,

    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Một trace chỉ xuất hiện một lần
    -- trong cùng một evaluation.
    UNIQUE (online_eval_id, trace)
);


-- =====================================================================
-- Index
-- =====================================================================

-- Lấy toàn bộ trace của một evaluation
CREATE INDEX idx_online_eval_traces_eval
    ON online_eval_traces(online_eval_id);


-- Lọc trace theo verdict
-- Ví dụ: lấy tất cả trace fail
CREATE INDEX idx_online_eval_traces_verdict
    ON online_eval_traces(online_eval_id, verdict);


-- Sort/filter theo score
CREATE INDEX idx_online_eval_traces_score
    ON online_eval_traces(online_eval_id, score);


-- Tìm trace theo session
CREATE INDEX idx_online_eval_traces_session
    ON online_eval_traces(online_eval_id, session);


-- Tìm một trace cụ thể
CREATE INDEX idx_online_eval_traces_trace
    ON online_eval_traces(trace);


-- Lấy trace theo thứ tự
CREATE INDEX idx_online_eval_traces_row
    ON online_eval_traces(online_eval_id, id);


-- Nguồn dữ liệu production (trang Online Eval Setup) — Langfuse/OTLP...
CREATE TABLE online_sources (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'langfuse',   -- langfuse | otlp | custom
    environment   TEXT NOT NULL DEFAULT 'production',
    host          TEXT,
    public_key    TEXT,
    secret_key    TEXT,                               -- không trả raw qua API sau khi lưu
    sync_schedule TEXT NOT NULL DEFAULT 'daily-0130', -- daily-0130 | hourly | manual
    auto_pause    BOOLEAN NOT NULL DEFAULT TRUE,      -- tự tạm dừng khi mất kết nối
    enabled       BOOLEAN NOT NULL DEFAULT TRUE,      -- Đã kết nối / Đã tắt
    trace_count   INTEGER DEFAULT 0,
    trace_window  TEXT DEFAULT '7 ngày',
    last_sync_at  TIMESTAMPTZ,
    last_test     TEXT
);

-- Phiên đánh giá online (trang Online Eval Setup) — cấu hình chấm liên tục
CREATE TABLE online_langfuse_configs (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    host          TEXT NOT NULL,
    public_key    TEXT NOT NULL,
    secret_key    TEXT NOT NULL,
    environment   TEXT NOT NULL DEFAULT 'production',
    enabled       BOOLEAN NOT NULL DEFAULT TRUE,
    last_sync_at  TIMESTAMPTZ,
    last_error    TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE online_langfuse_logs (
    id            TEXT PRIMARY KEY,
    project_slug  TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    config_id     TEXT NOT NULL REFERENCES online_langfuse_configs(id) ON DELETE CASCADE,
    trace_id      TEXT NOT NULL,
    session_id    TEXT,
    user_id       TEXT,
    input_text    TEXT,
    output_text   TEXT,
    metadata      JSONB,
    started_at    TIMESTAMPTZ,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(project_slug, config_id, trace_id)
);

CREATE TABLE online_sessions (
    id               TEXT PRIMARY KEY,
    project_slug     TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    name             TEXT NOT NULL,
    source_id        TEXT REFERENCES online_sources(id) ON DELETE SET NULL,
    dataset_code     TEXT,
    connector_id     TEXT,
    langfuse_config_id TEXT,
    eval_set         TEXT,                            -- bộ đánh giá (label)
    judge_model      TEXT DEFAULT 'gpt-4o',
    threshold        NUMERIC(3,2) DEFAULT 0.75,
    sample_strategy  TEXT DEFAULT 'newest',           -- newest | random | failed-first
    sample_limit     INTEGER DEFAULT 100,
    time_from        TIMESTAMPTZ,
    time_to          TIMESTAMPTZ,
    target_pass_rate INTEGER DEFAULT 75,
    alert_on_low     BOOLEAN DEFAULT TRUE,
    status           TEXT NOT NULL DEFAULT 'draft',   -- active | paused | draft
    last_run_at      TIMESTAMPTZ,
    last_result      TEXT                             -- vd "pass 13%"
);

-- Feedback like/dislike cho câu trả lời của Data Builder (trang Data · Data Builder)
CREATE TABLE builder_feedback (
    project_slug   TEXT NOT NULL REFERENCES projects(slug) ON DELETE CASCADE,
    chat_id        TEXT NOT NULL,
    message_index  INTEGER NOT NULL,
    rating         TEXT NOT NULL,          -- like | dislike
    content        TEXT,                   -- text câu trả lời được đánh giá
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (project_slug, chat_id, message_index)
);

-- ---------- Index cho truy vấn theo project + lọc status ----------
CREATE INDEX idx_members_project      ON members(project_slug);
CREATE INDEX idx_members_user         ON members(user_id);
CREATE INDEX idx_auth_sessions_user   ON auth_sessions(user_id);
CREATE INDEX idx_auth_tokens_user     ON auth_tokens(user_id);
CREATE INDEX idx_tags_project         ON tags(project_slug);
CREATE INDEX idx_models_project       ON models(project_slug);
CREATE INDEX idx_connectors_project   ON connectors(project_slug);
CREATE INDEX idx_evaluators_project   ON evaluators(project_slug);
CREATE INDEX idx_evalsets_project     ON evaluation_sets(project_slug);
CREATE INDEX idx_offline_project      ON offline_evals(project_slug);
CREATE INDEX idx_online_project       ON online_evals(project_slug);
CREATE INDEX idx_online_status        ON online_evals(project_slug, status);
CREATE INDEX idx_online_langfuse_configs_project ON online_langfuse_configs(project_slug);
CREATE INDEX idx_online_langfuse_logs_project_config ON online_langfuse_logs(project_slug, config_id);
CREATE INDEX idx_online_sessions_connector ON online_sessions(project_slug, connector_id);
CREATE INDEX idx_online_sessions_langfuse ON online_sessions(project_slug, langfuse_config_id);
