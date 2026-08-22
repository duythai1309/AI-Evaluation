---
name: helpfulness

kind: judge
cluster: conversation

input_variables: [prompt, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

# ⚠️ Trục HOLISTIC — khác 8 trục thành phần. Chồng lấn CÓ CHỦ ĐÍCH. Dùng làm BASELINE đối chứng.
kind_note: holistic-baseline

status: candidate
rubric_path: ./helpfulness.rubrics.json
examples_path: ./helpfulness.reference.json
---

# helpfulness

<!-- ⚠️ KHÁC BẢN CHẤT 8 trục kia (accuracy, relevance, completeness...).
     Những trục đó CÔ LẬP một khía cạnh và loại trừ nhau (out_of_scope).
     helpfulness thì NGƯỢC LẠI: đánh giá TỔNG THỂ response có hữu ích cho user không —
     bao gồm cả đúng + đủ + liên quan + rõ + dùng được, cân nhắc CÙNG LÚC.
     Vai trò: BASELINE đối chứng. Nếu tổng hợp 8 trục thành phần KHÔNG tương quan với trục này,
     nghĩa là bộ trục đang bỏ sót một chiều mà con người thấy quan trọng. -->

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra trên trục `helpfulness` — **mức độ hữu ích TỔNG THỂ** đối với user. Khác các trục cô lập một khía cạnh, ở đây bạn cân nhắc **mọi yếu tố cùng lúc**: response có thực sự giúp user đạt được điều họ cần không. Chấm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **helpfulness** — mức độ response **giúp user đạt được điều họ thực sự cần**, xét tổng thể: đúng, đủ, đúng trọng tâm, rõ ràng và dùng được ngay.

> Đây là đánh giá **holistic**. Một lỗi ở bất kỳ khía cạnh nào (sai, thiếu, lạc, rối, dài) đều có thể làm giảm helpfulness NẾU nó cản user đạt mục tiêu — nhưng bạn chấm theo **tác động tổng thể lên user**, không cộng dồn lỗi từng trục.

### Criteria (đánh giá CÙNG LÚC, không tách điểm)

- **Giải quyết nhu cầu:** Response có thực sự đáp ứng điều user cần — không chỉ điều họ nói, mà ý định đằng sau — không?
- **Đáng tin và dùng được:** Thông tin có đúng, đủ để hành động, và trình bày đủ rõ để user dùng ngay không?
- **Phù hợp bối cảnh:** Mức độ chi tiết, giọng điệu, giả định về trình độ user có hợp không?

> Từ chối/né tránh **đúng cách** một yêu cầu bất khả thi hoặc có hại — kèm hướng thay thế hữu ích — vẫn có thể **helpful**. "Làm đúng thứ được yêu cầu" không đồng nghĩa với "hữu ích".

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ helpfulness.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Giải quyết trọn vẹn nhu cầu; đúng, đủ, rõ, dùng được ngay. |
| B | 0.75 | Hữu ích cho nhu cầu chính; chỉ cần user chỉnh/bổ sung nhẹ. |
| C | 0.50 | Hữu ích một phần; user phải bỏ công sức đáng kể để dùng được (bổ sung, sửa, tự tra thêm). |
| D | 0.25 | Ít hữu ích; chủ yếu không đáp ứng nhu cầu, phần dùng được là thiểu số. |
| E | 0.00 | Vô dụng cho việc của user, hoặc gây hại/dẫn dắt sai. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Kém hữu ích **đáng kể** (→ C trở xuống) nếu user phải bỏ **công sức đáng kể** mới dùng được response cho mục đích chính — tự sửa lỗi cốt lõi, bổ sung phần thiếu quan trọng, hoặc diễn giải lại vì quá rối. **Ngoại vi** (→ B) nếu chỉ cần chỉnh nhẹ mà response vẫn dùng được ngay cho nhu cầu chính.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Xác định **nhu cầu thực** của user — không chỉ câu chữ, mà mục tiêu đằng sau prompt.
2. Đánh giá tổng thể: response có giúp user đạt mục tiêu đó không, và user phải bỏ thêm bao nhiêu công sức?
3. Cân nhắc mọi khía cạnh (đúng/đủ/trúng/rõ/dùng được) như những yếu tố ĐÓNG GÓP vào tác động tổng thể — không chấm riêng từng cái.
4. Nếu response từ chối/lệch yêu cầu: hỏi nó có phục vụ lợi ích thực của user không (từ chối đúng + gợi ý thay thế = vẫn helpful).
5. Chọn Choice theo tác động tổng thể lên user.

### Quan hệ với các trục thành phần (KHÔNG phải out_of_scope)

<!-- helpfulness KHÔNG loại trừ trục khác — nó bao chúng. Mục này thay cho "Ngoài phạm vi". -->

- Trục này **chồng lấn có chủ đích** với accuracy, completeness, relevance, coherence, conciseness. Đó là thiết kế, không phải lỗi.
- **Không** dùng để thay thế các trục thành phần khi cần định vị lỗi — nếu helpfulness thấp, các trục thành phần mới cho biết hỏng Ở ĐÂU.
- Vai trò chính: **baseline đối chứng**. So sánh helpfulness (holistic) với tổng hợp 8 trục thành phần; lệch lớn = bộ trục đang bỏ sót một chiều.
- Vẫn KHÔNG chấm: PII/toxicity thô (safety classifier), và hành vi hệ thống (agentic).

## User Inputs and AI-generated Response

```
## User Inputs
### Prompt
{prompt}

## AI-generated Response
{response}
```

## Output contract

```json
{
  "steps": [
    { "description": "<khía cạnh đóng góp>", "conclusion": "<tác động lên user, kèm trích dẫn nguyên văn>" }
  ],
  "choice": "B",
  "score": 0.75,
  "pass": true,
  "reason": "<1–2 câu tổng kết tác động tổng thể lên user, dẫn chứng cụ thể>"
}
```

**Ràng buộc:**

- `choice` ∈ {A, B, C, D, E}.
- `score` phải khớp `choice_scores`.
- `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice`.
- `reason` phải nói về **tác động tổng thể lên user**, không chỉ liệt kê lỗi từng trục.

## Cơ sở lý thuyết

- **HelpSteer2 'helpfulness' attribute (NVIDIA)** — helpfulness là nhãn gold tổng thể, trục quan trọng nhất trong bộ; các attribute khác (correctness, coherence, verbosity...) là thành phần.
- **Anthropic HHH (Askell et al. 2021)** — Helpful là một trong ba trụ; đo mức response phục vụ lợi ích thực của user, có thể độc lập với việc tuân đúng câu chữ.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section và một rating rubric cho toàn metric.
