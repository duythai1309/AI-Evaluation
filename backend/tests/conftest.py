import pytest

from backend.app.assistant import review_log


@pytest.fixture(autouse=True)
def _disable_local_assistant_review_log(monkeypatch):
    """Unit tests must not pollute the developer's real conversation review file."""
    monkeypatch.setattr(review_log, "ASSISTANT_REVIEW_LOG_ENABLED", False)
