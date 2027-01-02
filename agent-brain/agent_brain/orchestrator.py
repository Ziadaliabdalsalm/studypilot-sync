"""Bounded orchestration with policy checks before every tool call."""

from time import monotonic
from uuid import uuid4

from .policy import Policy, PolicyDenied
from .provider.base import ModelProvider
from .schemas import (
    Plan, TaskRequest, TaskResult, TaskStatus, ToolDefinition, ToolResult,
)
from .state.memory import MemoryTaskStore
from .tools.gateway import ToolGateway


class Orchestrator:
    def __init__(
        self,
        provider: ModelProvider,
        gateway: ToolGateway,
        policy: Policy,
        store: MemoryTaskStore | None = None,
        task_timeout_seconds: float = 30.0,
        per_tool_timeout_seconds: float = 10.0,
    ) -> None:
        if task_timeout_seconds <= 0 or per_tool_timeout_seconds <= 0:
            raise ValueError("timeouts must be positive")
        self.provider = provider
        self.gateway = gateway
        self.policy = policy
        self.store = store or MemoryTaskStore()
        self.task_timeout_seconds = task_timeout_seconds
        self.per_tool_timeout_seconds = per_tool_timeout_seconds

    def run(self, request: TaskRequest) -> TaskResult:
        request_id = request.request_id or str(uuid4())
        deadline = monotonic() + self.task_timeout_seconds
        results: list[ToolResult] = []
        try:
            catalog = self.gateway.list_tools()
            if not isinstance(catalog, list) or any(
                not isinstance(item, ToolDefinition) for item in catalog
            ):
                raise ValueError("invalid tool catalog")
            plan = self.provider.generate_plan(request, (), catalog)
            if monotonic() >= deadline:
                raise TimeoutError("task deadline exceeded")
            if not isinstance(plan, Plan):
                raise PolicyDenied("provider returned a malformed plan")
            self.policy.validate_plan(plan)
            available_tools = {item.name for item in catalog}
            if any(call.name not in available_tools for call in plan.calls):
                raise PolicyDenied("planned tool is not in the advertised catalog")

            for call in plan.calls:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise TimeoutError("task deadline exceeded")
                timeout = min(self.per_tool_timeout_seconds, remaining)
                # Revalidate immediately before execution; model output is untrusted.
                self.policy.validate_call(call)
                result = self.gateway.call_tool(call.name, call.arguments, timeout)
                if not isinstance(result, ToolResult):
                    raise ValueError("tool returned an invalid result")
                results.append(result)
                if not result.success:
                    return self._finish(
                        request_id, TaskStatus.FAILED, results, "tool call failed"
                    )

            return self._finish(
                request_id, TaskStatus.SUCCEEDED, results,
                "plan completed" if results else "no tool call required",
            )
        except TimeoutError:
            return self._finish(request_id, TaskStatus.TIMED_OUT, results, "task timed out")
        except PolicyDenied as exc:
            return self._finish(request_id, TaskStatus.DENIED, results, str(exc))
        except Exception:
            # Do not leak provider, gateway, or internal exception details.
            return self._finish(request_id, TaskStatus.FAILED, results, "execution failed")

    def _finish(
        self, request_id: str, status: TaskStatus,
        results: list[ToolResult], message: str,
    ) -> TaskResult:
        result = TaskResult(
            status=status, request_id=request_id,
            tool_results=tuple(results), message=message, calls_made=len(results),
        )
        self.store.update(request_id, result)
        return result
