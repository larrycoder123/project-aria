"""Tests for SQLiteStore — real SQLite I/O on tmp_path."""

import sqlite3
from pathlib import Path

import pytest

from aria.storage.sqlite import SQLiteStore


@pytest.fixture()
def store(tmp_path: Path) -> SQLiteStore:
    return SQLiteStore(tmp_path / "test.db")


# --- Tasks ---


async def test_create_and_list_task(store: SQLiteStore) -> None:
    task = await store.create_task(
        title="Buy milk", description="2%", priority="low", due_date="2026-06-10"
    )
    assert task.id > 0
    assert task.title == "Buy milk"
    assert task.status == "todo"
    assert task.priority == "low"
    assert task.due_date == "2026-06-10"

    tasks = await store.list_tasks(status=None, priority=None)
    assert len(tasks) == 1
    assert tasks[0].id == task.id


async def test_list_tasks_filter_by_status(store: SQLiteStore) -> None:
    await store.create_task(title="A", description="", priority="medium", due_date=None)
    t = await store.create_task(title="B", description="", priority="medium", due_date=None)
    await store.update_task(
        t.id, status="done", title=None, description=None, priority=None, due_date=None
    )

    done = await store.list_tasks(status="done", priority=None)
    assert len(done) == 1
    assert done[0].title == "B"


async def test_list_tasks_orders_by_priority_high_first(store: SQLiteStore) -> None:
    # Insert low, high, medium so neither insertion order nor alphabetical
    # order matches the expected result; only an explicit rank does.
    await store.create_task(title="low one", description="", priority="low", due_date=None)
    await store.create_task(title="high one", description="", priority="high", due_date=None)
    await store.create_task(title="medium one", description="", priority="medium", due_date=None)

    tasks = await store.list_tasks(status=None, priority=None)

    assert [t.priority for t in tasks] == ["high", "medium", "low"]


async def test_list_tasks_orders_same_priority_by_due_date(store: SQLiteStore) -> None:
    # Within one priority, the earlier due_date wins (the secondary sort key).
    await store.create_task(title="later", description="", priority="high", due_date="2026-06-20")
    await store.create_task(title="earlier", description="", priority="high", due_date="2026-06-10")

    tasks = await store.list_tasks(status=None, priority=None)

    assert [t.title for t in tasks] == ["earlier", "later"]


async def test_list_tasks_sorts_unknown_priority_last(store: SQLiteStore) -> None:
    # The store does not constrain priority values; an unexpected one sorts last.
    await store.create_task(title="weird", description="", priority="urgent", due_date=None)
    await store.create_task(title="normal", description="", priority="low", due_date=None)

    tasks = await store.list_tasks(status=None, priority=None)

    assert [t.title for t in tasks] == ["normal", "weird"]


async def test_update_task(store: SQLiteStore) -> None:
    task = await store.create_task(title="Old", description="", priority="low", due_date=None)
    updated = await store.update_task(
        task.id, status="in_progress", title="New", description=None, priority=None, due_date=None
    )
    assert updated is not None
    assert updated.title == "New"
    assert updated.status == "in_progress"
    assert updated.priority == "low"


async def test_update_task_returns_none_for_missing_id(store: SQLiteStore) -> None:
    result = await store.update_task(
        999, status="done", title=None, description=None, priority=None, due_date=None
    )
    assert result is None


async def test_delete_task(store: SQLiteStore) -> None:
    task = await store.create_task(title="Doomed", description="", priority="high", due_date=None)
    deleted = await store.delete_task(task.id)
    assert deleted is True
    tasks = await store.list_tasks(status=None, priority=None)
    assert tasks == []


async def test_delete_missing_task_returns_false(store: SQLiteStore) -> None:
    assert await store.delete_task(999) is False


# --- Notes ---


async def test_create_and_list_note(store: SQLiteStore) -> None:
    note = await store.create_note(title="Meeting notes", content="Discussed roadmap.", tags="work")
    assert note.id > 0
    assert note.title == "Meeting notes"
    assert note.tags == "work"

    notes = await store.list_notes(query=None)
    assert len(notes) == 1


async def test_list_notes_search(store: SQLiteStore) -> None:
    await store.create_note(title="Shopping list", content="Eggs, milk", tags="")
    await store.create_note(title="Project ideas", content="Build a rocket", tags="ideas")

    results = await store.list_notes(query="rocket")
    assert len(results) == 1
    assert results[0].title == "Project ideas"


async def test_update_note(store: SQLiteStore) -> None:
    note = await store.create_note(title="Draft", content="Old content", tags="")
    updated = await store.update_note(note.id, title=None, content="New content", tags="revised")
    assert updated is not None
    assert updated.content == "New content"
    assert updated.tags == "revised"
    assert updated.title == "Draft"


async def test_delete_note(store: SQLiteStore) -> None:
    note = await store.create_note(title="Temp", content="...", tags="")
    assert await store.delete_note(note.id) is True
    assert await store.list_notes(query=None) == []


async def test_delete_missing_note_returns_false(store: SQLiteStore) -> None:
    assert await store.delete_note(999) is False


async def test_search_notes_ranks_by_relevance(store: SQLiteStore) -> None:
    await store.create_note(title="Shopping list", content="Eggs, milk", tags="")
    await store.create_note(title="Project ideas", content="Build a rocket", tags="ideas")
    results = await store.search_notes(query="rocket", limit=20)
    assert len(results) == 1
    assert results[0].title == "Project ideas"


async def test_search_notes_prefix_matches(store: SQLiteStore) -> None:
    await store.create_note(title="Dentist", content="Teeth cleaning appointment", tags="")
    results = await store.search_notes(query="appoint", limit=20)
    assert len(results) == 1
    assert results[0].title == "Dentist"


async def test_search_notes_reflects_updates_and_deletes(store: SQLiteStore) -> None:
    note = await store.create_note(title="Draft", content="placeholder text", tags="")
    assert await store.search_notes(query="placeholder", limit=20)
    await store.update_note(note.id, title=None, content="rocket science", tags=None)
    assert not await store.search_notes(query="placeholder", limit=20)
    assert await store.search_notes(query="rocket", limit=20)
    await store.delete_note(note.id)
    assert not await store.search_notes(query="rocket", limit=20)


async def test_search_notes_empty_query_returns_nothing(store: SQLiteStore) -> None:
    await store.create_note(title="Anything", content="content", tags="")
    assert await store.search_notes(query="   ", limit=20) == []


async def test_search_notes_backfills_preexisting_notes(tmp_path: Path) -> None:
    db_path = tmp_path / "backfill.db"
    store = SQLiteStore(db_path)
    await store.create_note(title="Legacy", content="rocket science", tags="")
    # Simulate a DB written before the FTS index existed: drop it and its triggers,
    # then reopen so _init_note_search recreates and rebuilds the index.
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            "DROP TRIGGER IF EXISTS notes_fts_insert;"
            "DROP TRIGGER IF EXISTS notes_fts_update;"
            "DROP TRIGGER IF EXISTS notes_fts_delete;"
            "DROP TABLE IF EXISTS notes_fts;"
        )
    reopened = SQLiteStore(db_path)
    results = await reopened.search_notes(query="rocket", limit=20)
    assert len(results) == 1
    assert results[0].title == "Legacy"


async def test_search_notes_reindexes_when_triggers_drift(tmp_path: Path) -> None:
    db_path = tmp_path / "drift.db"
    SQLiteStore(db_path)
    # Drop a sync trigger, then write a note directly so it bypasses the index.
    with sqlite3.connect(db_path) as conn:
        conn.execute("DROP TRIGGER IF EXISTS notes_fts_insert")
        conn.execute(
            "INSERT INTO notes (title, content, tags, created_at, updated_at) "
            "VALUES ('Orphan', 'rocket science', '', '2026-01-01', '2026-01-01')"
        )
    # Reopening rebuilds the index from the notes table, so the orphan is found.
    reopened = SQLiteStore(db_path)
    results = await reopened.search_notes(query="rocket", limit=20)
    assert any(note.title == "Orphan" for note in results)


async def test_search_notes_ranks_more_term_matches_higher(store: SQLiteStore) -> None:
    await store.create_note(title="One term", content="just a rocket", tags="")
    await store.create_note(title="Two terms", content="a rocket and a museum", tags="")
    results = await store.search_notes(query="rocket museum", limit=20)
    assert results[0].title == "Two terms"


async def test_search_notes_falls_back_to_substring_without_fts5(store: SQLiteStore) -> None:
    await store.create_note(title="Project", content="Build a rocket", tags="")
    store._search_available = False  # simulate a SQLite build without FTS5
    results = await store.search_notes(query="rocket", limit=20)
    assert len(results) == 1
    assert results[0].title == "Project"


# --- Calendar events ---


async def test_create_and_list_event(store: SQLiteStore) -> None:
    event = await store.create_event(
        title="Team standup",
        start_time="2026-06-10T09:00",
        end_time="2026-06-10T09:30",
        description="Daily sync",
        location="Room A",
    )
    assert event.id > 0
    assert event.title == "Team standup"
    assert event.end_time == "2026-06-10T09:30"
    assert event.location == "Room A"

    events = await store.list_events(from_date=None, to_date=None)
    assert len(events) == 1


async def test_list_events_date_filter(store: SQLiteStore) -> None:
    await store.create_event(
        title="Past", start_time="2026-01-01T10:00", end_time=None, description="", location=None
    )
    await store.create_event(
        title="Future", start_time="2026-12-01T10:00", end_time=None, description="", location=None
    )

    results = await store.list_events(from_date="2026-06-01", to_date=None)
    assert len(results) == 1
    assert results[0].title == "Future"


async def test_delete_event(store: SQLiteStore) -> None:
    event = await store.create_event(
        title="Cancelled",
        start_time="2026-07-01T10:00",
        end_time=None,
        description="",
        location=None,
    )
    assert await store.delete_event(event.id) is True
    assert await store.list_events(from_date=None, to_date=None) == []


async def test_delete_missing_event_returns_false(store: SQLiteStore) -> None:
    assert await store.delete_event(999) is False


async def test_schema_persists_across_instances(tmp_path: Path) -> None:
    db = tmp_path / "persist.db"
    s1 = SQLiteStore(db)
    await s1.create_task(title="Persistent", description="", priority="medium", due_date=None)

    s2 = SQLiteStore(db)
    tasks = await s2.list_tasks(status=None, priority=None)
    assert len(tasks) == 1
    assert tasks[0].title == "Persistent"


# --- Memory blocks ---


async def test_set_and_list_memory_block(store: SQLiteStore) -> None:
    block = await store.set_memory_block("profile", content="Michi likes Python")
    assert block.label == "profile"
    blocks = await store.list_memory_blocks()
    assert len(blocks) == 1
    assert blocks[0].content == "Michi likes Python"


async def test_set_memory_block_upserts_on_label(store: SQLiteStore) -> None:
    await store.set_memory_block("profile", content="old")
    await store.set_memory_block("profile", content="new")
    blocks = await store.list_memory_blocks()
    assert len(blocks) == 1
    assert blocks[0].content == "new"


async def test_delete_memory_block(store: SQLiteStore) -> None:
    await store.set_memory_block("temp", content="x")
    assert await store.delete_memory_block("temp") is True
    assert await store.list_memory_blocks() == []


async def test_delete_missing_memory_block_returns_false(store: SQLiteStore) -> None:
    assert await store.delete_memory_block("ghost") is False


# --- Conversation summary (episodic memory) ---


async def test_conversation_summary_defaults_to_empty(store: SQLiteStore) -> None:
    assert await store.get_conversation_summary() == ""


async def test_conversation_summary_roundtrip_and_upsert(store: SQLiteStore) -> None:
    await store.set_conversation_summary("gist of session one")
    assert await store.get_conversation_summary() == "gist of session one"
    await store.set_conversation_summary("updated gist")
    assert await store.get_conversation_summary() == "updated gist"


async def test_conversation_summary_persists_across_store_instances(tmp_path: Path) -> None:
    db_path = tmp_path / "persist.db"
    await SQLiteStore(db_path).set_conversation_summary("remembered")
    # A brand-new store over the same file (a fresh process) still sees it.
    assert await SQLiteStore(db_path).get_conversation_summary() == "remembered"
