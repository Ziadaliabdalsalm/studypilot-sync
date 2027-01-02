"""Provider interface. Implementations must return validated Plan objects."""

from typing import Protocol, Sequence

from ..schemas import Plan, TaskRequest, ToolDefinition


class ModelProvider(Protocol):
    def generate_plan(
        self,
        task: TaskRequest,
        context: Sequence[str],
        tool_catalog: Sequence[ToolDefinition],
    ) -> Plan:
        """Return a structured plan; callers must treat it as untrusted."""
        ...
