"""Agent Brain integration tests over the fake MCP JSON-RPC protocol."""

from agent_brain.orchestrator import Orchestrator
from agent_brain.policy import Policy
from agent_brain.provider.fake import FakeProvider
from agent_brain.schemas import Plan, TaskRequest, TaskStatus, ToolCall, ToolResult
from .fake_mcp_protocol import (
    FakeMCPProtocolGateway, FakeMCPServer, InProcessMCPTransport, PROTOCOL_VERSION,
)


def make_gateway(result=None):
    server = FakeMCPServer(result)
    gateway = FakeMCPProtocolGateway(InProcessMCPTransport(server))
    return server, gateway


def test_initialize_and_initialized_notification_follow_mcp_lifecycle():
    server, gateway = make_gateway()
    tools = gateway.list_tools()

    assert server.initialized is True
    assert [tool.name for tool in tools] == ["inspect_page"]


def test_tools_list_exposes_schema_to_agent_brain():
    _, gateway = make_gateway()
    tool = gateway.list_tools()[0]

    assert tool.name == "inspect_page"
    assert tool.input_schema["required"] == ["url"]
    assert tool.input_schema["additionalProperties"] is False


def test_agent_brain_executes_tools_call_over_jsonrpc_gateway():
    server, gateway = make_gateway(ToolResult(True, "synthetic page body"))
    plan = Plan((ToolCall("inspect_page", {"url": "https://example.org/docs"}),))
    runner = Orchestrator(FakeProvider(plan), gateway, Policy({"example.org"}))

    result = runner.run(TaskRequest("Inspect synthetic docs", "mcp-int-1"))

    assert server.initialized is True
    assert result.status is TaskStatus.SUCCEEDED
    assert result.tool_results[0].content == "synthetic page body"
    assert server.calls == [("inspect_page", {"url": "https://example.org/docs"})]


def test_failed_mcp_tool_result_is_propagated_as_task_failure():
    _, gateway = make_gateway(ToolResult(False, "synthetic failure", "fixture_error"))
    plan = Plan((ToolCall("inspect_page", {"url": "https://example.org"}),))
    runner = Orchestrator(FakeProvider(plan), gateway, Policy({"example.org"}))

    result = runner.run(TaskRequest("Inspect", "mcp-int-2"))

    assert result.status is TaskStatus.FAILED
    assert result.tool_results[0].success is False
    assert result.tool_results[0].error_code == "mcp_tool_error"


def test_jsonrpc_unknown_method_returns_method_not_found():
    server, _ = make_gateway()
    gateway = FakeMCPProtocolGateway(InProcessMCPTransport(server))
    gateway.list_tools()
    response = gateway.transport.request("resources/list", {})

    assert response["error"]["code"] == -32601


def test_jsonrpc_rejects_unsupported_protocol_version():
    server, _ = make_gateway()
    response = server.handle({
        "jsonrpc": "2.0", "id": 91, "method": "initialize",
        "params": {
            "protocolVersion": "1900-01-01",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    })

    assert response["error"]["code"] == -32602


def test_tools_call_rejects_unexpected_argument_fields():
    server, gateway = make_gateway()
    gateway.list_tools()
    response = gateway.transport.request("tools/call", {
        "name": "inspect_page",
        "arguments": {"url": "https://example.org", "admin": True},
    })

    assert response["error"]["code"] == -32602
    assert server.calls == []


def test_server_rejects_tool_requests_before_initialization():
    server, _ = make_gateway()
    response = server.handle({
        "jsonrpc": "2.0", "id": 7, "method": "tools/list", "params": {},
    })

    assert response["error"]["code"] == -32002


def test_gateway_does_not_repeat_initialize_after_first_handshake():
    server, gateway = make_gateway()
    gateway.list_tools()
    gateway.list_tools()

    assert server.initialized is True
    # One initialize request, then one notification, then two tools/list requests.
    assert gateway.transport.next_id == 4


def test_jsonrpc_response_id_mismatch_is_rejected():
    class WrongIdServer(FakeMCPServer):
        def handle(self, message):
            response = super().handle(message)
            if response is not None and "id" in response:
                response["id"] = 999
            return response

    server = WrongIdServer()
    gateway = FakeMCPProtocolGateway(InProcessMCPTransport(server))

    try:
        gateway.list_tools()
    except ValueError as exc:
        assert "invalid MCP JSON-RPC response" in str(exc)
    else:
        raise AssertionError("mismatched JSON-RPC response ID was accepted")


def test_gateway_maps_jsonrpc_tool_error_to_safe_tool_result():
    class ErrorToolServer(FakeMCPServer):
        def handle(self, message):
            if message.get("method") == "tools/call":
                return self._error(message.get("id"), -32602, "synthetic invalid params")
            return super().handle(message)

    server = ErrorToolServer()
    gateway = FakeMCPProtocolGateway(InProcessMCPTransport(server))
    gateway.list_tools()
    result = gateway.call_tool(
        "inspect_page", {"url": "https://example.org"}, timeout=1.0
    )

    assert result.success is False
    assert result.error_code == "mcp_jsonrpc_error"


def test_protocol_constant_matches_server_initialize_response():
    server, _ = make_gateway()
    response = server.handle({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    })

    assert response["result"]["protocolVersion"] == PROTOCOL_VERSION
