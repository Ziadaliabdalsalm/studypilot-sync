# StudyPilot Browser Hub

Private browser-automation service for StudyPilot 2027. Initial scaffold only; it is not deployed or connected to ChatGPT yet.

## Providers
- Playwright: deterministic scripted browser checks; no model key needed.
- Browser Use: planned AI-guided browser adapter. The API route is deliberately disabled until network isolation and action auditing are implemented.
- TinyFish remains a separate optional provider. This service does not consume TinyFish credits.

## Current scope
- Authenticated REST API using BROWSER_HUB_API_KEY.
- HTTPS-only URL validation and explicit hostname allowlist.
- Playwright read-only page inspection.
- Browser Use dependency included, but the agent endpoint returns HTTP 501 until secure isolation is implemented.
- Temporary browser contexts only; no saved login cookies.
- No public deployment, purchases, or Wix publishing.

## Local REST service
1. Copy .env.example to .env.
2. Set a long random BROWSER_HUB_API_KEY.
3. Do not add an OpenAI key; the agent route is disabled.
4. Build and run with docker compose up --build.
5. Check GET http://localhost:8000/health.

## Local MCP adapter (stdio)
The repository includes a local stdio MCP adapter in mcp_server.py. It exposes one read-only tool, inspect_page, and forwards requests to the local REST service.
1. Install the adapter dependencies: pip install -r requirements-mcp.txt.
2. Set BROWSER_HUB_URL=http://127.0.0.1:8000 and BROWSER_HUB_API_KEY in the MCP host's local environment.
3. Start it with: python mcp_server.py.
4. Configure an MCP host that supports local stdio servers to launch this command.

The adapter deliberately rejects non-loopback REST origins and does not provide remote HTTP transport. ChatGPT cannot call a process on your computer merely because it is running locally. A secured remote MCP deployment with HTTPS, authentication, SSRF/network isolation, and operational monitoring is a separate later step.

## REST API
All /v1/* endpoints require Authorization: Bearer <BROWSER_HUB_API_KEY>.
- POST /v1/playwright/inspect with {"url":"https://..."} performs read-only title/text inspection.
- POST /v1/agent/run is intentionally disabled (HTTP 501) pending network isolation, enforced navigation policy, and action auditing.

The initial allowlist includes known StudyPilot Wix, Notion, and GitHub hosts. Expand deliberately; do not use wildcards.

## Security and limitations
- Keep keys in a host secret manager or local .env, never in GitHub or chat.
- Revoke the previously exposed OpenAI key; only add a fresh key if a later AI-agent feature actually requires it.
- Treat webpage content as untrusted. Never disclose secrets, change account/security settings, publish Wix, purchase services, or delete production data.
- Current hostname checks do not yet provide complete DNS-rebinding/redirect/subresource protection. Keep the service bound to loopback and do not deploy publicly until network-level egress isolation and redirect-safe SSRF protections are implemented.
- No persistent browser sessions, remote MCP endpoint, ChatGPT connection, or public deployment exists yet.
