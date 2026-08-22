---
name: tool-call-correctness

kind: agentic
cluster: agentic
eval_mode: trajectory_match
level: component

input_variables: [trajectory, expected_tools]
guardrail: false

match_mode: unordered
match_on: tool_name_args
consider_ordering: false
threshold: 1.0

status: candidate
config_path: ./tool-call-correctness.config.json
examples_path: ./tool-call-correctness.reference.json
---

# tool-call-correctness

<!-- Trục agentic ĐẦU TIÊN, điền từ _template.agentic.*, nhánh trajectory_match (deterministic).
     Chấm HÀNH VI gọi tool của agent so với kịch bản mong đợi. KHÔNG dùng LLM, KHÔNG rubric A–E. -->

## Mục tiêu

Agent có gọi **đúng tool** với **đúng tham số** so với tập tool mong đợi (`expected_tools`) không. Đây là phép đo deterministic ở mức component: đối chiếu từng tool call trong trace với danh sách đúng, không phán đoán chủ quan.

## Định dạng trajectory (input)

Trace là list message OpenAI; hành động gọi tool nằm trong `tool_calls`:

```json
[
  {"role": "user", "content": "..."},
  {"role": "assistant", "content": "",
   "tool_calls": [{"function": {"name": "get_weather", "arguments": "{\"city\": \"SF\"}"}}]},
  {"role": "tool", "content": "..."}
]
```

`expected_tools` là danh sách tool call đúng cần có:
```json
[ {"name": "get_weather", "arguments": {"city": "SF"}} ]
```

## Cách so khớp

- **match_mode: unordered** — đúng tập tool call, thứ tự bất kỳ (correctness không quan tâm thứ tự; thứ tự là việc của trục trajectory/efficiency).
- **match_on: tool_name_args** — một tool call chỉ tính **đúng** khi **trùng cả tên tool VÀ tham số**. Đây là điểm phân biệt với routing (chỉ cần đúng tên): gọi đúng `get_weather` nhưng sai `city` → **không** tính đúng.

## Chấm điểm

`score = số tool call đúng / tổng số tool call agent thực hiện`

- `matched_tools` — tool call trùng expected (đúng tên + tham số).
- `missing_tools` — tool trong expected nhưng agent không gọi.
- `extra_tools` — agent gọi nhưng không có trong expected (làm tăng mẫu số → giảm score).
- `pass = score >= threshold` (mặc định **1.0**: correctness đòi mọi tool đều đúng; hạ threshold nếu chấp nhận partial credit).

## Ngoài phạm vi

- **goal-completion** — gọi đúng tool vẫn có thể **không đạt** mục tiêu (vd tool trả kết quả rỗng), và đôi khi đạt mục tiêu bằng đường khác. Đó là trục riêng.
- **trajectory-efficiency** — gọi **đúng** nhưng **đi vòng / lặp** tool nhiều lần là kém hiệu quả, không phải sai. Correctness chỉ hỏi đúng/sai tool+tham số.
- **Chất lượng câu trả lời cuối** (đúng/đủ/mạch lạc) — thuộc trục conversation (accuracy, completeness...).
- Việc phán đoán tool nào *đáng lẽ* nên gọi khi KHÔNG có `expected_tools` — đó là nhánh llm_judge, không phải trục này.

## Output

```json
{
  "eval_mode": "trajectory_match",
  "matched": false,
  "score": 0.5,
  "matched_tools": ["search_hotels"],
  "missing_tools": ["book_hotel"],
  "extra_tools": ["send_email"],
  "detail": "<mô tả chỗ lệch so với expected_tools>"
}
```

**Ràng buộc:**
- `matched` = (`score >= threshold`).
- `score` ∈ [0, 1], = matched / tổng tool call agent thực hiện.
- Một tool call chỉ vào `matched_tools` khi trùng **cả tên lẫn tham số** (match_on=tool_name_args).
- Không có `choice`/band A–E — đây là detection deterministic.

## Đánh giá chính trục này

Đo **precision/recall/F1** của việc phát hiện tool call đúng, trên bộ trace có `expected_tools` (reference.json). Không phải agreement kiểu judge — có đáp án khách quan.

## Cơ sở

- **DeepEval ToolCorrectnessMetric** — so `tools_called` vs `expected_tools`, strictness theo tên/tham số/kết quả; `score = đúng / tổng`.
- **LangChain agentevals** — trajectory match mode `unordered`; định dạng trace message + `tool_calls`.
