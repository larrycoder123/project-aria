"""Calendar event management tools."""

from aria.models import ToolCall, ToolResult, ToolSchema
from aria.storage.models import CalendarEvent
from aria.storage.protocol import Store
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def _format_event(event: CalendarEvent) -> str:
    time_range = event.start_time
    if event.end_time:
        time_range += f" → {event.end_time}"
    location = f"  location: {event.location}" if event.location else ""
    desc = f"\n  {event.description}" if event.description else ""
    return f"[{event.id}] {event.title}  {time_range}{location}{desc}"


class CreateEvent:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="create_event",
        description="Create a calendar event and save it persistently.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Event title."},
                "start_time": {
                    "type": "string",
                    "description": "Start date/time in ISO format, e.g. '2026-06-10T14:00'.",
                },
                "end_time": {
                    "type": "string",
                    "description": "Optional end date/time in ISO format.",
                },
                "description": {"type": "string", "description": "Optional description."},
                "location": {"type": "string", "description": "Optional location."},
            },
            "required": ["title", "start_time"],
        },
    )

    def __init__(self, store: Store) -> None:
        self._store = store

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            title = args.required_string("title")
            start_time = args.required_string("start_time")
            end_time = args.optional_string("end_time")
            description = args.optional_string("description") or ""
            location = args.optional_string("location")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            event = await self._store.create_event(
                title=title,
                start_time=start_time,
                end_time=end_time,
                description=description,
                location=location,
            )
        except Exception as exc:
            return tool_error(call, f"create_event failed: {exc}")
        return tool_ok(call, f"Event created:\n{_format_event(event)}")


class ListEvents:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="list_events",
        description="List calendar events, optionally filtered by date range.",
        parameters={
            "type": "object",
            "properties": {
                "from_date": {
                    "type": "string",
                    "description": "Optional start of range (ISO date or datetime).",
                },
                "to_date": {
                    "type": "string",
                    "description": "Optional end of range (ISO date or datetime).",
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
            from_date = args.optional_string("from_date")
            to_date = args.optional_string("to_date")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            events = await self._store.list_events(from_date=from_date, to_date=to_date)
        except Exception as exc:
            return tool_error(call, f"list_events failed: {exc}")
        if not events:
            return tool_ok(call, "No events found.")
        lines = [f"{len(events)} event(s):"] + [_format_event(e) for e in events]
        return tool_ok(call, "\n".join(lines))


class DeleteEvent:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="delete_event",
        description="Permanently delete a calendar event by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "integer", "description": "Event ID to delete."},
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
            deleted = await self._store.delete_event(id_val)
        except Exception as exc:
            return tool_error(call, f"delete_event failed: {exc}")
        if not deleted:
            return tool_error(call, f"event {id_val} not found")
        return tool_ok(call, f"Event {id_val} deleted.")
