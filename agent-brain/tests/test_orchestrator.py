from agent_brain.orchestrator import Orchestrator
from agent_brain.policy import Policy
from agent_brain.provider.fake import FakeProvider
from agent_brain.schemas import Plan, TaskRequest, TaskStatus, ToolCall, ToolResult
from agent_brain.state.memory import MemoryTaskStore
from agent_brain.tools.gateway import FakeToolGateway


def test_runs_approved_read_only_call_and_records_state():
    plan = Plan((ToolCall("inspect_page", {"url": "https://example.org"}),))
    gateway = FakeToolGateway(ToolResult(success=True, content="page inspected"))
    store = MemoryTaskStore()
    runner = Orchestrator(FakeProvider(plan), gateway, Policy({"example.org"}), store)
    result = runner.run(TaskRequest("Inspect the documentation", "req-1"))
    assert result.status is TaskStatus.SUCCEEDED
    assert result.calls_made == 1
    assert gateway.calls[0][0] == "inspect_page"
    assert store.get("req-1") == result


def test_denies_unapproved_tool_before_gateway_call():
    plan = Plan((ToolCall("submit_form", {"url": "https://example.org"}),))
    gateway = FakeToolGateway()
    runner = Orchestrator(FakeProvider(plan), gateway, Policy({"example.org"}))
    result = runner.run(TaskRequest("Do a thing", "req-2"))
    assert result.status is TaskStatus.DENIED
    assert gateway.calls == []


def test_tool_failure_stops_execution():
    plan = Plan((ToolCall("inspect_page", {"url": "https://example.org"}),))
    gateway = FakeToolGateway(ToolResult(success=False, error_code="upstream_error"))
    runner = Orchestrator(FakeProvider(plan), gateway, Policy({"example.org"}))
    result = runner.run(TaskRequest("Inspect", "req-3"))
    assert result.status is TaskStatus.FAILED
    assert result.calls_made == 1


def test_no_tool_call_is_a_valid_completed_plan():
    runner = Orchestrator(FakeProvider(Plan()), FakeToolGateway(), Policy({"example.org"}))
    result = runner.run(TaskRequest("Answer without browsing", "req-4"))
    assert result.status is TaskStatus.SUCCEEDED
    assert result.calls_made == 0
