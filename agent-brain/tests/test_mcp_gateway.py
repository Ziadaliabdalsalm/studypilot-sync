"""Integration tests for the official MCP Streamable HTTP client.

All traffic stays on loopback and uses synthetic tools and credentials.
"""

import asyncio
import socket
import threading
import time

import pytest
import uvicorn
from mcp.server.mcpserver import MCPServer

from agent_brain.tools.mcp_gateway import StreamableHTTPMCPGateway


@pytest.fixture
def sdk_mcp_endpoint():
    server = MCPServer("StudyPilot synthetic MCP", version="0.0.1")
    calls = []
    state = {"delay": 0.0}

    @server.tool()
    async def inspect_page(url: str) -> dict:
        """Return synthetic page metadata without making a network request."""
        if state["delay"]:
            await asyncio.sleep(state["delay"])
        calls.append(url)
        return {"title": "Synthetic page", "url": url}

    app = server.streamable_http_app(stateless_http=True)
    observed_authorization = []

    class CaptureAuthorization:
        async def __call__(self, scope, receive, send):
            if scope["type"] == "http":
                headers = dict(scope.get("headers", []))
                observed_authorization.append(headers.get(b"authorization"))
            await app(scope, receive, send)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    config = uvicorn.Config(
        CaptureAuthorization(),
        host="127.0.0.1",
        port=port,
        log_level="critical",
        access_log=False,
    )
    uvicorn_server = uvicorn.Server(config)
    thread = threading.Thread(target=uvicorn_server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not uvicorn_server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.01)
    if not uvicorn_server.started:
        uvicorn_server.should_exit = True
        thread.join(timeout=2)
        pytest.fail("synthetic MCP server did not start")

    try:
        yield f"http://127.0.0.1:{port}/mcp", calls, observed_authorization, state
    finally:
        uvicorn_server.should_exit = True
        thread.join(timeout=5)


def test_official_sdk_streamable_http_lists_tools_and_calls_tool(sdk_mcp_endpoint):
    endpoint, calls, observed_authorization, _ = sdk_mcp_endpoint
    token_requests = []

    def token_provider():
        token_requests.append("requested")
        return "synthetic-test-token"

    gateway = StreamableHTTPMCPGateway(endpoint, token_provider, timeout_seconds=3)
    tools = gateway.list_tools()
    result = gateway.call_tool(
        "inspect_page",
        {"url": "https://example.org/synthetic"},
        timeout=3,
    )

    assert [tool.name for tool in tools] == ["inspect_page"]
    assert result.success is True
    assert "Synthetic page" in result.content
    assert calls == ["https://example.org/synthetic"]
    assert len(token_requests) == 2
    assert observed_authorization
    assert all(value == b"Bearer synthetic-test-token" for value in observed_authorization)


def test_token_is_requested_again_for_each_operation(sdk_mcp_endpoint):
    endpoint, _, observed_authorization, _ = sdk_mcp_endpoint
    supplied = iter(["first-synthetic-token", "second-synthetic-token"])
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: next(supplied), timeout_seconds=3)

    gateway.list_tools()
    gateway.list_tools()

    assert b"Bearer first-synthetic-token" in observed_authorization
    assert b"Bearer second-synthetic-token" in observed_authorization


def test_rejects_non_loopback_plain_http():
    with pytest.raises(ValueError, match="loopback"):
        StreamableHTTPMCPGateway(
            "http://remote.example/mcp",
            lambda: "synthetic-token",
        )


def test_rejects_endpoint_with_query_or_wrong_path():
    for endpoint in (
        "https://mcp.example.org/mcp?debug=true",
        "https://mcp.example.org/other",
        "https://user:pass@mcp.example.org/mcp",
    ):
        with pytest.raises(ValueError):
            StreamableHTTPMCPGateway(endpoint, lambda: "synthetic-token")


def test_missing_token_fails_before_network_request():
    gateway = StreamableHTTPMCPGateway(
        "https://mcp.example.org/mcp",
        lambda: "",
    )
    with pytest.raises(ConnectionError, match="request failed"):
        gateway.list_tools()


def test_tool_timeout_must_be_positive(sdk_mcp_endpoint):
    endpoint, _, _, _ = sdk_mcp_endpoint
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: "synthetic-token")
    with pytest.raises(ValueError, match="timeout"):
        gateway.call_tool("inspect_page", {"url": "https://example.org"}, 0)


def test_sync_gateway_requires_worker_thread_inside_async_application(sdk_mcp_endpoint):
    endpoint, _, _, _ = sdk_mcp_endpoint
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: "synthetic-token")

    async def invoke_from_event_loop():
        with pytest.raises(RuntimeError, match="worker thread"):
            gateway.list_tools()

    asyncio.run(invoke_from_event_loop())


def test_mcp_tool_call_enforces_timeout(sdk_mcp_endpoint):
    endpoint, _, _, state = sdk_mcp_endpoint
    state["delay"] = 0.2
    gateway = StreamableHTTPMCPGateway(endpoint, lambda: "synthetic-token", timeout_seconds=0.03)

    with pytest.raises(TimeoutError, match="timed out"):
        gateway.call_tool("inspect_page", {"url": "https://example.org/slow"}, 0.03)
