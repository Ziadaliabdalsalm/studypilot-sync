"""Local HTTP authentication tests for Browser Hub and Remote MCP service calls."""

import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from starlette.testclient import TestClient

import mcp_server
from app.main import app as browser_hub_app


class LocalBrowserHubHandler(BaseHTTPRequestHandler):
    expected_key = "synthetic-service-key"
    seen_authorization = None
    seen_payload = None

    def log_message(self, format, *args):
        return

    def do_POST(self):
        type(self).seen_authorization = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        type(self).seen_payload = json.loads(self.rfile.read(length).decode("utf-8"))

        if self.path != "/v1/playwright/inspect":
            self.send_error(404)
            return
        if self.headers.get("Authorization") != f"Bearer {self.expected_key}":
            body = b'{"detail":"Invalid bearer token."}'
            self.send_response(401)
        else:
            body = json.dumps({
                "ok": True,
                "http_status": 200,
                "final_url": "https://example.org/synthetic",
                "title": "Synthetic page",
                "text": "Synthetic response only",
                "requests_checked": 1,
            }).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def local_browser_hub_http():
    LocalBrowserHubHandler.seen_authorization = None
    LocalBrowserHubHandler.seen_payload = None
    server = ThreadingHTTPServer(("127.0.0.1", 0), LocalBrowserHubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_port}"
    try:
        yield origin
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)


def test_browser_hub_http_route_rejects_missing_and_wrong_service_key(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "synthetic-browser-hub-key")
    payload = {"task": "synthetic test request"}

    with TestClient(browser_hub_app) as client:
        missing = client.post("/v1/agent/run", json=payload)
        wrong = client.post(
            "/v1/agent/run",
            json=payload,
            headers={"Authorization": "Bearer incorrect"},
        )
        accepted_by_auth = client.post(
            "/v1/agent/run",
            json=payload,
            headers={"Authorization": "Bearer synthetic-browser-hub-key"},
        )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    # The route intentionally returns 501 after authentication: Browser Use is disabled.
    assert accepted_by_auth.status_code == 501


def test_remote_mcp_sends_service_bearer_over_local_http(
    monkeypatch, local_browser_hub_http
):
    monkeypatch.setenv("BROWSER_HUB_URL", local_browser_hub_http)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "synthetic-service-key")

    result = asyncio.run(
        mcp_server.inspect_page("https://example.org/synthetic")
    )

    assert result["ok"] is True
    assert result["title"] == "Synthetic page"
    assert LocalBrowserHubHandler.seen_authorization == (
        "Bearer synthetic-service-key"
    )
    assert LocalBrowserHubHandler.seen_payload == {
        "url": "https://example.org/synthetic"
    }


def test_remote_mcp_surfaces_browser_hub_rejection_for_wrong_service_key(
    monkeypatch, local_browser_hub_http
):
    monkeypatch.setenv("BROWSER_HUB_URL", local_browser_hub_http)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "wrong-synthetic-key")

    with pytest.raises(Exception) as exc:
        asyncio.run(mcp_server.inspect_page("https://example.org/synthetic"))

    assert "401" in str(exc.value)
    assert LocalBrowserHubHandler.seen_authorization == "Bearer wrong-synthetic-key"


def test_remote_mcp_fails_closed_when_service_key_is_missing(
    monkeypatch, local_browser_hub_http
):
    monkeypatch.setenv("BROWSER_HUB_URL", local_browser_hub_http)
    monkeypatch.delenv("BROWSER_HUB_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="required"):
        asyncio.run(mcp_server.inspect_page("https://example.org/synthetic"))
