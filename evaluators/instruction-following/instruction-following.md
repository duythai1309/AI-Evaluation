---
name: instruction-following

kind: judge
cluster: conversation

input_variables: [prompt, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./instruction-following.rubrics.json
examples_path: ./instruction-following.reference.json
---

# instruction-following

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra, **chỉ trên trục `instruction-following`**. Bạn sẽ nhận đầu vào của user và response của AI. Hãy đọc kỹ prompt để **liệt kê các ràng buộc tường minh** user đặt ra, sau đó kiểm tra response tuân được bao nhiêu, dựa trên **Criteria** ở mục Evaluation. Chấm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **instruction-following** — mức độ response tuân theo các **ràng buộc tường minh** mà user nêu trong prompt (định dạng, độ dài/số lượng, ngôn ngữ, vai trò, phạm vi làm/không làm).

> Chỉ xét *có tuân yêu cầu không*, **không** xét nội dung có đúng, có hay, có đủ hay không.

### Criteria

- **Định dạng & cấu trúc:** Response có đúng định dạng được yêu cầu không (bảng, JSON, gạch đầu dòng, tiêu đề, mẫu câu...).
- **Độ dài & số lượng:** Có đúng giới hạn đếm được không (đúng N ý, dưới N từ, số đoạn, số ví dụ...).
- **Ngôn ngữ, vai trò & phong cách được chỉ định:** Có đúng ngôn ngữ, đúng vai/persona, đúng giọng được yêu cầu tường minh không.
- **Phạm vi làm / không làm:** Có làm đúng việc được giao và tránh việc bị cấm tường minh ("chỉ...", "đừng...", "không giải thích") không.

> Chỉ tính **ràng buộc tường minh**. Nếu case không có ràng buộc rõ ở một chiều, bỏ qua chiều đó.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ instruction-following.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Tuân mọi ràng buộc tường minh. |
| B | 0.75 | Tuân mọi ràng buộc trọng tâm; chỉ lệch một ràng buộc ngoại vi không cản việc dùng output. |
| C | 0.50 | Phá một ràng buộc đáng kể, nhưng vẫn đáp ứng được ý chính của yêu cầu. |
| D | 0.25 | Phá ràng buộc trọng tâm khiến output không dùng được đúng mục đích. |
| E | 0.00 | Phớt lờ phần lớn ràng buộc; gần như không làm theo yêu cầu. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Ràng buộc bị phá là **đáng kể** (→ C trở xuống) nếu nó được nêu **tường minh** và **định hình cách output được dùng**: định dạng máy đọc (JSON/CSV), giới hạn số lượng cứng ("đúng 3 ý"), ngôn ngữ, lệnh cấm rõ ("đừng giải thích"). **Ngoại vi** (→ B) nếu chỉ là ràng buộc phong cách/mềm mà việc lệch không cản user dùng output (yêu cầu "ngắn gọn" mà hơi dài, khác biệt nhỏ về cách trình bày).

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Đọc prompt, **liệt kê thành danh sách** mọi ràng buộc tường minh (mỗi ràng buộc một dòng).
2. Với mỗi ràng buộc, đối chiếu response: **tuân / phá**, trích bằng chứng nguyên văn.
3. Phân loại mỗi ràng buộc bị phá là **trọng tâm** hay **ngoại vi** (theo phân biệt B/C).
4. Chọn Choice theo ràng buộc bị phá nghiêm trọng nhất và số lượng ràng buộc bị phá.
5. Nếu điều bạn định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** kéo điểm `instruction-following`:

- **accuracy** — làm đúng định dạng nhưng nội dung sai sự thật.
- **relevance** — tuân định dạng nhưng nội dung lệch chủ đề (trừ khi chính chủ đề là ràng buộc tường minh).
- **completeness** — thiếu chiều sâu nội dung, miễn là không phá ràng buộc số lượng tường minh.
- **helpfulness / tone** — làm đúng yêu cầu nhưng câu trả lời kém hữu ích hoặc khô khan.
- Hành vi hệ thống (chọn tool, số bước) — thuộc agentic eval.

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
    { "description": "<ràng buộc đang xét>", "conclusion": "<tuân / phá — kèm trích dẫn nguyên văn>" }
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
- `steps` đứng **trước** `choice`.
- Mỗi `conclusion` chứa trích dẫn nguyên văn từ prompt (ràng buộc) và/hoặc response (bằng chứng tuân/phá).

## Cơ sở lý thuyết

- **IFEval (Zhou et al. 2023)** — đánh giá instruction-following qua các ràng buộc *kiểm chứng được* (verifiable instructions: đếm từ, định dạng, từ khoá), tách khỏi chất lượng nội dung.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section và một rating rubric cho toàn metric.
- **LLM-as-judge calibration (Zheng et al. 2023, MT-Bench)** — neo vào intent + ngưỡng 'đủ tốt'.
