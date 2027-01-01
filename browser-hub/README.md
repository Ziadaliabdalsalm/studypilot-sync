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
- A dedicated CONNECT egress proxy is the browser container's only network path; it enforces exact hostname allowlisting, port 443, authenticated proxy access, public-only DNS answers, and connects to a validated numeric IP to reduce DNS-rebinding risk.\n- Browser Use agent endpoint remains disabled (HTTP 501).

## Important remaining security boundary
The browser container is attached only to an internal Docker network and has no direct external route; the proxy is dual-homed and is the intended egress choke point. The proxy validates every CONNECT request, rejects a DNS answer if any IPv4/IPv6 address is non-global, and connects to one of the validated numeric addresses (DNS pinning). This materially reduces SSRF and DNS-rebinding risk, but Docker host networking, proxy implementation, DNS infrastructure, and deployment configuration remain part of the security boundary. It is not a substitute for host-level firewall policy in a hostile multi-tenant environment. Keep the proxy unexposed, use unique credentials, and do not deploy remotely until independent network-level tests verify that the browser container cannot reach the internet except through this proxy.

## Local REST service
1. Copy .env.example to .env.
2. Set long random values for BROWSER_HUB_API_KEY, EGRESS_PROXY_USER, and EGRESS_PROXY_PASSWORD.
3. Keep the service bound to loopback; do not add public port mappings.
4. Build and run both isolated services with docker compose up --build. The browser container must not be given any additional network.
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
