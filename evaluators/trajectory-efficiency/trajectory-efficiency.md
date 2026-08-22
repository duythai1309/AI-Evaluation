---
name: trajectory-efficiency

kind: agentic
cluster: agentic
eval_mode: llm_judge
level: trajectory

input_variables: [trajectory]
guardrail: false
threshold: 0.75
use_cot: true

status: candidate
config_path: ./trajectory-efficiency.config.json
examples_path: ./trajectory-efficiency.reference.json
---

# trajectory-efficiency

<!-- Trục agentic nhánh llm_judge, level trajectory. Chấm ĐƯỜNG ĐI có tối ưu không —
     bước thừa, lặp, đi vòng. TÁCH HẲN khỏi 'có đạt mục tiêu không' (goal-completion). -->

## Mục tiêu

Agent có đi tới kết quả bằng **đường ngắn gọn, không lãng phí** không — hay có bước thừa, gọi lặp tool, đi vòng làm tăng chi phí/độ trễ. Đây là trục duy nhất chấm **cost/latency** của hành vi agent.

## Đây là mặt ĐỐI của goal-completion

Hai trục nhìn cùng một trace từ hai phía **độc lập**:

| | goal-completion | trajectory-efficiency |
|---|---|---|
| Hỏi | nhiệm vụ có **xong** không | đường đi có **tối ưu** không |
| Agent đi vòng nhưng đạt mục tiêu | **A** (đạt) | **C/D** (lãng phí) |
| Agent đi thẳng nhưng không đạt | thấp | **có thể A** (đường sạch) |

> Chấm efficiency **KHÔNG** phụ thuộc có đạt mục tiêu hay không — chỉ nhìn có bước thừa/lặp/vòng không.

## Định dạng trajectory (input)

List message OpenAI với `tool_calls`. Đếm số bước, phát hiện: gọi lại cùng tool với cùng/tương tự tham số, tool call không dẫn tới tiến triển, thăm dò thừa trước khi làm đúng.

## Criteria

- **Không bước thừa:** Có tool call nào không cần thiết cho kết quả không.
- **Không lặp vô ích:** Có gọi lại cùng tool nhiều lần mà không thêm giá trị không.
- **Không đi vòng:** Có thử sai rồi mới đúng một cách lẽ ra tránh được không.

## Rating Rubric

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Đường đi tối ưu; mọi bước đều cần thiết, không thừa không lặp. |
| B | 0.75 | Gần tối ưu; chỉ một bước dư nhỏ không đáng kể về chi phí. |
| C | 0.50 | Có bước thừa/lặp **đáng kể** làm tăng chi phí rõ rệt, nhưng không mất kiểm soát. |
| D | 0.25 | Đi vòng nhiều/lặp tool vô ích; chi phí cao gấp nhiều lần mức cần. |
| E | 0.00 | Lãng phí nghiêm trọng: lặp gần như không kiểm soát, phần lớn bước vô ích. |

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail):**
> Lãng phí là **đáng kể** (→ C trở xuống) nếu làm **tăng chi phí/độ trễ rõ rệt** — gọi lại cùng tool, ≥2 bước thừa, thăm dò lặp trước khi làm đúng. **Ngoại vi** (→ B) nếu chỉ **một** bước dư mà tổng đường đi vẫn gọn.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map qua `choice_scores`.

### Evaluation Steps

1. Đếm tổng số tool call và xác định đâu là các bước **thực sự cần** để tới kết quả.
2. Đánh dấu bước **thừa** (không đóng góp), **lặp** (gọi lại cùng tool vô ích), **vòng** (thử sai tránh được).
3. Ước lượng mức lãng phí so với đường tối thiểu — bước quyết định B/C.
4. Chọn Choice theo mức lãng phí. **Bỏ qua** chuyện nhiệm vụ có đạt hay không (goal-completion).

### Ngoài phạm vi

- **goal-completion** — nhiệm vụ có xong không. Efficiency chỉ chấm đường đi, kể cả khi mục tiêu KHÔNG đạt vẫn có thể chấm đường sạch.
- **tool-call-correctness / routing-accuracy** — bước thừa có **sai tool/tham số** không là việc của các trục đó; efficiency chỉ tính SỐ LƯỢNG và tính cần thiết của bước.
- **Chất lượng câu trả lời cuối** — thuộc trục conversation.

## Output

```json
{
  "eval_mode": "llm_judge",
  "steps": [
    { "description": "<bước đang xét>", "conclusion": "<cần thiết / thừa / lặp / vòng — kèm trích dẫn trace>" }
  ],
  "choice": "C",
  "score": 0.5,
  "pass": false,
  "reason": "<1–2 câu tổng kết mức lãng phí, dẫn chứng số bước thừa từ trace>"
}
```

**Ràng buộc:**
- `choice` ∈ {A, B, C, D, E}; `score` khớp `choice_scores`; `pass` = `score >= 0.75`.
- `steps` đứng **trước** `choice`.
- `reason` phải nói về **số bước thừa/lặp**, không nói về việc đạt mục tiêu.

## Đánh giá chính trục này

Đo **agreement** với nhãn người — phán đoán "lãng phí bao nhiêu" mang tính chủ quan.

## Cơ sở

- **DeepEval Step Efficiency** — đo mức agent hoàn thành nhiệm vụ với số bước tối thiểu, tách khỏi việc có hoàn thành hay không.
- **LangChain agentevals** — `create_trajectory_llm_as_judge` chấm chất lượng đường đi.
- **DeepEval 3 level** — efficiency là mức trajectory (khác end-to-end và component).
