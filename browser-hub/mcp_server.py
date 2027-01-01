from __future__ import annotations

import os
from ipaddress import ip_address
from urllib.parse import urlparse

import httpx
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("StudyPilot Browser Hub", version="0.1.0")
TIMEOUT_SECONDS = 60


def _local_api_config() -> tuple[str, str]:
    base_url = os.getenv("BROWSER_HUB_URL", "http://127.0.0.1:8000").rstrip("/")
    api_key = os.getenv("BROWSER_HUB_API_KEY", "")
    parsed = urlparse(base_url)

    if parsed.scheme != "http" or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
        raise RuntimeError("BROWSER_HUB_URL must be a plain loopback HTTP origin.")
    host = (parsed.hostname or "").lower()
    is_loopback = host == "localhost"
    try:
        is_loopback = is_loopback or ip_address(host).is_loopback
    except ValueError:
        pass
    if not is_loopback:
        raise RuntimeError("The stdio adapter may connect only to a loopback Browser Hub.")
    if not api_key:
        raise RuntimeError("BROWSER_HUB_API_KEY is required in the local environment.")
    return base_url, api_key


@mcp.tool()
async def inspect_page(url: str) -> dict:
    """Read the title and visible text of an allowlisted HTTPS page. This tool is read-only."""
    base_url, api_key = _local_api_config()
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
        response = await client.post(
            f"{base_url}/v1/playwright/inspect",
            json={"url": url},
            headers={"Authorization": f"Bearer {api_key}"},
        )
        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    # Local stdio transport only. Do not expose this process as a public HTTP server.
    mcp.run(transport="stdio")
