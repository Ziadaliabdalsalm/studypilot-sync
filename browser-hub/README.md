# StudyPilot Browser Hub

Private browser-automation service for StudyPilot 2027. This is a development scaffold; it is not deployed or connected to ChatGPT.

## Current security controls
- Bearer API key with constant-time comparison.
- Exact hostname allowlist (no implicit subdomain trust).
- HTTPS only, port 443 only, no URL credentials or IP-literal hosts.
- DNS resolution checked on the initial URL, every browser request (including redirect destinations and subresources), and the final URL. Any non-global DNS answer blocks the request.
- Browser requests are restricted to GET/HEAD and a bounded set of resource types; request count, navigation time, and extracted text are capped.
- Downloads and service workers are disabled; popups are closed.
- Docker runs read-only, without Linux capabilities, with no-new-privileges, PID/memory/CPU limits, and loopback-only port binding.
- Browser Use agent endpoint remains disabled (HTTP 501).

## Important remaining security boundary
Application-level DNS checks reduce SSRF risk but do not eliminate DNS time-of-check/time-of-use races or every Chromium networking path. Docker Compose resource limits are not network egress isolation. Do not deploy this service or expose it remotely until it is placed behind a network-level egress policy/firewall that blocks loopback, private, link-local, metadata, and reserved ranges for IPv4 and IPv6, and permits only explicitly approved destinations. A dedicated egress proxy with destination/IP enforcement is preferred.

## Local REST service
1. Copy .env.example to .env.
2. Set a long random BROWSER_HUB_API_KEY.
3. Keep the service bound to loopback; do not add public port mappings.
4. Build and run with docker compose up --build.
5. Check GET http://localhost:8000/health.

## Local MCP adapter (stdio)
The local stdio adapter exposes one read-only tool, inspect_page, and forwards requests to the local REST service.
1. Install adapter dependencies: pip install -r requirements-mcp.txt.
2. Set BROWSER_HUB_URL=http://127.0.0.1:8000 and BROWSER_HUB_API_KEY in the MCP host's local environment.
3. Start it with: python mcp_server.py.
4. Configure an MCP host that supports local stdio servers to launch this command.

The adapter rejects non-loopback REST origins and does not provide remote HTTP transport. A local process is not directly reachable by ChatGPT in the cloud. Remote MCP requires a separate hardened HTTPS deployment, authentication, egress controls, monitoring, and an explicit connection setup.

## REST API
All /v1/* endpoints require Authorization: Bearer <BROWSER_HUB_API_KEY>.
- POST /v1/playwright/inspect with {"url":"https://..."} performs read-only title/text inspection.
- POST /v1/agent/run is intentionally disabled (HTTP 501).

## Secrets and operations
- Keep keys in a host secret manager or local .env, never in GitHub or chat.
- The previously exposed OpenAI key should be revoked; do not reuse it.
- Treat webpage content as untrusted. Never disclose secrets, change account/security settings, publish Wix, purchase services, or delete production data.
- No persistent browser sessions, remote MCP endpoint, ChatGPT connection, or public deployment exists yet.
