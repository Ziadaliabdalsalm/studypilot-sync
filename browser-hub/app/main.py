from __future__ import annotations

import asyncio
import hmac
import os
import socket
from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from playwright.async_api import async_playwright

app = FastAPI(title="StudyPilot Browser Hub", version="0.3.0")
RUN_LIMIT = asyncio.Semaphore(1)
MAX_REQUESTS_PER_PAGE = 80
MAX_TEXT_CHARS = 8000
ALLOWED_RESOURCE_TYPES = {
    "document", "stylesheet", "image", "media", "font", "script", "xhr", "fetch"
}
SAFE_METHODS = {"GET", "HEAD"}


def allowed_hosts() -> set[str]:
    raw = os.getenv(
        "ALLOWED_HOSTS",
        "developement2025-studypilot-1.editor.wix.com,manage.wix.com,notion.so,www.notion.so,api.notion.com,github.com,www.github.com",
    )
    return {host.strip().lower().rstrip(".") for host in raw.split(",") if host.strip()}


def host_is_allowed(host: str) -> bool:
    # Exact-match only: no implicit subdomain trust.
    return host.lower().rstrip(".") in allowed_hosts()


def egress_proxy_url() -> str:
    """Accept only the loopback proxy used by the single-container Render profile,
    or the exact private service names used by the existing multi-container profile.
    """
    raw = os.getenv("EGRESS_PROXY_URL", "http://egress-proxy:3128").rstrip("/")
    try:
        parsed = urlsplit(raw)
        host = (parsed.hostname or "").lower().rstrip(".")
        port = parsed.port or 80
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Egress proxy URL is invalid.") from exc

    allowed_proxy_hosts = {
        "egress-proxy",
        "egress-proxy.railway.internal",
        "127.0.0.1",
        "::1",
        "localhost",
    }
    if (
        parsed.scheme != "http"
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or port != 3128
        or host not in allowed_proxy_hosts
    ):
        raise HTTPException(
            status_code=503,
            detail="Egress proxy must use an approved local or private service address.",
        )
    return raw


def _validate_https_url(url: str) -> tuple[str, str]:
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        raise HTTPException(status_code=400, detail="Malformed URL.")
    if parsed.scheme.lower() != "https" or not host:
        raise HTTPException(status_code=400, detail="Only HTTPS URLs are allowed.")
    if parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Credentials in URLs are not allowed.")
    if port not in (None, 443):
        raise HTTPException(status_code=403, detail="Only HTTPS port 443 is allowed.")
    host = host.encode("idna").decode("ascii").lower().rstrip(".")
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        raise HTTPException(status_code=403, detail="IP-literal targets are blocked.")
    if not host_is_allowed(host):
        raise HTTPException(status_code=403, detail="Hostname is not on the exact StudyPilot allowlist.")
    return host, url


def validate_target(url: str) -> str:
    host, normalized_url = _validate_https_url(url)
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise HTTPException(status_code=400, detail="Hostname could not be resolved.")
    if not records:
        raise HTTPException(status_code=400, detail="Hostname returned no addresses.")
    # Reject the entire answer if ANY address is non-global (mixed public/private DNS).
    for info in records:
        try:
            addr = ip_address(info[4][0].split("%", 1)[0])
        except ValueError:
            raise HTTPException(status_code=403, detail="DNS returned an invalid address.")
        if not addr.is_global:
            raise HTTPException(status_code=403, detail="Private, reserved, and local network targets are blocked.")
    return normalized_url


async def validate_request_url(url: str) -> str:
    # Resolve on every browser request, including redirect destinations and subresources.
    return await asyncio.to_thread(validate_target, url)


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
        # Browser Use 1.x runs model-generated Python in a persistent REPL.
        # It stays disabled until a separately hardened sandbox is available.
        "browser_use_agent": "disabled_pending_sandbox",
        "persistent_browser_profiles": False,
    }


@app.post("/v1/playwright/inspect", dependencies=[Depends(require_api_key)])
async def playwright_inspect(body: InspectRequest):
    target = await validate_request_url(body.url)
    async with RUN_LIMIT:
        async with async_playwright() as p:
            proxy_user = os.getenv("EGRESS_PROXY_USER", "")
            proxy_password = os.getenv("EGRESS_PROXY_PASSWORD", "")
            if not proxy_user or not proxy_password:
                raise HTTPException(status_code=503, detail="Egress proxy credentials are not configured.")
            browser = await p.chromium.launch(
                headless=True,
                proxy={
                    "server": egress_proxy_url(),
                    "username": proxy_user,
                    "password": proxy_password,
                },
            )
            context = await browser.new_context(
                accept_downloads=False,
                service_workers="block",
                java_script_enabled=True,
            )
            page = await context.new_page()
            request_count = 0

            async def guard_route(route):
                nonlocal request_count
                request = route.request
                request_count += 1
                if request_count > MAX_REQUESTS_PER_PAGE:
                    await route.abort("blockedbyclient")
                    return
                if request.method.upper() not in SAFE_METHODS:
                    await route.abort("blockedbyclient")
                    return
                if request.resource_type not in ALLOWED_RESOURCE_TYPES:
                    await route.abort("blockedbyclient")
                    return
                try:
                    await validate_request_url(request.url)
                except (HTTPException, ValueError):
                    await route.abort("blockedbyclient")
                    return
                await route.continue_()

            await page.route("**/*", guard_route)
            page.on("popup", lambda popup: asyncio.create_task(popup.close()))
            try:
                response = await page.goto(target, wait_until="domcontentloaded", timeout=30000)
                final_url = await validate_request_url(page.url)
                title = await page.title()
                text = (await page.locator("body").inner_text(timeout=8000))[:MAX_TEXT_CHARS]
                return {
                    "ok": True,
                    "http_status": response.status if response else None,
                    "final_url": final_url,
                    "title": title,
                    "text": text,
                    "requests_checked": request_count,
                }
            finally:
                await context.close()
                await browser.close()


@app.post("/v1/agent/run", dependencies=[Depends(require_api_key)])
async def browser_use_run(body: AgentRequest):
    # Browser Use 1.x can execute model-generated Python in a persistent REPL.
    # Do not expose this endpoint until that runtime has an OS-level sandbox,
    # restricted filesystem, secret isolation, and independently tested egress.
    raise HTTPException(
        status_code=501,
        detail="Browser Use is not enabled: a hardened execution sandbox is required.",
    )
