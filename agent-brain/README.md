# Agent Brain (Phase A)

Deterministic, provider-neutral core for StudyPilot. This package is a prototype and is not wired to a live model provider, Remote MCP server, or browser service.

## Safety boundary

- Only the `inspect_page` tool is permitted.
- Destinations must use HTTPS and match an exact configured hostname.
- At most five tool calls are allowed per task.
- Tool output is untrusted data and cannot change policy.
- The fake provider and in-memory gateway are test fixtures, not production fallbacks.
- No browser state-changing actions are implemented.

## Run tests

From this directory:

```bash
python -m pip install -r requirements.txt
python -m pytest
```

No secrets or provider credentials are needed for Phase A.
