import pytest

from mcp_server import (
    _browser_hub_config,
    _has_valid_bearer,
    _parse_allowed_hosts,
)


def test_mcp_adapter_accepts_local_browser_hub(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    assert _browser_hub_config() == ("http://127.0.0.1:8000", "local-test-secret")


def test_remote_mcp_can_reach_only_named_internal_browser_hub(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://browser-hub:8000")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    assert _browser_hub_config() == ("http://browser-hub:8000", "local-test-secret")

def test_remote_mcp_accepts_exact_railway_private_browser_hub(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://browser-hub.railway.internal:8000")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    assert _browser_hub_config() == ("http://browser-hub.railway.internal:8000", "local-test-secret")


@pytest.mark.parametrize("url", [
    "https://example.com",
    "http://example.com:8000",
    "http://127.0.0.1:8000/admin",
    "http://browser-hub:9000",
])
def test_mcp_adapter_rejects_untrusted_browser_hub_origin(monkeypatch, url):
    monkeypatch.setenv("BROWSER_HUB_URL", url)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    with pytest.raises(RuntimeError):
        _browser_hub_config()


def test_mcp_adapter_requires_key(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://localhost:8000")
    monkeypatch.delenv("BROWSER_HUB_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="required"):
        _browser_hub_config()


def test_remote_mcp_requires_exact_host_allowlist():
    with pytest.raises(RuntimeError, match="exact public hostname"):
        _parse_allowed_hosts("")
    with pytest.raises(RuntimeError, match="wildcard"):
        _parse_allowed_hosts("*.onrender.com")
    assert _parse_allowed_hosts("mcp.example.com, mcp2.example.com") == [
        "mcp.example.com", "mcp2.example.com"
    ]


def test_remote_mcp_bearer_auth_rejects_missing_and_duplicate_headers():
    token = "a" * 40
    assert not _has_valid_bearer([], token)
    assert not _has_valid_bearer(
        [(b"authorization", f"Bearer {token}".encode()), (b"authorization", f"Bearer {token}".encode())],
        token,
    )


def test_remote_mcp_bearer_auth_uses_exact_token():
    token = "a" * 40
    assert _has_valid_bearer([(b"authorization", f"Bearer {token}".encode())], token)
    assert not _has_valid_bearer([(b"authorization", b"Bearer wrong")], token)
