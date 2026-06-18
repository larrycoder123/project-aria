"""Tests for note tools — FakeStore, no real DB."""

import json
from datetime import UTC, datetime

from aria.models import ToolCall
from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task
from aria.tools.notes import CreateNote, DeleteNote, ListNotes, SearchNotes, UpdateNote


def _now() -> str:
    return datetime.now(UTC).isoformat()


class FakeStore:
    def __init__(self) -> None:
        self._notes: dict[int, Note] = {}
        self._next_id = 1

    async def create_note(self, *, title: str, content: str, tags: str) -> Note:
        now = _now()
        note = Note(
            id=self._next_id,
            title=title,
            content=content,
            tags=tags,
            created_at=now,
            updated_at=now,
        )
        self._notes[self._next_id] = note
        self._next_id += 1
        return note

    async def list_notes(self, *, query: str | None) -> list[Note]:
        notes = list(self._notes.values())
        if query:
            q = query.lower()
            notes = [
                n
                for n in notes
                if q in n.title.lower() or q in n.content.lower() or q in n.tags.lower()
            ]
        return notes

    async def update_note(
        self, id: int, *, title: str | None, content: str | None, tags: str | None
    ) -> Note | None:
        note = self._notes.get(id)
        if note is None:
            return None
        updated = Note(
            id=note.id,
            title=title if title is not None else note.title,
            content=content if content is not None else note.content,
            tags=tags if tags is not None else note.tags,
            created_at=note.created_at,
            updated_at=_now(),
        )
        self._notes[id] = updated
        return updated

    async def delete_note(self, id: int) -> bool:
        return self._notes.pop(id, None) is not None

    async def search_notes(self, *, query: str, limit: int) -> list[Note]:
        q = query.lower()
        matched = [
            n
            for n in self._notes.values()
            if q in n.title.lower() or q in n.content.lower() or q in n.tags.lower()
        ]
        return matched[:limit]

    # Task/event methods (not used in note tests)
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
    return ToolCall(id="n1", name=tool, arguments=json.dumps(args))


async def test_create_note() -> None:
    store = FakeStore()
    result = await CreateNote(store).run(
        _call("create_note", {"title": "Ideas", "content": "Build stuff"})
    )
    assert result.is_error is False
    assert "Ideas" in result.content
    assert "Build stuff" in result.content


async def test_create_note_missing_content() -> None:
    store = FakeStore()
    result = await CreateNote(store).run(_call("create_note", {"title": "No content"}))
    assert result.is_error is True


async def test_list_notes_empty() -> None:
    store = FakeStore()
    result = await ListNotes(store).run(_call("list_notes", {}))
    assert "No notes" in result.content


async def test_list_notes_shows_results() -> None:
    store = FakeStore()
    await store.create_note(title="Alpha", content="First", tags="")
    await store.create_note(title="Beta", content="Second", tags="")
    result = await ListNotes(store).run(_call("list_notes", {}))
    assert "Alpha" in result.content
    assert "Beta" in result.content


async def test_list_notes_with_query() -> None:
    store = FakeStore()
    await store.create_note(title="Shopping", content="Eggs", tags="")
    await store.create_note(title="Work", content="Rocket science", tags="")
    result = await ListNotes(store).run(_call("list_notes", {"query": "rocket"}))
    assert "Work" in result.content
    assert "Shopping" not in result.content


async def test_update_note() -> None:
    store = FakeStore()
    note = await store.create_note(title="Old", content="Old content", tags="")
    result = await UpdateNote(store).run(
        _call("update_note", {"id": note.id, "content": "New content"})
    )
    assert result.is_error is False
    assert "New content" in result.content


async def test_update_note_not_found() -> None:
    store = FakeStore()
    result = await UpdateNote(store).run(_call("update_note", {"id": 99, "title": "X"}))
    assert result.is_error is True
    assert "not found" in result.content


async def test_delete_note() -> None:
    store = FakeStore()
    note = await store.create_note(title="Temp", content="...", tags="")
    result = await DeleteNote(store).run(_call("delete_note", {"id": note.id}))
    assert result.is_error is False


async def test_delete_note_not_found() -> None:
    store = FakeStore()
    result = await DeleteNote(store).run(_call("delete_note", {"id": 99}))
    assert result.is_error is True


async def test_search_notes_returns_matches() -> None:
    store = FakeStore()
    await store.create_note(title="Shopping", content="Eggs and milk", tags="")
    await store.create_note(title="Work", content="Rocket science", tags="")
    result = await SearchNotes(store).run(_call("search_notes", {"query": "rocket"}))
    assert result.is_error is False
    assert "Work" in result.content
    assert "Shopping" not in result.content


async def test_search_notes_no_match() -> None:
    store = FakeStore()
    await store.create_note(title="Work", content="Rocket science", tags="")
    result = await SearchNotes(store).run(_call("search_notes", {"query": "dinosaur"}))
    assert result.is_error is False
    assert "No notes matched" in result.content


async def test_search_notes_requires_query() -> None:
    store = FakeStore()
    result = await SearchNotes(store).run(_call("search_notes", {}))
    assert result.is_error is True
