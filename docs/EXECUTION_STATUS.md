# StudyPilot-2027 Execution Status

Audit date: 2027-01-02
Repository: `Ziadaliabdalsalm/studypilot-sync`
Working branch: `test/hybrid-render-railway`
Latest verified Agent Brain source/test HEAD: `83ceee752affff4e06a60604132398c3d09964e9`. Subsequent commits update documentation only.

## Executive status

**Agent Brain now has an official-SDK Streamable HTTP MCP client adapter with synthetic loopback integration coverage. The project is still not fully end-to-end integrated, not production-ready, and not merged.**

The latest Agent Brain CI run completed successfully on the exact branch HEAD above:
- Run: [53280686877](https://github.com/Ziadaliabdalsalm/studypilot-sync/actions/runs/53280686877)
- Result: **62 passed** in 4.43 seconds.
- Python: 3.12.
- Dependencies installed successfully, including `mcp==2.3.0` and `httpx2==2.18.4`.

## Changes in this execution pass

1. Added `agent-brain/agent_brain/tools/mcp_gateway.py`.
   - Uses the official MCP Python SDK `ClientSession` and Streamable HTTP transport.
   - Preserves the current synchronous `ToolGateway` interface.
   - Uses an injected token supplier; obtains a token for each operation and does not cache or log it.
   - Requires HTTPS for non-loopback endpoints; plain HTTP is restricted to loopback.
   - Applies operation timeouts and a 1 MiB transport event limit.
   - Enforces the existing 12,000-character tool-result limit.
   - Does not automatically retry tool calls.
   - Rejects direct invocation from an active async event loop; async web applications must run the synchronous Orchestrator in a worker thread.
2. Added `mcp==2.3.0` and `httpx2>=2.5,<3.0` to Agent Brain runtime requirements.
3. Added `agent-brain/tests/test_mcp_gateway.py`.
   - Starts a synthetic MCP SDK server on loopback.
   - Exercises official Streamable HTTP initialize, tools/list, and tools/call.
   - Verifies bearer header forwarding and that the token supplier is invoked for each operation.
   - Covers endpoint validation, missing token behavior, timeout validation, and async event-loop misuse.
4. Updated Agent Brain documentation to describe the adapter and its limits.

## What the new tests prove — and do not prove

The new integration test uses the official MCP SDK client and server over local HTTP. It proves protocol compatibility for this synthetic setup and verifies that the supplied bearer header is forwarded.

It does **not** prove:
- JWT signature, issuer, audience, or scope validation against the real Auth0 tenant.
- Token acquisition, refresh, rotation, or expiry handling. Those remain the responsibility of the host application/token supplier and are not implemented here.
- A live Agent Brain → deployed Remote MCP → Browser Hub → Playwright → Egress Proxy request.
- Cross-provider connectivity between Render and Railway.
- Any live Groq request or provider account eligibility.

The legacy JSON-RPC transport and fake MCP fixtures under `agent-brain/tests` remain TEST_ONLY. They are not the production gateway.

## Existing Browser Hub evidence

The latest previously recorded Browser Hub CI evidence is:
- Run: [53279934357](https://github.com/Ziadaliabdalsalm/studypilot-sync/actions/runs/53279934357)
- Commit: `7e3d93867eb1f7f7dc0ccbd7a6059ffb924fc682`
- `security-tests`: 76 passed, 1 warning.
- `docker-network-isolation`: success.

This Browser Hub run is not a live cloud connectivity test. No Browser Hub source change was made during the Agent Brain gateway implementation pass; nevertheless, the Browser Hub workflow was not rerun on the latest overall branch HEAD.

## Branch and merge position

Latest GitHub comparisons, measured at source/test HEAD `83ceee752affff4e06a60604132398c3d09964e9`:
- `test/hybrid-render-railway` was **71 commits ahead** and 0 behind `feature/remote-mcp`.
- `test/hybrid-render-railway` was **161 commits ahead** and 0 behind `main`.

Later documentation-only commits do not change the tested Agent Brain source.

Existing open draft PR chain, last inspected:
- PR #1: `feature/browser-hub` → `main`.
- PR #2: `feature/remote-mcp` → `feature/browser-hub`.

The working branch has not been merged. No new PR has been opened. The existing PR chain and branch ancestry still require review before selecting a target for any future PR.

## Infrastructure status and safety

The last recorded read-only infrastructure audit found:
- Railway services were staged, not deployed; accepting the staged patch would create services and trigger deployments.
- Render had no StudyPilot services/projects in the inspected workspace.
- Render and Railway do not share a private network by default; cross-provider traffic requires a separately designed and authenticated HTTPS route.

These infrastructure observations were not re-queried during this code-only pass.

No deployments, staged-change acceptance, paid resource creation, DNS changes, production secret changes, or live provider requests were performed. No real credentials or student data were used.

## Remaining work before merge readiness

1. Define and implement the host application's approved short-lived Auth0 access-token supplier, including safe expiry/refresh behavior; do not store tokens in source control or logs.
2. Integrate the synchronous Orchestrator in the actual service runtime using a worker thread, or plan a deliberate async Orchestrator migration before embedding it in an async event loop.
3. Add a local integration test that uses the actual `browser-hub/mcp_server.py` Remote MCP ASGI app and actual Browser Hub auth route, with synthetic JWT/JWKS and synthetic downstream requests.
4. Exercise the real Egress Proxy code path in a local end-to-end integration test with synthetic DNS/network fixtures.
5. Review authorization boundaries, rate limits, task-level permissions, output-size limits, observability, and secret redaction.
6. Reconcile the hybrid Render/Railway topology, environment variable names, public ingress, TLS, and service authentication without creating or deploying resources.
7. Rerun both Agent Brain and Browser Hub CI on the exact final reviewed source HEAD.
8. Review the existing PR dependency chain and only then prepare a draft PR to the correct base branch.

## Recommendation

Keep `test/hybrid-render-railway` as an integration candidate. The missing production MCP client implementation has been addressed at the protocol-adapter level, but token lifecycle, actual service wiring, full Browser Hub/Egress integration, and infrastructure connectivity remain open. Do not call the system production-ready or merge-ready yet.
