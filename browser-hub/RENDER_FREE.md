# Render Free single-service profile

This profile is a deployment scaffold only. It does not create a Render service or deploy anything.

## Process layout

One Render web service runs three local processes in the same container:

- Remote MCP binds to Render's `PORT` and is the only public HTTP listener.
- Browser Hub binds to `127.0.0.1:8000`.
- The authenticated CONNECT egress proxy listens on local port `3128`.

The Browser Hub sends Chromium through `http://127.0.0.1:3128`. The MCP adapter calls Browser Hub through loopback and uses a separate `BROWSER_HUB_API_KEY`. The public Remote MCP server continues to use Auth0 OAuth/JWT validation; the existing SDK integration is an OAuth resource-server flow, not a proven static-key flow. This deliberately avoids weakening external authentication while retaining a private service key.

## Required Render environment variables

Set these as secret environment values in Render; never commit real values:

- `BROWSER_HUB_API_KEY`: long random value, used only by MCP to call Browser Hub.
- `EGRESS_PROXY_USER` and `EGRESS_PROXY_PASSWORD`: unique proxy credentials.
- `AUTH0_DOMAIN`: bare Auth0 tenant hostname.
- `AUTH0_AUDIENCE`: exact public HTTPS resource URL ending in `/mcp`.
- `MCP_ALLOWED_HOSTS`: exact public hostname used by the MCP resource URL.

`ALLOWED_HOSTS` is configured in render.yaml with the repository's current exact hostname allowlist. Change it only after reviewing the sites StudyPilot is intended to read.

## Important limitations before any deployment

1. Browser Use 1.x is not enabled. Its documented execution model runs model-generated Python in a persistent REPL. The current app has no OS-level sandbox, restricted filesystem, or secret isolation for that runtime. Enabling it inside the same container as Auth0 configuration and proxy credentials would expose secrets and host resources to model-generated code. The endpoint therefore remains HTTP 501 until a separate hardened execution boundary is designed and tested.
2. The single-container design routes Playwright through the authenticated proxy, but a Render container does not provide the same per-service Docker network isolation as the existing Compose topology. Application-level routing is not proof that a compromised process cannot open direct outbound connections. Do not treat this scaffold as independently network-isolated.
3. Render Free has a small memory budget. Chromium plus FastAPI, MCP, and the proxy may exceed it. A successful image build does not prove the service fits in memory or remains stable.
4. Render Free services can sleep and restart. This is not a 24/7 availability guarantee.
5. No service has been created, no environment secrets have been entered, and no deployment has been performed.

## Local checks

From `browser-hub/`:

```bash
python -m compileall -q app mcp_server.py egress_proxy.py start_render.py
pip install -r requirements-dev.txt
pytest -q
```

A real container build and a deployment-level egress/memory test are still required before deployment approval.
