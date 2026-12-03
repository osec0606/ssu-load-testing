import pytest

from app.security import ValidationError, bounded_int, check_target, host_allowed, normalize_url


def test_scheme_added_when_missing():
    assert normalize_url("example.com/a") == "https://example.com/a"


@pytest.mark.parametrize("bad", ["", "   ", "ftp://example.com", "javascript:alert(1)",
                                 "file:///etc/passwd", "http://", "https://user:pw@example.com",
                                 "example.com:99999", "mailto:a@b.com"])
def test_bad_urls_rejected(bad):
    with pytest.raises(ValidationError):
        normalize_url(bad)


@pytest.mark.parametrize("host,allowed,ok", [
    ("example.com", ["example.com"], True),
    ("EXAMPLE.com.", ["example.com"], True),
    ("evil.com", ["example.com"], False),
    ("api.example.com", ["*.example.com"], True),
    ("example.com", ["*.example.com"], True),
    ("notexample.com", ["*.example.com"], False),
    ("example.com.evil.com", ["example.com"], False),
    ("anything.org", ["*"], True),
    ("localhost", [], False),
])
def test_host_allowlist(host, allowed, ok):
    assert host_allowed(host, allowed) is ok


def test_check_target_blocks_hosts_off_the_list():
    assert check_target("http://127.0.0.1:8000/x", ["127.0.0.1"]) == "http://127.0.0.1:8000/x"
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        check_target("https://example.com", ["127.0.0.1"])


@pytest.mark.parametrize("value", ["0", "101", "abc", None, "1.5"])
def test_bounded_int_rejects(value):
    with pytest.raises(ValidationError):
        bounded_int(value, "Requests", 1, 100)


def test_bounded_int_accepts():
    assert bounded_int("50", "Requests", 1, 100) == 50
    assert bounded_int(1, "Requests", 1, 100) == 1


def test_host_with_port_without_scheme():
    assert normalize_url("localhost:5000/x") == "https://localhost:5000/x"
