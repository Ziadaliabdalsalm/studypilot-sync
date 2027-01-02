"""Production Streamable HTTP MCP client adapter for Agent Brain.

The synchronous ToolGateway contract is preserved. Each operation opens a short-lived
MCP session, initializes it, performs one read-only request, and closes it. Access
tokens are supplied by the hosting application and are never cached or logged.
"""

from __future__ import annotations

import asyncio
import json
import math
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse

import anyio
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from ..schemas import ToolDefinition, ToolResult


class StreamableHTTPMCPGateway:
    """Synchronous ToolGateway backed by the official MCP Streamable HTTP SDK.

    The gateway deliberately does not implement OAuth refresh or persist tokens.
    The caller must provide a token supplier that returns a currently valid,
    audience- and scope-restricted bearer token for every operation.

    Plain HTTP is accepted only for loopback development/test endpoints. Public
    endpoints must use HTTPS. Tool calls are never automatically retried.
    """

    MAX_RESULT_CHARS = 12_000

    def __init__(
        self,
        endpoint: str,
        token_provider: Callable[[], str],
        timeout_seconds: float = 10.0,
    ) -> None:
        if not isinstance(endpoint, str):
            raise ValueError("MCP endpoint must be a URL")
        parsed = urlparse(endpoint)
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path.rstrip("/") != "/mcp"
        ):
            raise ValueError("MCP endpoint must be an HTTPS /mcp URL")
        if parsed.scheme == "http":
            host = parsed.hostname.lower()
            if host not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("plain HTTP MCP endpoints are limited to loopback")
        if not callable(token_provider):
            raise ValueError("token_provider must be callable")
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive and finite")

        self.endpoint = endpoint
        self._token_provider = token_provider
        self.timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        try:
            token = self._token_provider()
        except Exception:
            raise RuntimeError("MCP access token is unavailable") from None
        if (
            not isinstance(token, str)
            or not token.strip()
            or any(char in token for char in "\r\n")
        ):
            raise RuntimeError("MCP access token is unavailable or invalid")
        return {"Authorization": f"Bearer {token.strip()}"}

    async def _request(
        self,
        operation: str,
        name: str | None = None,
        arguments: Mapping[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        request_timeout = timeout or self.timeout_seconds
        headers = self._headers()
        http_timeout = httpx2.Timeout(request_timeout, read=request_timeout)

        with anyio.fail_after(request_timeout):
            async with httpx2.AsyncClient(
                headers=headers,
                timeout=http_timeout,
                follow_redirects=False,
            ) as http_client:
                async with streamable_http_client(
                    self.endpoint,
                    http_client=http_client,
                    max_sse_event_size=1_048_576,
                ) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        if operation == "list":
                            return await session.list_tools()
                        if operation == "call" and name is not None:
                            return await session.call_tool(name, dict(arguments or {}))
                        raise ValueError("unsupported MCP operation")

    def _run(
        self,
        operation: str,
        name: str | None = None,
        arguments: Mapping[str, Any] | None = None,
        timeout: float | None = None,
    ) -> Any:
        request_timeout = timeout or self.timeout_seconds
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError(
                "synchronous MCP gateway must run outside an event loop; use a worker thread"
            )
        try:
            return anyio.run(
                self._request,
                operation,
                name,
                arguments,
                request_timeout,
            )
        except TimeoutError:
            raise TimeoutError("MCP request timed out") from None
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception:
            # Never expose HTTP response bodies, bearer tokens, or SDK internals.
            raise ConnectionError("MCP request failed") from None

    def list_tools(self) -> list[ToolDefinition]:
        response = self._run("list")
        tools = getattr(response, "tools", None)
        if not isinstance(tools, list):
            raise ValueError("MCP server returned an invalid tool catalog")

        definitions: list[ToolDefinition] = []
        for item in tools:
            tool_name = getattr(item, "name", None)
            if not isinstance(tool_name, str) or not tool_name:
                raise ValueError("MCP server returned an invalid tool definition")
            description = getattr(item, "description", "") or ""
            input_schema = getattr(item, "input_schema", {}) or {}
            if not isinstance(description, str) or not isinstance(input_schema, Mapping):
                raise ValueError("MCP server returned an invalid tool definition")
            definitions.append(
                ToolDefinition(
                    name=tool_name,
                    description=description[:2_000],
                    input_schema=dict(input_schema),
                )
            )
        return definitions

    def call_tool(
        self,
        name: str,
        arguments: Mapping[str, Any],
        timeout: float,
    ) -> ToolResult:
        if not isinstance(name, str) or not name:
            raise ValueError("tool name must be non-empty")
        if not isinstance(arguments, Mapping):
            raise ValueError("tool arguments must be a mapping")
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be positive and finite")

        response = self._run(
            "call",
            name=name,
            arguments=arguments,
            timeout=min(timeout, self.timeout_seconds),
        )
        is_error = getattr(response, "is_error", False) is True
        parts: list[str] = []
        for item in getattr(response, "content", []) or []:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                parts.append(text)

        if not parts:
            structured = getattr(response, "structured_content", None)
            if structured is not None:
                try:
                    parts.append(json.dumps(structured, ensure_ascii=False))
                except (TypeError, ValueError):
                    return ToolResult(success=False, error_code="invalid_tool_output")

        content = "\n".join(parts)
        if len(content) > self.MAX_RESULT_CHARS:
            return ToolResult(success=False, error_code="output_too_large")
        return ToolResult(
            success=not is_error,
            content=content,
            error_code="mcp_tool_error" if is_error else "",
        )
