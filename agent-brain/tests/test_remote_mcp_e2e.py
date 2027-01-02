"""Agent Brain -> actual Remote MCP ASGI app -> synthetic Browser Hub HTTP flow.

Uses the official MCP client and server SDKs, synthetic RSA/JWKS tokens, and
loopback-only HTTP. No live Auth0 tenant or cloud service is contacted.
"""
from __future__ import annotations

import base64
import importlib
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import jwt
import pytest
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa

BROWSER_HUB_ROOT = Path(__file__).resolve().parents[2] / "browser-hub"
sys.path.insert(0, str(BROWSER_HUB_ROOT))
mcp_server = importlib.import_module("mcp_server")
_ORIGINAL_AUTH0_JWT_VERIFIER = mcp_server.Auth0JWTVerifier

from agent_brain.tools.mcp_gateway import StreamableHTTPMCPGateway
from agent_brain.orchestrator import Orchestrator
from agent_brain.policy import Policy
from agent_brain.provider.fake import FakeProvider
from agent_brain.schemas import Plan, TaskRequest, TaskStatus, ToolCall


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
    seen_authorization = None
    expected_key = "synthetic-browser-hub-key"
    response_status = 200
    delay_seconds = 0

    def log_message(self, format, *args):
        return

    def do_POST(self):
        type(self).seen_authorization = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        request = json.loads(self.rfile.read(length).decode())
        if type(self).delay_seconds:
            time.sleep(type(self).delay_seconds)
        if self.path != "/v1/playwright/inspect":
            status, result = 404, {"detail": "Not found"}
        elif type(self).seen_authorization != f"Bearer {type(self).expected_key}":
            status, result = 401, {"detail": "Invalid bearer token."}
        elif type(self).response_status != 200:
            status, result = type(self).response_status, {"detail": "Synthetic upstream failure"}
        else:
            status, result = 200, {
                "ok": True,
                "http_status": 200,
                "final_url": request["url"],
                "title": "Synthetic page through Browser Hub",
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


@pytest.fixture
def full_remote_mcp_flow(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA", "use": "sig", "alg": "RS256", "kid": "synthetic-key",
        "n": _b64url_uint(numbers.n), "e": _b64url_uint(numbers.e),
    }
    _JWKSHandler.document = {"keys": [jwk]}
    jwks_server, jwks_thread, jwks_url = _serve(_JWKSHandler)
    hub_server, hub_thread, hub_url = _serve(_BrowserHubHandler)
    _BrowserHubHandler.expected_key = "synthetic-browser-hub-key"
    _BrowserHubHandler.seen_authorization = None
    _BrowserHubHandler.response_status = 200
    _BrowserHubHandler.delay_seconds = 0

    def local_verifier(domain, audience):
        verifier = _ORIGINAL_AUTH0_JWT_VERIFIER(domain=domain, audience=audience)
        verifier.jwks_url = jwks_url
        return verifier

    monkeypatch.setattr(mcp_server, "Auth0JWTVerifier", local_verifier)
    monkeypatch.setenv("AUTH0_DOMAIN", "synthetic-tenant.auth0.com")
    monkeypatch.setenv("AUTH0_AUDIENCE", "https://127.0.0.1/mcp")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "127.0.0.1")
    monkeypatch.setenv("BROWSER_HUB_URL", hub_url)
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "synthetic-browser-hub-key")

    app = mcp_server.build_remote_app()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    uvicorn_server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, log_level="critical", access_log=False,
    ))
    mcp_thread = threading.Thread(target=uvicorn_server.run, daemon=True)
    mcp_thread.start()
    deadline = time.monotonic() + 5
    while not uvicorn_server.started and mcp_thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not uvicorn_server.started:
        uvicorn_server.should_exit = True
        mcp_thread.join(timeout=2)
        pytest.fail("synthetic Remote MCP server did not start")

    now = int(time.time())
    token = jwt.encode({
        "iss": "https://synthetic-tenant.auth0.com/",
        "aud": "https://127.0.0.1/mcp",
        "sub": "auth0|synthetic-agent-brain",
        "azp": "synthetic-client",
        "scope": "browser:inspect",
        "iat": now,
        "exp": now + 300,
    }, private_key, algorithm="RS256", headers={"kid": "synthetic-key"})

    try:
        yield f"http://127.0.0.1:{port}/mcp", token
    finally:
        uvicorn_server.should_exit = True
        mcp_thread.join(timeout=5)
        jwks_server.shutdown()
        jwks_server.server_close()
        jwks_thread.join(timeout=2)
        hub_server.shutdown()
        hub_server.server_close()
        hub_thread.join(timeout=2)


def test_agent_brain_gateway_calls_actual_remote_mcp_server_and_browser_hub(full_remote_mcp_flow):
    endpoint, token = full_remote_mcp_flow
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: token, timeout_seconds=5)

    tools = gateway.list_tools()
    assert [tool.name for tool in tools] == ["inspect_page"]
    inspect_schema = tools[0].input_schema
    assert inspect_schema.get("type") == "object"
    assert inspect_schema.get("required") == ["url"]
    assert inspect_schema.get("properties", {}).get("url", {}).get("type") == "string"

    result = gateway.call_tool(
        "inspect_page",
        {"url": "https://example.org/synthetic"},
        timeout=5,
    )

    assert result.success is True
    assert "Synthetic page through Browser Hub" in result.content
    assert _BrowserHubHandler.seen_authorization == "Bearer synthetic-browser-hub-key"



def test_orchestrator_runs_fake_provider_through_real_mcp_and_browser_hub(full_remote_mcp_flow):
    endpoint, token = full_remote_mcp_flow
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: token, timeout_seconds=5)
    provider = FakeProvider(
        Plan((ToolCall("inspect_page", {"url": "https://example.org/synthetic"}),))
    )
    orchestrator = Orchestrator(
        provider=provider,
        gateway=gateway,
        policy=Policy({"example.org"}),
        task_timeout_seconds=10,
        per_tool_timeout_seconds=5,
    )

    result = orchestrator.run(
        TaskRequest("Inspect the synthetic example page", "full-e2e-success")
    )

    assert result.status is TaskStatus.SUCCEEDED
    assert result.calls_made == 1
    assert len(result.tool_results) == 1
    assert result.tool_results[0].success is True
    assert "Synthetic page through Browser Hub" in result.tool_results[0].content
    assert _BrowserHubHandler.seen_authorization == "Bearer synthetic-browser-hub-key"



def test_orchestrator_propagates_remote_mcp_tool_failure(full_remote_mcp_flow):
    endpoint, token = full_remote_mcp_flow
    _BrowserHubHandler.response_status = 503
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: token, timeout_seconds=5)
    orchestrator = Orchestrator(
        provider=FakeProvider(
            Plan((ToolCall("inspect_page", {"url": "https://example.org/synthetic"}),))
        ),
        gateway=gateway,
        policy=Policy({"example.org"}),
        task_timeout_seconds=10,
        per_tool_timeout_seconds=5,
    )

    result = orchestrator.run(TaskRequest("Inspect synthetic page", "full-e2e-failure"))

    assert result.status is TaskStatus.FAILED
    assert result.calls_made == 1
    assert result.tool_results[0].success is False


def test_orchestrator_marks_remote_mcp_timeout(full_remote_mcp_flow):
    endpoint, token = full_remote_mcp_flow
    _BrowserHubHandler.delay_seconds = 0.3
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: token, timeout_seconds=2)
    orchestrator = Orchestrator(
        provider=FakeProvider(
            Plan((ToolCall("inspect_page", {"url": "https://example.org/synthetic"}),))
        ),
        gateway=gateway,
        policy=Policy({"example.org"}),
        task_timeout_seconds=2,
        per_tool_timeout_seconds=0.05,
    )

    result = orchestrator.run(TaskRequest("Inspect synthetic page", "full-e2e-timeout"))

    assert result.status is TaskStatus.TIMED_OUT
    assert result.calls_made == 0
