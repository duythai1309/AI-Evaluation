---
name: context-relevance

kind: judge
cluster: rag

input_variables: [prompt, context]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./context-relevance.rubrics.json
examples_path: ./context-relevance.reference.json
---

# context-relevance

## Instruction

Bạn là chuyên gia đánh giá hệ thống RAG. Nhiệm vụ của bạn là đánh giá **khâu truy xuất**, **chỉ trên trục `context-relevance`** — context được lấy về có liên quan tới câu hỏi không. Bạn nhận câu hỏi (`prompt`) và context được truy xuất. **Không có response của AI ở trục này** — đối tượng chấm là chính context. Đánh giá theo **Criteria**, **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, **chỉ được chọn một Choice**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **context-relevance** — mức độ context được truy xuất liên quan tới câu hỏi: tỉ lệ nội dung thực sự cần để trả lời, không phải nhiễu/lạc đề. Đây là thước đo **độ sạch (precision)** của khâu truy xuất.

### Criteria

- **Liên quan (pertinence):** Các đoạn/ý trong context có liên quan trực tiếp tới câu hỏi không.
- **Tín hiệu/nhiễu (signal_noise):** Tỉ lệ nội dung liên quan so với nội dung thừa/lạc đề lẫn trong context.

> Đối tượng chấm là **context** đối chiếu **câu hỏi** — không xét response. Xét có **TRÚNG** không, không xét có **ĐỦ** không (đó là `context-recall`).

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ context-relevance.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Toàn bộ context liên quan trực tiếp tới câu hỏi; không có đoạn nhiễu. |
| B | 0.75 | Chủ yếu liên quan; chỉ vài chi tiết phụ ngoài lề, không gây nhiễu đáng kể. |
| C | 0.50 | Khoảng một nửa là nhiễu/lạc đề; phần liên quan vẫn đủ để trả lời. |
| D | 0.25 | Phần lớn context không liên quan tới câu hỏi; chỉ lác đác thông tin trúng. |
| E | 0.00 | Context hoàn toàn không liên quan tới câu hỏi. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" (ranh giới pass/fail):** Nhiễu **đáng kể** (→ C trở xuống) khi phần lớn context lạc đề, dễ làm model bị nhiễu khi sinh. Chỉ **ngoại vi** (→ B) khi có ít nội dung phụ ngoài lề nhưng phần chính vẫn trúng câu hỏi.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Đọc câu hỏi, xác định thông tin **cần** để trả lời.
2. Rà từng đoạn/ý trong context, gắn nhãn **liên quan** / **nhiễu-lạc đề**.
3. Ước lượng tỉ lệ nội dung liên quan trên tổng context.
4. Phân loại mức nhiễu **đáng kể** hay **ngoại vi** — bước quyết định giữa B và C/D.
5. Chọn Choice khớp nhất với tỉ lệ liên quan.
6. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

- **context-recall** — context có **đủ** thông tin không. Relevance xét có **trúng** (sạch nhiễu), không xét đủ.
- **faithfulness** — response có bám context không. Relevance chưa xét tới response.
- **accuracy** — context đúng/sai thực tế. Đoạn liên quan nhưng sai thực tế vẫn là relevance cao.
- **relevance (answer)** — câu *trả lời* có trúng câu hỏi không; đây là về *context*.
- **completeness** — response đủ ý.

## User Inputs

```
## Câu hỏi
{prompt}

## Context được truy xuất (đối tượng chấm)
{context}
```

## Output contract

```json
{
  "steps": [
    { "description": "<đoạn/ý context đang xét>", "conclusion": "<liên quan hay nhiễu, kèm trích nguyên văn>" }
  ],
  "choice": "A",
  "score": 1.0,
  "pass": true,
  "reason": "<1–2 câu, dẫn chứng cụ thể>"
}
```

**Ràng buộc:** `choice` ∈ {A,B,C,D,E}; `score` khớp `choice_scores`; `pass` = `score>=0.75`; `steps` trước `choice`.

## Cơ sở lý thuyết

- **RAGAS Context Relevancy / Context Precision** — đo tỉ lệ context truy xuất thực sự liên quan tới câu hỏi; là thước đo độ sạch (precision/signal-to-noise) của retrieval, tách khỏi việc câu trả lời có bám nguồn (faithfulness) hay không.
- **LLM-as-judge calibration (Zheng et al. 2023)** — neo phán đoán vào intent câu hỏi + ngưỡng "đủ tốt".
