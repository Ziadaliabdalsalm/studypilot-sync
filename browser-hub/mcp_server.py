from __future__ import annotations

import hmac
import json
import os
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx
import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

mcp = MCPServer("StudyPilot Browser Hub", version="0.2.0")
TIMEOUT_SECONDS = 60
DEFAULT_BROWSER_HUB_URL = "http://127.0.0.1:8000"


def _browser_hub_config() -> tuple[str, str]:
    """Allow loopback in local mode or the exact Docker service name in remote mode."""
    base_url = os.getenv("BROWSER_HUB_URL", DEFAULT_BROWSER_HUB_URL).rstrip("/")
    api_key = os.getenv("BROWSER_HUB_API_KEY", "")
    parsed = urlparse(base_url)

    if (
        parsed.scheme != "http"
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise RuntimeError("BROWSER_HUB_URL must be an internal plain-HTTP origin.")

    host = (parsed.hostname or "").lower()
    port = parsed.port or 80
    is_loopback = host == "localhost"
    try:
        is_loopback = is_loopback or ip_address(host).is_loopback
    except ValueError:
        pass

    # Accept only the exact Docker service name or Railway private DNS name.
    allowed_internal_hosts = {"browser-hub", "browser-hub.railway.internal"}
    if not is_loopback and not (host in allowed_internal_hosts and port == 8000):
        raise RuntimeError("Browser Hub must use loopback or an approved private browser-hub:8000 address.")
    if not api_key:
        raise RuntimeError("BROWSER_HUB_API_KEY is required in the MCP server environment.")
    return base_url, api_key


@mcp.tool()
async def inspect_page(url: str) -> dict:
    """Read the title and visible text of an allowlisted HTTPS page. This tool is read-only."""
    base_url, api_key = _browser_hub_config()
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        response = await client.post(
            f"{base_url}/v1/playwright/inspect",
            json={"url": url},
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        return response.json()


def _parse_allowed_hosts(raw: str | None) -> list[str]:
    hosts = [item.strip().lower() for item in (raw or "").split(",") if item.strip()]
    if not hosts:
        raise RuntimeError("MCP_ALLOWED_HOSTS must list the exact public hostname before remote mode can start.")
    if any("*" in host for host in hosts):
        raise RuntimeError("MCP_ALLOWED_HOSTS does not support wildcard hostnames.")
    return hosts


def _has_valid_bearer(headers: list[tuple[bytes, bytes]], expected: str) -> bool:
    authorization_values = [
        value.decode("latin-1").strip()
        for name, value in headers
        if name.lower() == b"authorization"
    ]
    if len(authorization_values) != 1:
        return False
    supplied = authorization_values[0]
    if not supplied.startswith("Bearer "):
        return False
    return hmac.compare_digest(supplied[7:].strip(), expected)


class RemoteMCPGateway:
    """Small ASGI gate: health is public; every MCP HTTP request needs one bearer token."""

    def __init__(self, inner_app, bearer_token: str):
        self.inner_app = inner_app
        self.bearer_token = bearer_token

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.inner_app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path == "/health" and scope.get("method") == "GET":
            body = json.dumps({"status": "ok", "service": "studypilot-remote-mcp"}).encode()
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
            })
            await send({"type": "http.response.body", "body": body})
            return

        if path == "/mcp" and not _has_valid_bearer(scope.get("headers", []), self.bearer_token):
            body = b'{"error":"Unauthorized"}'
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"www-authenticate", b"Bearer"),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        await self.inner_app(scope, receive, send)


def build_remote_app():
    token = os.getenv("REMOTE_MCP_BEARER_TOKEN", "")
    if len(token) < 32:
        raise RuntimeError("REMOTE_MCP_BEARER_TOKEN must contain at least 32 characters.")
    allowed_hosts = _parse_allowed_hosts(os.getenv("MCP_ALLOWED_HOSTS"))
    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[],
        validate_host=True,
        validate_origin=True,
    )
    inner_app = mcp.streamable_http_app(
        transport_security=security,
        stateless_http=True,
    )
    return RemoteMCPGateway(inner_app, token)


if __name__ == "__main__":
    transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
    if transport == "stdio":
        mcp.run(transport="stdio")
    elif transport == "streamable-http":
        _browser_hub_config()
        app = build_remote_app()
        uvicorn.run(
            app,
            host=os.getenv("MCP_HOST", "0.0.0.0"),
            port=int(os.getenv("MCP_PORT", "3001")),
            proxy_headers=False,
            server_header=False,
        )
    else:
        raise RuntimeError("MCP_TRANSPORT must be either 'stdio' or 'streamable-http'.")
