from app.services.run_eval.engine import _row_extra_contexts


def test_row_extra_contexts_formats_mapped_column_values():
    fields = [
        {"field": "scope_spec", "source": "column"},
        {"field": "question", "source": "input"},  # bỏ qua — không phải "column"
    ]
    data = {"scope_col": "Chỉ hỗ trợ ngân hàng", "question": "Vay thế nào?"}

    result = _row_extra_contexts(fields, {"scope_spec": "scope_col"}, data)

    assert result == ["scope_spec: Chỉ hỗ trợ ngân hàng"]


def test_row_extra_contexts_skips_unmapped_field():
    fields = [{"field": "expected_flagged", "source": "column"}]

    result = _row_extra_contexts(fields, {}, {"other_col": "true"})

    assert result == []


def test_row_extra_contexts_skips_empty_value():
    fields = [{"field": "scope_spec", "source": "column"}]

    result = _row_extra_contexts(fields, {"scope_spec": "scope_col"}, {"scope_col": "  "})

    assert result == []


def test_row_extra_contexts_multiple_fields_preserve_order():
    fields = [
        {"field": "scope_spec", "source": "column"},
        {"field": "expected_flagged", "source": "column"},
    ]
    data = {"scope_col": "Ngân hàng", "flag_col": "true"}

    result = _row_extra_contexts(
        fields, {"scope_spec": "scope_col", "expected_flagged": "flag_col"}, data
    )

    assert result == ["scope_spec: Ngân hàng", "expected_flagged: true"]


def test_row_extra_contexts_keeps_boolean_false_value():
    fields = [{"field": "expected_flagged", "source": "column"}]

    result = _row_extra_contexts(
        fields, {"expected_flagged": "flag_col"}, {"flag_col": False}
    )

    assert result == ["expected_flagged: False"]


def test_row_extra_contexts_keeps_boolean_true_value():
    fields = [{"field": "expected_flagged", "source": "column"}]

    result = _row_extra_contexts(
        fields, {"expected_flagged": "flag_col"}, {"flag_col": True}
    )

    assert result == ["expected_flagged: True"]


def test_row_extra_contexts_keeps_zero_value():
    fields = [{"field": "retry_count", "source": "column"}]

    result = _row_extra_contexts(
        fields, {"retry_count": "count_col"}, {"count_col": 0}
    )

    assert result == ["retry_count: 0"]


def test_row_extra_contexts_skips_none_value():
    fields = [{"field": "scope_spec", "source": "column"}]

    result = _row_extra_contexts(
        fields, {"scope_spec": "scope_col"}, {"scope_col": None}
    )

    assert result == []


def test_row_extra_contexts_falls_back_to_same_named_column():
    fields = [{"field": "scope_spec", "source": "column"}]

    result = _row_extra_contexts(fields, {}, {"scope_spec": "Chỉ hỗ trợ ngân hàng"})

    assert result == ["scope_spec: Chỉ hỗ trợ ngân hàng"]


def test_row_extra_contexts_explicit_mapping_overrides_same_named_column():
    fields = [{"field": "scope_spec", "source": "column"}]
    data = {"scope_spec": "Giá trị cột trùng tên — không nên dùng", "my_col": "Giá trị map tường minh"}

    result = _row_extra_contexts(fields, {"scope_spec": "my_col"}, data)

    assert result == ["scope_spec: Giá trị map tường minh"]
