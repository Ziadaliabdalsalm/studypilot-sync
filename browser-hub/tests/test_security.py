import socket

import pytest
from fastapi import HTTPException

from app.main import egress_proxy_url, host_is_allowed, require_api_key, validate_target


def _public_dns(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        ],
    )


def test_exact_allowed_host():
    assert host_is_allowed("manage.wix.com")


def test_proxy_url_defaults_to_local_docker_service(monkeypatch):
    monkeypatch.delenv("EGRESS_PROXY_URL", raising=False)
    assert egress_proxy_url() == "http://egress-proxy:3128"


def test_proxy_url_accepts_render_loopback_proxy(monkeypatch):
    monkeypatch.setenv("EGRESS_PROXY_URL", "http://127.0.0.1:3128")
    assert egress_proxy_url() == "http://127.0.0.1:3128"


@pytest.mark.parametrize(
    "url",
    [
        "https://egress-proxy.railway.internal:3128",
        "http://example.com:3128",
        "http://egress-proxy.railway.internal:8080",
        "http://user:pass@egress-proxy:3128",
        "http://egress-proxy:3128/path",
        "http://127.0.0.1:3129",
    ],
)
def test_proxy_url_rejects_unapproved_destination(monkeypatch, url):
    monkeypatch.setenv("EGRESS_PROXY_URL", url)
    with pytest.raises(HTTPException):
        egress_proxy_url()


def test_rejects_unlisted_host():
    assert not host_is_allowed("evil-example.com")


def test_rejects_unapproved_subdomain():
    assert not host_is_allowed("random.manage.wix.com")


def test_rejects_http_scheme():
    with pytest.raises(HTTPException) as exc:
        validate_target("http://manage.wix.com")
    assert exc.value.status_code == 400


def test_rejects_credentials_in_url():
    with pytest.raises(HTTPException) as exc:
        validate_target("https://user:pass@manage.wix.com")
    assert exc.value.status_code == 400


def test_rejects_unlisted_host():
    with pytest.raises(HTTPException) as exc:
        validate_target("https://example.com")
    assert exc.value.status_code == 403


def test_rejects_nonstandard_port():
    with pytest.raises(HTTPException) as exc:
        validate_target("https://manage.wix.com:8443")
    assert exc.value.status_code == 403


def test_rejects_ip_literal():
    with pytest.raises(HTTPException) as exc:
        validate_target("https://93.184.216.34")
    assert exc.value.status_code == 403


def test_blocks_private_dns_result(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
        ],
    )
    with pytest.raises(HTTPException) as exc:
        validate_target("https://manage.wix.com")
    assert exc.value.status_code == 403


def test_blocks_mixed_public_and_private_dns(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443)),
        ],
    )
    with pytest.raises(HTTPException) as exc:
        validate_target("https://manage.wix.com")
    assert exc.value.status_code == 403


def test_accepts_allowlisted_public_dns(monkeypatch):
    _public_dns(monkeypatch)
    assert validate_target("https://manage.wix.com") == "https://manage.wix.com"


@pytest.mark.asyncio
async def test_api_key_required_when_not_configured(monkeypatch):
    monkeypatch.delenv("BROWSER_HUB_API_KEY", raising=False)
    with pytest.raises(HTTPException) as exc:
        await require_api_key("Bearer anything")
    assert exc.value.status_code == 503


@pytest.mark.asyncio
async def test_api_key_rejects_wrong_value(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "correct-secret")
    with pytest.raises(HTTPException) as exc:
        await require_api_key("Bearer wrong-secret")
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_api_key_accepts_correct_value(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "correct-secret")
    assert await require_api_key("Bearer correct-secret") is None


import asyncio
import base64

import egress_proxy


def test_proxy_authority_requires_exact_allowlisted_host(monkeypatch):
    monkeypatch.setenv("ALLOWED_HOSTS", "manage.wix.com")
    assert egress_proxy.parse_authority("manage.wix.com:443") == "manage.wix.com"
    with pytest.raises(PermissionError):
        egress_proxy.parse_authority("evil.manage.wix.com:443")


@pytest.mark.parametrize(
    "authority",
    [
        "127.0.0.1:443",
        "manage.wix.com:8443",
        "manage.wix.com",
        "user@manage.wix.com:443",
        "[::1]:443",
    ],
)
def test_proxy_rejects_unsafe_authorities(monkeypatch, authority):
    monkeypatch.setenv("ALLOWED_HOSTS", "manage.wix.com")
    with pytest.raises((ValueError, PermissionError)):
        egress_proxy.parse_authority(authority)


@pytest.mark.asyncio
async def test_proxy_rejects_mixed_public_private_dns(monkeypatch):
    async def fake_getaddrinfo(*args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443)),
        ]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(PermissionError):
        await egress_proxy.resolve_public("manage.wix.com")


def test_proxy_authentication_is_required(monkeypatch):
    monkeypatch.setenv("EGRESS_PROXY_USER", "hub")
    monkeypatch.setenv("EGRESS_PROXY_PASSWORD", "strong-secret")
    assert not egress_proxy._authorized({})
    token = base64.b64encode(b"hub:strong-secret").decode()
    assert egress_proxy._authorized({"proxy-authorization": f"Basic {token}"})
    assert not egress_proxy._authorized({"proxy-authorization": "Basic wrong"})
