"""Small in-memory task store for the Phase A prototype."""

from dataclasses import dataclass, field
from threading import RLock

from ..schemas import TaskResult


@dataclass
class MemoryTaskStore:
    _items: dict[str, TaskResult] = field(default_factory=dict)
    _lock: RLock = field(default_factory=RLock)

    def get(self, task_id: str) -> TaskResult | None:
        with self._lock:
            return self._items.get(task_id)

    def create(self, task_id: str, state: TaskResult) -> None:
        with self._lock:
            if task_id in self._items:
                raise ValueError("task already exists")
            self._items[task_id] = state

    def update(self, task_id: str, state: TaskResult) -> None:
        with self._lock:
            if task_id not in self._items:
                raise KeyError("task does not exist")
            self._items[task_id] = state
