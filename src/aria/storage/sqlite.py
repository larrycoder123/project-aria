"""SQLite-backed Store implementation."""

import logging
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import aiosqlite

from aria.storage.models import CalendarEvent, MemoryBlock, Note, Task

_logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(UTC).isoformat()


# Priority is stored as text, so ordering by the column sorts it
# alphabetically (high, low, medium), not by urgency. Rank explicitly: high first.
_TASK_ORDER = (
    "ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 "
    "WHEN 'low' THEN 2 ELSE 3 END, due_date ASC, created_at ASC"
)


def _to_fts_query(text: str) -> str:
    """Build a safe FTS5 MATCH expression from free text.

    Each whitespace-separated token is quoted so punctuation can't break the
    query syntax and given a prefix wildcard so partial words match; tokens are
    OR-ed so any term can hit, while bm25 ranks notes matching more terms higher.
    Returns "" when the text has no usable tokens.
    """
    tokens: list[str] = []
    for raw in text.split():
        cleaned = raw.replace('"', "")
        if cleaned:
            tokens.append(f'"{cleaned}"*')
    return " OR ".join(tokens)


class SQLiteStore:
    """Persists tasks, notes, and calendar events in a local SQLite database."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._search_available = self._init_schema()

    def _init_schema(self) -> bool:
        with sqlite3.connect(self._db_path) as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status      TEXT NOT NULL DEFAULT 'todo',
                    priority    TEXT NOT NULL DEFAULT 'medium',
                    due_date    TEXT,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS notes (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT NOT NULL,
                    content     TEXT NOT NULL,
                    tags        TEXT NOT NULL DEFAULT '',
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    start_time  TEXT NOT NULL,
                    end_time    TEXT,
                    location    TEXT,
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memory_blocks (
                    label       TEXT PRIMARY KEY,
                    content     TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversation_summary (
                    id          INTEGER PRIMARY KEY CHECK (id = 1),
                    content     TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );
            """)
            return self._init_note_search(conn)

    def _init_note_search(self, conn: sqlite3.Connection) -> bool:
        """Mirror notes into an FTS5 index kept in sync by triggers.

        Uses an external-content FTS5 table (content='notes'), so note text is
        not duplicated; the triggers forward every insert, update, and delete.
        The index is rebuilt from the notes table on every startup, which is
        cheap at personal scale and keeps it correct even if it ever drifts (for
        example if a trigger were dropped by hand or by a future migration).

        Returns False when this SQLite build lacks the FTS5 module, so the store
        falls back to substring search instead of aborting the whole app.
        """
        try:
            conn.executescript("""
                CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
                    title, content, tags, content='notes', content_rowid='id'
                );
                CREATE TRIGGER IF NOT EXISTS notes_fts_insert AFTER INSERT ON notes BEGIN
                    INSERT INTO notes_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;
                CREATE TRIGGER IF NOT EXISTS notes_fts_delete AFTER DELETE ON notes BEGIN
                    INSERT INTO notes_fts(notes_fts, rowid, title, content, tags)
                    VALUES ('delete', old.id, old.title, old.content, old.tags);
                END;
                CREATE TRIGGER IF NOT EXISTS notes_fts_update AFTER UPDATE ON notes BEGIN
                    INSERT INTO notes_fts(notes_fts, rowid, title, content, tags)
                    VALUES ('delete', old.id, old.title, old.content, old.tags);
                    INSERT INTO notes_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;
                INSERT INTO notes_fts(notes_fts) VALUES ('rebuild');
            """)
        except sqlite3.OperationalError as exc:
            _logger.warning(
                "SQLite FTS5 unavailable (%s); search_notes will fall back to substring matching",
                exc,
            )
            return False
        return True

    # --- Tasks ---

    async def create_task(
        self, *, title: str, description: str, priority: str, due_date: str | None
    ) -> Task:
        now = _now()
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "INSERT INTO tasks "
                "(title, description, priority, due_date, status, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 'todo', ?, ?)",
                (title, description, priority, due_date, now, now),
            )
            await db.commit()
            assert cursor.lastrowid is not None
            row_id = cursor.lastrowid
        return Task(
            id=row_id,
            title=title,
            description=description,
            status="todo",
            priority=priority,
            due_date=due_date,
            created_at=now,
            updated_at=now,
        )

    async def list_tasks(self, *, status: str | None, priority: str | None) -> list[Task]:
        clauses: list[str] = []
        params: list[object] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        if priority is not None:
            clauses.append("priority = ?")
            params.append(priority)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                f"SELECT * FROM tasks {where} {_TASK_ORDER}",
                params,
            ) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_task(row) for row in rows]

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
        updates: dict[str, object] = {}
        if status is not None:
            updates["status"] = status
        if title is not None:
            updates["title"] = title
        if description is not None:
            updates["description"] = description
        if priority is not None:
            updates["priority"] = priority
        if due_date is not None:
            updates["due_date"] = due_date
        now = _now()
        updates["updated_at"] = now
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        params: list[object] = [*updates.values(), id]
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", params)
            await db.commit()
            async with db.execute("SELECT * FROM tasks WHERE id = ?", (id,)) as cursor:
                row = await cursor.fetchone()
        return _row_to_task(row) if row is not None else None

    async def delete_task(self, id: int) -> bool:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("DELETE FROM tasks WHERE id = ?", (id,))
            await db.commit()
            return cursor.rowcount > 0

    # --- Notes ---

    async def create_note(self, *, title: str, content: str, tags: str) -> Note:
        now = _now()
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "INSERT INTO notes (title, content, tags, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (title, content, tags, now, now),
            )
            await db.commit()
            assert cursor.lastrowid is not None
            row_id = cursor.lastrowid
        return Note(
            id=row_id, title=title, content=content, tags=tags, created_at=now, updated_at=now
        )

    async def list_notes(self, *, query: str | None) -> list[Note]:
        if query:
            pattern = f"%{query}%"
            sql = (
                "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? OR tags LIKE ?"
                " ORDER BY updated_at DESC"
            )
            params: tuple[object, ...] = (pattern, pattern, pattern)
        else:
            sql = "SELECT * FROM notes ORDER BY updated_at DESC"
            params = ()
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(sql, params) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_note(row) for row in rows]

    async def update_note(
        self, id: int, *, title: str | None, content: str | None, tags: str | None
    ) -> Note | None:
        updates: dict[str, object] = {}
        if title is not None:
            updates["title"] = title
        if content is not None:
            updates["content"] = content
        if tags is not None:
            updates["tags"] = tags
        now = _now()
        updates["updated_at"] = now
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        params: list[object] = [*updates.values(), id]
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute(f"UPDATE notes SET {set_clause} WHERE id = ?", params)
            await db.commit()
            async with db.execute("SELECT * FROM notes WHERE id = ?", (id,)) as cursor:
                row = await cursor.fetchone()
        return _row_to_note(row) if row is not None else None

    async def delete_note(self, id: int) -> bool:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("DELETE FROM notes WHERE id = ?", (id,))
            await db.commit()
            return cursor.rowcount > 0

    async def search_notes(self, *, query: str, limit: int = 20) -> list[Note]:
        """Search notes, best matches first.

        Uses FTS5 bm25 ranking when available; on a SQLite build without FTS5 it
        falls back to substring matching so search still works, just unranked.
        """
        if not self._search_available:
            return await self._keyword_search_notes(query, limit)
        match = _to_fts_query(query)
        if not match:
            return []
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT notes.* FROM notes "
                "JOIN notes_fts ON notes_fts.rowid = notes.id "
                "WHERE notes_fts MATCH ? ORDER BY bm25(notes_fts) LIMIT ?",
                (match, limit),
            ) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_note(row) for row in rows]

    async def _keyword_search_notes(self, query: str, limit: int) -> list[Note]:
        """Substring fallback for search_notes when FTS5 is unavailable."""
        if not query.strip():
            return []
        pattern = f"%{query}%"
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM notes WHERE title LIKE ? OR content LIKE ? OR tags LIKE ? "
                "ORDER BY updated_at DESC LIMIT ?",
                (pattern, pattern, pattern, limit),
            ) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_note(row) for row in rows]

    # --- Calendar events ---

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
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute(
                "INSERT INTO events "
                "(title, description, start_time, end_time, location, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (title, description, start_time, end_time, location, now, now),
            )
            await db.commit()
            assert cursor.lastrowid is not None
            row_id = cursor.lastrowid
        return CalendarEvent(
            id=row_id,
            title=title,
            description=description,
            start_time=start_time,
            end_time=end_time,
            location=location,
            created_at=now,
            updated_at=now,
        )

    async def list_events(
        self, *, from_date: str | None, to_date: str | None
    ) -> list[CalendarEvent]:
        clauses: list[str] = []
        params: list[object] = []
        if from_date is not None:
            clauses.append("start_time >= ?")
            params.append(from_date)
        if to_date is not None:
            clauses.append("start_time <= ?")
            params.append(to_date)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                f"SELECT * FROM events {where} ORDER BY start_time ASC", params
            ) as cursor:
                rows = await cursor.fetchall()
        return [_row_to_event(row) for row in rows]

    async def delete_event(self, id: int) -> bool:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("DELETE FROM events WHERE id = ?", (id,))
            await db.commit()
            return cursor.rowcount > 0

    # --- Memory blocks ---

    async def list_memory_blocks(self) -> list[MemoryBlock]:
        async with aiosqlite.connect(self._db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM memory_blocks ORDER BY label ASC") as cursor:
                rows = await cursor.fetchall()
        return [_row_to_memory_block(row) for row in rows]

    async def set_memory_block(self, label: str, *, content: str) -> MemoryBlock:
        now = _now()
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO memory_blocks (label, content, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(label) DO UPDATE SET content = excluded.content, "
                "updated_at = excluded.updated_at",
                (label, content, now),
            )
            await db.commit()
        return MemoryBlock(label=label, content=content, updated_at=now)

    async def delete_memory_block(self, label: str) -> bool:
        async with aiosqlite.connect(self._db_path) as db:
            cursor = await db.execute("DELETE FROM memory_blocks WHERE label = ?", (label,))
            await db.commit()
            return cursor.rowcount > 0

    # --- Conversation summary (episodic memory) ---

    async def get_conversation_summary(self) -> str:
        """Return the persisted rolling summary, or '' if none has been saved."""
        async with (
            aiosqlite.connect(self._db_path) as db,
            db.execute("SELECT content FROM conversation_summary WHERE id = 1") as cursor,
        ):
            row = await cursor.fetchone()
        return str(row[0]) if row is not None else ""

    async def set_conversation_summary(self, content: str) -> None:
        """Upsert the single rolling-summary row (one conversation per store)."""
        now = _now()
        async with aiosqlite.connect(self._db_path) as db:
            await db.execute(
                "INSERT INTO conversation_summary (id, content, updated_at) VALUES (1, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET content = excluded.content, "
                "updated_at = excluded.updated_at",
                (content, now),
            )
            await db.commit()


def _row_to_task(row: aiosqlite.Row) -> Task:
    return Task(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        status=row["status"],
        priority=row["priority"],
        due_date=row["due_date"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_note(row: aiosqlite.Row) -> Note:
    return Note(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        tags=row["tags"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_event(row: aiosqlite.Row) -> CalendarEvent:
    return CalendarEvent(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        start_time=row["start_time"],
        end_time=row["end_time"],
        location=row["location"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _row_to_memory_block(row: aiosqlite.Row) -> MemoryBlock:
    return MemoryBlock(
        label=row["label"],
        content=row["content"],
        updated_at=row["updated_at"],
    )
