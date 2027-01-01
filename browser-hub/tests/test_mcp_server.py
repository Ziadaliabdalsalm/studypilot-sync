import pytest

from mcp_server import (
    _auth0_config,
    _browser_hub_config,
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
    assert _browser_hub_config() == (
        "http://browser-hub.railway.internal:8000",
        "local-test-secret",
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com:8000",
        "http://127.0.0.1:8000/admin",
        "http://browser-hub:9000",
    ],
)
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
        _parse_allowed_hosts("*.example.com")
    with pytest.raises(RuntimeError, match="hostnames only"):
        _parse_allowed_hosts("localhost:3001")
    assert _parse_allowed_hosts("mcp.example.com, mcp2.example.com") == [
        "mcp.example.com",
        "mcp2.example.com",
    ]


def test_auth0_config_accepts_matching_resource_and_host(monkeypatch):
    monkeypatch.setenv("AUTH0_DOMAIN", "ci-tenant.auth0.com")
    monkeypatch.setenv("AUTH0_AUDIENCE", "https://localhost/mcp")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "localhost")
    assert _auth0_config() == (
        "ci-tenant.auth0.com",
        "https://localhost/mcp",
        ["localhost", "localhost:*"],
    )


@pytest.mark.parametrize(
    ("domain", "audience", "hosts"),
    [
        ("https://tenant.auth0.com", "https://localhost/mcp", "localhost"),
        ("tenant.auth0.com/path", "https://localhost/mcp", "localhost"),
        ("tenant.auth0.com", "http://localhost/mcp", "localhost"),
        ("tenant.auth0.com", "https://localhost/", "localhost"),
        ("tenant.auth0.com", "https://localhost/mcp?x=1", "localhost"),
        ("tenant.auth0.com", "https://localhost/mcp", "127.0.0.1"),
        ("tenant.auth0.com", "https://localhost:3001/mcp", "localhost"),
    ],
)
def test_auth0_config_rejects_invalid_or_mismatched_values(
    monkeypatch, domain, audience, hosts
):
    monkeypatch.setenv("AUTH0_DOMAIN", domain)
    monkeypatch.setenv("AUTH0_AUDIENCE", audience)
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", hosts)
    with pytest.raises(RuntimeError):
        _auth0_config()
