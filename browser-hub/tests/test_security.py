import socket

import pytest
from fastapi import HTTPException

from app.main import host_is_allowed, require_api_key, validate_target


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
