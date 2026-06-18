"""Tests for memory-block tools — FakeStore, no real DB."""

import json
from datetime import UTC, datetime

from aria.models import ToolCall
from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task
from aria.tools.memory import DeleteMemory, SetMemory, render_memory_blocks


def _now() -> str:
    return datetime.now(UTC).isoformat()


class FakeStore:
    def __init__(self) -> None:
        self._blocks: dict[str, MemoryBlock] = {}

    async def list_memory_blocks(self) -> list[MemoryBlock]:
        return [self._blocks[label] for label in sorted(self._blocks)]

    async def set_memory_block(self, label: str, *, content: str) -> MemoryBlock:
        block = MemoryBlock(label=label, content=content, updated_at=_now())
        self._blocks[label] = block
        return block

    async def delete_memory_block(self, label: str) -> bool:
        return self._blocks.pop(label, None) is not None

    async def get_conversation_summary(self) -> str:
        raise NotImplementedError

    async def set_conversation_summary(self, content: str) -> None:
        raise NotImplementedError

    # Unused Store methods
    async def create_task(
        self, *, title: str, description: str, priority: str, due_date: str | None
    ) -> Task:
        raise NotImplementedError

    async def list_tasks(self, *, status: str | None, priority: str | None) -> list[Task]:
        raise NotImplementedError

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
        raise NotImplementedError

    async def delete_task(self, id: int) -> bool:
        raise NotImplementedError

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


def _call(tool: str, args: dict[str, object]) -> ToolCall:
    return ToolCall(id="m1", name=tool, arguments=json.dumps(args))


async def test_set_memory_creates_block() -> None:
    store = FakeStore()
    result = await SetMemory(store).run(
        _call("set_memory", {"label": "prefs", "content": "likes tea"})
    )
    assert result.is_error is False
    assert "prefs" in result.content
    blocks = await store.list_memory_blocks()
    assert blocks[0].content == "likes tea"


async def test_set_memory_overwrites_existing_label() -> None:
    store = FakeStore()
    await SetMemory(store).run(_call("set_memory", {"label": "prefs", "content": "old"}))
    await SetMemory(store).run(_call("set_memory", {"label": "prefs", "content": "new"}))
    blocks = await store.list_memory_blocks()
    assert len(blocks) == 1
    assert blocks[0].content == "new"


async def test_set_memory_requires_content() -> None:
    store = FakeStore()
    result = await SetMemory(store).run(_call("set_memory", {"label": "prefs"}))
    assert result.is_error is True


async def test_delete_memory_removes_block() -> None:
    store = FakeStore()
    await SetMemory(store).run(_call("set_memory", {"label": "prefs", "content": "x"}))
    result = await DeleteMemory(store).run(_call("delete_memory", {"label": "prefs"}))
    assert result.is_error is False
    assert await store.list_memory_blocks() == []


async def test_delete_memory_missing_label_errors() -> None:
    store = FakeStore()
    result = await DeleteMemory(store).run(_call("delete_memory", {"label": "nope"}))
    assert result.is_error is True


def test_render_memory_blocks_formats_labels() -> None:
    blocks = [
        MemoryBlock(label="profile", content="Michi", updated_at="t"),
        MemoryBlock(label="prefs", content="tea", updated_at="t"),
    ]
    rendered = render_memory_blocks(blocks)
    assert "[profile] Michi" in rendered
    assert "[prefs] tea" in rendered
