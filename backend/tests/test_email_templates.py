from backend.app.services import email


def test_build_link_encodes_token_as_query_param():
    link = email.build_link("/verify-email", "abc def+/=")
    assert link.startswith("http")
    assert "/verify-email?token=abc%20def%2B%2F%3D" in link


def test_verify_message_contains_name_and_link():
    subject, body = email.verify_email_message("Khải", "https://x/verify-email?token=t")
    assert "Xác thực" in subject
    assert "Khải" in body
    assert "https://x/verify-email?token=t" in body


def test_reset_message_states_one_hour_expiry():
    subject, body = email.reset_password_message("Khải", "https://x/reset?token=t")
    assert "mật khẩu" in subject.lower()
    assert "1 giờ" in body


def test_mime_encodes_vietnamese_header_and_body():
    raw = email._build_mime("ai@do.vn", "Xác thực email", "Chào Khải")
    headers = raw.split("\n\n")[0]
    assert "To: ai@do.vn" in headers
    # Tiêu đề tiếng Việt phải được mã hoá, không để nguyên byte thô trong header
    assert "Xác thực email" not in headers
    assert "utf-8" in raw.lower()
