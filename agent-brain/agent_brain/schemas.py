"""Typed, provider-neutral task and tool contracts."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping


class TaskStatus(str, Enum):
    SUCCEEDED = "succeeded"
    DENIED = "denied"
    FAILED = "failed"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True)
class TaskRequest:
    task: str
    request_id: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.task, str) or not self.task.strip():
            raise ValueError("task must be a non-empty string")
        if len(self.task) > 4000:
            raise ValueError("task exceeds 4000 characters")


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class Plan:
    calls: tuple[ToolCall, ...] = ()
    rationale: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.calls, tuple):
            raise TypeError("plan calls must be a tuple")


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str = ""
    input_schema: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolResult:
    success: bool
    content: str = ""
    error_code: str = ""

    def __post_init__(self) -> None:
        if len(self.content) > 12000:
            raise ValueError("tool result exceeds 12000 characters")


@dataclass(frozen=True)
class TaskResult:
    status: TaskStatus
    request_id: str
    tool_results: tuple[ToolResult, ...] = ()
    message: str = ""
    calls_made: int = 0
