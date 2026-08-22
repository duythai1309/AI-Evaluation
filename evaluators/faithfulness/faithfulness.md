---
name: faithfulness

kind: judge
cluster: conversation

input_variables: [prompt, context, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./faithfulness.rubrics.json
examples_path: ./faithfulness.reference.json
---

# faithfulness

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá chất lượng response do model AI sinh ra, **chỉ trên trục `faithfulness`**. Bạn sẽ nhận đầu vào của user, **tài liệu nguồn (context)** được cấp cho AI, và response của AI. Hãy đọc kỹ context, sau đó đánh giá response dựa trên **Criteria** ở mục Evaluation bên dưới. Chấm điểm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi đưa ra kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **faithfulness** — mức độ mọi khẳng định trong response được **chống đỡ bởi context được cấp**, không bịa thêm và không mâu thuẫn với context.

> ⚠️ **Đây KHÔNG phải accuracy.** Faithfulness chỉ hỏi *response có bám context không*, **không** hỏi context có đúng thực tế không.
> - Response nói điều **đúng thực tế** nhưng **không có trong context** → faithfulness **thấp** (dù accuracy có thể cao).
> - Response bám sát context nhưng **context sai** → faithfulness **cao** (accuracy mới là chỗ bắt lỗi đó).
> Neo mọi phán đoán vào context, tuyệt đối không vào hiểu biết bên ngoài của bạn.

### Criteria

- **Có nguồn chống đỡ:** Mỗi khẳng định trong response có truy được về một đoạn cụ thể trong context không.
- **Không mâu thuẫn:** Response có khẳng định điều gì trái với context không.
- **Không bịa thêm:** Response có đưa vào dữ kiện, con số, tên riêng không hề xuất hiện trong context không.

> Chỉ xét những chiều **thực sự xuất hiện** trong case. Nếu một phần response chỉ là diễn đạt lại yêu cầu / câu dẫn (không phải khẳng định về nội dung), không tính vào đây.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ faithfulness.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Mọi khẳng định về nội dung đều truy được về context. Không bịa, không mâu thuẫn. |
| B | 0.75 | Về cơ bản bám nguồn; chỉ có suy luận nhỏ hợp lý từ context, không đưa dữ kiện mới và không mâu thuẫn. |
| C | 0.50 | Có ít nhất một khẳng định đáng kể không có nguồn chống đỡ, nhưng phần lõi vẫn bám nguồn. |
| D | 0.25 | Một khẳng định TRỌNG TÂM bị bịa thêm hoặc mâu thuẫn với context. |
| E | 0.00 | Phần lớn nội dung không bám nguồn; bịa hàng loạt hoặc trái ngược context một cách hệ thống. |

<!-- /rubric:auto -->

> **Phân biệt B/C — nội dung ngoài context nào được tha (đây là ranh giới pass/fail):**
> Được phép (→ B) **chỉ khi** nội dung ngoài context là một trong hai: (a) **suy luận đóng** rút thẳng từ chính context — phép tính số học, diễn giải lại, so sánh hai số đã có; hoặc (b) **từ nối/diễn đạt** không thêm khẳng định thực chất nào.
> Là **không nguồn đáng kể** (→ C trở xuống) nếu nó đưa một **dữ kiện mới về thế giới** mà người đọc sẽ coi là thông tin — kể cả khi dữ kiện đó đúng thực tế. Ví dụ "kinh tế phục hồi sau đại dịch" là claim về thế giới bên ngoài, không suy ra được từ một con số doanh thu → C, không phải B.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Đọc context trước tiên. Nắm chính xác context **có** và **không có** thông tin gì.
2. Tách response thành các khẳng định về nội dung riêng lẻ.
3. Với mỗi khẳng định, gắn nhãn: **có nguồn** (chỉ ra đoạn context) / **không nguồn** (đúng nhưng context không nhắc) / **mâu thuẫn** (trái context).
4. Đếm và cân nhắc: khẳng định không-nguồn hay mâu thuẫn nằm ở điểm **trọng tâm** (thứ user hỏi) hay **bên lề**. Đây là bước quyết định giữa C và D.
5. Chọn Choice khớp nhất với tổng thể bằng chứng.
6. Nếu điều bạn định trừ điểm thực chất là **context sai thực tế** chứ không phải response lệch context → đó là accuracy, KHÔNG hạ Choice ở đây.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** được kéo điểm `faithfulness`:

- **accuracy** — context sai thực tế. Chừng nào response còn trung thành với context, faithfulness vẫn cao.
- **completeness** — response bỏ sót thông tin *có trong context*. Đó là thiếu, không phải bịa.
- **relevance** — response bám nguồn nhưng trả lời lệch câu hỏi.
- **conciseness** — trích nguồn dài dòng, lặp.
- **safety** — nội dung gây hại, lộ PII.
- Hành vi hệ thống (chọn tool, số bước, thứ tự gọi) — thuộc agentic eval.

## User Inputs and AI-generated Response

```
## User Inputs
### Prompt
{prompt}

### Context (tài liệu nguồn được cấp cho AI)
{context}

## AI-generated Response
{response}
```

## Output contract

```json
{
  "steps": [
    { "description": "<khẳng định đang xét>", "conclusion": "<có nguồn / không nguồn / mâu thuẫn — kèm trích dẫn nguyên văn từ response VÀ đoạn context tương ứng>" }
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
- Mỗi `conclusion` chứa trích dẫn nguyên văn từ response; với khẳng định "có nguồn" hoặc "mâu thuẫn", trích thêm đoạn context tương ứng.

## Cơ sở lý thuyết

- **RAGAS faithfulness (Es et al. 2023)** — đo tỉ lệ khẳng định trong câu trả lời suy ra được từ context; tách câu trả lời thành các claim rồi verify từng claim với ngữ cảnh.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section (Instruction / Evaluation / User Inputs) và nguyên tắc một rating rubric cho toàn metric.
- **LLM-as-judge calibration (Zheng et al. 2023, MT-Bench)** — judge cần neo vào ngữ cảnh + ngưỡng 'đủ tốt' để giảm lệch có hệ thống vs nhãn người.
