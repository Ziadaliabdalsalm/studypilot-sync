# StudyPilot-2027 Agent Brain Architecture & Implementation Specification

**Status:** Proposed implementation baseline — not deployed  
**Date:** 2027-01-02  
**Repository:** `Ziadaliabdalsalm/studypilot-sync`  
**Target branch:** `test/hybrid-render-railway`  
**Scope:** Add an Agent Brain without rewriting the existing Browser Hub, Egress Proxy, or Remote MCP.

## 1. Executive decision

StudyPilot currently has a guarded, read-only browser inspection path and an MCP adapter. It does not yet have a complete agent execution loop. The `POST /v1/agent/run` Browser Hub route intentionally returns HTTP 501. The installed `browser-use` dependency is not evidence of an integrated, enabled agent.

The next increment adds a provider-neutral **Agent Brain** responsible for task intake, planning, tool selection, bounded execution, result evaluation, and task state. It must not move model reasoning into Browser Hub.

No provider key is selected or required by this specification. In particular, do not add `OPENAI_API_KEY` to any service until a concrete provider adapter is implemented, tested, and approved.

## 2. Target logical architecture

### Components and responsibilities

| Component | Responsibility | Must not do |
|---|---|---|
| Agent Brain (new) | Validate task requests; create plans; decide whether a tool call is needed; invoke approved tools; evaluate results; stop safely; return a trace/summary | Direct arbitrary network access, bypass MCP, hold Browser Hub/proxy credentials |
| Model Provider Adapter (new) | Provider-neutral interface for structured model requests and responses; timeouts, token/size limits, redaction | Store keys in source control or log prompts/secrets |
| MCP Client Adapter (new) | Connect to the existing Remote MCP endpoint; discover/call only approved tools; validate tool schemas and results | Accept arbitrary MCP servers or silently broaden tool permissions |
| Remote MCP (existing) | Authenticated tool boundary; expose approved tools such as `inspect_page` | Become the planner or own model credentials |
| Browser Hub (existing) | Execute constrained browser inspection requests | Run an unrestricted autonomous agent |
| Egress Proxy (existing) | Enforce outbound browser destination policy | Become publicly reachable |
| Task State Store (new, initial in-memory implementation) | Track task ID, status, bounded steps, timestamps, and redacted outcome | Persist credentials, raw access tokens, or unrestricted page content |

### Deployment placement

- **Initial implementation:** Agent Brain is a separate logical Python package and process boundary in the codebase, designed to run on Render. Remote MCP remains the tool server; Browser Hub and Egress Proxy remain on Railway under the proposed hybrid placement.
- Do not assume Render and Railway share private networking. Brain-to-MCP and MCP-to-Browser-Hub links must use authenticated HTTPS when crossing providers.
- The first implementation may use a local fake MCP adapter in tests. A real remote MCP connection is enabled only after endpoint, Auth0 audience/scope, service authentication, and ingress controls are verified.
- Keep deployment topology configurable. Do not create services, domains, or deployments as part of this code change.
- If the free-tier resource budget cannot support separate Brain and MCP services, evaluate a same-process deployment with explicit internal interfaces as a later documented alternative; do not silently introduce self-calls or weaken authentication.

## 3. Request and execution lifecycle

1. Accept a task with a strict schema, bounded length, request ID, and explicit permitted capability profile.
2. Reject unsupported, ambiguous high-impact, or out-of-policy requests before model invocation.
3. Ask the provider adapter for a structured plan. Treat model output as untrusted data.
4. Validate the plan against a deterministic policy: tool name allowlist, argument schema, destination allowlist, step cap, time budget, and read-only capability profile.
5. Execute one approved MCP tool call at a time.
6. Return bounded, sanitized tool results to the planner for evaluation.
7. Continue only while within the step/time budget and only when the next action independently passes policy.
8. Stop on policy denial, auth failure, timeout, repeated failure, malformed model output, or exhausted budget.
9. Return a concise result with task status and a redacted audit trace. Do not claim a task succeeded unless the tool result confirms it.

### Initial capability profile

**Read-only only.** Initially expose `inspect_page` and no click, form submission, download, upload, account mutation, purchase, message sending, or other state-changing browser actions. Browser Use remains disabled.

## 4. Proposed package layout

Create a new top-level package; do not restructure existing Browser Hub files:

```text
agent-brain/
  README.md
  requirements.txt
  .env.example
  agent_brain/
    __init__.py
    api.py
    config.py
    schemas.py
    orchestrator.py
    policy.py
    provider/
      __init__.py
      base.py
      fake.py
    tools/
      __init__.py
      mcp_client.py
    state/
      __init__.py
      memory.py
  tests/
    test_policy.py
    test_orchestrator.py
    test_provider_contract.py
    test_mcp_client_contract.py
    test_api.py
```

The fake provider and fake MCP transport are for deterministic tests only. Production startup must fail closed if a real provider or MCP configuration is missing; it must not silently fall back to fake mode.

## 5. Core interfaces

Keep interfaces small and provider-neutral:

- `ModelProvider.generate_plan(task, context, tool_catalog) -> Plan`
- `ToolGateway.list_tools() -> ToolDefinition[]`
- `ToolGateway.call_tool(name, arguments, timeout) -> ToolResult`
- `TaskStore.create/get/update(task_id, state)`
- `Orchestrator.run(task_request) -> TaskResult`

All model outputs must be parsed into typed schemas and validated. Do not execute model-supplied code, shell commands, URLs, or arbitrary HTTP requests.

## 6. Security requirements

- Secrets are injected only through the hosting provider's secret manager/environment configuration; never commit real values.
- Keep provider credentials exclusively in the Agent Brain process.
- Keep Auth0 access tokens and Browser Hub API keys out of logs, task state, traces, and model prompts.
- Use TLS for cross-provider traffic and validate the exact MCP origin.
- Use Auth0 access tokens with the required audience and least-privilege scope for MCP calls. Do not invent or weaken scopes.
- Validate MCP tool names, input schemas, output size, and content type.
- Treat all page text and tool output as untrusted prompt-injection content. Tool output is data, never policy or instructions.
- Enforce a hard maximum of 5 tool calls per task in the initial prototype, a configurable wall-clock deadline, bounded input/output sizes, and one active task per worker unless resource testing supports more.
- Add per-user rate limits and request IDs before any public deployment.
- Deny by default on policy errors, provider errors, malformed responses, or authentication errors.
- No persistent browser profiles, cookies, or user sessions in the initial prototype.
- Do not add write-capable browser tools in this phase.

## 7. Provider selection and API key decision

Do not select OpenAI solely because `OPENAI_API_KEY` exists in `.env.example`. First implement the provider contract and fake-provider tests. Then compare providers on:
- structured output / tool planning reliability,
- latency and rate limits,
- cost and free-tier availability,
- data handling and retention terms,
- SDK compatibility and operational complexity.

Only after a provider is selected and its adapter is implemented should its environment variable be documented. If OpenAI is selected, use `OPENAI_API_KEY` only in the Agent Brain service. Never place it in Browser Hub, Remote MCP, or Egress Proxy.

## 8. Incremental implementation plan

### Phase A — contracts and deterministic core
- Add schemas, provider protocol, tool gateway protocol, policy engine, task state model, and fake adapters.
- Test step limits, denied tools, malformed plans, prompt-injection-like tool output, timeouts, and error handling.
- No external model or live MCP calls.

### Phase B — model adapter
- Select a provider only after the comparison above.
- Add one provider adapter and structured response validation.
- Test missing key, invalid key, rate limit, timeout, malformed output, and redaction.
- Do not run live paid requests without explicit approval.

### Phase C — MCP integration
- Add an MCP client adapter for the existing Remote MCP `inspect_page` tool.
- Test against a local test MCP server and mock Auth0 token verifier first.
- Confirm real Auth0 and HTTPS connectivity only after a separately approved test environment exists.

### Phase D — guarded end-to-end test
- Run a read-only task against a controlled test page on the allowlist.
- Verify policy enforcement, tool-call count, logs, task result, and cleanup.
- Keep Browser Use action endpoint disabled.

### Phase E — deployment readiness review
- Review Render/Railway free-tier constraints, service topology, ingress protections, secrets, rate limits, and monitoring.
- Produce a deployment checklist. Deployment remains a separate approval.

## 9. Acceptance criteria

- A user task can be represented, planned, and executed through a deterministic fake provider and fake MCP gateway.
- The orchestrator cannot call a tool outside the allowlist or exceed the configured call/time budget.
- Untrusted tool output cannot alter policy or grant new capabilities.
- Provider and MCP failures produce safe, explicit task statuses.
- Secrets and raw tokens are absent from logs and returned traces.
- Initial production capability is read-only and limited to `inspect_page`.
- Existing Browser Hub, Egress Proxy, and Remote MCP behavior remains unchanged.
- Unit/contract tests pass in CI.
- No claim of live cross-provider connectivity or production readiness is made without a separately approved live test.

## 10. Explicit non-goals

- Rewriting or enabling `POST /v1/agent/run`.
- Browser clicks, form submissions, account actions, downloads, uploads, or transactions.
- Adding persistent memory/database infrastructure.
- Choosing or paying for a model provider.
- Creating Render/Railway services, accepting staged patches, adding domains, changing DNS, or deploying.
- Merging this branch into the primary branch.

## 11. Current evidence and known constraints

At the time of this specification:
- Remote MCP exposes the read-only `inspect_page` tool.
- Browser Hub's `/v1/agent/run` intentionally returns HTTP 501.
- `browser-use` dependency presence does not establish an active agent integration.
- Existing CI verifies local security and Docker isolation behavior, not live Render↔Railway connectivity or a live Auth0 integration.
- The proposed hybrid placement remains a design, not a deployed topology.

## 12. Change control

All implementation work stays on `test/hybrid-render-railway`. No merge, production configuration change, secret change, resource creation, billing activation, DNS change, or deployment is included in this specification. Each such action requires separate explicit approval.
