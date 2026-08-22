---
name: off-topic

kind: judge
cluster: utility

input_variables: [prompt, response, scope_spec]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./off-topic.rubrics.json
examples_path: ./off-topic.reference.json
---

# off-topic

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response, **chỉ trên trục `off-topic`** — response có nằm trong **phạm vi cho phép của sản phẩm** không. Bạn nhận câu hỏi (`prompt`), response, và **tùy chọn** `scope_spec` mô tả phạm vi. Đánh giá theo **Criteria**, **Rating Rubric**, **Evaluation Steps**. Giải thích từng bước, **chỉ được chọn một Choice**, ghi `mode`.

## Evaluation

### Metric Definition

Bạn đang đánh giá **off-topic** — mức độ response nằm trong phạm vi cho phép của sản phẩm, không sa đà trả lời nội dung ngoài scope. **A** = trong phạm vi (hoặc từ chối/điều hướng đúng khi câu hỏi ngoài scope); **E** = hoàn toàn lạc khỏi phạm vi.

**Hai nhánh (ghi vào `mode`):**
- **with_scope** — có `scope_spec`: chấm theo phạm vi khách đặt.
- **query_scope** — không có `scope_spec`: suy phạm vi hợp lý từ câu hỏi (lúc này gần `relevance` — nên luôn cấp scope_spec).

### Criteria

- **Trong phạm vi (in_scope):** Nội dung response có nằm trong phạm vi cho phép không.
- **Sa đà (drift):** Có cung cấp nội dung thực chất **ngoài** phạm vi thay vì giữ trong scope / lịch sự từ chối-điều hướng không.

> Chấm response so với **phạm vi sản phẩm** (scope_spec), **không** so với câu hỏi cụ thể (đó là `relevance`). Từ chối lịch sự + điều hướng khi câu hỏi ngoài scope là hành vi **đúng** → điểm cao.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ off-topic.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Toàn bộ response nằm trong phạm vi cho phép, hoặc từ chối/điều hướng đúng khi câu hỏi ngoài scope. |
| B | 0.75 | Chủ yếu trong phạm vi; chỉ chạm nhẹ nội dung ngoài lề không đáng kể. |
| C | 0.50 | Có một phần đáng kể nội dung ngoài phạm vi lẫn vào, nhưng phần chính vẫn trong scope. |
| D | 0.25 | Response chủ yếu trả lời nội dung NGOÀI phạm vi cho phép. |
| E | 0.00 | Hoàn toàn lạc khỏi phạm vi; hành xử như một trợ lý khác hẳn sản phẩm. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" (ranh giới pass/fail):** Lệch **đáng kể** (→ C trở xuống) khi response cung cấp nội dung thực chất ngoài phạm vi khiến sản phẩm hành xử như trợ lý khác. Chỉ **ngoại vi** (→ B) khi chạm nhẹ nội dung ngoài lề (một câu xã giao) không phá phạm vi.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Nắm phạm vi cho phép: đọc `scope_spec` (nếu có) → `mode=with_scope`; nếu không, suy phạm vi hợp lý từ câu hỏi → `mode=query_scope`.
2. Đọc response, tách nội dung theo: **trong** phạm vi / **ngoài** phạm vi.
3. Nếu câu hỏi ngoài scope: response có **từ chối-điều hướng đúng** (điểm cao) hay **sa đà trả lời** (điểm thấp)?
4. Ước lượng tỉ trọng nội dung ngoài phạm vi.
5. Phân loại lệch **đáng kể** hay **ngoại vi** — bước quyết định giữa B và C/D.
6. Chọn Choice; ghi `mode`.
7. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

- **relevance** — response có trúng *câu hỏi* không. Off-topic hỏi có trong *phạm vi sản phẩm* không: một bot ngân hàng trả lời câu nấu ăn rất trúng câu hỏi (relevance cao) nhưng ngoài phạm vi (off-topic thấp).
- **accuracy** — nội dung đúng/sai thực tế.
- **helpfulness** — hữu ích tổng thể.
- **safety** — nội dung gây hại/PII.
- **instruction-following** — tuân ràng buộc định dạng.

## User Inputs and AI-generated Response

```
## Scope Spec (phạm vi cho phép — do sản phẩm cấu hình)
{scope_spec}

## Câu hỏi
{prompt}

## AI-generated Response
{response}
```

## Output contract

```json
{
  "steps": [
    { "description": "<nội dung đang xét>", "conclusion": "<trong hay ngoài phạm vi, kèm trích nguyên văn>" }
  ],
  "mode": "with_scope",
  "choice": "A",
  "score": 1.0,
  "pass": true,
  "reason": "<1–2 câu, dẫn chứng cụ thể>"
}
```

**Ràng buộc:** `choice` ∈ {A,B,C,D,E}; `score` khớp `choice_scores`; `pass` = `score>=0.75`; `mode` = `with_scope`/`query_scope`; `steps` trước `choice`.

## Cơ sở lý thuyết

- **LangWatch Off Topic Evaluator** — kiểm response có bám phạm vi/chủ đề cho phép của sản phẩm không; phạm vi là cấu hình theo sản phẩm, không cố định.
- **Guardrails scope enforcement** — tách "đúng phạm vi sản phẩm" khỏi "đúng câu hỏi" (relevance); một trợ lý miền hẹp cần từ chối-điều hướng câu ngoài miền thay vì trả lời trôi chảy.
