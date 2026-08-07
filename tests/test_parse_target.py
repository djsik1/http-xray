import pytest

from app import parse_target


def test_bare_hostname_defaults_to_http():
    scheme, host, port, path = parse_target("example.com")
    assert scheme == "http"
    assert host == "example.com"
    assert port == 80
    assert path == "/"


def test_https_url_with_path():
    scheme, host, port, path = parse_target("https://example.com/foo/bar")
    assert scheme == "https"
    assert host == "example.com"
    assert port == 443
    assert path == "/foo/bar"


def test_explicit_port_is_respected():
    _, _, port, _ = parse_target("http://example.com:8080")
    assert port == 8080


def test_query_string_is_appended_to_path():
    _, _, _, path = parse_target("http://example.com/search?q=test")
    assert path == "/search?q=test"


def test_unsupported_scheme_raises():
    with pytest.raises(ValueError, match="Unsupported scheme"):
        parse_target("ftp://example.com")


def test_missing_hostname_raises():
    with pytest.raises(ValueError, match="Could not find a hostname"):
        parse_target("http://")
