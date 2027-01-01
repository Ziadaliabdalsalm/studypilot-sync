import time

from mcp.server.auth.provider import AccessToken
from starlette.testclient import TestClient

import mcp_server


class StubVerifier:
    async def verify_token(self, token):
        if token == "no-scope":
            scopes = []
        elif token == "valid":
            scopes = ["browser:inspect"]
        else:
            return None
        return AccessToken(
            token=token,
            client_id="test-client",
            scopes=scopes,
            expires_at=int(time.time()) + 300,
            resource="https://mcp.example.test/mcp",
            subject="auth0|test-user",
        )


def test_native_mcp_http_auth_enforces_bearer_and_required_scope(monkeypatch):
    monkeypatch.setenv("AUTH0_DOMAIN", "ci-tenant.auth0.com")
    monkeypatch.setenv("AUTH0_AUDIENCE", "https://mcp.example.test/mcp")
    monkeypatch.setenv("MCP_ALLOWED_HOSTS", "mcp.example.test")
    monkeypatch.setattr(
        mcp_server,
        "Auth0JWTVerifier",
        lambda domain, audience: StubVerifier(),
    )
    app = mcp_server.build_remote_app()

    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "auth-test", "version": "1.0.0"},
        },
    }
    with TestClient(app, base_url="https://mcp.example.test") as client:
        missing = client.post("/mcp", json=initialize)
        assert missing.status_code == 401

        insufficient = client.post(
            "/mcp",
            json=initialize,
            headers={"Authorization": "Bearer no-scope"},
        )
        assert insufficient.status_code == 403

        accepted = client.post(
            "/mcp",
            json=initialize,
            headers={
                "Authorization": "Bearer valid",
                "Accept": "application/json, text/event-stream",
            },
        )
        assert accepted.status_code == 200
