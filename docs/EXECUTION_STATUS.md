# StudyPilot-2027 Execution Status

Audit date: 2027-01-02
Repository: `Ziadaliabdalsalm/studypilot-sync`
Audited branch: `test/hybrid-render-railway`
Audited HEAD: `b07ee8744cf22aa1b6c9c06ed5ba0d675bb62e1b`

## Executive status

**Not deployed; not production-ready.** The repository's automated security and Docker-isolation workflow passed on the audited commit, but neither Railway nor Render currently has a live StudyPilot service deployment in the inspected workspaces.

## Verified facts

### GitHub

- Repository is public and the connected account has push/admin permissions.
- The audited branch exists and HEAD is `b07ee8744cf22aa1b6c9c06ed5ba0d675bb62e1b`.
- GitHub Actions run `53214973668` (Browser Hub CI, run 124) completed successfully on this HEAD.
- Both jobs passed: `security-tests` and `docker-network-isolation`.
- The workflow verifies the local Docker Compose topology, blocks direct egress from Browser Hub, checks proxy authentication and destination allowlisting, and checks the local MCP health/auth endpoints.
- The tests do not prove cross-provider connectivity or a live Auth0 tenant integration.

### Railway

- Project: `StudyPilot-2027`; environment: `production`.
- Pending patch `44ccfdac-5d6b-4f2b-ae2c-1d3cd8572665` remains STAGED with 24 changes.
- The three services are all `staged-create`; none has a deployment:
  - `egress-proxy`
  - `browser-hub`
  - `remote-mcp`
- All three staged services currently point to branch `feature/remote-mcp`, not the audited hybrid test branch.
- The staged configuration shows no environment variable names for any of the three services. Required runtime configuration is therefore not demonstrated as present.
- The staged patch is non-destructive, but accepting it would create services and trigger deployments. It was not accepted.

### Render

- The confirmed workspace contains no services and no projects in the latest read-only listing.
- No Render deployment or live cross-platform connection could be tested.

## Code and security review

- Browser Hub requires a bearer API key and restricts target URLs to HTTPS, port 443, exact host allowlisting, and public DNS results.
- The egress proxy requires Basic proxy authentication, supports CONNECT only to port 443, enforces exact host allowlisting, rejects non-global DNS results, and limits concurrent tunnels.
- Remote MCP validates Auth0 issuer/audience configuration and uses an RS256 JWKS-backed token verifier with required scope enforcement.
- The Browser Use Agent endpoint `POST /v1/agent/run` intentionally returns HTTP 501; only read-only Playwright inspection is currently enabled.
- Docker network isolation is tested locally in CI. This does not establish that Railway or Render has the same network topology.

## Blockers before any deployment

1. Decide and implement the intended hybrid placement: Remote MCP on Render, Browser Hub and Egress Proxy on Railway, or another explicitly approved design. The current staged Railway patch instead creates all three services on Railway.
2. Align service source branches with the reviewed commit before deployment.
3. Configure required secrets and runtime variables through the provider dashboards or an approved secret-management flow. Never place secret values in Git.
4. Establish a secured HTTPS route from Render Remote MCP to Railway Browser Hub if the hybrid design is retained. Railway private networking does not extend to Render.
5. Verify Auth0 tenant, API audience, callback/resource configuration, and real signed-token behavior before enabling remote access.
6. Perform deployment-level connectivity, authorization, DNS-rebinding/SSRF, rate-limit, and failure-mode tests after a separately approved deployment.
7. Keep Browser Use disabled until action auditing and isolation requirements are implemented and verified.

## Actions taken

- Read-only audit of GitHub branch, source files, tests, workflow results, Railway environment/service configurations, staged changes, and Render workspace.
- No Railway staged changes were accepted or modified.
- No Render resources were created.
- No deployments, billing changes, secret changes, DNS changes, merges, or deletions were performed.

## Next safe step

Resolve the deployment topology and required runtime variable names first. The present evidence is sufficient to retain the current code as a CI-passing scaffold, but not to deploy or claim production readiness.
