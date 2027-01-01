# Auth0 setup for StudyPilot Remote MCP

This document describes the Auth0 tenant configuration required by
`mcp_server.py`. It contains no credentials. Do not commit tenant secrets,
access tokens, or client secrets to this repository.

## Current implementation

- Remote transport: Streamable HTTP at `/mcp`.
- Authorization server: Auth0.
- Resource identifier / audience: the exact public MCP URL, ending in `/mcp`.
- Required tool scope: `browser:inspect`.
- Client authentication: the MCP client uses its own supported public-client
  registration flow; the MCP server does not need an Auth0 client secret just
  to validate incoming access tokens.
- Browser Hub remains private and continues to use its separate
  `BROWSER_HUB_API_KEY`.

## Required environment variables

Set these only in the Remote MCP service's secret/environment settings after
the public service hostname has been assigned:

| Variable | Required value |
| --- | --- |
| `MCP_TRANSPORT` | `streamable-http` |
| `MCP_HOST` | `0.0.0.0` |
| `MCP_PORT` | `3001` |
| `AUTH0_DOMAIN` | Auth0 tenant hostname only, without scheme or path |
| `AUTH0_AUDIENCE` | Exact public MCP URL, e.g. `https://<public-host>/mcp` |
| `MCP_ALLOWED_HOSTS` | Exact public hostname only, e.g. `<public-host>` |
| `BROWSER_HUB_URL` | Existing private Browser Hub URL |
| `BROWSER_HUB_API_KEY` | Existing internal secret shared with Browser Hub |

The example hostname above is a placeholder, not a configured address. The
public hostname must be known before setting the audience.

## Auth0 tenant configuration checklist

1. Create an Auth0 API whose Identifier is exactly the value of
   `AUTH0_AUDIENCE`.
2. Register the API permission `browser:inspect`.
3. Enable the Resource Parameter Compatibility Profile.
4. Enable Include Issuer in Authorization Responses.
5. Ensure access tokens for the API are signed JWTs and the tenant issuer
   matches `AUTH0_DOMAIN`.
6. Configure the applicable third-party client registration / CIMD flow for
   the MCP client. The client must use Authorization Code with PKCE S256 and
   public-client authentication (`none`) where supported.
7. Ensure the client grant permits `browser:inspect`; merely adding the
   permission to the API does not guarantee it will appear in the token.
8. Assign the permission to the intended user/role and confirm the issued
   access token contains `browser:inspect` in its `scope` claim.

Auth0's current Python MCP SDK documentation describes scope checks against
the token's `scope` claim, not only the RBAC `permissions` claim. A missing
scope causes the tool call to fail before its implementation runs.

## Public resource metadata

The Auth0 middleware publishes Protected Resource Metadata. Verify both:

- `/.well-known/oauth-protected-resource`
- `/.well-known/oauth-protected-resource/mcp`

The metadata's `resource` value must exactly equal `AUTH0_AUDIENCE`, and its
authorization server must identify the configured Auth0 tenant.

## Important release and rollout notes

- The pinned `auth0-ai-mcp==1.0.0b0` package is a pre-release. It is pinned
  intentionally for reproducibility, but it must pass isolated compatibility
  and security tests before production use.
- The code has not been deployed. No Auth0 tenant settings have been changed.
- Do not remove the old Railway bearer-token variable until the OAuth build
  has passed tests and a separately approved rollout.
- Do not expose Browser Hub or Egress Proxy publicly.
- Do not enable deployment or paid resources as part of this configuration
  checklist.
