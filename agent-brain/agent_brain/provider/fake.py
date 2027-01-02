"""Deterministic provider fixture. Never use as a production fallback."""

from collections.abc import Sequence

from ..schemas import Plan, TaskRequest, ToolDefinition


class FakeProvider:
    TEST_ONLY = True

    def __init__(self, plan: Plan) -> None:
        self._plan = plan

    def generate_plan(
        self,
        task: TaskRequest,
        context: Sequence[str],
        tool_catalog: Sequence[ToolDefinition],
    ) -> Plan:
        return self._plan
