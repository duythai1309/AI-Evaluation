from backend.app.core.config import parse_email_domains


def test_parse_domains_splits_trims_and_lowercases():
    assert parse_email_domains(" Dracaena.IO , example.com ") == ("dracaena.io", "example.com")


def test_parse_domains_strips_leading_at():
    assert parse_email_domains("@dracaena.io") == ("dracaena.io",)


def test_parse_domains_empty_means_no_domain_allowed():
    assert parse_email_domains("") == ()
    assert parse_email_domains("   ,  ") == ()
