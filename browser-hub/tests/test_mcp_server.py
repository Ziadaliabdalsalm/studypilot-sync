import pytest

from mcp_server import (
    _auth0_config,
    _browser_hub_config,
    _parse_allowed_hosts,
)


def test_mcp_listen_port_prefers_platform_port(monkeypatch):
    from mcp_server import _mcp_listen_port

    monkeypatch.setenv("PORT", "10000")
    monkeypatch.setenv("MCP_PORT", "3001")
    assert _mcp_listen_port() == 10000


def test_mcp_listen_port_falls_back_to_local_default(monkeypatch):
    from mcp_server import _mcp_listen_port

    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("MCP_PORT", raising=False)
    assert _mcp_listen_port() == 3001


def test_mcp_listen_port_rejects_invalid_values(monkeypatch):
    import pytest
    from mcp_server import _mcp_listen_port

    monkeypatch.setenv("PORT", "not-a-port")
    with pytest.raises(RuntimeError, match="integer"):
        _mcp_listen_port()
    monkeypatch.setenv("PORT", "70000")
    with pytest.raises(RuntimeError, match="between 1 and 65535"):
        _mcp_listen_port()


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
    with pytest.raises(RuntimeError, match="MCP_ALLOWED_HOSTS"):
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

def test_remote_mcp_accepts_exact_allowlisted_https_browser_hub(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "https://browser-hub-production.up.railway.app")
    monkeypatch.setenv("BROWSER_HUB_ALLOWED_HOSTS", "browser-hub-production.up.railway.app")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "service-test-secret")
    assert _browser_hub_config() == (
        "https://browser-hub-production.up.railway.app",
        "service-test-secret",
    )


@pytest.mark.parametrize(
    ("url", "allowed_hosts"),
    [
        ("https://browser-hub-production.up.railway.app", ""),
        ("https://unlisted.up.railway.app", "browser-hub-production.up.railway.app"),
        ("https://browser-hub-production.up.railway.app:8443", "browser-hub-production.up.railway.app"),
        ("https://browser-hub-production.up.railway.app/api", "browser-hub-production.up.railway.app"),
        ("http://browser-hub-production.up.railway.app:8000", "browser-hub-production.up.railway.app"),
    ],
)
def test_remote_mcp_rejects_untrusted_or_insecure_public_browser_hub(
    monkeypatch, url, allowed_hosts
):
    monkeypatch.setenv("BROWSER_HUB_URL", url)
    monkeypatch.setenv("BROWSER_HUB_ALLOWED_HOSTS", allowed_hosts)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "service-test-secret")
    with pytest.raises(RuntimeError):
        _browser_hub_config()


def test_browser_hub_https_allowlist_rejects_wildcards_and_ip_literals(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "https://browser-hub-production.up.railway.app")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "service-test-secret")
    for allowed_hosts in ("*.up.railway.app", "203.0.113.10"):
        monkeypatch.setenv("BROWSER_HUB_ALLOWED_HOSTS", allowed_hosts)
        with pytest.raises(RuntimeError):
            _browser_hub_config()



def test_browser_hub_inspection_response_contract_accepts_valid_payload():
    from mcp_server import _validate_inspect_response

    payload = {
        "ok": True,
        "http_status": 200,
        "final_url": "https://example.org/",
        "title": "Synthetic page",
        "text": "Synthetic content",
        "requests_checked": 3,
    }
    assert _validate_inspect_response(payload) == payload


@pytest.mark.parametrize(
    "payload",
    [
        None,
        [],
        {"ok": True},
        {
            "ok": "true", "http_status": 200, "final_url": "https://example.org/",
            "title": "Synthetic", "text": "content", "requests_checked": 1,
        },
        {
            "ok": True, "http_status": "200", "final_url": "https://example.org/",
            "title": "Synthetic", "text": "content", "requests_checked": 1,
        },
        {
            "ok": True, "http_status": 200, "final_url": "https://example.org/",
            "title": "Synthetic", "text": "content", "requests_checked": True,
        },
        {
            "ok": True, "http_status": 200, "final_url": "https://example.org/",
            "title": "Synthetic", "text": "content", "requests_checked": 81,
        },
        {
            "ok": True, "http_status": 200, "final_url": "https://example.org/",
            "title": "Synthetic", "text": "x" * 8001, "requests_checked": 1,
        },
        {
            "ok": True, "http_status": 200, "final_url": "https://example.org/",
            "title": "Synthetic", "text": "content", "requests_checked": 1,
            "unexpected": "field",
        },
    ],
)
def test_browser_hub_inspection_response_contract_rejects_invalid_payload(payload):
    from mcp_server import _validate_inspect_response

    with pytest.raises(ValueError, match="invalid Browser Hub response"):
        _validate_inspect_response(payload)
