"""Tests for task tools — FakeStore, no real DB."""

import json
from datetime import UTC, datetime

from aria.models import ToolCall
from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task
from aria.tools.tasks import CreateTask, DeleteTask, ListTasks, UpdateTask


def _now() -> str:
    return datetime.now(UTC).isoformat()


class FakeStore:
    """In-memory store for tool tests."""

    def __init__(self) -> None:
        self._tasks: dict[int, Task] = {}
        self._next_id = 1

    async def create_task(
        self, *, title: str, description: str, priority: str, due_date: str | None
    ) -> Task:
        now = _now()
        task = Task(
            id=self._next_id,
            title=title,
            description=description,
            status="todo",
            priority=priority,
            due_date=due_date,
            created_at=now,
            updated_at=now,
        )
        self._tasks[self._next_id] = task
        self._next_id += 1
        return task

    async def list_tasks(self, *, status: str | None, priority: str | None) -> list[Task]:
        tasks = list(self._tasks.values())
        if status:
            tasks = [t for t in tasks if t.status == status]
        if priority:
            tasks = [t for t in tasks if t.priority == priority]
        return tasks

    async def update_task(
        self,
        id: int,
        *,
        status: str | None,
        title: str | None,
        description: str | None,
        priority: str | None,
        due_date: str | None,
    ) -> Task | None:
        task = self._tasks.get(id)
        if task is None:
            return None
        updated = Task(
            id=task.id,
            title=title if title is not None else task.title,
            description=description if description is not None else task.description,
            status=status if status is not None else task.status,
            priority=priority if priority is not None else task.priority,
            due_date=due_date if due_date is not None else task.due_date,
            created_at=task.created_at,
            updated_at=_now(),
        )
        self._tasks[id] = updated
        return updated

    async def delete_task(self, id: int) -> bool:
        return self._tasks.pop(id, None) is not None

    # Note/event methods (not used in task tests)
    async def create_note(self, *, title: str, content: str, tags: str) -> Note:
        raise NotImplementedError

    async def list_notes(self, *, query: str | None) -> list[Note]:
        raise NotImplementedError

    async def update_note(
        self, id: int, *, title: str | None, content: str | None, tags: str | None
    ) -> Note | None:
        raise NotImplementedError

    async def delete_note(self, id: int) -> bool:
        raise NotImplementedError

    async def search_notes(self, *, query: str, limit: int) -> list[Note]:
        raise NotImplementedError

    async def create_event(
        self,
        *,
        title: str,
        start_time: str,
        end_time: str | None,
        description: str,
        location: str | None,
    ) -> CalendarEvent:
        raise NotImplementedError

    async def list_events(
        self, *, from_date: str | None, to_date: str | None
    ) -> list[CalendarEvent]:
        raise NotImplementedError

    async def delete_event(self, id: int) -> bool:
        raise NotImplementedError

    async def list_memory_blocks(self) -> list[MemoryBlock]:
        raise NotImplementedError

    async def set_memory_block(self, label: str, *, content: str) -> MemoryBlock:
        raise NotImplementedError

    async def delete_memory_block(self, label: str) -> bool:
        raise NotImplementedError

    async def get_conversation_summary(self) -> str:
        raise NotImplementedError

    async def set_conversation_summary(self, content: str) -> None:
        raise NotImplementedError


def _call(tool: str, args: dict[str, object]) -> ToolCall:
    return ToolCall(id="t1", name=tool, arguments=json.dumps(args))


async def test_create_task_returns_formatted_result() -> None:
    store = FakeStore()
    result = await CreateTask(store).run(_call("create_task", {"title": "Write tests"}))
    assert result.is_error is False
    assert "Write tests" in result.content
    assert "todo" in result.content


async def test_create_task_uses_defaults() -> None:
    store = FakeStore()
    result = await CreateTask(store).run(_call("create_task", {"title": "Simple"}))
    assert result.is_error is False
    assert "medium" in result.content


async def test_create_task_rejects_invalid_priority() -> None:
    store = FakeStore()
    result = await CreateTask(store).run(_call("create_task", {"title": "X", "priority": "urgent"}))
    assert result.is_error is True
    assert "priority" in result.content


async def test_create_task_missing_title() -> None:
    store = FakeStore()
    result = await CreateTask(store).run(_call("create_task", {}))
    assert result.is_error is True


async def test_list_tasks_empty() -> None:
    store = FakeStore()
    result = await ListTasks(store).run(_call("list_tasks", {}))
    assert result.is_error is False
    assert "No tasks" in result.content


async def test_list_tasks_shows_created_tasks() -> None:
    store = FakeStore()
    await store.create_task(title="A", description="", priority="high", due_date=None)
    await store.create_task(title="B", description="", priority="low", due_date=None)
    result = await ListTasks(store).run(_call("list_tasks", {}))
    assert result.is_error is False
    assert "A" in result.content
    assert "B" in result.content


async def test_update_task_changes_status() -> None:
    store = FakeStore()
    task = await store.create_task(title="T", description="", priority="medium", due_date=None)
    result = await UpdateTask(store).run(_call("update_task", {"id": task.id, "status": "done"}))
    assert result.is_error is False
    assert "done" in result.content


async def test_update_task_not_found() -> None:
    store = FakeStore()
    result = await UpdateTask(store).run(_call("update_task", {"id": 99, "status": "done"}))
    assert result.is_error is True
    assert "not found" in result.content


async def test_update_task_missing_id() -> None:
    store = FakeStore()
    result = await UpdateTask(store).run(_call("update_task", {"status": "done"}))
    assert result.is_error is True


async def test_delete_task_success() -> None:
    store = FakeStore()
    task = await store.create_task(title="Gone", description="", priority="low", due_date=None)
    result = await DeleteTask(store).run(_call("delete_task", {"id": task.id}))
    assert result.is_error is False
    assert str(task.id) in result.content


async def test_delete_task_not_found() -> None:
    store = FakeStore()
    result = await DeleteTask(store).run(_call("delete_task", {"id": 42}))
    assert result.is_error is True
