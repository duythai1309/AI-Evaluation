from backend.app.repositories.dataset.datasets import _next_dataset_name


def test_dataset_name_is_kept_when_unused():
    assert _next_dataset_name("Travel", ["Support"]) == "Travel"


def test_dataset_name_uses_first_free_windows_suffix():
    assert _next_dataset_name(
        "Travel", ["Travel", "Travel (1)", "Travel (3)"]
    ) == "Travel (2)"


def test_dataset_name_match_ignores_case_and_outer_spaces():
    assert _next_dataset_name(" Travel ", ["travel", "TRAVEL (1)"]) == "Travel (2)"
