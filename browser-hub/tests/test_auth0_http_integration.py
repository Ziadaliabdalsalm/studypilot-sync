"""End-to-end local Auth0-JWKS -> Remote MCP -> Browser Hub HTTP tests.

All keys, tokens, endpoints, and page responses are synthetic and loopback-only.
"""
import base64
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

import mcp_server
from auth0_jwt import Auth0JWTVerifier


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class _JWKSHandler(BaseHTTPRequestHandler):
    document = {}

    def log_message(self, format, *args):
        return

    def do_GET(self):
        body = json.dumps(type(self).document).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _BrowserHubHandler(BaseHTTPRequestHandler):
    expected_key = "synthetic-browser-hub-key"
    seen_authorization = None

    def log_message(self, format, *args):
        return

    def do_POST(self):
        type(self).seen_authorization = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length).decode())
        if self.path != "/v1/playwright/inspect":
            self.send_error(404)
            return
        if type(self).seen_authorization != f"Bearer {type(self).expected_key}":
            status, result = 401, {"detail": "Invalid bearer token."}
        else:
            status, result = 200, {
                "ok": True,
                "http_status": 200,
                "final_url": request["url"],
                "title": "Synthetic page",
                "text": "Synthetic content only",
                "requests_checked": 1,
            }
        body = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _serve(handler):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}"


def _signing_material():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": "synthetic-key-1",
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }
    return private_key, jwk


def _token(private_key, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://ci-tenant.auth0.com/",
        "aud": "https://mcp.example.test/mcp",
        "sub": "auth0|synthetic-user",
        "azp": "synthetic-client",
        "scope": "browser:inspect",
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(
        claims, private_key, algorithm="RS256",
        headers={"kid": "synthetic-key-1"},
    )


def _rpc(client, token, message):
    return client.post(
        "/mcp",
        json=message,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        },
    )


def _response_json(response):
    if "application/json" in response.headers.get("content-type", ""):
        return response.json()
    for line in response.text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[5:].strip())
    raise AssertionError(f"Unexpected MCP response content type: {response.headers.get('content-type')}")


def test_real_jwks_http_auth_and_remote_mcp_to_browser_hub_flow(monkeypatch):
    private_key, jwk = _signing_material()
    _JWKSHandler.document = {"keys": [jwk]}
    jwks_server, jwks_thread, jwks_url = _serve(_JWKSHandler)
    hub_server, hub_thread, hub_url = _serve(_BrowserHubHandler)
    _BrowserHubHandler.expected_key = "synthetic-browser-hub-key"
    _BrowserHubHandler.seen_authorization = None

    def local_verifier(domain, audience):
        verifier = Auth0JWTVerifier(domain, audience)
        verifier.jwks_url = jwks_url
        return verifier

    monkeypatch.setattr(mcp_server, "Auth0JWTVerifier", local_verifier)
    monkeypatch.setenv("AUTH0_DOMAIN", "ci-tenant.auth0.com")
    monkeypatch.setenv("AUTH0_AUDIENCE", "https://mcp.example.test/mcp")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "mcp.example.test")
    monkeypatch.setenv("BROWSER_HUB_URL", hub_url)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "synthetic-browser-hub-key")

    try:
        app = mcp_server.build_remote_app()
        valid = _token(private_key)
        initialize = {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "synthetic-integration-test", "version": "1.0"},
            },
        }
        with TestClient(app, base_url="https://mcp.example.test") as client:
            missing = client.post("/mcp", json=initialize)
            assert missing.status_code == 401

            expired = _rpc(client, _token(private_key, exp=int(time.time()) - 60), initialize)
            assert expired.status_code == 401

            wrong_audience = _rpc(
                client, _token(private_key, aud="https://wrong.example/mcp"), initialize
            )
            assert wrong_audience.status_code == 401

            missing_scope = _rpc(
                client, _token(private_key, scope="profile:read"), initialize
            )
            assert missing_scope.status_code == 403

            accepted = _rpc(client, valid, initialize)
            assert accepted.status_code == 200
            initialized = _response_json(accepted)
            assert initialized["result"]["serverInfo"]["name"] == "StudyPilot Browser Hub"

            tools = _rpc(client, valid, {
                "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {},
            })
            assert tools.status_code == 200
            tool_data = _response_json(tools)
            assert any(item["name"] == "inspect_page" for item in tool_data["result"]["tools"])

            called = _rpc(client, valid, {
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {
                    "name": "inspect_page",
                    "arguments": {"url": "https://example.org/synthetic"},
                },
            })
            assert called.status_code == 200
            result = _response_json(called)
            assert result["result"]["content"]
            assert "Synthetic page" in json.dumps(result)
            assert _BrowserHubHandler.seen_authorization == (
                "Bearer synthetic-browser-hub-key"
            )
    finally:
        jwks_server.shutdown()
        jwks_server.server_close()
        jwks_thread.join(timeout=1)
        hub_server.shutdown()
        hub_server.server_close()
        hub_thread.join(timeout=1)


def test_auth0_jwks_http_failure_fails_closed():
    private_key, _ = _signing_material()
    unavailable = ThreadingHTTPServer(("127.0.0.1", 0), _JWKSHandler)
    unavailable.server_close()
    verifier = Auth0JWTVerifier("ci-tenant.auth0.com", "https://mcp.example.test/mcp")
    verifier.jwks_url = f"http://127.0.0.1:{unavailable.server_port}/.well-known/jwks.json"

    import asyncio
    assert asyncio.run(verifier.verify_token(_token(private_key))) is None


def test_remote_mcp_does_not_return_service_key_in_error(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_URL", "http://127.0.0.1:1")
    secret = "synthetic-never-log-this-key"
    monkeypatch.setenv("BROWSER_HUB_API_KEY", secret)

    import asyncio
    import pytest
    with pytest.raises(Exception) as exc:
        asyncio.run(mcp_server.inspect_page("https://example.org/synthetic"))
    assert secret not in str(exc.value)
