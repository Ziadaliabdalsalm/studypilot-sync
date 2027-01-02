# Agent Brain

Provider-neutral orchestration core for StudyPilot. Phase B adds an opt-in Groq adapter; it is not enabled by default and is not connected to any deployed service.

## Provider adapter

- Adapter: `agent_brain.provider.groq.GroqProvider`
- Default model candidate: `openai/gpt-oss-20b`
- Uses Groq Chat Completions with strict JSON Schema structured output.
- Uses Python standard library only; no additional runtime dependency.
- Constructing the provider does not send a request. A request is sent only when `generate_plan` is called.
- `GroqProvider.from_environment()` reads `GROQ_API_KEY` only when explicitly invoked.
- No automatic retries: this avoids accidental duplicate requests and usage.
- Provider output remains untrusted. The existing Orchestrator and Policy must validate every proposed call before the gateway can execute it.

## Safe local tests

From this directory:

```bash
python -m pip install -r requirements.txt
python -m pytest -q
```

- Provider tests inject a fake transport and never contact Groq.
- Orchestrator integration tests use `FakeProvider` and an in-memory fake MCP contract gateway.
- The fake gateway covers the application's tool-list/call boundary; it does not implement MCP JSON-RPC framing and does not prove connectivity to a real MCP server.
- Tests use synthetic data only. Do not add credentials to Git, logs, Browser Hub, Remote MCP, or Egress Proxy.

## Current limits

This adapter is a code-only integration candidate. It has not been tested against a live Groq account or API, and it is not approved for real student data. Provider account eligibility, terms, retention, privacy, and any billing implications require review by the adult project owner before any live connection is considered.
