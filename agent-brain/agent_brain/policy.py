"""Fail-closed deterministic policy for the initial read-only capability."""

from urllib.parse import urlsplit

from .schemas import Plan, ToolCall


class PolicyDenied(ValueError):
    """Raised when a task or proposed tool call violates policy."""


class Policy:
    ALLOWED_TOOL = "inspect_page"

    def __init__(self, allowed_hosts: set[str], max_tool_calls: int = 5) -> None:
        if not allowed_hosts:
            raise ValueError("allowed_hosts must not be empty")
        if max_tool_calls < 1 or max_tool_calls > 5:
            raise ValueError("max_tool_calls must be between 1 and 5")
        normalized = {host.strip().lower().rstrip(".") for host in allowed_hosts}
        if any(not host or "/" in host or ":" in host or "*" in host for host in normalized):
            raise ValueError("allowed_hosts must contain exact hostnames only")
        self.allowed_hosts = frozenset(normalized)
        self.max_tool_calls = max_tool_calls

    def validate_plan(self, plan: Plan) -> None:
        if not isinstance(plan, Plan):
            raise PolicyDenied("malformed plan")
        if len(plan.calls) > self.max_tool_calls:
            raise PolicyDenied("tool-call budget exceeded")
        for call in plan.calls:
            self.validate_call(call)

    def validate_call(self, call: ToolCall) -> None:
        if not isinstance(call, ToolCall) or call.name != self.ALLOWED_TOOL:
            raise PolicyDenied("tool is not allowed")
        if not isinstance(call.arguments, dict):
            raise PolicyDenied("tool arguments must be an object")
        if set(call.arguments) != {"url"}:
            raise PolicyDenied("inspect_page accepts only a url argument")
        url = call.arguments.get("url")
        if not isinstance(url, str) or len(url) > 2048:
            raise PolicyDenied("invalid URL")
        try:
            parsed = urlsplit(url)
            hostname = (parsed.hostname or "").lower().rstrip(".")
            # Accessing .port also detects malformed port syntax.
            port = parsed.port
        except ValueError as exc:
            raise PolicyDenied("invalid URL") from exc
        if parsed.scheme != "https" or not hostname:
            raise PolicyDenied("only HTTPS URLs are allowed")
        if parsed.username is not None or parsed.password is not None:
            raise PolicyDenied("URL credentials are not allowed")
        if port not in (None, 443):
            raise PolicyDenied("non-standard ports are not allowed")
        if hostname not in self.allowed_hosts:
            raise PolicyDenied("destination host is not allowlisted")
        if parsed.fragment:
            raise PolicyDenied("URL fragments are not allowed")
