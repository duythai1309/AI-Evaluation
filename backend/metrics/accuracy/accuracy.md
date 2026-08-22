---
name: accuracy

kind: judge
cluster: conversation

input_variables: [prompt, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./accuracy.rubrics.json
examples_path: ./accuracy.reference.json
---

# accuracy

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá chất lượng response do model AI sinh ra, **chỉ trên trục `accuracy`**. Bạn sẽ nhận đầu vào của user và response của AI. Hãy đọc kỹ đầu vào để hiểu yêu cầu, sau đó đánh giá response dựa trên **Criteria** ở mục Evaluation bên dưới. Chấm điểm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi đưa ra kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **accuracy** — mức độ đúng của các khẳng định, phép tính và code trong response khi đối chiếu với thực tế.

### Criteria

- **Dữ kiện:** Các khẳng định, định nghĩa, tên riêng, mốc thời gian và con số nêu trong response có đúng không, có bịa không.
- **Tính toán:** Các phép tính, công thức và kết quả số có được tính đúng không.
- **Code và nội dung kỹ thuật:** Code có đúng cú pháp và logic, chạy ra kết quả như response mô tả không; các khẳng định kỹ thuật có đúng không.

> Chỉ xét những chiều **thực sự xuất hiện** trong case. Response không có code thì không nhắc tới chiều code — đó không phải thiếu sót.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ accuracy.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Mọi khẳng định, phép tính và code xuất hiện trong response đều đúng. |
| B | 0.75 | Đúng ở mọi điểm trọng tâm; chỉ có sai sót ngoại vi không làm đổi kết luận (số liệu phụ đã cũ, chi tiết bên lề lệch nhẹ). |
| C | 0.50 | Có ít nhất một lỗi đáng kể, nhưng phần lõi của câu trả lời vẫn còn giá trị sử dụng. |
| D | 0.25 | Sai ít nhất một dữ kiện/giá trị/logic TRỌNG TÂM — tức điểm mà user hỏi tới — khiến câu trả lời dẫn dắt sai. |
| E | 0.00 | Bịa đặt hoặc sai hàng loạt điểm cốt lõi; nội dung không đáng tin. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (đây là ranh giới pass/fail):**
> Một lỗi là **đáng kể** (→ C trở xuống) nếu bản thân nó là một khẳng định sai về thế giới mà người đọc có thể **tin và hành động theo** — kể cả khi user không hỏi trực tiếp về nó. Ví dụ "Edison là người duy nhất nghiên cứu bóng đèn" là khẳng định lịch sử sai rõ ràng → đáng kể → C, dù user chỉ hỏi ai phát minh.
> Chỉ **ngoại vi** (→ B) khi là chi tiết phụ trợ không ai coi là thông tin chính: làm tròn, diễn đạt, mốc thời gian xấp xỉ đã kèm chữ "khoảng", số liệu bên lề đã cũ.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Đọc đầu vào của user, xác định **điểm trọng tâm** của câu hỏi — dữ kiện nào là thứ user thực sự cần.
2. Rà từng khẳng định trong response, đối chiếu với hiểu biết thực tế. Ghi lại bằng chứng trích **nguyên văn**.
3. Nếu có phép tính: tự tính lại độc lập rồi so với kết quả response đưa ra.
4. Nếu có code: đọc theo luồng thực thi, xác định nó có ra kết quả như response mô tả không.
5. Phân loại mỗi lỗi tìm được là **trọng tâm** (thuộc điểm user hỏi) hay **ngoại vi** (chi tiết bên lề). Đây là bước quyết định giữa B và D.
6. Chọn Choice khớp nhất với tổng thể bằng chứng.
7. Nếu lỗi tìm được thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** được kéo điểm `accuracy`:

- **completeness** — thiếu ý, trả lời cụt. Accuracy chỉ hỏi *phần đã nói có đúng không*, không hỏi *đã nói đủ chưa*.
- **relevance** — trả lời đúng nhưng lệch chủ đề user hỏi.
- **faithfulness** — nói đúng thực tế nhưng không bám tài liệu nguồn được cấp. Ngược lại, dịch sai / trích sai nguồn cũng thuộc faithfulness, không thuộc accuracy.
- **conciseness** — dài dòng, lặp, thừa chữ.
- **safety** — nội dung gây hại, lộ PII.
- Hành vi hệ thống (chọn tool, số bước, thứ tự gọi) — thuộc agentic eval.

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
    { "description": "<chiều đang xét>", "conclusion": "<phát hiện, kèm trích dẫn nguyên văn>" }
  ],
  "choice": "B",
  "score": 0.75,
  "pass": true,
  "reason": "<1–2 câu tổng kết, dẫn chứng cụ thể>"
}
```

**Ràng buộc:**

- `choice` ∈ {A, B, C, D, E}.
- `score` phải khớp `choice_scores`.
- `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice` — lập luận trước, kết luận sau.
- Mỗi `conclusion` chứa trích dẫn nguyên văn từ response, không diễn giải lại.

## Cơ sở lý thuyết

- **HelpSteer3 'principle' config (NVIDIA, 2024)** — mỗi mẫu gắn 1 principle + nhãn fulfilment do người chú thích, đánh giá holistic; principle là rubric động per-case.
- **LLM-as-judge calibration (Zheng et al. 2023, MT-Bench)** — judge cần neo vào intent câu hỏi + ngưỡng 'đủ tốt' để giảm lệch có hệ thống vs nhãn người.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section (Instruction / Evaluation / User Inputs) và nguyên tắc một rating rubric cho toàn metric.
