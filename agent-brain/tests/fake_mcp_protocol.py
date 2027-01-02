"""TEST_ONLY in-process MCP JSON-RPC server and client transport.

This fixture exercises MCP message shapes and lifecycle without sockets, cloud
networking, credentials, or a third-party MCP SDK.
"""

from collections.abc import Mapping
from typing import Any

from agent_brain.schemas import ToolDefinition, ToolResult


PROTOCOL_VERSION = "2025-03-26"


class FakeMCPServer:
    TEST_ONLY = True

    def __init__(self, result: ToolResult | None = None) -> None:
        self.result = result or ToolResult(success=True, content="synthetic MCP result")
        self.initialized = False
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def handle(self, message: Mapping[str, Any]) -> dict[str, Any] | None:
        if not isinstance(message, Mapping) or message.get("jsonrpc") != "2.0":
            return self._error(message.get("id") if isinstance(message, Mapping) else None,
                               -32600, "Invalid Request")

        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params", {})
        if not isinstance(method, str):
            return self._error(request_id, -32600, "Invalid Request")
        if request_id is None:
            if method == "notifications/initialized" and self.initialized:
                return None
            return None

        if method == "initialize":
            if not isinstance(params, Mapping):
                return self._error(request_id, -32602, "Invalid params")
            requested = params.get("protocolVersion")
            if requested != PROTOCOL_VERSION:
                return self._error(request_id, -32602, "Unsupported protocol version")
            self.initialized = True
            return self._result(request_id, {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "studypilot-fake-mcp", "version": "0.1.0"},
            })

        if not self.initialized:
            return self._error(request_id, -32002, "Server not initialized")
        if method == "tools/list":
            return self._result(request_id, {"tools": [{
                "name": "inspect_page",
                "description": "Read-only synthetic page inspection",
                "inputSchema": {
                    "type": "object",
                    "properties": {"url": {"type": "string"}},
                    "required": ["url"],
                    "additionalProperties": False,
                },
            }]})
        if method == "tools/call":
            if not isinstance(params, Mapping):
                return self._error(request_id, -32602, "Invalid params")
            name, arguments = params.get("name"), params.get("arguments", {})
            if name != "inspect_page" or not isinstance(arguments, Mapping):
                return self._error(request_id, -32602, "Unknown tool or invalid arguments")
            if set(arguments) != {"url"} or not isinstance(arguments.get("url"), str):
                return self._error(request_id, -32602, "Invalid tool arguments")
            self.calls.append((name, dict(arguments)))
            return self._result(request_id, {
                "content": [{"type": "text", "text": self.result.content}],
                "isError": not self.result.success,
            })
        return self._error(request_id, -32601, "Method not found")

    @staticmethod
    def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": code, "message": message}}


class InProcessMCPTransport:
    TEST_ONLY = True

    def __init__(self, server: FakeMCPServer) -> None:
        self.server = server
        self.next_id = 1

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self.next_id
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        response = self.server.handle(message)
        if not isinstance(response, dict) or response.get("id") != request_id:
            raise ValueError("invalid MCP JSON-RPC response")
        return response

    def notify(self, method: str) -> None:
        self.server.handle({"jsonrpc": "2.0", "method": method})


class FakeMCPProtocolGateway:
    """ToolGateway adapter that speaks MCP JSON-RPC to FakeMCPServer."""

    TEST_ONLY = True

    def __init__(self, transport: InProcessMCPTransport) -> None:
        self.transport = transport
        self._initialized = False

    def _ensure_initialized(self) -> None:
        if self._initialized:
            return
        response = self.transport.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "studypilot-test-client", "version": "0.1.0"},
        })
        if "error" in response:
            raise ValueError("MCP initialization failed")
        result = response.get("result")
        if not isinstance(result, dict) or result.get("protocolVersion") != PROTOCOL_VERSION:
            raise ValueError("invalid MCP initialization result")
        self.transport.notify("notifications/initialized")
        self._initialized = True

    def list_tools(self) -> list[ToolDefinition]:
        self._ensure_initialized()
        response = self.transport.request("tools/list", {})
        if "error" in response:
            raise ValueError("MCP tools/list failed")
        tools = response.get("result", {}).get("tools")
        if not isinstance(tools, list):
            raise ValueError("invalid MCP tools/list result")
        definitions = []
        for item in tools:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                raise ValueError("invalid MCP tool definition")
            definitions.append(ToolDefinition(
                name=item["name"],
                description=item.get("description", ""),
                input_schema=item.get("inputSchema", {}),
            ))
        return definitions

    def call_tool(self, name: str, arguments: Mapping[str, Any], timeout: float) -> ToolResult:
        del timeout  # In-process deterministic fixture; no real I/O timeout exists.
        self._ensure_initialized()
        response = self.transport.request("tools/call", {
            "name": name, "arguments": dict(arguments),
        })
        if "error" in response:
            return ToolResult(success=False, error_code="mcp_jsonrpc_error")
        result = response.get("result")
        if not isinstance(result, dict) or not isinstance(result.get("content"), list):
            raise ValueError("invalid MCP tools/call result")
        text_parts = [
            item.get("text", "") for item in result["content"]
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        return ToolResult(
            success=result.get("isError") is not True,
            content="\\n".join(text_parts),
            error_code="mcp_tool_error" if result.get("isError") is True else "",
        )
