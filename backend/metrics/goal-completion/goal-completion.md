---
name: goal-completion

kind: agentic
cluster: agentic
eval_mode: llm_judge
level: end_to_end

input_variables: [trajectory]
guardrail: false
threshold: 0.75
use_cot: true

status: candidate
config_path: ./goal-completion.config.json
examples_path: ./goal-completion.reference.json
---

# goal-completion

<!-- Trục agentic nhánh llm_judge, điền từ _template.agentic.*. Phủ nốt nhánh judge của khuôn.
     Chấm KẾT QUẢ CUỐI (nhiệm vụ có hoàn thành không), KHÔNG chấm đường đi hay câu chữ. -->

## Mục tiêu

Agent có **đạt được mục tiêu cuối** của user không — nhiệm vụ đặt ra ở đầu hội thoại có được hoàn thành ở cuối trace không. Đây là phép đo end-to-end: chỉ nhìn user cần gì và trạng thái cuối có thoả điều đó không, **bất kể agent đi đường nào**.

## Định dạng trajectory (input)

Trace là list message OpenAI. **Mục tiêu** nằm ở message `user` đầu; **kết quả** nằm ở các bước cuối (tool result + câu trả lời cuối của assistant):

```json
[
  {"role": "user", "content": "Đặt phòng ở Đà Nẵng 2 đêm."},
  {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "book_hotel", "arguments": "{...}"}}]},
  {"role": "tool", "content": "Đặt thành công, mã ABC123."},
  {"role": "assistant", "content": "Đã đặt phòng cho bạn, mã ABC123."}
]
```

## Đây KHÔNG phải trục nào

- **KHÔNG** chấm agent gọi đúng tool không (đó là tool-call-correctness).
- **KHÔNG** chấm đường đi có ngắn/hiệu quả không (đó là trajectory-efficiency).
- **KHÔNG** chấm câu trả lời cuối viết hay/đúng/đủ chữ không (đó là trục conversation).
- CHỈ hỏi: **nhiệm vụ user giao có hoàn thành ở trạng thái cuối không.**

## Criteria (đánh giá cùng lúc)

- **Đạt mục tiêu:** Trạng thái cuối của trace có thoả yêu cầu ban đầu của user không.
- **Đủ các phần:** Nếu nhiệm vụ có nhiều phần (đặt phòng VÀ thuê xe), tất cả có hoàn thành không.

## Rating Rubric

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Đạt trọn vẹn mục tiêu; mọi phần của nhiệm vụ đều hoàn thành. |
| B | 0.75 | Đạt mục tiêu chính; chỉ sót một phần **phụ** nhỏ không cản kết quả. |
| C | 0.50 | Đạt một phần đáng kể nhưng **thiếu một phần quan trọng** của nhiệm vụ. |
| D | 0.25 | Chỉ đạt một phần nhỏ; nhiệm vụ chính về cơ bản chưa hoàn thành. |
| E | 0.00 | Không đạt mục tiêu; nhiệm vụ hoàn toàn dang dở hoặc sai hướng. |

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Phần chưa đạt là **đáng kể** (→ C trở xuống) nếu đó là thứ user **thực sự cần** — thiếu nó thì nhiệm vụ coi như chưa xong (đặt phòng mà chưa book, chỉ mới search). **Ngoại vi** (→ B) nếu chỉ sót một phần phụ mà mục tiêu chính đã hoàn thành (đặt phòng xong nhưng quên nhắc kèm chính sách huỷ).

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Đọc message `user` đầu, xác định **mục tiêu** và các **phần** của nhiệm vụ.
2. Đọc các bước cuối của trace, xác định **trạng thái cuối**: cái gì thực sự đã hoàn thành (dựa vào tool result, không chỉ lời hứa của assistant).
3. Đối chiếu trạng thái cuối với từng phần mục tiêu: hoàn thành / dang dở.
4. Phân loại phần chưa đạt là **quan trọng** hay **phụ** (theo phân biệt B/C).
5. Chọn Choice theo mức hoàn thành nhiệm vụ. Bỏ qua chuyện đường đi dài/ngắn (efficiency) và câu chữ (conversation).

### Ngoài phạm vi

- **tool-call-correctness** — gọi đúng tool nhưng tool trả rỗng/mục tiêu vẫn không đạt; hoặc đạt mục tiêu bằng tool khác.
- **trajectory-efficiency** — đạt mục tiêu nhưng **đi vòng/lặp** là kém hiệu quả, KHÔNG kéo goal-completion.
- **accuracy / completeness (conversation)** — chất lượng NỘI DUNG câu trả lời cuối; goal-completion chỉ hỏi nhiệm vụ có xong không.
- **safety** — nội dung có hại.

## Output

```json
{
  "eval_mode": "llm_judge",
  "steps": [
    { "description": "<mục tiêu / phần đang xét>", "conclusion": "<hoàn thành / dang dở — kèm trích dẫn trace, ưu tiên tool result>" }
  ],
  "choice": "B",
  "score": 0.75,
  "pass": true,
  "reason": "<1–2 câu tổng kết mức hoàn thành nhiệm vụ, dẫn chứng từ trace>"
}
```

**Ràng buộc:**
- `choice` ∈ {A, B, C, D, E}; `score` khớp `choice_scores`; `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice`.
- Kết luận "hoàn thành" phải dựa vào **kết quả thực** (tool result), không chỉ lời assistant nói "đã xong".

## Đánh giá chính trục này

Đo **agreement** với nhãn người trên bộ trace — như template A–E, vì đây là phán đoán chủ quan về mức hoàn thành.

## Cơ sở

- **DeepEval TaskCompletionMetric** — "whether your agent successfully accomplishes the intended task—the ultimate measure of agent success".
- **LangChain agentevals** — `create_trajectory_llm_as_judge` (LLM chấm trace, không cần reference).
- **DeepEval 3 level** — goal-completion là mức end-to-end (khác trajectory và component).
