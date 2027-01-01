# StudyPilot Browser Hub

Private browser-inspection service and Remote MCP adapter for StudyPilot 2027.

## Current functionality

- `POST /v1/playwright/inspect` performs read-only page inspection (title and visible text).
- Browser Hub REST endpoints under `/v1/*` require `Authorization: Bearer <BROWSER_HUB_API_KEY>`.
- URLs must use HTTPS, port 443, and an exact hostname in `ALLOWED_HOSTS`; URL credentials and IP-literal targets are rejected.
- DNS answers are checked for non-global addresses. Browser requests, redirects, subresources, and the final URL are validated.
- Browser requests are restricted to GET/HEAD and an allowlisted set of resource types; request count, navigation time, and extracted text are bounded.
- Playwright uses the authenticated CONNECT egress proxy. The proxy enforces its own exact destination allowlist, port 443, public-only DNS, and connects to a validated numeric IP.
- Downloads and service workers are disabled; popups are closed.
- The Browser Use agent endpoint `POST /v1/agent/run` is intentionally disabled (HTTP 501) until stronger isolation and action auditing are implemented.

## Remote MCP authentication

Remote MCP uses Auth0 JWT verification, not a shared static MCP bearer token.

Required configuration:
- `MCP_TRANSPORT=streamable-http`
- `AUTH0_DOMAIN`: bare Auth0 tenant hostname, without scheme or path.
- `AUTH0_AUDIENCE`: exact HTTPS MCP resource URL ending in `/mcp`; it must match the Auth0 API identifier.
- `MCP_ALLOWED_HOSTS`: exact public MCP hostname(s), without scheme, port, path, or wildcard.
- Auth0 access tokens must include the required `browser:inspect` scope.
- `BROWSER_HUB_API_KEY`: separate service-to-service key used by Remote MCP when calling Browser Hub. Do not reuse the Auth0 client secret or proxy credentials.

The MCP endpoint is `/mcp`. `/health` is public and returns health status only. OAuth Protected Resource Metadata is exposed at the standard well-known paths.

## Service networking

### Local Docker Compose

The Compose topology places Browser Hub and Remote MCP on an internal Docker network. The egress proxy is dual-homed to that internal network and a separate egress network. Browser Hub has no direct external route in this local topology; its browser traffic must pass through the proxy.

The GitHub Actions workflow tests this Docker topology, direct-egress blocking, proxy authentication, destination allowlisting, service health, and unauthenticated MCP rejection.

### Railway and Render

Railway private DNS names provide service-to-service addressing; they do not by themselves prove that a container has no direct internet egress. The Docker Compose isolation test is not proof of equivalent network-level isolation on a cloud host.

For a Render Remote MCP service calling a Railway Browser Hub service, the current adapter accepts an HTTPS Browser Hub origin only when:
- `BROWSER_HUB_URL` is an HTTPS origin on port 443, without a path or credentials.
- Its exact hostname is included in `BROWSER_HUB_ALLOWED_HOSTS`.
- `BROWSER_HUB_API_KEY` is configured and sent on every service request.

This HTTPS allowlist and API key are application-layer controls; they do not make a public Browser Hub endpoint private. Before exposing Browser Hub publicly, add suitable ingress restrictions, rate limiting, monitoring, and stronger service authentication (such as mTLS or signed short-lived requests where supported). Keep Egress Proxy private and never publish its port.

## Local setup

1. Copy `.env.example` to `.env`.
2. Generate separate strong random values for `BROWSER_HUB_API_KEY`, `EGRESS_PROXY_USER`, and `EGRESS_PROXY_PASSWORD`.
3. Keep `.env` out of Git.
4. Run `docker compose up --build` from this directory.
5. Check `GET http://127.0.0.1:8000/health` and `GET http://127.0.0.1:3001/health`.

For the local stdio adapter, use `MCP_TRANSPORT=stdio` and `BROWSER_HUB_URL=http://127.0.0.1:8000`.

For a same-platform Railway deployment, configure the Remote MCP service to use the Railway private Browser Hub address and the Browser Hub service to use the Railway private Egress Proxy address. Do not assume that private DNS alone provides network isolation.

## Deployment status and limitations

A green GitHub Actions run proves the tested Docker/CI behavior only. It does not prove live Render↔Railway connectivity, cloud network isolation, real Auth0 tenant configuration, free-tier capacity, or 24/7 availability.

No cloud deployment should be considered complete until those items are independently verified. Free services may sleep and may impose resource or usage limits. Browser Use remains disabled; only the read-only Playwright inspection path is enabled.
