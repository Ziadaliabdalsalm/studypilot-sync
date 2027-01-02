from __future__ import annotations

import json
import os
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx
import uvicorn
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from auth0_jwt import Auth0JWTVerifier

mcp = MCPServer("StudyPilot Browser Hub", version="0.2.0")
TIMEOUT_SECONDS = 60
DEFAULT_BROWSER_HUB_URL = "http://127.0.0.1:8000"
MCP_TRANSPORT = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
REQUIRED_SCOPES = ["browser:inspect"]


def _mcp_listen_port() -> int:
    """Honor Render's assigned PORT while preserving the local Compose default."""
    raw_port = os.getenv("PORT") or os.getenv("MCP_PORT", "3001")
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise RuntimeError("MCP listen port must be an integer.") from exc
    if not 1 <= port <= 65535:
        raise RuntimeError("MCP listen port must be between 1 and 65535.")
    return port
RESOURCE_METADATA_PATHS = {
    "/.well-known/oauth-protected-resource",
    "/.well-known/oauth-protected-resource/mcp",
}


def _parse_browser_hub_allowed_hosts(raw: str | None) -> set[str]:
    hosts = {item.strip().lower().rstrip(".") for item in (raw or "").split(",") if item.strip()}
    if any("*" in host or "/" in host or ":" in host or any(c.isspace() for c in host) for host in hosts):
        raise RuntimeError("BROWSER_HUB_ALLOWED_HOSTS must contain exact hostnames only; wildcards are not accepted.")
    for host in hosts:
        try:
            ip_address(host)
        except ValueError:
            continue
        raise RuntimeError("BROWSER_HUB_ALLOWED_HOSTS must contain DNS hostnames, not IP literals.")
    return hosts


def _browser_hub_config() -> tuple[str, str]:
    """Allow loopback/private HTTP locally, or exact allowlisted HTTPS for cross-platform calls."""
    base_url = os.getenv("BROWSER_HUB_URL", DEFAULT_BROWSER_HUB_URL).rstrip("/")
    api_key = os.getenv("BROWSER_HUB_API_KEY", "")
    parsed = urlparse(base_url)

    if (
        parsed.scheme not in {"http", "https"}
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or not parsed.hostname
    ):
        raise RuntimeError("BROWSER_HUB_URL must be a valid HTTP(S) origin without credentials or paths.")

    host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    if parsed.scheme == "https":
        allowed_hosts = _parse_browser_hub_allowed_hosts(os.getenv("BROWSER_HUB_ALLOWED_HOSTS"))
        if port != 443 or host not in allowed_hosts:
            raise RuntimeError("HTTPS Browser Hub URL must use port 443 and an exact BROWSER_HUB_ALLOWED_HOSTS entry.")
    else:
        is_loopback = host == "localhost"
        try:
            is_loopback = is_loopback or ip_address(host).is_loopback
        except ValueError:
            pass

        allowed_internal_hosts = {"browser-hub", "browser-hub.railway.internal"}
        if not is_loopback and not (host in allowed_internal_hosts and port == 8000):
            raise RuntimeError("Plain HTTP is allowed only for loopback or the approved private browser-hub:8000 address.")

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


def _validate_inspect_response(payload: object) -> dict:
    """Enforce the Browser Hub response contract before exposing data to MCP clients."""
    if not isinstance(payload, dict):
        raise ValueError("invalid Browser Hub response")
    required = {"ok", "http_status", "final_url", "title", "text", "requests_checked"}
    if set(payload) != required:
        raise ValueError("invalid Browser Hub response")
    if type(payload["ok"]) is not bool:
        raise ValueError("invalid Browser Hub response")
    status = payload["http_status"]
    if status is not None and (type(status) is not int or not 100 <= status <= 599):
        raise ValueError("invalid Browser Hub response")
    for key, limit in (("final_url", 2048), ("title", 1000), ("text", 8000)):
        value = payload[key]
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError("invalid Browser Hub response")
    checked = payload["requests_checked"]
    if type(checked) is not int or not 0 <= checked <= 80:
        raise ValueError("invalid Browser Hub response")
    return payload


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
        try:
            return _validate_inspect_response(response.json())
        except (ValueError, TypeError):
            raise RuntimeError("Browser Hub returned an invalid inspection response") from None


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
    verifier = Auth0JWTVerifier(domain=domain, audience=audience)
    remote_mcp = MCPServer(
        "StudyPilot Browser Hub",
        version="0.2.0",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=f"https://{domain}/",
            resource_server_url=audience,
            required_scopes=REQUIRED_SCOPES,
            validate_token_resource=True,
        ),
    )
    remote_mcp.tool()(inspect_page)
    mcp_app = remote_mcp.streamable_http_app(
        transport_security=security,
        stateless_http=True,
    )
    return RemoteMCPGateway(mcp_app)


if __name__ == "__main__":
    if MCP_TRANSPORT == "stdio":
        mcp.run(transport="stdio")
    elif MCP_TRANSPORT == "streamable-http":
        _browser_hub_config()
        app = build_remote_app()
        uvicorn.run(
            app,
            host=os.getenv("MCP_HOST", "0.0.0.0"),
            port=_mcp_listen_port(),
            proxy_headers=False,
            server_header=False,
        )
    else:
        raise RuntimeError("MCP_TRANSPORT must be either 'stdio' or 'streamable-http'.")
