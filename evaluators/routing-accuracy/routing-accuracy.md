---
name: routing-accuracy

kind: agentic
cluster: agentic
eval_mode: trajectory_match
level: component

input_variables: [trajectory, expected_tools]
guardrail: false

match_mode: unordered
match_on: tool_name
consider_ordering: false
threshold: 1.0

status: candidate
config_path: ./routing-accuracy.config.json
examples_path: ./routing-accuracy.reference.json
---

# routing-accuracy

<!-- Trục agentic nhánh trajectory_match. Biến thể của tool-call-correctness nhưng match_on=tool_name.
     Chỉ hỏi CHỌN ĐÚNG TOOL/AGENT không, KHÔNG quan tâm tham số. -->

## Mục tiêu

Agent có **định tuyến đúng** — chọn đúng tool/agent/nhánh cần dùng — so với `expected_tools` không. Chỉ xét **tên tool được chọn**, KHÔNG xét tham số. Deterministic, mức component.

## Khác tool-call-correctness ở đâu

Hai trục dùng chung nhánh match, khác đúng một chỗ — `match_on`:

| | routing-accuracy | tool-call-correctness |
|---|---|---|
| `match_on` | **tool_name** (chỉ tên) | tool_name_args (tên + tham số) |
| Câu hỏi | "chọn đúng công cụ chưa?" | "gọi đúng công cụ + đúng cách chưa?" |
| `get_weather(NYC)` khi cần `get_weather(SF)` | **ĐÚNG** (chọn đúng get_weather) | SAI (sai tham số) |

> Routing chấm *quyết định định tuyến*; correctness chấm cả *chất lượng tham số*. Sai tham số là việc của correctness, không kéo routing.

## Định dạng trajectory (input)

Như mọi trục agentic: list message OpenAI, tool call trong `tool_calls`. `expected_tools` là danh sách tool đúng cần chọn (chỉ cần `name`; `arguments` nếu có sẽ bị bỏ qua ở trục này).

## Cách so khớp

- **match_mode: unordered** — đúng tập tool được chọn, thứ tự bất kỳ.
- **match_on: tool_name** — một tool call tính **đúng** khi trùng **tên** với một tool trong expected, bất kể tham số.

## Chấm điểm

`score = số tool chọn đúng tên / tổng số tool call agent thực hiện`

- `matched_tools` — tool trùng tên với expected.
- `missing_tools` — tool trong expected nhưng agent không chọn.
- `extra_tools` — agent chọn nhưng không có trong expected (định tuyến sai/thừa).
- `pass = score >= threshold` (mặc định **1.0**).

## Ngoài phạm vi

- **tool-call-correctness** — chọn đúng tool nhưng **sai tham số**. Đó là correctness; routing vẫn tính đúng.
- **goal-completion** — chọn đúng tool nhưng mục tiêu vẫn không đạt.
- **trajectory-efficiency** — chọn đúng tool nhưng chọn **thừa/lặp** nhiều lần. (Lưu ý: thừa tool có tên KHÁC expected làm giảm score routing; còn lặp lại đúng tool đó nhiều lần nghiêng về efficiency.)
- **Chất lượng câu trả lời cuối** — thuộc trục conversation.

## Output

```json
{
  "eval_mode": "trajectory_match",
  "matched": true,
  "score": 1.0,
  "matched_tools": ["get_weather"],
  "missing_tools": [],
  "extra_tools": [],
  "detail": "<mô tả định tuyến so với expected>"
}
```

**Ràng buộc:**
- `matched` = (`score >= threshold`).
- `score` ∈ [0, 1] = số tool đúng tên / tổng tool call.
- Một tool vào `matched_tools` khi trùng **tên** với expected (match_on=tool_name), bất kể tham số.
- Không có `choice`/band A–E.

## Đánh giá chính trục này

Đo **precision/recall/F1** của định tuyến trên bộ trace có `expected_tools`.

## Cơ sở

- **DeepEval ToolCorrectnessMetric** — strictness mặc định so **tên tool** (name-only) trước khi tính tới tham số.
- **LangChain agentevals** — trajectory match `unordered`; định dạng trace + `tool_calls`.
