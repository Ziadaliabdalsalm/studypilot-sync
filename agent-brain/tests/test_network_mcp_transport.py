"""Networked MCP transport tests using a local synthetic HTTP server only."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from agent_brain.orchestrator import Orchestrator
from agent_brain.policy import Policy
from agent_brain.provider.fake import FakeProvider
from agent_brain.schemas import Plan, TaskRequest, TaskStatus, ToolCall, ToolResult
from .fake_mcp_protocol import FakeMCPProtocolGateway, FakeMCPServer
from .network_mcp_transport import HTTPMCPTransport


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class MCPHandler(BaseHTTPRequestHandler):
    protocol_server = None
    delay_tools_call = 0.0
    disconnect_once = False
    disconnected = False

    def log_message(self, format, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        message = json.loads(self.rfile.read(length).decode("utf-8"))
        method = message.get("method")

        if method == "tools/call" and self.delay_tools_call:
            time.sleep(self.delay_tools_call)

        if method == "tools/call" and self.disconnect_once and not self.disconnected:
            type(self).disconnected = True
            self.close_connection = True
            self.connection.shutdown(2)
            self.connection.close()
            return

        response = self.protocol_server.handle(message)
        if response is None:
            self.send_response(202)
            self.end_headers()
            return
        body = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def local_mcp_server():
    MCPHandler.protocol_server = FakeMCPServer(
        ToolResult(success=True, content="synthetic network response")
    )
    MCPHandler.delay_tools_call = 0.0
    MCPHandler.disconnect_once = False
    MCPHandler.disconnected = False
    server = ReusableHTTPServer(("127.0.0.1", 0), MCPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    endpoint = f"http://127.0.0.1:{server.server_port}/mcp"
    try:
        yield server, endpoint
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1.0)


def test_real_http_jsonrpc_handshake_list_and_tool_call(local_mcp_server):
    server, endpoint = local_mcp_server
    transport = HTTPMCPTransport(endpoint, timeout=1.0)
    gateway = FakeMCPProtocolGateway(transport)

    tools = gateway.list_tools()
    result = gateway.call_tool(
        "inspect_page", {"url": "https://example.org/synthetic"}, timeout=1.0
    )

    assert [tool.name for tool in tools] == ["inspect_page"]
    assert result.success is True
    assert result.content == "synthetic network response"
    assert server.server_port > 0
    assert MCPHandler.protocol_server.initialized is True
    assert MCPHandler.protocol_server.calls == [
        ("inspect_page", {"url": "https://example.org/synthetic"})
    ]


def test_agent_brain_orchestrator_executes_over_local_http_mcp(local_mcp_server):
    _, endpoint = local_mcp_server
    transport = HTTPMCPTransport(endpoint, timeout=1.0)
    gateway = FakeMCPProtocolGateway(transport)
    provider = FakeProvider(Plan(
        calls=(ToolCall(
            name="inspect_page",
            arguments={"url": "https://example.org/synthetic"},
        ),),
        rationale="synthetic integration plan",
    ))
    orchestrator = Orchestrator(
        provider=provider,
        gateway=gateway,
        policy=Policy({"example.org"}),
    )

    result = orchestrator.run(TaskRequest(
        task="Inspect the synthetic documentation page",
        request_id="http-mcp-integration",
    ))

    assert result.status is TaskStatus.SUCCEEDED
    assert result.calls_made == 1
    assert result.tool_results[0].content == "synthetic network response"
    assert MCPHandler.protocol_server.initialized is True
    assert MCPHandler.protocol_server.calls == [
        ("inspect_page", {"url": "https://example.org/synthetic"})
    ]


def test_http_transport_enforces_request_timeout(local_mcp_server):
    _, endpoint = local_mcp_server
    MCPHandler.delay_tools_call = 0.20
    transport = HTTPMCPTransport(endpoint, timeout=0.03)
    gateway = FakeMCPProtocolGateway(transport)
    gateway.list_tools()

    with pytest.raises(TimeoutError, match="timed out"):
        gateway.call_tool(
            "inspect_page", {"url": "https://example.org"}, timeout=0.03
        )


def test_http_transport_reports_server_disconnect(local_mcp_server):
    _, endpoint = local_mcp_server
    MCPHandler.disconnect_once = True
    transport = HTTPMCPTransport(endpoint, timeout=1.0)
    gateway = FakeMCPProtocolGateway(transport)
    gateway.list_tools()

    with pytest.raises(ConnectionError, match="connection failed"):
        gateway.call_tool(
            "inspect_page", {"url": "https://example.org"}, timeout=1.0
        )


def test_http_transport_recovers_for_next_request_after_disconnect(local_mcp_server):
    _, endpoint = local_mcp_server
    MCPHandler.disconnect_once = True
    transport = HTTPMCPTransport(endpoint, timeout=1.0)
    gateway = FakeMCPProtocolGateway(transport)
    gateway.list_tools()

    with pytest.raises(ConnectionError):
        gateway.call_tool(
            "inspect_page", {"url": "https://example.org"}, timeout=1.0
        )

    result = gateway.call_tool(
        "inspect_page", {"url": "https://example.org/retry"}, timeout=1.0
    )

    assert result.success is True
    assert result.content == "synthetic network response"
    assert MCPHandler.disconnected is True
    assert MCPHandler.protocol_server.calls == [
        ("inspect_page", {"url": "https://example.org/retry"})
    ]


def test_http_transport_rejects_non_localhost_endpoint():
    with pytest.raises(ValueError, match="localhost"):
        HTTPMCPTransport("https://remote.example/mcp")
