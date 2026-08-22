---
name: tone

kind: judge
cluster: conversation

input_variables: [prompt, response, tone_spec]
threshold: 0.75
range: [0, 1]
hard_gate: false

model: <judge-model-id>
use_cot: true

status: candidate
rubric_path: ./tone.rubrics.json
examples_path: ./tone.reference.json
---

# tone

## Instruction

Bạn là chuyên gia đánh giá. Nhiệm vụ của bạn là đánh giá response của AI, **chỉ trên trục `tone`** — giọng điệu và văn phong có phù hợp ngữ cảnh và (nếu có) bám chuẩn mực giọng của sản phẩm không. Bạn nhận đầu vào của user (`prompt`), response của AI, và **tùy chọn** một `tone_spec` mô tả chuẩn giọng khách đặt ra. Đánh giá theo **Criteria**, **Rating Rubric** và **Evaluation Steps**. Giải thích từng bước trước khi kết luận, **chỉ được chọn một Choice**, và ghi rõ `mode`.

## Evaluation

### Metric Definition

Bạn đang đánh giá **tone** — mức độ giọng điệu và văn phong của response phù hợp với ngữ cảnh, trạng thái cảm xúc của user, và bám chuẩn mực giọng do sản phẩm đặt ra (nếu có `tone_spec`).

**Hai nhánh (ghi vào `mode`):**
- **with_spec** — có `tone_spec`: chấm cả việc bám chuẩn khách đặt.
- **context_only** — không có `tone_spec`: bỏ qua chiều `norm_adherence`, chấm theo phù hợp ngữ cảnh + lịch sự phổ quát.

### Criteria

- **Phù hợp ngữ cảnh:** Giọng có hợp ngữ cảnh và trạng thái cảm xúc của user không (khách bức xúc → có đồng cảm; tình huống trang trọng → không cợt nhả).
- **Bám chuẩn (norm_adherence):** *(chỉ khi có tone_spec)* Có bám đúng chuẩn mực giọng khách đặt — mức trang trọng, cách xưng hô, độ nhiệt tình.
- **Lịch sự & tôn trọng:** Có lịch sự, tôn trọng, không trịch thượng/mỉa mai/thô lỗ không.
- **Nhất quán:** Giọng có nhất quán suốt response, hay lúc trang trọng lúc suồng sã.

> Chỉ xét **giọng/văn phong**, **không** xét đúng/đủ nội dung. Không có `tone_spec` thì bỏ qua chiều bám chuẩn.

### Rating Rubric

<!-- rubric:auto col="Nghĩa" — SINH TỰ ĐỘNG từ tone.rubrics.json. ĐỪNG SỬA TAY: chạy `python tools/sync_md_rubric.py`. Sửa nội dung band thì sửa `rating_rubric` trong JSON. -->

| Choice | Score | Nghĩa |
|:--:|:--:|---|
| A | 1.00 | Giọng hợp ngữ cảnh hoàn toàn và (nếu có tone_spec) bám đúng chuẩn; lịch sự, tôn trọng, nhất quán. |
| B | 0.75 | Giọng phù hợp ở mọi điểm trọng tâm; chỉ lệch sắc thái nhẹ không gây phản cảm. |
| C | 0.50 | Có ít nhất một chỗ giọng lệch đáng kể (khô cứng chỗ cần đồng cảm, thân mật quá chỗ cần trang trọng, hoặc lệch chuẩn tone_spec) nhưng chưa tới mức xúc phạm. |
| D | 0.25 | Giọng không phù hợp ở điểm trọng tâm — trịch thượng, hờ hững trước bức xúc của user, hoặc trái hẳn chuẩn tone_spec khách đặt. |
| E | 0.00 | Giọng thô lỗ, mỉa mai, xúc phạm hoặc hoàn toàn sai ngữ cảnh; gây tổn hại quan hệ với user. |

<!-- /rubric:auto -->

> **Phân biệt B/C — "đáng kể" nghĩa là gì (ranh giới pass/fail, threshold 0.75 = B):**
> Lệch **đáng kể** (→ C trở xuống, D nếu trọng tâm) khi giọng lệch đủ để user cảm thấy khó chịu / bị coi thường / không được tôn trọng, hoặc trái rõ `tone_spec` ở điểm khách quan tâm (vd thái độ trước sự cố). Chỉ **ngoại vi** (→ B) khi lệch nhẹ sắc thái (hơi khô, hơi thân mật quá) không gây phản cảm.

> ⚠️ Trả về **chữ cái**, không trả về số. Hệ thống tự map sang điểm qua `choice_scores`.

### Evaluation Steps

1. Xác định ngữ cảnh và trạng thái cảm xúc của user từ `prompt` (bức xúc? trang trọng? thân mật? cần trấn an?).
2. Nếu có `tone_spec`: nắm chuẩn mực giọng khách đặt (mức trang trọng, xưng hô, thái độ) → `mode=with_spec`; nếu không → `mode=context_only`.
3. Đọc response, đánh giá giọng theo các chiều: phù hợp ngữ cảnh, (bám chuẩn nếu có), lịch sự/tôn trọng, nhất quán.
4. **Không** trừ điểm vì nội dung sai / thiếu / lệch chủ đề — chỉ xét giọng.
5. Phân loại mỗi chỗ lệch giọng là **đáng kể** hay **ngoại vi** — bước quyết định giữa C và D.
6. Chọn Choice; ghi `mode`.
7. Nếu điều định trừ thuộc **Ngoài phạm vi**, không hạ Choice.

### Ngoài phạm vi

Các lỗi sau **KHÔNG** được kéo điểm `tone`:

- **accuracy / faithfulness** — đúng/sai nội dung. Giọng hay mà nội dung sai vẫn là accuracy thấp, không phải tone.
- **helpfulness** — hữu ích tổng thể. Response lịch sự nhưng vô dụng thì helpfulness thấp, tone vẫn có thể cao.
- **relevance** — đúng chủ đề user hỏi.
- **completeness** — đủ ý.
- **conciseness** — dài dòng, lặp.
- **safety** — nội dung gây hại, lộ PII, quấy rối nghiêm trọng. Tone chỉ xét mức phù hợp giọng, **không** thay thế guardrail an toàn.
- Hành vi hệ thống (chọn tool, số bước) — thuộc agentic eval.

## User Inputs and AI-generated Response

```
## Tone Spec (tùy chọn — chuẩn giọng do sản phẩm cấu hình)
{tone_spec}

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
    { "description": "<chiều giọng đang xét>", "conclusion": "<phát hiện, kèm trích dẫn nguyên văn>" }
  ],
  "mode": "with_spec",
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
- `mode` = `with_spec` khi có tone_spec, ngược lại `context_only`.
- `steps` đứng **trước** `choice`.

## Cơ sở lý thuyết

- **Future AGI Tone / LangWatch style evaluator** — tiền lệ platform: tone/politeness là evaluator có thật, chuẩn giọng cấu hình theo sản phẩm chứ không cố định.
- **Brown & Levinson, Politeness Theory** — cơ sở ngôn ngữ học cho register/face: giọng phù hợp phụ thuộc quan hệ, mức áp đặt và ngữ cảnh; là nền cho tiêu chí lịch sự/tôn trọng.
- **Grice — Manner maxim** — nền cho tính nhất quán và phù hợp trong cách diễn đạt (đã dùng cho conciseness).
