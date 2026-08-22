from pathlib import Path

from backend.app.assistant.knowledge import (
    feature_for_query,
    knowledge_for_query,
    load_catalog,
    load_sections,
)
from backend.app.assistant.tools import tool_schemas


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_every_catalog_feature_has_a_knowledge_section():
    sections = load_sections()
    for feature in load_catalog():
        assert feature["knowledge_section"] in sections, feature["id"]


def test_every_related_tool_exists_in_closed_registry():
    tool_names = {schema["function"]["name"] for schema in tool_schemas()}
    for feature in load_catalog():
        assert set(feature.get("related_tools") or []) <= tool_names, feature["id"]


def test_every_catalog_feature_has_existing_verified_sources():
    for feature in load_catalog():
        sources = feature.get("verified_sources") or []
        assert sources, feature["id"]
        for source in sources:
            assert (REPO_ROOT / source).is_file(), f"{feature['id']}: {source}"


def test_explicit_feature_wins_over_current_page():
    feature = feature_for_query(
        "Data Builder sinh output như thế nào?", page="offline_evaluation"
    )
    assert feature is not None
    assert feature["id"] == "data_builder"


def test_dataset_creation_intent_routes_to_data_builder():
    feature = feature_for_query(
        "tôi muốn tạo dataset thì vào đâu\\", page="evaluators"
    )
    assert feature is not None
    assert feature["id"] == "data_builder"

    result = knowledge_for_query(
        "tôi muốn tạo dataset thì vào đâu\\",
        page="evaluators",
        project_slug="demo",
    )
    assert "[Mở Data Builder](/projects/demo/data/data-builder)" in result


def test_existing_dataset_management_intent_routes_to_datasets():
    feature = feature_for_query(
        "Tôi muốn quản lý dataset đã tạo", page="data_builder"
    )
    assert feature is not None
    assert feature["id"] == "datasets"


def test_current_page_resolves_ambiguous_this_feature_question():
    feature = feature_for_query("Feature này dùng để làm gì?", page="evaluators")
    assert feature is not None
    assert feature["id"] == "evaluators"


def test_explanation_does_not_expose_route():
    result = knowledge_for_query("Cách cấu hình connector?", project_slug="demo")
    assert "# Connectors" in result
    assert "/projects/" not in result


def test_navigation_question_gets_labeled_link_instead_of_template_route():
    result = knowledge_for_query(
        "Mở trang cấu hình connector ở đâu?", project_slug="demo"
    )
    assert "[Mở Connectors](/projects/demo/setup/agents)" in result
    assert "{slug}" not in result


def test_unknown_feature_without_page_returns_no_knowledge():
    assert knowledge_for_query("Một thứ hoàn toàn chưa được hỗ trợ") == ""
