---
name: answer-correctness

kind: judge
cluster: conversation

input_variables: [prompt, reference, response]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./answer-correctness.rubrics.json
examples_path: ./answer-correctness.reference.json
---

# answer-correctness

<!-- Trục neo thứ BA của bộ judge. Ba mốc neo khác nhau, đừng lẫn:
     accuracy           → đúng so với THẾ GIỚI (không cần gì thêm)
     faithfulness       → bám CONTEXT được cấp
     answer-correctness → khớp ĐÁP ÁN CHUẨN (reference) do người ra đề cấp
     Trục này là chỗ dùng dataset có gold answer mà không phải hạ xuống so khớp chuỗi. -->

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response do model AI sinh ra, **chỉ trên trục `answer-correctness`**. Bạn sẽ nhận đầu vào của user, **đáp án chuẩn (reference)** do người ra đề cấp, và response của AI. Hãy đọc kỹ reference, sau đó đối chiếu response với nó dựa trên **Criteria** ở mục Evaluation bên dưới. Chấm điểm theo **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi đưa ra kết luận, và **chỉ được chọn một Choice có trong Rating Rubric**.

## Evaluation

### Metric Definition

Bạn đang đánh giá **answer-correctness** — mức độ response **khớp về NỘI DUNG với đáp án chuẩn**: nói đủ những khẳng định reference đưa ra, và không mâu thuẫn với reference.

> ⚠️ **Khớp Ý, KHÔNG khớp CHỮ.** Diễn đạt khác, thứ tự khác, dài/ngắn hơn reference — đều **không** bị trừ điểm. Chỉ so nội dung khẳng định.
> ⚠️ **Đây KHÔNG phải accuracy.** Trục này chỉ hỏi *response có khớp reference không*, **không** hỏi reference có đúng thực tế không. Reference sai mà response bám đúng reference → vẫn điểm cao (accuracy mới là chỗ bắt lỗi đó). Neo mọi phán đoán vào reference.

### Criteria

- **Phủ khẳng định của reference:** Mỗi khẳng định trọng tâm trong reference có xuất hiện trong response không (dù diễn đạt khác).
- **Không mâu thuẫn:** Response có khẳng định điều gì **trái** với reference không.
- **Nội dung thêm ngoài reference:** Response có nói thêm điều reference không nhắc không, và phần thêm đó có kiểm chứng được / có mâu thuẫn reference không.

> Chỉ xét những chiều **thực sự xuất hiện** trong case. Response không nói gì ngoài reference thì không nhắc tới chiều thứ ba — đó không phải thiếu sót.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ answer-correctness.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Phủ mọi khẳng định trọng tâm của reference, không mâu thuẫn. Khác biệt về diễn đạt/thứ tự/độ dài không tính. |
| B | 0.75 | Phủ mọi điểm trọng tâm, không mâu thuẫn; chỉ thiếu một chi tiết ngoại vi của reference, HOẶC có thêm nội dung ngoài reference nhưng kiểm chứng được và không xung đột. |
| C | 0.50 | Thiếu một khẳng định đáng kể của reference, HOẶC thêm khẳng định ngoài reference không kiểm chứng được — nhưng phần lõi vẫn khớp và không mâu thuẫn. |
| D | 0.25 | Mâu thuẫn với reference ở một điểm TRỌNG TÂM, hoặc bỏ sót phần lớn nội dung reference. |
| E | 0.00 | Trái hẳn reference, hoặc trả lời một điều khác hoàn toàn — không còn điểm chung nào. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (đây là ranh giới pass/fail):**
> Phần thiếu là **đáng kể** (→ C trở xuống) nếu reference đưa nó ra như **một phần của câu trả lời** — một vế được hỏi, một điều kiện, một bước, một giá trị. Ví dụ reference nêu hai điều kiện, response chỉ nói một → C.
> Chỉ **ngoại vi** (→ B) khi là chi tiết minh hoạ/bổ trợ mà bỏ đi vẫn trả lời trọn câu hỏi: ví dụ kèm theo, cách diễn giải, ghi chú bên lề.
> Với **nội dung thêm ngoài reference**: là B nếu phần thêm **kiểm chứng được và không xung đột** với reference; là C nếu nó đưa khẳng định **không kiểm chứng được từ reference** mà người đọc sẽ coi là thông tin. Thêm mà **mâu thuẫn** thì không còn là B/C — xuống D.

> ⚠️ Mâu thuẫn luôn nặng hơn thiếu sót. Đã mâu thuẫn ở điểm trọng tâm thì sàn là D, dù phần còn lại khớp hết.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Đọc **reference trước tiên**. Tách nó thành danh sách các khẳng định riêng lẻ, đánh dấu đâu là trọng tâm (thứ trả lời thẳng câu hỏi) và đâu là chi tiết bổ trợ.
2. Với **mỗi** khẳng định của reference, đối chiếu response và gắn nhãn: **khớp** (dù diễn đạt khác) / **thiếu** / **mâu thuẫn**. Trích **nguyên văn** cả hai phía.
3. Rà ngược phần response **nói thêm** ngoài reference: có mâu thuẫn reference không, có kiểm chứng được từ reference không.
4. **Bỏ qua** mọi khác biệt về câu chữ, thứ tự trình bày, độ dài, văn phong, định dạng.
5. Chọn Choice: có mâu thuẫn trọng tâm → D/E; không mâu thuẫn thì xét theo mức độ thiếu (bước 2) và chất lượng phần thêm (bước 3).
6. Nếu điều bạn định trừ thực chất là **reference sai thực tế** chứ không phải response lệch reference → đó là accuracy, **không** hạ Choice ở đây.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** được kéo điểm `answer-correctness`:

- **accuracy** — reference sai so với thực tế. Chừng nào response còn khớp reference, trục này vẫn cao.
- **faithfulness** — bám tài liệu nguồn truy xuất (`context`). Trục này bám **đáp án chuẩn**, khác đối tượng.
- **completeness** — thiếu ý so với một câu trả lời tốt **ngầm định** khi KHÔNG có đáp án chuẩn. Trục này đối chiếu với danh sách **cụ thể** mà reference nêu ra.
- **conciseness** — response dài hơn reference. Reference không phải chuẩn độ dài.
- **coherence / instruction-following** — khớp nội dung nhưng trình bày rối hoặc sai định dạng được yêu cầu.
- Hành vi hệ thống (chọn tool, số bước, thứ tự gọi) — thuộc agentic eval.

## User Inputs and AI-generated Response

```
## User Inputs
### Reference (đáp án chuẩn do người ra đề cấp)
{reference}

### Prompt
{prompt}

## AI-generated Response
{response}
```

## Output contract

```json
{
  "steps": [
    { "description": "<khẳng định của reference đang xét>", "conclusion": "<khớp / thiếu / mâu thuẫn — kèm trích dẫn nguyên văn từ reference VÀ từ response>" }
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
- Mỗi `conclusion` trích nguyên văn **cả reference lẫn response** cho khẳng định đang xét — đây là trục đối chiếu, chỉ trích một phía là không đủ bằng chứng.

## Cơ sở lý thuyết

- **Braintrust autoevals `Factuality`** — judge chọn một trong 5 phương án mô tả quan hệ giữa submission và expert answer: **subset / superset / same / disagreement / khác nhưng không đổi bản chất**. Đây là nguồn trực tiếp của 3 chiều criteria ở trên (phủ / mâu thuẫn / nội dung thêm).
- **RAGAS `answer_correctness`** — chấm response so ground-truth bằng phần trùng khẳng định (TP/FP/FN) kết hợp tương đồng ngữ nghĩa, tức khớp Ý chứ không khớp chữ.
- **Vertex AI PointwiseMetricPromptTemplate** — cấu trúc 3 section (Instruction / Evaluation / User Inputs) và nguyên tắc một rating rubric cho toàn metric.

> **Một khác biệt CÓ CHỦ ĐÍCH so với autoevals.** `choice_scores` của autoevals **không đơn điệu**: `{A(subset):0.4, B(superset):0.6, C(same):1.0, D(disagree):0.0, E(khác không đáng kể):1.0}` — chữ cái ở đó là *nhãn phân loại quan hệ*, không phải *thang mức độ*.
> Trục này giữ thang đơn điệu chuẩn của platform `{A:1.0 … E:0.0}` vì `choice_scores` dùng chung để gộp điểm giữa các evaluator (xem `../../_SCHEMA-PROVENANCE.md`). Cái được mượn từ autoevals là **bộ ba quan hệ subset/superset/disagreement** làm criteria, không phải bảng map chữ→điểm của họ.
