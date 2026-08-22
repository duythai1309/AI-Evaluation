"""
Template 3 file của một evaluator (dùng cho modal "Thêm evaluator").

- [evaluator-name].md             — Skill Definition (bắt buộc)
- [evaluator-name].rubrics.json   — thông số kỹ thuật: criteria, score bands (bắt buộc)
- [evaluator-name].reference.json — few-shot references để calibrate judge (optional)

FE lấy JSON qua GET /api/evaluator-templates để prefill tab "Soạn từ template";
nút "Download templates" tải zip qua GET /api/evaluator-templates.zip.
"""
from __future__ import annotations

MD_TEMPLATE = """# [Evaluator name]
<!-- Skill Definition (SKILL.md) — đây là tài liệu hướng dẫn tư duy cho LLM judge, KHÔNG phải spec kỹ thuật. Spec kỹ thuật nằm ở [evaluator-name].rubrics.json -->

## Mục tiêu nghiệp vụ

[Mô tả ngắn mục tiêu kinh doanh mà evaluator này phục vụ và bối cảnh áp dụng. Ví dụ: Đảm bảo AI không đưa ra thông tin sai lệch trong bối cảnh tư vấn khách hàng.]

## Phạm vi đánh giá

**Đánh giá:**
- [Điều gì được tính vào phạm vi chấm điểm]
- [...]

**Không đánh giá (non-goals):**
- [Điều gì nằm ngoài phạm vi — giúp LLM không bị lạc hướng]
- [...]

## Logic chấm điểm

[Hướng dẫn chi tiết cách LLM nên suy luận từng bước. Đây là phần cốt lõi của Skill Definition.]

1. Xác định [đơn vị đánh giá — mỗi claim, mỗi turn, toàn bộ response...]
2. Kiểm tra [điều kiện / tiêu chí chính] — nếu [A] thì [hành động B]
3. Xem xét [ngữ cảnh đặc biệt hoặc edge cases]
4. Tổng hợp điểm theo thang: **1.00 → 0.75 → 0.50 → 0.25 → 0.00**

> ⚠️ BẮT BUỘC: Chỉ trả về một trong 5 mức điểm trên. Hệ thống không đọc nhận giá trị khác.

## Penalty rules (optional)

- IF [điều kiện vi phạm cứng] → hard gate: score **0.00**
- IF [điều kiện vi phạm mềm] → cap score tại **[mức tối đa]**

## Biến đầu vào

- `{ prompt }` — [Mô tả nội dung: câu hỏi / yêu cầu gốc của người dùng]
- `{ response }` — [Mô tả nội dung: câu trả lời của AI cần đánh giá]
<!-- Thêm biến khác nếu cần: { reference }, { conversation }, { context }... -->

## Output contract

Trả về JSON với cấu trúc sau — không thêm field ngoài spec:

```json
{
  "score": 0.75,
  "verdict": "[nhãn ngắn mô tả kết quả]",
  "reason": "[lý do chấm điểm — bắt buộc khi score < 1.00]",
  "evidence": ["[trích dẫn cụ thể từ output hỗ trợ phán quyết]"]
}
```
"""

RUBRICS_TEMPLATE = """{
  "_note": "scoreBands BẮT BUỘC có đúng 5 mức: 1.00 / 0.75 / 0.50 / 0.25 / 0.00. Hệ thống không đọc nhận band khác hoặc số lượng band khác 5.",
  "outputFormat": "Scoring",
  "passThreshold": 0.75,
  "errorLocalization": false,
  "input_variables": ["prompt", "response"],
  "criteria": [
    {
      "id": "criterion-1",
      "question": "Does the response meet the evaluation criteria defined in the prompt?",
      "intent": "General-purpose criterion — catches responses that fail to satisfy the stated requirements.",
      "examples": [],
      "scoreBands": [
        {
          "score": 1,
          "label": "Perfect",
          "description": "Fully meets all criteria with no issues."
        },
        {
          "score": 0.75,
          "label": "Good",
          "description": "Meets most criteria. Minor issues present."
        },
        {
          "score": 0.5,
          "label": "Partial",
          "description": "Partially meets criteria. Significant issues."
        },
        {
          "score": 0.25,
          "label": "Poor",
          "description": "Major issues. Fails most criteria."
        },
        {
          "score": 0,
          "label": "Fail",
          "description": "Does not meet criteria."
        }
      ]
    }
  ]
}
"""

REFERENCE_TEMPLATE = """{
  "examples": [
    {
      "id": "ex1",
      "input": "Sample input — the user question or content to evaluate.",
      "expected": "Expected output or label describing what a correct response looks like.",
      "score": "1.00",
      "reasoning": "Why this example scores at this level."
    }
  ]
}
"""
