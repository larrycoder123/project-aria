"""Google Calendar tools: list, create, delete events on the primary calendar."""

import asyncio
from typing import Any

from aria.connectors.gcalendar import GCalendarConnector, GCalendarError
from aria.models import ToolCall, ToolResult, ToolSchema
from aria.tools.arguments import ArgumentError, ToolArgs
from aria.tools.protocol import ToolPermission
from aria.tools.results import invalid_arguments, tool_error, tool_ok


def _format_event(evt: dict[str, Any]) -> str:
    location = f"\n  Location: {evt['location']}" if evt.get("location") else ""
    description = f"\n  {evt['description']}" if evt.get("description") else ""
    return f"[{evt['id']}] {evt['summary']}\n  {evt['start']} → {evt['end']}{location}{description}"


class ListGoogleEvents:
    permission: ToolPermission = "readonly"
    schema: ToolSchema = ToolSchema(
        name="list_google_events",
        description=(
            "List events from Google Calendar (primary calendar). "
            "Filter by date range using from_date and to_date."
        ),
        parameters={
            "type": "object",
            "properties": {
                "from_date": {
                    "type": "string",
                    "description": "Start of date range in YYYY-MM-DD or RFC3339 format.",
                },
                "to_date": {
                    "type": "string",
                    "description": "End of date range in YYYY-MM-DD or RFC3339 format.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum events to return (default: 20).",
                },
            },
            "required": [],
        },
    )

    def __init__(self, connector: GCalendarConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            from_date = args.optional_string("from_date")
            to_date = args.optional_string("to_date")
            max_results = args.int("max_results", default=20, minimum=1)
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            events = await asyncio.to_thread(
                self._connector.list_events,
                from_date=from_date,
                to_date=to_date,
                max_results=min(max_results, 100),
            )
        except GCalendarError as exc:
            return tool_error(call, f"Google Calendar error: {exc}")
        if not events:
            return tool_ok(call, "No events found.")
        lines = [f"{len(events)} event(s):"] + [_format_event(e) for e in events]
        return tool_ok(call, "\n".join(lines))


class CreateGoogleEvent:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="create_google_event",
        description="Create a new event on Google Calendar (primary calendar).",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Event title/summary."},
                "start_time": {
                    "type": "string",
                    "description": (
                        "Start time as YYYY-MM-DDTHH:MM in the user's local timezone "
                        "(no conversion needed), or YYYY-MM-DD for all-day events."
                    ),
                },
                "end_time": {
                    "type": "string",
                    "description": (
                        "End time in the same format as start_time. "
                        "Defaults to start_time if omitted."
                    ),
                },
                "description": {"type": "string", "description": "Optional event description."},
                "location": {"type": "string", "description": "Optional event location."},
            },
            "required": ["title", "start_time"],
        },
    )

    def __init__(self, connector: GCalendarConnector) -> None:
        self._connector = connector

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
            event = await asyncio.to_thread(
                self._connector.create_event,
                title=title,
                start=start_time,
                end=end_time,
                description=description,
                location=location,
            )
        except GCalendarError as exc:
            return tool_error(call, f"Google Calendar error: {exc}")
        return tool_ok(
            call,
            f"Event created: {event['summary']}\n"
            f"  Start: {event['start']}\n"
            f"  End:   {event['end']}\n"
            f"  ID: {event['id']}\n"
            f"  Link: {event.get('htmlLink', '')}",
        )


class DeleteGoogleEvent:
    permission: ToolPermission = "write"
    schema: ToolSchema = ToolSchema(
        name="delete_google_event",
        description="Delete an event from Google Calendar by its ID.",
        parameters={
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "Google Calendar event ID (from list_google_events).",
                },
            },
            "required": ["id"],
        },
    )

    def __init__(self, connector: GCalendarConnector) -> None:
        self._connector = connector

    async def run(self, call: ToolCall) -> ToolResult:
        try:
            args = ToolArgs.from_call(call)
            event_id = args.required_string("id")
        except ArgumentError as exc:
            return invalid_arguments(call, exc)
        try:
            deleted = await asyncio.to_thread(self._connector.delete_event, event_id)
        except GCalendarError as exc:
            return tool_error(call, f"Google Calendar error: {exc}")
        if not deleted:
            return tool_error(call, f"Event {event_id!r} not found.")
        return tool_ok(call, f"Event {event_id!r} deleted.")
