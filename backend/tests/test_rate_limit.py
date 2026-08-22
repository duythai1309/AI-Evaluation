from backend.app.services.auth import rate_limit


def test_allows_up_to_the_limit_then_blocks():
    rate_limit.reset()
    assert all(rate_limit.hit("login", "a@x.vn", limit=3, window_seconds=60) for _ in range(3))
    assert rate_limit.hit("login", "a@x.vn", limit=3, window_seconds=60) is False


def test_buckets_and_keys_are_independent():
    rate_limit.reset()
    assert rate_limit.hit("login", "a@x.vn", limit=1, window_seconds=60) is True
    assert rate_limit.hit("login", "b@x.vn", limit=1, window_seconds=60) is True
    assert rate_limit.hit("forgot", "a@x.vn", limit=1, window_seconds=60) is True
    assert rate_limit.hit("login", "a@x.vn", limit=1, window_seconds=60) is False


def test_window_expiry_frees_the_key():
    rate_limit.reset()
    now = [1000.0]

    def clock():
        return now[0]

    assert rate_limit.hit("login", "a@x.vn", 1, 60, clock=clock) is True
    assert rate_limit.hit("login", "a@x.vn", 1, 60, clock=clock) is False
    now[0] = 1061.0
    assert rate_limit.hit("login", "a@x.vn", 1, 60, clock=clock) is True
