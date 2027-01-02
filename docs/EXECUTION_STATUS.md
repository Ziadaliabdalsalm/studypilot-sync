# StudyPilot-2027 Execution Status

Audit date: 2027-01-02
Repository: `Ziadaliabdalsalm/studypilot-sync`
Working branch: `test/hybrid-render-railway`
Current branch HEAD: `5bd9d84771ce15793357172dbd8e8ff742e90e9c` (documentation-only commit after the latest tested code HEAD).\nLatest tested code HEAD: `7e3d93867eb1f7f7dc0ccbd7a6059ffb924fc682`

## Executive status

**CI scaffold improved; not fully integrated; not production-ready; not merged.**

The current branch contains Agent Brain Phase A, Remote MCP / Browser Hub security work, synthetic integration tests, and CI workflows. Recent unit/security jobs passed. The latest Docker network-isolation job for the current HEAD is still running at the time of this audit. No claim of full end-to-end cloud connectivity is made.

## Branch and merge position

- `feature/remote-mcp` is the requested comparison base.
- `test/hybrid-render-railway` is 55 commits ahead of `feature/remote-mcp` and 0 behind.
- Repository default branch is `main`.
- `feature/remote-mcp` is itself 90 commits ahead of `main` and 0 behind.
- The working branch is 145 commits ahead of `main` and 0 behind.
- Existing open PRs:
  - PR #1: `feature/browser-hub` → `main`.
  - PR #2: `feature/remote-mcp` → `feature/browser-hub`.
- No PR has been created from `test/hybrid-render-railway`.
- No merge has been performed.

Because the feature branches are not yet integrated into `main`, the intended merge chain must be reviewed before opening a PR. Do not target `main` automatically.

## Latest verified CI evidence

### Agent Brain

- Run: [53279891686](https://github.com/Ziadaliabdalsalm/studypilot-sync/actions/runs/53279891686)
- Commit: `0646e864ac9f74d8e444f9513d3dc30a62e3bad6`
- Result: **54 passed**.
- Includes an Orchestrator test using a local synthetic HTTP MCP JSON-RPC server and Fake Provider.

### Browser Hub

- Run: [53279934357](https://github.com/Ziadaliabdalsalm/studypilot-sync/actions/runs/53279934357)
- Commit: `7e3d93867eb1f7f7dc0ccbd7a6059ffb924fc682`
- `security-tests`: **76 passed**, 1 warning.
- `docker-network-isolation`: in progress at audit time.
- The previous Browser Hub run [53279830389](https://github.com/Ziadaliabdalsalm/studypilot-sync/actions/runs/53279830389) completed its Docker checks successfully on the earlier commit `79fc0fea27438e653800e659b956cfd12ccf326e`; this does not replace the pending check on the latest HEAD.

## Changes made during this audit

1. Added `browser-hub/tests/test_auth0_http_integration.py`.
   - Uses an ephemeral RSA key and local synthetic JWKS HTTP server.
   - Exercises valid, expired, wrong-audience, missing-scope, and unavailable-JWKS cases.
   - Sends an authenticated Streamable HTTP MCP initialize, tools/list, and tools/call flow.
   - The tool call reaches a local synthetic Browser Hub HTTP server.
   - Verifies the service bearer header and checks that a service key is not exposed in an error string.
2. Added `agent-brain/tests/test_network_mcp_transport.py` coverage for the Orchestrator executing a planned tool call through a local HTTP JSON-RPC fake MCP gateway.
3. Fixed Browser Hub API-key parsing in `browser-hub/app/main.py` to require an explicit Bearer authorization scheme (case-insensitive), rather than accepting the raw secret as the entire Authorization header.
4. Added `browser-hub/tests/test_bearer_scheme.py` regression coverage for missing, malformed, non-Bearer, and wrong credentials.

All new tests use synthetic credentials and loopback endpoints.

## Important integration gaps

- The Auth0 integration test uses a local synthetic JWKS endpoint, not a real Auth0 tenant.
- The Remote MCP → Browser Hub HTTP call in the new integration test uses a synthetic Browser Hub server; it does not launch Playwright or traverse the real Egress Proxy.
- Agent Brain's HTTP test uses a Fake MCP server. The HTTP transport in `agent-brain/tests` is explicitly TEST_ONLY.
- `agent-brain/agent_brain/tools/gateway.py` currently defines the gateway protocol and FakeToolGateway; a production Streamable HTTP MCP client/gateway with bearer-token lifecycle is not implemented.
- Therefore the real Agent Brain → Remote MCP → Browser Hub → Egress Proxy path is not yet proven or implemented as a production-connected path.
- Groq Provider has contract tests only; no live provider request was made.
- Browser Use `POST /v1/agent/run` remains deliberately disabled with HTTP 501. The enabled browser capability remains read-only inspection.

## Infrastructure status and limits

The last recorded read-only infrastructure audit found:
- Railway's three services were staged, not deployed; accepting the staged patch would create services and trigger deployments.
- Render had no StudyPilot services/projects in the inspected workspace.
- Render and Railway do not share a private network by default; cross-provider traffic requires a separately designed and authenticated HTTPS route.

These infrastructure observations are carried forward from the previous audit and were not re-queried during this code-only pass. No deployments, staged-change acceptance, paid resource creation, DNS changes, secret changes, or provider configuration changes were performed during this audit.

## Remaining work before merge readiness

1. Complete the current HEAD's Docker network-isolation job and verify the full Browser Hub CI conclusion.
2. Implement or explicitly scope out a production Agent Brain MCP client/gateway using the actual Streamable HTTP protocol and a controlled access-token source.
3. Add a real local integration test using the actual Remote MCP ASGI application and actual Browser Hub auth route, while keeping external navigation synthetic and avoiding real student data.
4. Exercise Egress Proxy in an end-to-end local integration test with synthetic DNS/network fixtures.
5. Review retries and idempotency: do not automatically retry a tool call when the request may already have reached the server unless the operation is known to be safe.
6. Review task-level authorization, rate limits, output-size limits, observability, and secret redaction before exposing Agent Brain publicly.
7. Reconcile the hybrid Render/Railway topology, environment variable names, public ingress, TLS, and service authentication without creating or deploying resources.
8. Review all changes and existing open PR dependencies; decide whether the next PR targets `feature/remote-mcp` or another branch.
9. Run final CI on the exact reviewed HEAD and prepare a draft PR only after the integration gaps are resolved or clearly accepted.

## Actions and safety

- Work was confined to `test/hybrid-render-railway`.
- No changes were made to `feature/remote-mcp` or `main`.
- No PR was opened and no merge was performed.
- No real API credentials or student data were used.
- No cloud deployment, billing change, DNS change, or production secret change was performed.

## Recommendation

Keep the branch as a CI-passing integration scaffold for now. Do not call it fully integrated or ready for production merge until the production MCP client/gateway gap and the remaining full-path integration tests are resolved, and the latest Docker job is green.
