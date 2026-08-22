from backend.app.builders.wizard.blocks import _slot_table


def test_slot_table_includes_content_scope_explanation():
    table = _slot_table(
        [{"topic": "le-phi", "difficulty": "easy", "type": "single_hop", "n": 2}],
        {"le phi": {"label": "Lệ phí", "why": "Chỉ hỏi chi phí và trường hợp miễn phí.", "axis": "content"}},
    )

    assert 'chủ đề "Lệ phí"' in table
    assert "phạm vi phải bám: Chỉ hỏi chi phí và trường hợp miễn phí." in table


def test_slot_table_keeps_failure_explanation_distinct():
    table = _slot_table(
        [{"topic": "bia-so-lieu", "difficulty": "hard", "type": "negative", "n": 1}],
        {"bia so lieu": {"label": "Bịa số liệu", "why": "Nêu con số không có căn cứ.", "axis": "failure"}},
    )

    assert "[CÂU BẪY]" in table
    assert "kiểu lỗi cần bắt: Nêu con số không có căn cứ." in table
