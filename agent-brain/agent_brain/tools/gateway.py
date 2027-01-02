"""Tool gateway interface and deterministic in-memory fixture."""

from typing import Mapping, Protocol, Any

from ..schemas import ToolDefinition, ToolResult


class ToolGateway(Protocol):
    def list_tools(self) -> list[ToolDefinition]:
        ...

    def call_tool(
        self, name: str, arguments: Mapping[str, Any], timeout: float
    ) -> ToolResult:
        ...


class FakeToolGateway:
    TEST_ONLY = True

    def __init__(self, result: ToolResult | None = None) -> None:
        self.result = result or ToolResult(success=True, content="fixture result")
        self.calls: list[tuple[str, dict[str, Any], float]] = []

    def list_tools(self) -> list[ToolDefinition]:
        return [ToolDefinition(name="inspect_page", description="Read-only page inspection")]

    def call_tool(
        self, name: str, arguments: Mapping[str, Any], timeout: float
    ) -> ToolResult:
        self.calls.append((name, dict(arguments), timeout))
        return self.result
