from __future__ import annotations

import asyncio
import hmac
import os
import socket
from ipaddress import ip_address
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from playwright.async_api import async_playwright

app = FastAPI(title="StudyPilot Browser Hub", version="0.1.0")
RUN_LIMIT = asyncio.Semaphore(1)


def allowed_hosts() -> set[str]:
    raw = os.getenv(
        "ALLOWED_HOSTS",
        "developement2025-studypilot-1.editor.wix.com,manage.wix.com,notion.so,www.notion.so,api.notion.com,github.com,www.github.com",
    )
    return {host.strip().lower() for host in raw.split(",") if host.strip()}


def host_is_allowed(host: str) -> bool:
    host = host.lower().rstrip(".")
    return any(host == item or host.endswith("." + item) for item in allowed_hosts())


def validate_target(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Only HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Credentials in URLs are not allowed.")
    host = parsed.hostname.lower().rstrip(".")
    if not host_is_allowed(host):
        raise HTTPException(status_code=403, detail="Hostname is not on the StudyPilot allowlist.")
    try:
        for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
            addr = ip_address(info[4][0])
            if not addr.is_global:
                raise HTTPException(status_code=403, detail="Private and local network targets are blocked.")
    except socket.gaierror:
        raise HTTPException(status_code=400, detail="Hostname could not be resolved.")
    return url


async def require_api_key(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("BROWSER_HUB_API_KEY", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Browser Hub API key is not configured.")
    supplied = authorization.removeprefix("Bearer ").strip() if authorization else ""
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid bearer token.")


class InspectRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2048)


class AgentRequest(BaseModel):
    task: str = Field(min_length=8, max_length=4000)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "playwright_inspection": True,
        "browser_use_agent": "disabled_pending_isolation",
        "persistent_browser_profiles": False,
    }


@app.post("/v1/playwright/inspect", dependencies=[Depends(require_api_key)])
async def playwright_inspect(body: InspectRequest):
    target = validate_target(body.url)
    async with RUN_LIMIT:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            page = await context.new_page()

            async def guard_route(route):
                request_url = route.request.url
                request_host = urlparse(request_url).hostname or ""
                if request_url.startswith(("data:", "blob:")) or host_is_allowed(request_host):
                    await route.continue_()
                else:
                    await route.abort()

            await page.route("**/*", guard_route)
            try:
                response = await page.goto(target, wait_until="domcontentloaded", timeout=45000)
                title = await page.title()
                text = (await page.locator("body").inner_text(timeout=10000))[:12000]
                return {
                    "ok": True,
                    "http_status": response.status if response else None,
                    "final_url": page.url,
                    "title": title,
                    "text": text,
                }
            finally:
                await context.close()
                await browser.close()


@app.post("/v1/agent/run", dependencies=[Depends(require_api_key)])
async def browser_use_run(body: AgentRequest):
    # Deliberately disabled until the agent runs in a network-isolated browser
    # with enforced navigation allowlists, bounded execution, and audited actions.
    raise HTTPException(
        status_code=501,
        detail="Browser Use adapter is scaffolded but disabled until network isolation and action auditing are implemented.",
    )
