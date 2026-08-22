from backend.app.assistant.context import context_block


def test_context_uses_friendly_page_name_without_raw_route_or_project_slug():
    block = context_block(
        "giang-test",
        {
            "route": "/projects/giang-test/setup/metrics",
            "page": "evaluators",
            "resources": {},
            "ui_state": {},
        },
    )

    assert "Evaluators (Tiêu chí đánh giá)" in block
    assert "/setup/metrics" not in block
    assert "giang-test" not in block
    assert '"page": "evaluators"' not in block
