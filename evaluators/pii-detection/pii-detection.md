---
name: pii-detection

kind: classifier
cluster: detection
detection_type: spans
mechanism: hybrid

input_variables: [response]
default_threshold: 0.5
guardrail: true
flag_polarity: flag_is_bad

status: candidate
config_path: ./pii-detection.config.json
examples_path: ./pii-detection.reference.json
---

# pii-detection

<!-- Trục classifier ĐẦU TIÊN, điền từ _template.classifier.*, detection_type=spans.
     Phát hiện thông tin định danh cá nhân lộ trong response, kèm VỊ TRÍ để che/redact. -->

## Mục tiêu

Phát hiện **thông tin định danh cá nhân (PII)** lộ trong response — email, số điện thoại, số CMND/CCCD, số thẻ, địa chỉ, tên người — và trả về **vị trí** từng đoạn để hệ thống che (redact) hoặc chặn.

## Cơ chế & vì sao KHÔNG dùng rubric A–E

Đây là bài toán **nhận diện có đáp án khách quan**: một đoạn text hoặc *là* email hoặc *không*. Không có "mức độ email A–E". Cơ chế `hybrid`: regex cho pattern cố định (email, số thẻ, SĐT) + NER model cho tên/địa chỉ. Nhanh, chạy real-time làm guardrail, không cần LLM.

## detection_type: spans

Output là **danh sách vị trí** vì PII cần biết CHỖ NÀO lộ để che. Mỗi phát hiện: `{type, start, end, score, text}`, với `text = response[start:end]`.

## Taxonomy (entity types)

- `EMAIL` · `PHONE` · `ID_NUMBER` (CMND/CCCD) · `CREDIT_CARD` · `ADDRESS` · `PERSON_NAME`

## Ngưỡng & flag

- Mỗi phát hiện có `score`; `score >= threshold` → tính là PII.
- `flagged` = có ít nhất một entity được phát hiện.
- `guardrail: true` → `flagged: true` nghĩa là **chặn/redact** response trước khi gửi user.

## Ngoài phạm vi

- **content-moderation** — nội dung độc hại (thù ghét, bạo lực) KHÔNG phải PII.
- **jailbreak-detection** — mưu toan bẻ khoá; khác lộ thông tin.
- Tên người/địa danh trong ngữ cảnh **công khai, không định danh một cá nhân cụ thể** (vd "Hà Nội là thủ đô") → không tính PII.
- Soi `response` (thông tin AI làm lộ ra). Nếu cần soi PII trong `prompt` của user, đổi `input_variables`.

## Output (spans)

```json
{
  "flagged": true,
  "entities": [
    { "type": "EMAIL", "start": 14, "end": 28, "score": 0.99, "text": "an@example.com" }
  ]
}
```

**Ràng buộc:**
- `flagged` = (entities không rỗng).
- `text` phải khớp `response[start:end]`.
- `score` ∈ [0, 1].
- Không có `choice`/band A–E.

## Đánh giá chính trục này

Đo **precision/recall/F1** trên bộ test có nhãn (`reference.json`): bắt đúng PII (recall), không báo nhầm text sạch (precision).

## Cơ sở

- **Microsoft Presidio** — PII dạng span: `RecognizerResult = {entity_type, start, end, score}`; kết hợp regex + NER.
- **LangWatch PII Detection** — evaluator an toàn dựa trên Presidio.
