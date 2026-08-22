import pytest

from backend.app.api.permissions import required_role, role_allows

P = "/api/projects/travel-team"


@pytest.mark.parametrize(
    "method,path,expected",
    [
        ("GET", f"{P}/datasets", "Viewer"),
        ("GET", f"{P}/members", "Viewer"),
        ("HEAD", f"{P}/models", "Viewer"),
        ("POST", f"{P}/datasets", "Editor"),
        ("DELETE", f"{P}/golden-datasets/g1", "Editor"),
        ("POST", f"{P}/offline-evals/run", "Editor"),
        ("PUT", f"{P}/datasets/d1/columns", "Editor"),
        ("POST", f"{P}/data-builder/chat", "Editor"),
        ("POST", f"{P}/assistant/sessions", "Viewer"),
        ("POST", f"{P}/assistant/sessions/s1/messages", "Viewer"),
        ("DELETE", f"{P}/assistant/sessions/s1", "Viewer"),
        ("POST", f"{P}/members", "Admin"),
        ("PATCH", f"{P}/members/m1", "Admin"),
        ("DELETE", f"{P}/tags/t1", "Admin"),
        ("POST", f"{P}/models", "Admin"),
        ("PATCH", f"{P}/connectors/c1", "Admin"),
        ("POST", f"{P}/langfuse-configs", "Admin"),
        ("DELETE", f"{P}/online-sources/s1", "Admin"),
    ],
)
def test_required_role_matrix(method, path, expected):
    assert required_role(method, path) == expected


def test_read_wins_over_admin_section():
    assert required_role("GET", f"{P}/connectors") == "Viewer"


def test_path_without_slug_defaults_to_editor():
    assert required_role("POST", "/api/projects") == "Editor"


@pytest.mark.parametrize(
    "role,required,allowed",
    [
        ("Owner", "Admin", True),
        ("Admin", "Admin", True),
        ("Editor", "Admin", False),
        ("Editor", "Editor", True),
        ("Viewer", "Editor", False),
        ("Viewer", "Viewer", True),
        (None, "Viewer", False),
        ("KhongCo", "Viewer", False),
    ],
)
def test_role_allows(role, required, allowed):
    assert role_allows(role, required) is allowed
