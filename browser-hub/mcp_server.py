from __future__ import annotations

import json
import os
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx
import uvicorn
from auth0_ai_mcp import create_mcp_client, with_required_scopes
from auth0_ai_mcp.middleware import Auth0AsgiMiddleware
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

mcp = MCPServer("StudyPilot Browser Hub", version="0.2.0")
TIMEOUT_SECONDS = 60
DEFAULT_BROWSER_HUB_URL = "http://127.0.0.1:8000"
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
REQUIRED_SCOPES = ["browser:inspect"]
RESOURCE_METADATA_PATHS = {
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
}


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

    allowed_internal_hosts = {"browser-hub", "browser-hub.railway.internal"}
    if not is_loopback and not (host in allowed_internal_hosts and port == 8000):
        raise RuntimeError(
            "Browser Hub must use loopback or an approved private browser-hub:8000 address."
        )
    if not api_key:
        raise RuntimeError("BROWSER_HUB_API_KEY is required in the MCP server environment.")

    return base_url, api_key


def _parse_allowed_hosts(raw: str | None) -> list[str]:
    hosts = [item.strip().lower() for item in (raw or "").split(",") if item.strip()]
    if not hosts:
        raise RuntimeError(
            "MCP_ALLOWED_HOSTS must contain the exact public MCP hostname before remote mode can start."
        )
    if any("*" in host or "/" in host or ":" in host for host in hosts):
        raise RuntimeError("MCP_ALLOWED_HOSTS must contain hostnames only; wildcards are not accepted.")
    return hosts


def _auth0_config() -> tuple[str, str, list[str]]:
    """Validate Auth0's issuer domain, API audience, and the public Host allowlist."""
    domain = os.getenv("AUTH0_DOMAIN", "").strip().lower()
    audience = os.getenv("AUTH0_AUDIENCE", "").strip()

    if (
        not domain
        or "://" in domain
        or "/" in domain
        or "@" in domain
        or ":" in domain
        or any(char.isspace() for char in domain)
    ):
        raise RuntimeError("AUTH0_DOMAIN must be a bare Auth0 hostname without scheme or path.")

    parsed = urlparse(audience)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.path != "/mcp"
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or parsed.port is not None
    ):
        raise RuntimeError(
            "AUTH0_AUDIENCE must exactly match the public HTTPS MCP resource URL ending in /mcp."
        )

    allowed_hosts = _parse_allowed_hosts(os.getenv("MCP_ALLOWED_HOSTS"))
    public_host = parsed.hostname.lower()
    if public_host not in allowed_hosts:
        raise RuntimeError(
            "The hostname in AUTH0_AUDIENCE must also appear in MCP_ALLOWED_HOSTS."
        )

    # The MCP SDK requires the hostname both with and without an explicit port.
    # Only the hostname bound to this MCP resource is accepted; do not widen
    # the Host allowlist to unrelated names from the environment.
    transport_hosts = [public_host, f"{public_host}:*"]
    return domain, audience, transport_hosts


def _scope_guard(scope: str):
    """Require an Auth0 permission in remote mode; leave local stdio usable."""
    if MCP_TRANSPORT == "streamable-http":
        return with_required_scopes(scope)
    return lambda function: function


@mcp.tool()
@_scope_guard("browser:inspect")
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


class RemoteMCPGateway:
    """Expose only health, OAuth metadata, and the protected MCP endpoint."""

    def __init__(self, secured_app):
        self.secured_app = secured_app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.secured_app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "")

        if path == "/health" and method == "GET":
            body = json.dumps(
                {"status": "ok", "service": "studypilot-remote-mcp"}
            ).encode()
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        if path == "/mcp" or path in RESOURCE_METADATA_PATHS:
            await self.secured_app(scope, receive, send)
            return

        body = b'{"error":"Not Found"}'
        await send({
            "type": "http.response.start",
            "status": 404,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"cache-control", b"no-store"),
            ],
        })
        await send({"type": "http.response.body", "body": body})


def build_remote_app():
    domain, audience, allowed_hosts = _auth0_config()

    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[],
        validate_host=True,
        validate_origin=True,
    )
    auth0_client = create_mcp_client(domain=domain, audience=audience)
    mcp_app = mcp.streamable_http_app(
        transport_security=security,
        stateless_http=True,
    )
    secured_app = Auth0AsgiMiddleware(
        mcp_app,
        mcp_client=auth0_client,
        scopes_supported=REQUIRED_SCOPES,
        resource_name="StudyPilot Remote MCP",
    )
    return RemoteMCPGateway(secured_app)


if __name__ == "__main__":
    if MCP_TRANSPORT == "stdio":
        mcp.run(transport="stdio")
    elif MCP_TRANSPORT == "streamable-http":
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
