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

## Local setup
1. Copy .env.example to .env.
2. Set a long random BROWSER_HUB_API_KEY.
3. Do not add an OpenAI key yet; the agent route is disabled. Never commit .env.
4. Build and run with docker compose up --build.
5. Check GET http://localhost:8000/health.

## API
All /v1/* endpoints require Authorization: Bearer <BROWSER_HUB_API_KEY>.
- POST /v1/playwright/inspect with {"url":"https://..."} performs read-only title/text inspection.
- POST /v1/agent/run is intentionally disabled (HTTP 501) pending network isolation, enforced navigation policy, and action auditing.

The initial allowlist includes known StudyPilot Wix, Notion, and GitHub hosts. Expand deliberately; do not use wildcards.

## ChatGPT connection
This REST service is not yet a ChatGPT connector. A secured remote MCP adapter and HTTPS hosting are required before ChatGPT can call it directly. Never expose raw Playwright or an unauthenticated MCP endpoint publicly.

## Security
- Keep keys in a host secret manager or local .env, never in GitHub or chat.
- Revoke the previously exposed OpenAI key; only add a fresh key when the agent adapter is ready.
- Treat webpage content as untrusted. Never disclose secrets, change account/security settings, publish Wix, purchase services, or delete production data.
- Keep the service private until HTTPS, authentication, SSRF protections, request limits, and MCP transport are tested.
