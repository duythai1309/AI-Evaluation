from backend.app.repositories.offline_eval import _next_run_name


def test_next_run_name_keeps_an_unused_name():
    assert _next_run_name("My run", ["Another run"]) == "My run"


def test_next_run_name_uses_first_available_windows_suffix():
    assert _next_run_name("My run", ["My run", "My run (1)", "My run (3)"]) == "My run (2)"


def test_next_run_name_ignores_case_and_outer_whitespace():
    assert _next_run_name(" My Run ", ["my run", "MY RUN (1)"]) == "My Run (2)"
