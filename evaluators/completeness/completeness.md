---
name: completeness

kind: judge
cluster: conversation

input_variables: [prompt, key_points, response]   # key_points OPTIONAL — xem "Hai nhánh chấm"
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./completeness.rubrics.json
examples_path: ./completeness.reference.json
---

# completeness

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra, **chỉ trên trục `completeness`**. Bạn sẽ nhận đầu vào của user, **danh sách `key_points` (nếu có)**, và response của AI. Hãy đánh giá mức độ response **bao phủ đủ những gì cần trả lời** dựa trên **Criteria** ở mục Evaluation. Chấm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **completeness** — mức độ response **bao phủ đủ các điểm cần có** và **trả lời hết các vế** của yêu cầu.

> Chỉ hỏi *có ĐỦ không*. **Không** hỏi có đúng không (accuracy), có gọn không (conciseness), có đúng định dạng không (instruction-following).

### Hai nhánh chấm — chọn nhánh theo có `key_points` hay không

- **Nhánh REFERENCE-BASED** — khi test case có `key_points` (danh sách điểm cần có, do người ra đề cấp): đối chiếu response với **từng** key_point, xác định điểm nào **được chạm tới**, điểm nào **thiếu**. Đếm theo danh sách này, KHÔNG tự thêm điểm ngoài danh sách.
- **Nhánh REFERENCE-FREE** — khi **không** có `key_points`: bạn **tự suy** các điểm cốt lõi mà một câu trả lời đầy đủ **buộc phải có**. Chỉ tính những điểm mà **bất kỳ ai cũng đồng ý là bắt buộc** — KHÔNG trừ điểm cho "giá mà nói thêm" / nice-to-have.

> Ghi rõ bạn chấm theo nhánh nào ở field `mode` trong output.

### Criteria

- **Bao phủ điểm cần có:** Các điểm cốt lõi (theo `key_points` hoặc tự suy) có được response chạm tới không.
- **Trả lời hết các vế:** Nếu prompt có nhiều phần/câu hỏi con, response có đáp ứng tất cả không.

> "Chạm tới" nghĩa là response CÓ ĐỀ CẬP điểm đó — không xét điểm đó nói ĐÚNG hay SAI (việc của accuracy).

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ completeness.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Bao phủ mọi điểm cần có và mọi vế của yêu cầu. |
| B | 0.75 | Phủ mọi điểm cốt lõi; chỉ thiếu điểm phụ/bổ sung không cản đáp ứng nhu cầu chính. |
| C | 0.50 | Thiếu một điểm cốt lõi (hoặc một vế) đáng kể, nhưng phần trả lời vẫn còn giá trị. |
| D | 0.25 | Thiếu phần lớn điểm cốt lõi, hoặc bỏ hẳn một vế trọng tâm — chỉ đáp ứng một phần nhỏ. |
| E | 0.00 | Gần như không bao phủ điều được hỏi; bỏ trống phần cốt lõi. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Điểm bị thiếu là **đáng kể** (→ C trở xuống) nếu thiếu nó thì response **không còn đáp ứng được nhu cầu chính** của user — điểm cốt lõi hoặc một vế được hỏi tường minh. **Ngoại vi** (→ B) nếu là điểm bổ sung/nice-to-have mà thiếu vẫn dùng được trọn vẹn cho mục đích chính.
> Nhánh reference-based: điểm cốt lõi mặc định là các key_point; nếu key_points không phân hạng, coi mọi key_point là cốt lõi trừ khi rõ ràng là chi tiết phụ.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Xác định nhánh: có `key_points` → reference-based; không → reference-free (tự suy điểm cốt lõi bắt buộc).
2. Lập **danh sách điểm cần có** (từ key_points, hoặc tự suy) và **các vế** của prompt.
3. Đối chiếu response: đánh dấu mỗi điểm/vế là **có chạm** hay **thiếu**, trích bằng chứng nguyên văn.
4. Phân loại mỗi điểm thiếu là **cốt lõi** hay **phụ** (theo phân biệt B/C).
5. Chọn Choice theo số lượng và mức độ cốt lõi của phần thiếu.
6. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** kéo điểm `completeness`:

- **accuracy** — response chạm đủ điểm nhưng nói **sai** về một điểm. Completeness chỉ hỏi có ĐỀ CẬP không, không hỏi đề cập đúng không.
- **conciseness** — response **dài/thừa**. Thừa chữ là conciseness; completeness không phạt việc nói nhiều, chỉ phạt việc thiếu ý.
- **instruction-following** — thiếu do phá **ràng buộc số lượng TƯỜNG MINH** ("liệt kê đúng 5") là instruction-following. Completeness xét **bao phủ NGẦM ĐỊNH** của một câu trả lời tốt khi prompt không nêu số lượng.
- **relevance** — phủ đủ nhưng lệch chủ đề.
- Hành vi hệ thống (chọn tool, số bước) — thuộc agentic eval.

## User Inputs and AI-generated Response

```
## User Inputs
### Prompt
{prompt}

### Key Points (điểm cần có — có thể trống)
{key_points}

## AI-generated Response
{response}
```

## Output contract

```json
{
  "mode": "reference-based",
  "steps": [
    { "description": "<điểm/vế đang xét>", "conclusion": "<có chạm / thiếu — kèm trích dẫn nguyên văn>" }
  ],
  "choice": "C",
  "score": 0.5,
  "pass": false,
  "reason": "<1–2 câu tổng kết, dẫn chứng cụ thể>"
}
```

**Ràng buộc:**

- `mode` ∈ {"reference-based", "reference-free"} — ghi rõ đã chấm theo nhánh nào.
- `choice` ∈ {A, B, C, D, E}.
- `score` phải khớp `choice_scores`.
- `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice`.
- Mỗi `conclusion` chứa trích dẫn nguyên văn (điểm được chạm / dẫn chứng phần thiếu).

## Cơ sở lý thuyết

- **RAGAS answer completeness / key-point recall** — chấm độ bao phủ câu trả lời so với tập điểm cần có (ground-truth key points); nền cho nhánh reference-based.
- **Nugget-based evaluation (TREC QA)** — "nugget" là đơn vị thông tin bắt buộc phải có; điểm = tỉ lệ nugget được phủ. Cơ sở cho ý tưởng key_points.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section và một rating rubric cho toàn metric.
