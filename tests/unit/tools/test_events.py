"""Tests for calendar event tools — FakeStore, no real DB."""

import json
from datetime import UTC, datetime

from aria.models import ToolCall
from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task
from aria.tools.events import CreateEvent, DeleteEvent, ListEvents


def _now() -> str:
    return datetime.now(UTC).isoformat()


class FakeStore:
    def __init__(self) -> None:
        self._events: dict[int, CalendarEvent] = {}
        self._next_id = 1

    async def create_event(
        self,
        *,
        title: str,
        start_time: str,
        end_time: str | None,
        description: str,
        location: str | None,
    ) -> CalendarEvent:
        now = _now()
        event = CalendarEvent(
            id=self._next_id,
            title=title,
            description=description,
            start_time=start_time,
            end_time=end_time,
            location=location,
            created_at=now,
            updated_at=now,
        )
        self._events[self._next_id] = event
        self._next_id += 1
        return event

    async def list_events(
        self, *, from_date: str | None, to_date: str | None
    ) -> list[CalendarEvent]:
        events = sorted(self._events.values(), key=lambda e: e.start_time)
        if from_date:
            events = [e for e in events if e.start_time >= from_date]
        if to_date:
            events = [e for e in events if e.start_time <= to_date]
        return events

    async def delete_event(self, id: int) -> bool:
        return self._events.pop(id, None) is not None

    # Task/note methods (not used in event tests)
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
    return ToolCall(id="e1", name=tool, arguments=json.dumps(args))


async def test_create_event() -> None:
    store = FakeStore()
    result = await CreateEvent(store).run(
        _call("create_event", {"title": "Standup", "start_time": "2026-06-10T09:00"})
    )
    assert result.is_error is False
    assert "Standup" in result.content
    assert "2026-06-10T09:00" in result.content


async def test_create_event_with_all_fields() -> None:
    store = FakeStore()
    result = await CreateEvent(store).run(
        _call(
            "create_event",
            {
                "title": "Meeting",
                "start_time": "2026-06-10T14:00",
                "end_time": "2026-06-10T15:00",
                "description": "Quarterly review",
                "location": "Room B",
            },
        )
    )
    assert result.is_error is False
    assert "Room B" in result.content
    assert "2026-06-10T15:00" in result.content


async def test_create_event_missing_start_time() -> None:
    store = FakeStore()
    result = await CreateEvent(store).run(_call("create_event", {"title": "No time"}))
    assert result.is_error is True


async def test_list_events_empty() -> None:
    store = FakeStore()
    result = await ListEvents(store).run(_call("list_events", {}))
    assert "No events" in result.content


async def test_list_events_shows_results() -> None:
    store = FakeStore()
    await store.create_event(
        title="A", start_time="2026-06-01T10:00", end_time=None, description="", location=None
    )
    await store.create_event(
        title="B", start_time="2026-06-02T10:00", end_time=None, description="", location=None
    )
    result = await ListEvents(store).run(_call("list_events", {}))
    assert "A" in result.content
    assert "B" in result.content


async def test_list_events_with_date_filter() -> None:
    store = FakeStore()
    await store.create_event(
        title="Past", start_time="2026-01-01T10:00", end_time=None, description="", location=None
    )
    await store.create_event(
        title="Future", start_time="2026-12-01T10:00", end_time=None, description="", location=None
    )
    result = await ListEvents(store).run(_call("list_events", {"from_date": "2026-06-01"}))
    assert "Future" in result.content
    assert "Past" not in result.content


async def test_delete_event() -> None:
    store = FakeStore()
    event = await store.create_event(
        title="Gone", start_time="2026-07-01T10:00", end_time=None, description="", location=None
    )
    result = await DeleteEvent(store).run(_call("delete_event", {"id": event.id}))
    assert result.is_error is False


async def test_delete_event_not_found() -> None:
    store = FakeStore()
    result = await DeleteEvent(store).run(_call("delete_event", {"id": 99}))
    assert result.is_error is True
