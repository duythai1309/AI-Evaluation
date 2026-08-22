# Gom prompt về `backend/app/prompt/` — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trích toàn bộ text prompt tĩnh (và các đoạn inline) mà code gửi cho LLM vào folder `backend/app/prompt/`, kèm README mục lục; cập nhật import ở code cũ.

**Architecture:** Mỗi domain một module trong `prompt/` chỉ chứa hằng số text. Logic (regex, config số, hàm parse, hàm dựng prompt động) ở lại chỗ cũ và import text từ `prompt/`. Không giữ shim re-export ở file cũ.

**Tech Stack:** Python, FastAPI. Chạy từ thư mục `backend/` (package gốc `app`).

## Global Constraints

- Giữ NGUYÊN VĂN nội dung prompt khi di chuyển — không sửa chữ, không sửa khoảng trắng bên trong chuỗi.
- Không đụng vào hàm dựng prompt động; chỉ thay chuỗi literal bằng import hằng số.
- `services/evaluators/templates.py` KHÔNG di chuyển (còn serve cho FE); chỉ import từ đó.
- Import nội bộ dùng relative theo tầng hiện có (vd từ `builders/golden/profile.py`: `from ...prompt.golden_builder import ...`).
- Working language tiếng Việt — tên hằng số mới bằng tiếng Anh viết hoa, khớp phong cách hiện có.

---

### Task 1: Scaffold package + `web_source.py`

**Files:**
- Create: `backend/app/prompt/__init__.py` (tạm rỗng, điền re-export ở Task 6)
- Create: `backend/app/prompt/web_source.py`
- Modify: `backend/app/builders/web_source.py`

**Interfaces:**
- Produces: `prompt.web_source.SOURCE_BLOCK_HEADER` (hoặc hằng text tương ứng dùng trong `as_prompt_block`).

- [ ] **Step 1:** Đọc `builders/web_source.py::as_prompt_block`, xác định chuỗi literal model-facing (vd `"[Tài liệu tải từ {url}]\n\`\`\`…"`). Trích phần text cố định thành hằng trong `prompt/web_source.py` (giữ f-string nội suy `{url}` ở call site nếu cần — chỉ tách phần cố định).
- [ ] **Step 2:** Sửa `builders/web_source.py` import hằng từ `..prompt.web_source` và dùng lại.
- [ ] **Step 3:** Verify: `cd backend && python -c "from app.builders.web_source import as_prompt_block; print('ok')"`
- [ ] **Step 4:** Commit: `git add backend/app/prompt backend/app/builders/web_source.py && git commit -m "refactor(prompt): tách text web_source vào prompt/"`

---

### Task 2: `evaluator_builder.py`

**Files:**
- Create: `backend/app/prompt/evaluator_builder.py`
- Modify: `backend/app/builders/evaluator/prompts.py` (bỏ 3 hằng text, GIỮ 3 regex + import MD/RUBRICS/REFERENCE nếu còn cần)
- Modify: `backend/app/builders/evaluator/builder.py` và `builders/evaluator/__init__.py` (điểm import/re-export)

**Interfaces:**
- Produces: `prompt.evaluator_builder.SYSTEM_BRIEF`, `SUMMARY_PROMPT`, `NUDGE_PROMPT`.
- Consumes: `services.evaluators.templates.{MD_TEMPLATE,RUBRICS_TEMPLATE,REFERENCE_TEMPLATE}` (import vào `prompt/evaluator_builder.py` để dựng `SYSTEM_BRIEF`).

- [ ] **Step 1:** Chuyển `SYSTEM_BRIEF` (kèm phần nối MD/RUBRICS/REFERENCE), `SUMMARY_PROMPT`, `NUDGE_PROMPT` từ `builders/evaluator/prompts.py` sang `prompt/evaluator_builder.py` NGUYÊN VĂN. Import templates từ `...services.evaluators.templates`.
- [ ] **Step 2:** Trong `builders/evaluator/prompts.py`: xoá 3 hằng đã chuyển; giữ `FILE_OPEN_RE/FENCE_LINE_RE/QUESTIONS_RE`. Nếu file khác import 3 hằng này qua `evaluator/prompts.py` hoặc `evaluator/__init__.py`, sửa import trỏ sang `...prompt.evaluator_builder`.
- [ ] **Step 2b:** `grep -rn "SYSTEM_BRIEF\|SUMMARY_PROMPT\|NUDGE_PROMPT" backend/app/builders/evaluator` để tìm mọi điểm dùng và cập nhật.
- [ ] **Step 3:** Verify: `cd backend && python -c "from app.builders.evaluator import builder; print('ok')"`
- [ ] **Step 4:** Commit: `git add ... && git commit -m "refactor(prompt): tách prompt evaluator builder vào prompt/"`

---

### Task 3: `golden_builder.py` (+ gỡ inline `BATCH_NUDGE`)

**Files:**
- Create: `backend/app/prompt/golden_builder.py`
- Modify: `backend/app/builders/golden/prompts.py` (bỏ text, GIỮ config số `BATCH_SIZE`, `DIFFICULTIES`, mixes, `NEAR_DUP_RATIO`…)
- Modify: `backend/app/builders/golden/profile.py` (import `SYSTEM_BRIEF/SYSTEM_TAIL/SUMMARY_PROMPT`)
- Modify: `backend/app/builders/golden/batch.py` (thay chuỗi inline dòng ~89–91 bằng `BATCH_NUDGE`)
- Modify: `backend/app/builders/golden/__init__.py` (re-export nếu có)

**Interfaces:**
- Produces: `prompt.golden_builder.{DATASET_TEMPLATE, SYSTEM_BRIEF, SYSTEM_TAIL, SUMMARY_PROMPT, BATCH_NUDGE}`.

- [ ] **Step 1:** Chuyển `DATASET_TEMPLATE`, `SYSTEM_BRIEF` (kèm nối `DATASET_TEMPLATE + "\n"`), `SYSTEM_TAIL`, `SUMMARY_PROMPT` sang `prompt/golden_builder.py` NGUYÊN VĂN.
- [ ] **Step 2:** Thêm hằng `BATCH_NUDGE = "Bạn chưa trả về file. Trả về ĐÚNG 1 block \`\`\`file:golden_dataset.json\`\`\` như yêu cầu trên, không kèm chữ nào khác."` vào `prompt/golden_builder.py` (ghép đúng nguyên văn 3 mảnh ở `batch.py:89-91`).
- [ ] **Step 3:** `builders/golden/prompts.py`: xoá các hằng text đã chuyển; giữ toàn bộ hằng config số. `profile.py`: đổi import sang `from ...prompt.golden_builder import SYSTEM_BRIEF, SYSTEM_TAIL, SUMMARY_PROMPT`. `batch.py`: import `BATCH_NUDGE`, thay literal ở `llm_chat(chat_id, BATCH_NUDGE, config)`.
- [ ] **Step 3b:** `grep -rn "DATASET_TEMPLATE\|SYSTEM_BRIEF\|SYSTEM_TAIL\|SUMMARY_PROMPT" backend/app/builders/golden` cập nhật mọi điểm dùng.
- [ ] **Step 4:** Verify: `cd backend && python -c "from app.builders.golden import profile, batch; print('ok')"`
- [ ] **Step 5:** Commit.

---

### Task 4: `wizard.py` (+ gỡ inline `TRAP_ANSWER_RULE`)

**Files:**
- Create: `backend/app/prompt/wizard.py`
- Modify: `backend/app/builders/wizard/prompts.py` (bỏ `SYSTEM`, GIỮ `MAX_DOC_CHARS`, `_JSON_RE`, `_parse_json`, `_model_or_422`)
- Modify: `backend/app/builders/wizard/topics.py` (bỏ `TOPIC_SCHEMA`, `SUBTOPIC_SCHEMA`; import từ prompt/)
- Modify: `backend/app/builders/wizard/fields.py` (bỏ `TYPE_GLOSSARY`, `TRAP_INPUT_RULE`; GIỮ `SOURCE_QUOTE` dict + helpers)
- Modify: `backend/app/builders/wizard/outputs.py` (thay `trap_rule` literal bằng builder dùng `TRAP_ANSWER_RULE`)
- Modify: `backend/app/builders/wizard/generate.py`, `builders/wizard/__init__.py` (import)

**Interfaces:**
- Produces: `prompt.wizard.{SYSTEM, TOPIC_SCHEMA, SUBTOPIC_SCHEMA, TYPE_GLOSSARY, TRAP_INPUT_RULE, TRAP_ANSWER_RULE_HEAD, TRAP_ANSWER_RULE_TAIL}`.
  - `trap_rule` ở `outputs.py` nội suy `traps` vào giữa; tách phần cố định thành đầu (`...KHÔNG phải một khẳng định...`) và đuôi, GIỮ f-string ghép ở call site. Đặt tên hằng cho hai mảnh cố định.

- [ ] **Step 1:** Chuyển `SYSTEM` sang `prompt/wizard.py` NGUYÊN VĂN. Chuyển `TOPIC_SCHEMA`, `SUBTOPIC_SCHEMA` (từ `topics.py`), `TYPE_GLOSSARY`, `TRAP_INPUT_RULE` (từ `fields.py`) sang `prompt/wizard.py`.
- [ ] **Step 2:** Tách phần cố định của `trap_rule` (outputs.py:54-64) thành `TRAP_ANSWER_RULE_HEAD`/`TRAP_ANSWER_RULE_TAIL` trong `prompt/wizard.py`; ở `outputs.py` dựng lại: `trap_rule = TRAP_ANSWER_RULE_HEAD + ", ".join(...) + TRAP_ANSWER_RULE_TAIL if traps else ""` (giữ đúng chuỗi nối hiện có).
- [ ] **Step 3:** Cập nhật import: `prompts.py` bỏ `SYSTEM` (các file import `SYSTEM` từ `.prompts` đổi sang `...prompt.wizard`); `topics.py`, `generate.py`, `outputs.py`, `fields.py` import hằng từ `...prompt.wizard`.
- [ ] **Step 3b:** `grep -rn "SYSTEM\b\|TOPIC_SCHEMA\|SUBTOPIC_SCHEMA\|TYPE_GLOSSARY\|TRAP_INPUT_RULE" backend/app/builders/wizard` cập nhật.
- [ ] **Step 4:** Verify: `cd backend && python -c "from app.builders.wizard import topics, generate, outputs; print('ok')"`
- [ ] **Step 5:** Commit.

---

### Task 5: `judging.py` (+ gỡ inline judge/eval_config/few_shot)

**Files:**
- Create: `backend/app/prompt/judging.py`
- Modify: `backend/app/services/judging/prompt_builder.py` (bỏ `JUDGE_PROMPT` + text trong 3 helper + fragment `"Chỉ chấm theo MỘT evaluator dưới đây."`; GIỮ hàm)
- Modify: `backend/app/services/judging/eval_config.py` (2 mảnh nối `JUDGE_PROMPT`)
- Modify: `backend/app/services/judging/judge.py` (`GROUND_TRUTH_LABEL`)
- Modify: `backend/app/services/judging/few_shot.py` (nhãn `"Đáp án chuẩn (ground truth)"`, `"Key Points:"`, `"Conversation:"`)
- Modify: `backend/app/services/judging/__init__.py`, `services/run_eval/engine.py` (import `JUDGE_PROMPT`)

**Interfaces:**
- Produces: `prompt.judging.{JUDGE_PROMPT, GROUND_TRUTH_LABEL, MISSING_EVAL_HEADER, ...}` và các mảnh text cố định của 3 instruction + nhãn few-shot. Hàm `_choice/_pass_fail/_numeric_instruction`, `render_axis_block`, `build_axis_prompt`, `build_set_prompt`, `build_few_shot` GIỮ NGUYÊN, chỉ tham chiếu hằng text.

- [ ] **Step 1:** Chuyển `JUDGE_PROMPT` sang `prompt/judging.py` NGUYÊN VĂN.
- [ ] **Step 2:** Trích các chuỗi cố định trong `_choice_instruction`, `_pass_fail_instruction`, `_numeric_instruction`, `build_axis_prompt` (fragment `"\n\nChỉ chấm theo MỘT evaluator dưới đây.\n\n"` và fallback numeric text), `build_set_prompt` header text sang hằng trong `prompt/judging.py`; các hàm dùng lại hằng (giữ nguyên f-string nội suy). Chỉ trích phần model-facing cố định — phần có nội suy `{letters}`, `{allowed}`… giữ ở hàm.
- [ ] **Step 3:** `judge.py`: `GROUND_TRUTH_LABEL = "Đáp án chuẩn (ground truth)"`; dùng trong f-string contexts. `few_shot.py`: đặt tên nhãn `"Key Points:"`, `"Conversation:"`, ground-truth. `eval_config.py`: đặt tên 2 mảnh nối `JUDGE_PROMPT`.
- [ ] **Step 4:** Cập nhật import ở `prompt_builder.py`, `eval_config.py`, `judge.py`, `few_shot.py`, `services/judging/__init__.py`, `services/run_eval/engine.py` sang `from ...prompt.judging import JUDGE_PROMPT, ...`.
- [ ] **Step 4b:** `grep -rn "JUDGE_PROMPT" backend/app` cập nhật mọi điểm (offline + online + __init__).
- [ ] **Step 5:** Verify: `cd backend && python -c "from app.services.judging import judge, eval_config, prompt_builder, few_shot; from app.services.run_eval import engine; from app.services.online import engine as oe; print('ok')"`
- [ ] **Step 6:** Commit.

---

### Task 6: `prompt/__init__.py` re-export + `prompt/README.md`

**Files:**
- Modify: `backend/app/prompt/__init__.py`
- Create: `backend/app/prompt/README.md`

- [ ] **Step 1:** `__init__.py`: re-export các hằng từ 5 module con (`from .judging import *` kiểu tường minh, liệt kê tên) để cho phép `from app.prompt import JUDGE_PROMPT`.
- [ ] **Step 2:** `README.md`: bảng nhóm theo domain (evaluator / golden / wizard / judging / web_source), mỗi dòng `Tên hằng | Công dụng | File | Module tiêu thụ`. Thêm 2 ghi chú: `services/evaluators/templates.py` là nguồn template dùng chung FE; danh sách hàm dựng prompt động (file + hằng text dùng).
- [ ] **Step 3:** Verify: `cd backend && python -c "from app.prompt import JUDGE_PROMPT; print('ok')"`
- [ ] **Step 4:** Commit.

---

### Task 7: Kiểm chứng tổng

- [ ] **Step 1:** Import sạch cả app: `cd backend && python -c "import app.main; print('ok')"`.
- [ ] **Step 2:** Không còn text inline: `grep -rn "Bạn chưa trả về file\|Đáp án chuẩn (ground truth)\|Chỉ chấm theo MỘT evaluator" backend/app/builders backend/app/services` — chỉ được xuất hiện ở `backend/app/prompt/` (hoặc không còn ở call site).
- [ ] **Step 3:** Nếu chạy được test: `cd backend && python -m pytest -q` (hoặc bộ test hiện có) — không hồi quy.
- [ ] **Step 4:** Commit cuối nếu còn thay đổi.

## Self-Review

- **Spec coverage:** evaluator (T2), golden + BATCH_NUDGE (T3), wizard + TRAP_ANSWER_RULE (T4), judging + inline judge/eval_config/few_shot (T5), web_source (T1), README + __init__ (T6), verify (T7), templates.py giữ nguyên (T2 ghi chú). Đủ.
- **Placeholder:** không có TBD; hằng số nêu tên cụ thể.
- **Type consistency:** tên hằng dùng nhất quán giữa các task (`BATCH_NUDGE`, `GROUND_TRUTH_LABEL`, `JUDGE_PROMPT`, `TRAP_ANSWER_RULE_*`).
