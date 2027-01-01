# Browser Hub and Remote MCP validation

The GitHub Actions workflow validates:
- Browser Hub security unit tests.
- Remote MCP bearer-token and host-allowlist unit tests.
- Docker network topology: Browser Hub and Remote MCP must attach only to the internal network; the egress proxy must be dual-homed.
- Direct egress from Browser Hub must remain blocked.
- Egress proxy authentication and exact destination allowlisting.
- Browser Hub and Remote MCP health endpoints.
- Remote MCP must reject unauthenticated calls and accept an authenticated Streamable HTTP initialize handshake.

Local validation commands:

```bash
cd browser-hub
pip install -r requirements-dev.txt
pytest -q
docker compose config
```

For local integration validation, copy .env.example to .env and generate separate random values for all three secrets: BROWSER_HUB_API_KEY, EGRESS_PROXY_PASSWORD, and REMOTE_MCP_BEARER_TOKEN. Never commit .env.

A green workflow is required before this scaffold is considered test-validated. Passing CI is not a substitute for independent deployment-level network testing. Browser Use remains intentionally disabled.
