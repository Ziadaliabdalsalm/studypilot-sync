import pytest

from mcp_server import _local_api_config


def test_mcp_adapter_requires_local_api_key(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://127.0.0.1:8000")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    assert _local_api_config() == ("http://127.0.0.1:8000", "local-test-secret")


def test_mcp_adapter_rejects_remote_origin(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "https://example.com")
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "local-test-secret")
    with pytest.raises(RuntimeError, match="loopback"):
        _local_api_config()


def test_mcp_adapter_requires_key(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://localhost:8000")
    monkeypatch.delenv("BROWSER_HUB_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="required"):
        _local_api_config()
