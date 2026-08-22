---
# ┌────────────────────────────────────────────────────────────────────────────┐
# │ HEURISTIC / CODE evaluator — chấm bằng CODE, không LLM                      │
# │                                                                            │
# │ Một hàm xác định trên text: so khớp / regex / kiểm cú pháp / khoảng cách.   │
# │ KHÔNG LLM, KHÔNG model, KHÔNG trace. Rẻ nhất, nhanh nhất, tái lập 100%.     │
# │                                                                            │
# │ Dùng khi có ĐÁP ÁN CHÍNH XÁC hoặc quy tắc HÌNH THỨC rõ ràng.                │
# │ Cần phán đoán chất lượng chủ quan? → dùng evaluator LLM-judge.              │
# │ Khác các cơ chế khác: operation là THAM SỐ — cấu hình lúc dùng, không đẻ    │
# │ ra danh sách trục preset. Schema: promptfoo deterministic + OpenAI graders. │
# │ Nguồn: ../../_SCHEMA-PROVENANCE.md (mục heuristic)                            │
# └────────────────────────────────────────────────────────────────────────────┘

name: heuristic

kind: heuristic
cluster: utility
operation: <equals | contains | icontains | starts_with | regex | is_json | levenshtein | bleu | rouge | length | custom_code>

input_variables: [response]          # thêm 'reference' nếu cần so với đáp án chuẩn
case_sensitive: true                 # false = bỏ qua hoa/thường (contains vs icontains)

# ── chỉ cho nhóm similarity (levenshtein/bleu/rouge) ──
# threshold: 0.8                     # score >= threshold → passed (similarity ra score liên tục)
# ── các operation boolean (equals/contains/regex/is_json...) KHÔNG cần threshold ──

status: candidate
config_path: ./heuristic.config.json
examples_path: ./heuristic.reference.json
---

# heuristic

## Mục tiêu

Kiểm một quy tắc **hình thức** trên response bằng code — output có khớp đáp án, chứa chuỗi, đúng regex, hợp lệ JSON, hay đủ gần reference không. Chọn phép kiểm qua `operation`.

## Cơ chế & vì sao KHÔNG LLM

Đây là quy tắc **xác định**: hoặc đúng hoặc sai, tính bằng code. Không cần LLM (không có gì để phán đoán), không có nhiễu, không tốn token. Chạy tức thì, tái lập 100%.

## Operation & tham số

- **Nhóm boolean** (`equals`, `contains`, `icontains`, `starts_with`, `regex`, `is_json`, `length`): trả `passed` true/false trực tiếp.
- **Nhóm similarity** (`levenshtein`, `bleu`, `rouge`): trả `score` ∈ [0,1] so với `reference`; `passed = score >= threshold`.
- **Nhóm detection** (`blocklist`, `language_detect`): phát hiện vi phạm bằng code.
  - `blocklist` — `reference` = danh sách từ cấm; `passed` = response **sạch** (không dính từ nào). Dùng cho **competitor-mention** / brand cấm.
  - `language_detect` — `reference` = mã ngôn ngữ kỳ vọng (`vi`/`en`...); `passed` = ngôn ngữ response **khớp**. Dùng cho **language-mismatch**. Detector nhẹ (vi/en/CJK); production nên thay bằng Lingua/fastText.
- **`custom_code`**: hàm do khách viết, tự trả `passed`/`score`.

`reference` (nếu operation cần): đáp án chuẩn (equals/levenshtein/bleu/rouge), chuỗi tìm (contains/starts_with), mẫu (regex), hoặc JSON schema (is_json).

## Ngoài phạm vi

- Chất lượng chủ quan (đúng/đủ/hay) — thuộc LLM-judge. Heuristic chỉ kiểm quy tắc HÌNH THỨC.
- `contains` khớp CHUỖI, không hiểu NGỮ NGHĨA: "SF" không khớp "San Francisco". Cần khớp ý nghĩa → LLM-judge.

## Input

```
{response}
<{reference} nếu operation cần đáp án chuẩn>
```

## Output

**Nhóm boolean:**
```json
{ "passed": true, "operation": "contains", "detail": "tìm thấy 'refund' trong output" }
```

**Nhóm similarity:**
```json
{ "passed": true, "score": 0.86, "threshold": 0.8, "operation": "rouge", "detail": "ROUGE-L=0.86 so với reference" }
```

**Ràng buộc:**
- Nhóm boolean: `passed` là kết quả trực tiếp của phép kiểm, không có `score`.
- Nhóm similarity: `score` ∈ [0,1], `passed = score >= threshold`.
- `detail` nêu bằng chứng cụ thể (chuỗi tìm thấy / lý do fail / giá trị score). Không có `choice`/band A–E.

## Đánh giá chính evaluator này

Hàm đã xác định → chỉ cần **unit test**: bộ (input, reference, expected_passed) trong `heuristic.reference.json`. Không cần precision/recall hay agreement — đầu ra là hàm thuần, đúng là đúng.

## Cơ sở

- **promptfoo deterministic assertions** — equals/contains/icontains/starts-with/regex/is-json/levenshtein/javascript/python.
- **OpenAI Graders** — string_check (eq/ne/like/ilike), text_similarity (bleu/rouge/fuzzy_match/cosine).
