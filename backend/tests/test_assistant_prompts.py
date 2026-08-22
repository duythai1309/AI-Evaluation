from backend.app.assistant.prompts import PROMPT_VERSION, SYSTEM_PROMPT


def test_prompt_has_explicit_product_scope_boundary():
    assert PROMPT_VERSION == "v18"
    assert "Bạn là Evalain — Evaluation AI Navigator" in SYSTEM_PROMPT
    assert "KHÔNG trả lời nội dung câu hỏi" in SYSTEM_PROMPT
    assert "kiến thức phổ thông" in SYSTEM_PROMPT
    assert "Người dùng có thể hỏi feature khác màn hình hiện tại" in SYSTEM_PROMPT


def test_scope_policy_preserves_contextual_follow_ups():
    assert "follow-up ngắn hoặc mơ hồ" in SYSTEM_PROMPT
    assert "lịch sử hội thoại và App Context" in SYSTEM_PROMPT
