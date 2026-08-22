from backend.app.core import security


def test_hash_is_not_the_password_and_verifies():
    h = security.hash_password("mat-khau-du-dai")
    assert h != "mat-khau-du-dai"
    assert security.verify_password("mat-khau-du-dai", h) is True


def test_verify_rejects_wrong_password():
    h = security.hash_password("mat-khau-du-dai")
    assert security.verify_password("sai-mat-khau", h) is False


def test_verify_rejects_garbage_hash_without_raising():
    assert security.verify_password("bat-ky", "khong-phai-hash") is False


def test_same_password_hashes_differently():
    assert security.hash_password("trung-nhau") != security.hash_password("trung-nhau")


def test_opaque_token_returns_raw_and_matching_sha256():
    raw, hashed = security.new_opaque_token()
    assert raw != hashed
    assert security.sha256(raw) == hashed


def test_access_token_round_trips_user_id():
    token = security.encode_access_token("u123")
    assert security.decode_access_token(token) == "u123"


def test_expired_access_token_decodes_to_none():
    token = security.encode_access_token("u123", ttl_minutes=-1)
    assert security.decode_access_token(token) is None


def test_tampered_access_token_decodes_to_none():
    assert security.decode_access_token("khong-phai-jwt") is None
