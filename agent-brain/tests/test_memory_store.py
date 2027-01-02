from agent_brain.schemas import TaskResult, TaskStatus
from agent_brain.state.memory import MemoryTaskStore


def test_store_create_get_and_update():
    store = MemoryTaskStore()
    initial = TaskResult(TaskStatus.FAILED, "task-1", message="started")
    updated = TaskResult(TaskStatus.SUCCEEDED, "task-1", message="finished")

    store.create("task-1", initial)
    assert store.get("task-1") == initial

    store.update("task-1", updated)
    assert store.get("task-1") == updated


def test_get_unknown_task_returns_none():
    assert MemoryTaskStore().get("missing") is None
