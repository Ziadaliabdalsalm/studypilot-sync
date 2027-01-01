# Browser Use execution isolation — architecture decision

Status: designed, not implemented. Browser Use remains disabled.

## Threat model

Browser Use 1.x executes model-generated Python in a persistent REPL. Treat every generated cell as arbitrary code execution, not as a constrained browser action. A compromised or manipulated agent must not be able to read application secrets, access the host filesystem, reach internal services, or bypass outbound destination policy.

## Required trust boundaries

1. **Remote MCP gateway (trusted control plane)**
   - Retains Auth0 JWT validation and the public MCP resource.
   - Holds the Browser Hub service credential.
   - Validates the user's request, applies quotas and a hard task timeout.
   - Does not pass Auth0 tokens, the Browser Hub API key, or proxy credentials into the execution environment.

2. **Task broker (trusted control plane)**
   - Creates a one-task execution environment.
   - Issues a random, short-lived, single-use task capability.
   - Passes only the task text, the minimal site allowlist, and task capability.
   - Accepts bounded structured results; never accepts arbitrary callback URLs or client-supplied CDP endpoints.

3. **Ephemeral execution sandbox (untrusted workload)**
   - One sandbox per task; destroy after completion or timeout.
   - Runs as an unprivileged user with a read-only base filesystem and a small writable temporary directory.
   - Has explicit CPU, memory, process-count, and wall-clock limits.
   - Has no Auth0 configuration, MCP signing material, Browser Hub API key, proxy password, deployment credentials, or host mounts.
   - Uses an outbound network allowlist. Deny private, loopback, link-local, metadata, and arbitrary destinations. Revalidate every redirect and subresource.
   - No persistent REPL or filesystem state between tasks.

4. **Result validator (trusted control plane)**
   - Treats sandbox output as untrusted data.
   - Enforces response-size and schema limits, strips active content, and records task status without logging secrets or full sensitive page contents.

## Request flow

1. Authenticated MCP request reaches the gateway.
2. Gateway validates scope, request size, user quota, and allowed destination.
3. Broker creates a fresh sandbox with the restricted network policy and resource limits.
4. Sandbox performs the browser task and returns a bounded result.
5. Gateway validates the result and returns it to MCP.
6. Broker terminates the sandbox and discards its filesystem.

## Mandatory security acceptance tests

- A sandbox cannot read gateway environment variables or secrets.
- A sandbox cannot reach loopback, private ranges, link-local metadata endpoints, or internal service names.
- A sandbox cannot connect to non-allowlisted public hosts, including through redirects, DNS rebinding, WebSockets, or alternate protocols.
- A sandbox cannot access another task's filesystem, browser profile, cookies, or process.
- Expired and replayed task capabilities are rejected.
- Timeout, memory exhaustion, process exhaustion, and sandbox termination do not affect the gateway.
- Oversized, malformed, or prompt-injected page content is treated as untrusted output.
- No secrets or full browser payloads appear in logs.

## Render cost and free-tier decision

Render's managed Sandboxes are the appropriate Render-native execution boundary for untrusted agent code, but they are not free. The currently published minimum is 1 CPU / 2 GB RAM, with provisioned memory billed at $0.038 per hour and CPU usage billed at $0.12 per active CPU-hour. Therefore this design cannot be enabled while the project requirement is strictly zero cost.

Render Free web services are not a substitute for this boundary: they have 512 MB RAM and 0.1 CPU, cannot receive private-network traffic, and do not provide the same per-task sandbox network policy. A separate public free web service would still need to be treated as an exposed API and would not by itself establish the required network isolation.

## Decision for the zero-cost profile

- Keep `/v1/agent/run` disabled (HTTP 501).
- Keep Chromium/Playwright available only through the existing narrowly scoped Browser Hub API.
- If broader browser automation is needed without arbitrary Python execution, implement a typed, finite Playwright action protocol with explicit URL/host validation, read-only defaults, strict timeouts, per-action limits, and human confirmation before any state-changing action.
- Enable Browser Use 1.x only after a genuine per-task sandbox and all mandatory acceptance tests are available. Do not emulate a sandbox with a subprocess, Python virtual environment, or another process in the same container.

## References

- Render Sandboxes overview: https://render.com/docs/sandboxes
- Render Sandboxes limits and pricing: https://render.com/docs/sandboxes-limits
- Render Free limitations: https://render.com/docs/free
- Browser Use 1.0 execution model: https://docs.browser-use.com/open-source/migrating
