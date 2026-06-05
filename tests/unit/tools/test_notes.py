"""Tests for note tools — FakeStore, no real DB."""

import json
from datetime import datetime, timezone

from aria.models import ToolCall
from aria.storage.models import Note
from aria.tools.notes import CreateNote, DeleteNote, ListNotes, UpdateNote


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FakeStore:
    def __init__(self) -> None:
        self._notes: dict[int, Note] = {}
        self._next_id = 1

    async def create_note(self, *, title: str, content: str, tags: str) -> Note:
        now = _now()
        note = Note(id=self._next_id, title=title, content=content, tags=tags, created_at=now, updated_at=now)
        self._notes[self._next_id] = note
        self._next_id += 1
        return note

    async def list_notes(self, *, query: str | None) -> list[Note]:
        notes = list(self._notes.values())
        if query:
            q = query.lower()
            notes = [n for n in notes if q in n.title.lower() or q in n.content.lower() or q in n.tags.lower()]
        return notes

    async def update_note(self, id: int, *, title: str | None, content: str | None, tags: str | None) -> Note | None:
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

    async def create_task(self, **_: object) -> object: ...  # type: ignore[return]
    async def list_tasks(self, **_: object) -> list[object]: return []
    async def update_task(self, *_: object, **__: object) -> object: ...  # type: ignore[return]
    async def delete_task(self, *_: object) -> bool: return False
    async def create_event(self, **_: object) -> object: ...  # type: ignore[return]
    async def list_events(self, **_: object) -> list[object]: return []
    async def delete_event(self, *_: object) -> bool: return False


def _call(tool: str, args: dict[str, object]) -> ToolCall:
    return ToolCall(id="n1", name=tool, arguments=json.dumps(args))


async def test_create_note() -> None:
    store = FakeStore()
    result = await CreateNote(store).run(_call("create_note", {"title": "Ideas", "content": "Build stuff"}))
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
    result = await UpdateNote(store).run(_call("update_note", {"id": note.id, "content": "New content"}))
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
