---
name: context-recall

kind: judge
cluster: rag

input_variables: [prompt, context, reference]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./context-recall.rubrics.json
examples_path: ./context-recall.reference.json
---

# context-recall

## Instruction

Bạn là chuyên gia đánh giá hệ thống RAG. Nhiệm vụ của bạn là đánh giá **khâu truy xuất**, **chỉ trên trục `context-recall`** — context được lấy về có chứa **đủ** thông tin cần để dựng câu trả lời chuẩn không. Bạn nhận câu hỏi (`prompt`), context được truy xuất, và `reference` (đáp án chuẩn). **Không có response của AI** — bạn đối chiếu **reference với context**. Đánh giá theo **Criteria**, **Rating Rubric**, **Evaluation Steps**. Giải thích từng bước, **chỉ được chọn một Choice**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **context-recall** — mức độ context truy xuất chứa đủ thông tin để dựng `reference`: mọi khẳng định trong reference có truy được về context không. Đây là thước đo **độ đầy đủ (recall)** của khâu truy xuất — có bỏ sót nguồn không.

### Criteria

- **Độ phủ (coverage):** Mỗi khẳng định trong reference có tìm được nguồn chống đỡ trong context không.
- **Thiếu sót (gap):** Có mảng thông tin nào của reference không có trong context — tức retrieval bỏ sót — không.

> Đối chiếu **reference ↔ context**, không đụng response. Xét context có **đủ** không (recall), không xét context có **sạch nhiễu** không (đó là `context-relevance`).

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ context-recall.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Mọi khẳng định trong reference đều truy được về context. Retrieval lấy đủ. |
| B | 0.75 | Đủ ở mọi điểm trọng tâm; chỉ thiếu chi tiết phụ không làm đổi câu trả lời chuẩn. |
| C | 0.50 | Thiếu một mảng đáng kể của reference, nhưng phần lõi vẫn có nguồn trong context. |
| D | 0.25 | Thiếu một phần TRỌNG TÂM của reference — không thể dựng câu trả lời đúng chỉ từ context. |
| E | 0.00 | Context gần như không chứa thông tin cần cho reference; retrieval trượt. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" (ranh giới pass/fail, threshold 0.75 = B):** Thiếu **đáng kể** (→ C trở xuống, D nếu trọng tâm) khi thiếu một mảng thông tin reference cần, khiến không thể dựng câu trả lời đúng chỉ từ context. Chỉ **ngoại vi** (→ B) khi thiếu chi tiết phụ, phần cốt lõi vẫn có nguồn.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Tách `reference` (đáp án chuẩn) thành các **khẳng định** riêng lẻ.
2. Với mỗi khẳng định, tìm trong context có đoạn chống đỡ không; gắn nhãn **có-nguồn** / **thiếu**.
3. Ước lượng tỉ lệ khẳng định của reference được context phủ.
4. Phân loại phần thiếu là **trọng tâm** hay **ngoại vi** — bước quyết định giữa C và D.
5. Chọn Choice khớp nhất với độ phủ.
6. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

- **context-relevance** — context có nhiễu/lạc đề không. Recall xét có **đủ**, không xét sạch.
- **faithfulness** — response có bám context không. Recall đối chiếu reference với context, không đụng response.
- **completeness** — *response* của AI có đủ ý không. Recall xét khâu *truy xuất* có đủ nguồn không.
- **accuracy** — reference đúng/sai thực tế. Recall chỉ hỏi context có chứa reference không.
- **answer relevance** — câu trả lời có trúng câu hỏi không.

## User Inputs

```
## Câu hỏi
{prompt}

## Context được truy xuất
{context}

## Reference (đáp án chuẩn — đối chiếu độ phủ)
{reference}
```

## Output contract

```json
{
  "steps": [
    { "description": "<khẳng định trong reference>", "conclusion": "<có nguồn trong context hay thiếu, kèm trích nguyên văn>" }
  ],
  "choice": "A",
  "score": 1.0,
  "pass": true,
  "reason": "<1–2 câu, dẫn chứng cụ thể>"
}
```

**Ràng buộc:** `choice` ∈ {A,B,C,D,E}; `score` khớp `choice_scores`; `pass` = `score>=0.75`; `steps` trước `choice`.

## Cơ sở lý thuyết

- **RAGAS Context Recall** — đối chiếu từng khẳng định của ground-truth answer với context truy xuất; đo độ đầy đủ (recall) của retrieval, tách khỏi độ sạch (context-relevance) và khỏi việc response có bám nguồn (faithfulness).
- **LLM-as-judge calibration (Zheng et al. 2023)** — neo phán đoán vào các khẳng định cụ thể + ngưỡng "đủ tốt".
