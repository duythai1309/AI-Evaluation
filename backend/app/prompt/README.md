# `app/prompt/` — Kho prompt tập trung

Nơi **duy nhất** khai báo text tĩnh gửi cho LLM trong backend. Mỗi module con chỉ chứa
hằng số text; **logic dựng prompt động** (bảng quota, few-shot, avoid-list…) vẫn ở nơi
cũ và import text từ đây. Các file `prompts.py`/`fields.py`/`topics.py` cũ chỉ **re-import**
lại để giữ nguyên API công khai của package — không định nghĩa lại text.

Chuỗi có `{...}` là template dùng với `str.format(...)` tại call site.

## `evaluator_builder.py` — Evaluators Builder (chat sinh 3 file evaluator)

| Hằng | Công dụng | Module tiêu thụ |
|------|-----------|-----------------|
| `SYSTEM_BRIEF` | System prompt: phỏng vấn user rồi xuất 3 block `file:` hoặc `questions` | `builders/evaluator/{prompts,builder,__init__}.py` |
| `SUMMARY_PROMPT` | Nhắc tóm tắt bộ evaluator vừa build (4–6 gạch đầu dòng) | `builders/evaluator/builder.py` |
| `NUDGE_PROMPT` | Nhắc 1 lần khi model trả văn xuôi thay vì `questions`/`file:` | `builders/evaluator/builder.py` |

## `golden_builder.py` — Data Builder chat (sinh `golden_dataset.json`)

| Hằng | Công dụng | Module tiêu thụ |
|------|-----------|-----------------|
| `DATASET_TEMPLATE` | Mẫu 1 item golden dataset (nhúng vào `SYSTEM_BRIEF`) | `builders/golden/prompts.py` |
| `SYSTEM_BRIEF` | System prompt Data Builder: luật từng field, trần 25 item/lô, dòng `<!--spec-->` | `builders/golden/profile.py` |
| `SYSTEM_TAIL` | Đuôi system prompt (chèn sau mô tả evaluator để đè template mặc định) | `builders/golden/profile.py` |
| `SUMMARY_PROMPT` | Nhắc tóm tắt dataset vừa build | `builders/golden/profile.py` |
| `BATCH_NUDGE` | Nhắc trả đúng 1 block file khi sinh theo lô (trước inline ở `batch.py`) | `builders/golden/batch.py` |

## `wizard.py` — Data Builder wizard (sinh theo bước, không phiên chat)

| Hằng | Công dụng | Module tiêu thụ |
|------|-----------|-----------------|
| `SYSTEM` | System prompt chung mọi lượt wizard + ràng buộc ngôn ngữ tiếng Việt | `builders/wizard/{prompts,topics,generate,outputs}.py` |
| `TOPIC_SCHEMA` | Schema JSON cho đề xuất chủ đề (content/failure) | `builders/wizard/topics.py` |
| `SUBTOPIC_SCHEMA` | Schema JSON cho tách chủ đề con | `builders/wizard/topics.py` |
| `TYPE_GLOSSARY` | Giải nghĩa single_hop/multi_hop/negative cho model | `builders/wizard/generate.py` |
| `TRAP_INPUT_RULE` | Luật viết câu bẫy ở bước sinh input | `builders/wizard/generate.py` |
| `TRAP_ANSWER_RULE_HEAD` / `_TAIL` | Luật viết đáp án cho câu bẫy (nối danh sách bẫy vào giữa) | `builders/wizard/outputs.py` |

## `judging.py` — LLM-as-a-Judge (dùng chung offline + online eval)

| Hằng | Công dụng | Module tiêu thụ |
|------|-----------|-----------------|
| `JUDGE_PROMPT` | Header trung lập ở system message của mọi lần chấm | `services/judging/{prompt_builder,judge,eval_config,__init__}.py`, `services/run_eval/engine.py` |
| `GROUND_TRUTH_LABEL` | Nhãn "Đáp án chuẩn (ground truth)" trong contexts | `services/judging/{judge,few_shot}.py` |
| `ONE_EVALUATOR_ONLY` | Dòng chốt "chỉ chấm 1 evaluator" | `services/judging/{prompt_builder,eval_config}.py` |
| `CHOICE_INSTRUCTION` | Đuôi hướng dẫn trả `choice` chữ cái (`{letters}`) | `services/judging/prompt_builder.py::_choice_instruction` |
| `PASS_FAIL_INSTRUCTION` / `PASS_FAIL_BAND_TAIL` | Đuôi PASS/FAIL + ánh xạ band→pass/fail (`{passing}`/`{failing}`) | `services/judging/prompt_builder.py::_pass_fail_instruction` |
| `NUMERIC_INSTRUCTION` / `NUMERIC_INSTRUCTION_NO_BAND` / `NUMERIC_THRESHOLD_TAIL` | Đuôi `final_score` số neo vào band (`{allowed}`/`{threshold}`) | `services/judging/prompt_builder.py::_numeric_instruction` |
| `AXIS_NO_RUBRIC_FALLBACK` | Đuôi khi rubric không có band | `services/judging/prompt_builder.py::build_axis_prompt` |
| `SET_PROMPT_BODY` | Thân prompt chấm nhiều trục 1 lần (`{set_name}`/`{count}`) | `services/judging/prompt_builder.py::build_set_prompt` |

## `web_source.py` — tài liệu tải từ URL

| Hằng | Công dụng | Module tiêu thụ |
|------|-----------|-----------------|
| `SOURCE_BLOCK` | Khung ghép tài liệu tải về vào đuôi prompt (`{url}`/`{text}`) | `builders/web_source.py::as_prompt_block` |

## Ghi chú

- **`services/evaluators/templates.py`** (`MD_TEMPLATE`, `RUBRICS_TEMPLATE`, `REFERENCE_TEMPLATE`)
  KHÔNG nằm ở đây vì còn được serve thẳng cho FE qua `GET /api/evaluator-templates`.
  Đó là nguồn template; `evaluator_builder.py::SYSTEM_BRIEF` import từ đó để dựng system prompt.

- **Hàm dựng prompt động** (giữ nguyên vị trí, chỉ tham chiếu text ở đây):
  - `builders/golden/profile.py::target_brief` — mô tả evaluator chèn vào system prompt.
  - `builders/golden/batch_prompt.py::_batch_prompt` — prompt "sinh thêm N câu" + bảng quota + avoid-list.
  - `builders/wizard/blocks.py` — `_docs_block` / `_context_block` / `_fields_block` / `_slot_table`.
  - `services/judging/prompt_builder.py` — `render_axis_block` (nhãn section rubric), `build_axis_prompt`, `build_set_prompt`, các `_*_instruction`.
  - `services/judging/few_shot.py::build_few_shot` — ghép message few-shot hiệu chuẩn.

- **Các dict field-spec** có `desc` mang tính chỉ dẫn (`SOURCE_QUOTE` ở `builders/wizard/fields.py`;
  `VAR_FIELDS`/`KIND_FIELDS`/`BASE_FIELDS` ở `builders/eval_target/fields.py`) giữ nguyên tại chỗ
  vì là schema field trộn instruction, tách ra sẽ vỡ cấu trúc.
