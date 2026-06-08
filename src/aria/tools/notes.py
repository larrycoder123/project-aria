"""Note management tools."""

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.storage.models import Note
from aria.storage.protocol import Store
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def _format_note(note: Note) -> str:
    tags = f"  tags: {note.tags}" if note.tags else ""
    return f"[{note.id}] {note.title}{tags}\n{note.content}"


def _format_note_summary(note: Note) -> str:
    tags = f" [{note.tags}]" if note.tags else ""
    preview = note.content[:80].replace("\n", " ")
    if len(note.content) > 80:
        preview += "…"
    return f"[{note.id}] {note.title}{tags}: {preview}"


class CreateNote:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="create_note",
        description="Create a new note and save it persistently.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Note title."},
                "content": {"type": "string", "description": "Note body text."},
                "tags": {
                    "type": "string",
                    "description": "Optional comma-separated tags (e.g. 'work,ideas').",
                },
            },
            "required": ["title", "content"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            title = args.required_string("title")
            content = args.required_string("content")
            tags = args.optional_string("tags") or ""
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            note = await self._store.create_note(title=title, content=content, tags=tags)
        except Exception as exc:
            return tool_error(call, f"create_note failed: {exc}")
        return tool_ok(call, f"Note created:\n{_format_note(note)}")


class ListNotes:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="list_notes",
        description="List notes, optionally searching by keyword across title, content, and tags.",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional keyword to search for.",
                },
            },
            "required": [],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            query = args.optional_string("query")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            notes = await self._store.list_notes(query=query)
        except Exception as exc:
            return tool_error(call, f"list_notes failed: {exc}")
        if not notes:
            return tool_ok(call, "No notes found.")
        lines = [f"{len(notes)} note(s):"] + [_format_note_summary(n) for n in notes]
        return tool_ok(call, "\n".join(lines))


class SearchNotes:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="search_notes",
        description=(
            "Search notes by relevance, best matches first. Prefer this over "
            "list_notes for recalling notes by keyword from a large collection."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Keywords to match across note titles, content, and tags.",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum number of results to return (default 20).",
                },
            },
            "required": ["query"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            query = args.required_string("query")
            limit = args.optional_int("limit", minimum=1) or 20
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            notes = await self._store.search_notes(query=query, limit=limit)
        except Exception as exc:
            return tool_error(call, f"search_notes failed: {exc}")
        if not notes:
            return tool_ok(call, f"No notes matched '{query}'.")
        lines = [f"{len(notes)} note(s) matching '{query}':"] + [
            _format_note_summary(n) for n in notes
        ]
        return tool_ok(call, "\n".join(lines))


class UpdateNote:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="update_note",
        description="Update the title, content, or tags of an existing note by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Note ID to update."},
                "title": {"type": "string", "description": "New title."},
                "content": {"type": "string", "description": "New content."},
                "tags": {"type": "string", "description": "New comma-separated tags."},
            },
            "required": ["id"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            id_val = args.optional_int("id", minimum=1)
            if id_val is None:
                return invalid_arguments(call, ArgumentError("missing required argument: id"))
            title = args.optional_string("title")
            content = args.optional_string("content")
            tags = args.optional_string("tags")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            note = await self._store.update_note(id_val, title=title, content=content, tags=tags)
        except Exception as exc:
            return tool_error(call, f"update_note failed: {exc}")
        if note is None:
            return tool_error(call, f"note {id_val} not found")
        return tool_ok(call, f"Note updated:\n{_format_note(note)}")


class DeleteNote:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="delete_note",
        description="Permanently delete a note by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Note ID to delete."},
            },
            "required": ["id"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            id_val = args.optional_int("id", minimum=1)
            if id_val is None:
                return invalid_arguments(call, ArgumentError("missing required argument: id"))
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            deleted = await self._store.delete_note(id_val)
        except Exception as exc:
            return tool_error(call, f"delete_note failed: {exc}")
        if not deleted:
            return tool_error(call, f"note {id_val} not found")
        return tool_ok(call, f"Note {id_val} deleted.")
