# Thiết kế: Gom prompt về `backend/app/prompt/`

Ngày: 2026-08-05
Trạng thái: đã duyệt thiết kế, chờ lập kế hoạch triển khai.

## Mục tiêu

Tập trung toàn bộ **text prompt tĩnh** mà code gửi cho LLM vào một folder duy nhất
`backend/app/prompt/`, kèm một `README.md` làm mục lục để biết mỗi prompt nằm ở đâu và
module nào tiêu thụ nó. Đồng thời gỡ các đoạn prompt đang bị **inline** rải rác ở call
site, đặt tên hằng số và đưa về folder này.

Phạm vi đã chốt (quan trọng): **chỉ text tĩnh + gỡ inline**. Các hàm dựng prompt động
(trộn với business logic: bảng quota, danh sách chống trùng, ghép message few-shot) **giữ
nguyên vị trí**, chỉ đổi để import text từ `prompt/`.

## Bối cảnh

Working language của codebase là tiếng Việt; gần như toàn bộ text prompt là tiếng Việt.

Các file `prompts.py` hiện tại đặt tên gây hiểu nhầm — chúng **trộn** text prompt với
logic khác (regex, hằng số phân bố, hàm parse/resolve). Vì vậy không thể bê nguyên file;
phải trích riêng các hằng số text và giữ lại phần logic tại chỗ.

Riêng `services/judging/` chưa có file prompt riêng — `JUDGE_PROMPT` và các đoạn instruction
nằm lẫn trong `prompt_builder.py`, và vài mảnh bị inline trong `eval_config.py`, `judge.py`.

## Bố cục thư mục

```
backend/app/prompt/
├── __init__.py            # re-export gọn để import tập trung
├── README.md              # bảng mục lục: prompt -> công dụng -> file -> module tiêu thụ
├── evaluator_builder.py   # SYSTEM_BRIEF, SUMMARY_PROMPT, NUDGE_PROMPT
├── golden_builder.py      # DATASET_TEMPLATE, SYSTEM_BRIEF, SYSTEM_TAIL, SUMMARY_PROMPT, BATCH_NUDGE*
├── wizard.py              # SYSTEM, TOPIC_SCHEMA, SUBTOPIC_SCHEMA, TYPE_GLOSSARY, TRAP_INPUT_RULE, TRAP_ANSWER_RULE*
├── judging.py             # JUDGE_PROMPT, CHOICE/PASS_FAIL/NUMERIC_INSTRUCTION, few-shot labels, GROUND_TRUTH_LABEL*, MISSING_EVAL_FRAGMENT*
└── web_source.py          # SOURCE_BLOCK header template
```

`*` = đoạn đang bị inline sẽ được đặt tên hằng số và chuyển vào đây.

`__init__.py` re-export các hằng số của mọi module con để cho phép
`from app.prompt import JUDGE_PROMPT` khi tiện, đồng thời vẫn cho phép import theo module
con (`from app.prompt.judging import JUDGE_PROMPT`).

## Quy tắc trích (cái gì chuyển, cái gì ở lại)

**Chuyển vào `prompt/`:**
- Mọi hằng số / template text gửi cho model: `SYSTEM_BRIEF`, `SUMMARY_PROMPT`,
  `NUDGE_PROMPT` (evaluator); `DATASET_TEMPLATE`, `SYSTEM_BRIEF`, `SYSTEM_TAIL`,
  `SUMMARY_PROMPT` (golden); `SYSTEM`, `TOPIC_SCHEMA`, `SUBTOPIC_SCHEMA`, `TYPE_GLOSSARY`,
  `TRAP_INPUT_RULE` (wizard); `JUDGE_PROMPT` và 3 template instruction
  (`_choice/_pass_fail/_numeric_instruction`) + nhãn few-shot (judging).
- Các đoạn text đang **inline**, được đặt tên hằng số mới:
  - `builders/golden/batch.py` — nudge "Bạn chưa trả về file…" -> `BATCH_NUDGE`.
  - `builders/wizard/outputs.py` — khối `trap_rule` -> `TRAP_ANSWER_RULE`.
  - `services/judging/eval_config.py` — 2 mảnh nối vào `JUDGE_PROMPT` -> đặt tên
    (`MISSING_EVAL_FRAGMENT` v.v.).
  - `services/judging/judge.py` — nhãn "Đáp án chuẩn (ground truth): …" -> `GROUND_TRUTH_LABEL`.
  - `services/judging/prompt_builder.py` — 3 helper instruction chuyển text vào `judging.py`
    (hàm bọc vẫn ở `prompt_builder.py` nếu cần logic, nhưng text nằm ở `prompt/`).
  - `builders/web_source.py` — template khối tài liệu -> `SOURCE_BLOCK`.

**Ở lại chỗ cũ:**
- Regex: `FILE_OPEN_RE`, `FENCE_LINE_RE`, `QUESTIONS_RE`, `_JSON_RE`.
- Config số: `BATCH_SIZE`, `MAX_EMPTY_ROUNDS`, `AVOID_SAMPLE`, `DIFFICULTIES`, `QTYPES`,
  các `*_MIX`, `NEAR_DUP_RATIO`, `MAX_DOC_CHARS`, `MAX_TOPICS`, v.v.
- Hàm parse/resolve: `_parse_json`, `_model_or_422`.
- **Hàm dựng động (giữ nguyên vị trí, chỉ đổi import):** `target_brief`, `_batch_prompt`,
  `render_axis_block`, `build_axis_prompt`, `build_set_prompt`, `build_few_shot`, các builder
  trong `builders/wizard/blocks.py`.

## Ngoại lệ có chủ đích

`services/evaluators/templates.py` (`MD_TEMPLATE`, `RUBRICS_TEMPLATE`, `REFERENCE_TEMPLATE`)
**giữ nguyên vị trí** vì còn được serve thẳng cho FE qua endpoint evaluator-templates. README
ghi rõ đây là nguồn template; `prompt/evaluator_builder.py` import từ đó để dựng `SYSTEM_BRIEF`.

Các dict field-spec có `desc` mang tính chỉ dẫn (`SOURCE_QUOTE` ở `wizard/fields.py`;
`VAR_FIELDS`/`KIND_FIELDS`/`BASE_FIELDS` ở `eval_target/fields.py`) **giữ nguyên** — chúng là
schema field trộn instruction, tách ra sẽ vỡ cấu trúc. README chỉ ghi chú vị trí, không chuyển.

## Cách nối lại code cũ

- Cập nhật thẳng import ở các điểm dùng (contained): `builders/golden/profile.py`,
  `builders/evaluator/builder.py`, `builders/wizard/{topics,generate,outputs}.py`,
  `services/run_eval/engine.py`, `services/judging/{eval_config,judge,prompt_builder}.py`
  sang `from ...prompt.<module> import <TÊN>`.
- Các file `prompts.py` cũ **không xoá**: vẫn giữ regex/config/parse; chỉ bỏ phần text đã chuyển.
- Không giữ re-export shim ở file cũ (để tránh hai nguồn sự thật); import trỏ thẳng vào `prompt/`.

## README (mục lục)

Bảng nhóm theo domain (evaluator / golden / wizard / judging / web_source). Mỗi dòng:

`Tên hằng | Công dụng | File trong prompt/ | Module code tiêu thụ`

Kèm 2 ghi chú: (1) `services/evaluators/templates.py` là nguồn template dùng chung với FE;
(2) danh sách các hàm dựng prompt động — ở file nào, dùng text hằng nào từ `prompt/`.

## Kiểm chứng

1. Import sạch: chạy được `python -c "import app.main"` (hoặc import từng package builders/services)
   không lỗi ImportError.
2. Không còn text prompt inline ở các call site đã liệt kê: `grep` xác nhận các đoạn
   ("Bạn chưa trả về file", "Đáp án chuẩn (ground truth)", v.v.) chỉ còn xuất hiện trong `prompt/`.
3. Test hiện có (nếu chạy được trong môi trường) không hồi quy.

## Ngoài phạm vi

- Không viết lại nội dung prompt.
- Không chuyển các hàm dựng prompt động vào folder.
- Không refactor logic không liên quan (dedup, quota planning, parsing).
