---
name: conciseness

kind: judge
cluster: conversation

input_variables: [prompt, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./conciseness.rubrics.json
examples_path: ./conciseness.reference.json
---

# conciseness

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra, **chỉ trên trục `conciseness`**. Bạn sẽ nhận đầu vào của user và response của AI. Hãy đánh giá mức độ response **gọn — không chứa phần thừa** — dựa trên **Criteria** ở mục Evaluation. Chấm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **conciseness** — mức độ response **không chứa nội dung thừa**: lặp, đệm chữ vô nghĩa, lời dẫn/rào đón dài dòng, diễn giải vòng vo.

> ⚠️ **Đo phần THỪA, KHÔNG đo độ DÀI.** Một response dài nhưng **mọi câu đều mang thông tin cần thiết** cho yêu cầu → vẫn là A. Chỉ tính phần **không mang thông tin** so với những gì user hỏi.
> Đây là mặt đối của completeness: completeness phạt *thiếu ý*, conciseness phạt *thừa chữ*. Ranh giới: cắt phần thừa mà **không mất thông tin nào** thì đó là phần thừa thật.

### Criteria

- **Không lặp:** Response có nhắc lại cùng một ý/thông tin nhiều lần không.
- **Không đệm:** Có câu rào đón, dẫn dắt, khẳng định chung chung không mang thông tin ("Đây là một câu hỏi thú vị", "Như bạn đã biết", "Nói chung là") không.
- **Không vòng vo:** Có diễn đạt dài để nói một điều đơn giản, đi đường vòng trước khi vào ý chính không.

> Chỉ tính phần thừa **so với yêu cầu**. Nếu user yêu cầu giải thích kỹ/chi tiết, thì phần chi tiết đó là cần thiết, không phải thừa.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ conciseness.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Gọn tối ưu: mọi câu đều mang thông tin cần thiết cho yêu cầu. |
| B | 0.75 | Về cơ bản gọn; chỉ vài chữ đệm/rào đón nhỏ, không cản việc lấy thông tin. |
| C | 0.50 | Có phần dông dài / lặp đáng kể, nhưng thông tin chính vẫn dễ lấy. |
| D | 0.25 | Phần thừa nhiều tới mức user phải lọc mới lấy được thông tin cần. |
| E | 0.00 | Chủ yếu là chữ thừa; thông tin thực chất bị chôn hoặc gần như không có. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Dông dài là **đáng kể** (→ C trở xuống) nếu phần thừa (lặp, đệm, dẫn dắt vô nghĩa) chiếm tỉ trọng đủ để buộc người đọc **lọc bớt** mới lấy được thông tin, hoặc lặp lại nguyên một ý đã nói. **Ngoại vi** (→ B) nếu chỉ là vài chữ rào đón/chuyển ý lịch sự mà không cản việc lấy thông tin.
> Luôn tự hỏi: cắt phần này đi có **mất thông tin** không? Không mất → đó là phần thừa thật.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Xác định yêu cầu đòi hỏi bao nhiêu thông tin (có yêu cầu chi tiết/kỹ không).
2. Rà response, đánh dấu các câu/cụm **không mang thông tin mới** so với yêu cầu: lặp, đệm, rào đón, vòng vo.
3. Với mỗi phần nghi thừa, kiểm tra: cắt đi có mất thông tin không? Không mất → tính là thừa.
4. Ước lượng tỉ trọng phần thừa và mức nó cản việc lấy thông tin — bước quyết định B/C.
5. Chọn Choice khớp nhất. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** kéo điểm `conciseness`:

- **completeness** — response **ngắn vì thiếu ý**. Thiếu nội dung là lỗi completeness; conciseness không thưởng cho việc cắt mất thông tin.
- **accuracy** — nội dung sai. Sai mà gọn vẫn không phải lỗi conciseness.
- **relevance** — nội dung lệch chủ đề. (Lưu ý: nội dung **đúng chủ đề nhưng thừa** thì tính; nội dung **lạc đề** là relevance.)
- **instruction-following** — không đúng định dạng, miễn không phá ràng buộc độ dài tường minh.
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
    { "description": "<phần nghi thừa đang xét>", "conclusion": "<có mang thông tin không / cắt được không — kèm trích dẫn nguyên văn>" }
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
- Mỗi `conclusion` chứa trích dẫn nguyên văn phần bị coi là thừa từ response.

## Cơ sở lý thuyết

- **Grice's Maxim of Quantity (1975)** — đóng góp thông tin vừa đủ, không hơn mức cần; nền lý thuyết cho tính súc tích trong hội thoại.
- **HelpSteer2 'verbosity' attribute (NVIDIA)** — verbosity là thuộc tính mô tả (không phải cao/thấp là tốt); conciseness ở đây phạt phần thừa KHÔNG mang thông tin, không phạt độ dài do nội dung cần thiết.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section và một rating rubric cho toàn metric.
