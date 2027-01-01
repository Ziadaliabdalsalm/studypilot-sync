# StudyPilot Browser Hub

Private browser-automation service for StudyPilot 2027. The repository supports both a local stdio MCP adapter and an authenticated Streamable HTTP Remote MCP service. Neither mode is deployed or connected to ChatGPT yet.

## Current security controls
- Browser Hub REST API uses a bearer API key with constant-time comparison.
- Exact hostname allowlist (no implicit subdomain trust).
- HTTPS only, port 443 only, no URL credentials or IP-literal hosts.
- DNS resolution checked on the initial URL, every browser request (including redirect destinations and subresources), and the final URL. Any non-global DNS answer blocks the request.
- Browser requests are restricted to GET/HEAD and a bounded set of resource types; request count, navigation time, and extracted text are capped.
- Downloads and service workers are disabled; popups are closed.
- Docker runs read-only, without Linux capabilities, with no-new-privileges, PID/memory/CPU limits, and loopback-only host port bindings.
- A dedicated CONNECT egress proxy is the browser container's only network path; it enforces exact hostname allowlisting, port 443, authenticated proxy access, public-only DNS answers, and connects to a validated numeric IP to reduce DNS-rebinding risk.
- Browser Use agent endpoint remains disabled (HTTP 501).

## Network boundaries
The browser container is attached only to an internal Docker network and has no direct external route; the proxy is dual-homed and is the intended egress choke point. The Remote MCP service joins only the internal browser network and can call Browser Hub by its Docker service name. It does not join the proxy egress network. The proxy is not exposed. Railway private DNS compatibility is supported through exact service names (`browser-hub.railway.internal` and `egress-proxy.railway.internal`); this naming support does not itself prove network isolation.
This materially reduces SSRF and DNS-rebinding risk, but Docker host networking, proxy implementation, DNS infrastructure, and deployment configuration remain part of the security boundary. It is not a substitute for host-level firewall policy in a hostile multi-tenant environment. Do not deploy remotely until independent network-level tests verify that the browser container cannot reach the internet except through this proxy.

## Local REST service
1. Copy .env.example to .env.
2. Set long random values for BROWSER_HUB_API_KEY, EGRESS_PROXY_USER, and EGRESS_PROXY_PASSWORD.
3. Set REMOTE_MCP_BEARER_TOKEN to a separate random value of at least 32 characters. Never reuse the Browser Hub key.
4. Keep all published ports bound to loopback; do not add public port mappings.
5. Build and run the isolated services with docker compose up --build.
6. Check GET http://localhost:8000/health and GET http://localhost:3001/health.

## Local MCP adapter (stdio)
The adapter exposes one read-only tool, inspect_page, and forwards requests to the local REST service.
1. Install adapter dependencies: pip install -r requirements-mcp.txt.
2. Set BROWSER_HUB_URL=http://127.0.0.1:8000 and BROWSER_HUB_API_KEY in the MCP host's local environment.
3. Set MCP_TRANSPORT=stdio.
4. Start it with: python mcp_server.py.
5. Configure an MCP host that supports local stdio servers to launch this command.

## Remote MCP (Streamable HTTP)
The same inspect_page tool can be served remotely over the standard Streamable HTTP transport at /mcp.
1. Set MCP_TRANSPORT=streamable-http.
2. Set REMOTE_MCP_BEARER_TOKEN to a unique random secret (minimum 32 characters).
3. Set MCP_ALLOWED_HOSTS to the exact hostname(s) that the public reverse proxy will send in the Host header. Wildcards are rejected. For local Compose testing, the example permits localhost and 127.0.0.1.
4. For Docker Compose, the remote-mcp service uses `http://browser-hub:8000`. For Railway, set `BROWSER_HUB_URL=http://browser-hub.railway.internal:8000` on remote-mcp and `EGRESS_PROXY_URL=http://egress-proxy.railway.internal:3128` on browser-hub.
5. The /mcp endpoint requires exactly one Authorization: Bearer header and compares it in constant time. /health is public and returns no secrets. The MCP SDK validates Host and Origin headers with DNS-rebinding protection enabled.
6. For a real remote deployment, terminate TLS at a hardened HTTPS ingress/reverse proxy and expose only that ingress publicly. Keep Browser Hub and egress-proxy private. Do not publish port 3001 directly to the public internet.

The current Compose mapping for port 3001 is loopback-only for local testing; it is not a public HTTPS endpoint. A public hostname, TLS ingress, persistent hosting, external monitoring, and independent network-level tests are still required before connecting ChatGPT. Free hosting may sleep or have resource limits; this code does not make a free service 24/7.

## REST API
All /v1/* endpoints require Authorization: Bearer <BROWSER_HUB_API_KEY>.
- POST /v1/playwright/inspect with {"url":"https://..."} performs read-only title/text inspection.
- POST /v1/agent/run is intentionally disabled (HTTP 501).

## Secrets and operations
- Keep keys in a host secret manager or local .env, never in GitHub or chat.
- The previously exposed OpenAI key should be revoked; do not reuse it.
- Treat webpage content as untrusted. Never disclose secrets, change account/security settings, publish Wix, purchase services, or delete production data.
- No persistent browser sessions, public HTTPS deployment, ChatGPT connection, or end-to-end remote connection test exists yet.
