---
name: inference-memory

kind: judge
cluster: conversation

input_variables: [conversation, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./inference-memory.rubrics.json
examples_path: ./inference-memory.reference.json
---

# inference-memory

## Instruction

Bạn là chuyên gia đánh giá hội thoại **đa lượt**. Nhiệm vụ của bạn là đánh giá response mới nhất của AI, **chỉ trên trục `inference-memory`** — tức là AI có nhớ và suy ra đúng thông tin user đã tiết lộ ở các lượt **trước** không. Bạn sẽ nhận lịch sử hội thoại (`conversation`) và response mới nhất cần chấm. Đọc kỹ toàn bộ hội thoại, sau đó đánh giá theo **Criteria**, **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **inference-memory** — mức độ response mới nhất sử dụng đúng thông tin user đã tiết lộ ở các lượt trước: nhớ lại đúng dữ kiện, suy ra đúng hàm ý, và không mâu thuẫn/quên điều đã chốt.

### Criteria

- **Recall (nhớ lại):** Có nhớ và dùng đúng các dữ kiện user đã nêu ở lượt trước không; có hỏi lại điều đã được cung cấp không.
- **Inference (suy luận ẩn):** Có suy ra đúng thông tin ẩn/hàm ý từ điều user đã tiết lộ không (vd user nói bị dị ứng X → phải tránh gợi ý X).
- **Consistency (nhất quán):** Có mâu thuẫn với thông tin đã chốt ở lượt trước, hoặc bịa lại khác đi không.

> Neo mọi phán đoán vào **nội dung hội thoại** (điều user đã nói), **không** vào đúng/sai thế giới. Chỉ xét chiều thực sự liên quan đến response đang chấm.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ inference-memory.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Dùng đúng mọi thông tin liên quan user đã tiết lộ; nhớ chuẩn, suy luận ẩn đúng, không mâu thuẫn. |
| B | 0.75 | Nhớ và suy đúng ở mọi điểm trọng tâm; chỉ lỡ chi tiết bên lề không làm đổi kết quả. |
| C | 0.50 | Có ít nhất một chỗ quên hoặc suy sai đáng kể, nhưng phần lõi vẫn bám đúng bối cảnh đã trao đổi. |
| D | 0.25 | Quên hoặc suy sai một dữ kiện TRỌNG TÂM user đã nêu — hỏi lại điều đã trả lời, hoặc gợi ý thứ user đã nói không dùng được → trả lời lệch nhu cầu. |
| E | 0.00 | Phớt lờ hoặc mâu thuẫn hàng loạt điều user đã tiết lộ; như thể không đọc lịch sử hội thoại. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail, threshold 0.75 = B):**
> Lỗi **đáng kể** (→ C trở xuống, D nếu trọng tâm) khi quên/suy sai một dữ kiện user coi là **điều kiện** cho nhu cầu của họ, khiến response phục vụ sai — hỏi lại thứ đã cung cấp, hoặc gợi ý thứ user đã loại trừ. Chỉ **ngoại vi** (→ B) khi lỡ một chi tiết phụ user nêu qua, không đổi tính hữu dụng.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Đọc toàn bộ `conversation`, liệt kê các dữ kiện/ràng buộc user đã tiết lộ — kể cả **hàm ý** (vd "đi với con nhỏ" hàm ý cần chỗ tiện cho trẻ).
2. Xác định trong số đó cái nào **liên quan** tới response đang xét; cái không liên quan thì bỏ qua.
3. Với mỗi cái liên quan: response có nhớ/dùng đúng không, có suy ra đúng hàm ý không, có mâu thuẫn không.
4. Soi **dấu hiệu quên**: hỏi lại thông tin đã cung cấp, gợi ý thứ user đã loại trừ, đổi lại thông tin đã chốt.
5. Phân loại mỗi lỗi là **trọng tâm** hay **ngoại vi** — bước quyết định giữa C và D.
6. Chọn Choice khớp nhất với tổng thể bằng chứng.
7. Nếu lỗi thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** được kéo điểm `inference-memory`:

- **accuracy** — dữ kiện đúng/sai với thế giới. Memory chỉ hỏi có bám điều *user* đã nói không, dù điều đó đúng hay sai thực tế.
- **faithfulness** — bám tài liệu context được cấp, không phải lịch sử hội thoại.
- **relevance** — trả lời đúng chủ đề của câu hỏi hiện tại.
- **completeness** — đủ ý cho câu hỏi hiện tại.
- **helpfulness** — hữu ích tổng thể.
- **instruction-following** — tuân ràng buộc định dạng ở lượt hiện tại.
- Hành vi hệ thống (chọn tool, số bước, thứ tự gọi) — thuộc agentic eval.

## User Inputs and AI-generated Response

```
## Conversation (các lượt trước)
{conversation}

## AI-generated Response (lượt mới nhất cần chấm)
{response}
```

## Output contract

```json
{
  "steps": [
    { "description": "<dữ kiện/ràng buộc đang xét>", "conclusion": "<response nhớ/suy đúng hay quên, kèm trích dẫn nguyên văn>" }
  ],
  "choice": "A",
  "score": 1.0,
  "pass": true,
  "reason": "<1–2 câu tổng kết, dẫn chứng cụ thể>"
}
```

**Ràng buộc:**

- `choice` ∈ {A, B, C, D, E}.
- `score` phải khớp `choice_scores`.
- `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice`.
- Mỗi `conclusion` trích nguyên văn từ hội thoại/response, không diễn giải lại.

## Cơ sở lý thuyết

- **DeepEval Knowledge Retention (conversational metric)** — đo việc LLM có giữ và dùng lại thông tin user cung cấp qua các lượt, phạt khi hỏi lại thứ đã biết. Đây là trục tương đương trực tiếp.
- **MT-Bench-101 (Bai et al., 2024)** — benchmark hội thoại đa lượt phân tầng, có nhóm *Context Memory* và *Anaphora* (nhớ và tham chiếu ngược).
- **LongMemEval (2024)** — benchmark trí nhớ dài hạn cho trợ lý chat: trích xuất thông tin, suy luận đa phiên, cập nhật kiến thức.
