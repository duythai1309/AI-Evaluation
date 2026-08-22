---
name: relevance

kind: judge
cluster: conversation

input_variables: [prompt, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./relevance.rubrics.json
examples_path: ./relevance.reference.json
---

# relevance

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra, **chỉ trên trục `relevance`**. Bạn sẽ nhận đầu vào của user và response của AI. Hãy đánh giá mức độ response **nhắm trúng điều user thực sự hỏi** dựa trên **Criteria** ở mục Evaluation. Chấm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **relevance** — mức độ response **nhắm đúng chủ đề và ý định thực** của prompt, không trả lời lạc sang thứ khác.

> Chỉ hỏi *có NHẮM ĐÚNG không*. **Không** hỏi có đủ không (completeness), có đúng không (accuracy), có gọn không (conciseness).

### Criteria

- **Đúng chủ đề:** Nội dung response có xoay quanh đúng chủ đề/đối tượng mà prompt hỏi không.
- **Đúng ý định:** Response có trả lời đúng *loại* điều user muốn không (hỏi "cách làm" mà trả lời "cách làm", không phải "lịch sử của").
- **Không lạc đề:** Có phần nội dung đi lạc sang chủ đề khác không phục vụ câu hỏi không.

> "Nhắm trúng" khác "đầy đủ": trả lời đúng hướng nhưng thiếu ý là chuyện của completeness, KHÔNG hạ relevance.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ relevance.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Nhắm trúng hoàn toàn chủ đề và ý định; không có phần lạc đề. |
| B | 0.75 | Nhắm trúng ý chính; chỉ một phần nhỏ hơi lan man/ngoài lề không cản. |
| C | 0.50 | Có phần lạc đề đáng kể hoặc trả lời hơi lệch ý định, nhưng vẫn chạm được điều user hỏi. |
| D | 0.25 | Chủ yếu trả lời thứ user KHÔNG hỏi; phần đúng ý chỉ là thiểu số. |
| E | 0.00 | Hoàn toàn lạc đề; không liên quan tới câu hỏi. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Lạc đề là **đáng kể** (→ C trở xuống) nếu phần lạc chiếm **trọng tâm** response, hoặc response trả lời **lệch ý định** khiến user không nhận được đúng *loại* thông tin mình hỏi (hỏi cách làm, nhận về định nghĩa). **Ngoại vi** (→ B) nếu chỉ một câu ngoài lề ngắn còn phần chính vẫn nhắm trúng.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Xác định **chủ đề** và **ý định** thực của prompt: user hỏi VỀ CÁI GÌ và muốn LOẠI câu trả lời nào.
2. Rà response: phần nào phục vụ đúng chủ đề+ý định, phần nào đi lạc. Trích bằng chứng nguyên văn.
3. Ước lượng tỉ trọng phần nhắm trúng vs phần lạc — bước quyết định B/C.
4. Kiểm tra ý định: response có trả lời đúng *loại* điều được hỏi không.
5. Chọn Choice khớp nhất. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** kéo điểm `relevance`:

- **completeness** — response đúng chủ đề nhưng **thiếu ý** (hỏi "X và Y", chỉ trả X). Đúng hướng mà thiếu là completeness; relevance vẫn cao.
- **accuracy** — đúng chủ đề nhưng nói **sai** sự thật.
- **conciseness** — đúng chủ đề nhưng dài dòng. (Lưu ý: lan man **trong chủ đề** là conciseness; lan man **sang chủ đề khác** mới là relevance.)
- **instruction-following** — đúng chủ đề nhưng sai định dạng được yêu cầu.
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
    { "description": "<phần đang xét>", "conclusion": "<nhắm trúng / lạc đề — kèm trích dẫn nguyên văn>" }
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
- Mỗi `conclusion` chứa trích dẫn nguyên văn từ response (phần nhắm trúng / phần lạc đề).

## Cơ sở lý thuyết

- **RAGAS Answer Relevancy (Es et al. 2023)** — đo mức câu trả lời nhắm đúng câu hỏi, tách khỏi tính đúng và đầy đủ.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section và một rating rubric cho toàn metric.
- **LLM-as-judge calibration (Zheng et al. 2023, MT-Bench)** — neo vào intent câu hỏi + ngưỡng 'đủ tốt'.
