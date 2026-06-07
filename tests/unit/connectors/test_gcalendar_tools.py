"""Tests for Google Calendar tools — FakeGCalendarConnector, no real API calls."""

import json
from typing import Any

from aria.connectors.gcalendar import GCalendarConnector
from aria.models import ToolCall
from aria.tools.google_calendar import CreateGoogleEvent, DeleteGoogleEvent, ListGoogleEvents


def _call(tool: str, args: dict[str, Any]) -> ToolCall:
    return ToolCall(id="t1", name=tool, arguments=json.dumps(args))


class FakeGCalendarConnector(GCalendarConnector):
    """In-memory Google Calendar connector for tool tests."""

    def __init__(self) -> None:
        self._events: dict[str, dict[str, Any]] = {}
        self._next_id = 1

    def list_events(
        self, *, from_date: str | None = None, to_date: str | None = None, max_results: int = 20
    ) -> list[dict[str, Any]]:
        events = list(self._events.values())
        if from_date:
            events = [e for e in events if e["start"] >= from_date]
        if to_date:
            events = [e for e in events if e["start"] <= to_date]
        return events[:max_results]

    def create_event(
        self,
        *,
        title: str,
        start: str,
        end: str | None = None,
        description: str = "",
        location: str | None = None,
    ) -> dict[str, Any]:
        eid = f"evt{self._next_id}"
        self._next_id += 1
        event = {
            "id": eid,
            "summary": title,
            "start": start,
            "end": end or start,
            "location": location or "",
            "description": description,
            "htmlLink": f"https://calendar.google.com/event?eid={eid}",
        }
        self._events[eid] = event
        return event

    def delete_event(self, event_id: str) -> bool:
        return self._events.pop(event_id, None) is not None


async def test_list_events_empty() -> None:
    connector = FakeGCalendarConnector()
    result = await ListGoogleEvents(connector).run(_call("list_google_events", {}))
    assert result.is_error is False
    assert "No events" in result.content


async def test_list_events_returns_events() -> None:
    connector = FakeGCalendarConnector()
    connector.create_event(title="Team Meeting", start="2025-06-10T09:00")
    connector.create_event(title="Lunch", start="2025-06-11T12:00")
    result = await ListGoogleEvents(connector).run(_call("list_google_events", {}))
    assert result.is_error is False
    assert "Team Meeting" in result.content
    assert "Lunch" in result.content


async def test_list_events_date_filter() -> None:
    connector = FakeGCalendarConnector()
    connector.create_event(title="Past", start="2025-01-01T09:00")
    connector.create_event(title="Future", start="2025-12-01T09:00")
    result = await ListGoogleEvents(connector).run(
        _call("list_google_events", {"from_date": "2025-06-01", "to_date": "2025-12-31"})
    )
    assert result.is_error is False
    assert "Future" in result.content
    assert "Past" not in result.content


async def test_create_event_success() -> None:
    connector = FakeGCalendarConnector()
    result = await CreateGoogleEvent(connector).run(
        _call("create_google_event", {"title": "Sprint Review", "start_time": "2025-06-15T14:00"})
    )
    assert result.is_error is False
    assert "Sprint Review" in result.content
    assert len(connector._events) == 1


async def test_create_event_with_all_fields() -> None:
    connector = FakeGCalendarConnector()
    result = await CreateGoogleEvent(connector).run(
        _call(
            "create_google_event",
            {
                "title": "Conf Call",
                "start_time": "2025-06-20T10:00",
                "end_time": "2025-06-20T11:00",
                "description": "Monthly sync",
                "location": "Zoom",
            },
        )
    )
    assert result.is_error is False
    event = list(connector._events.values())[0]
    assert event["location"] == "Zoom"
    assert event["description"] == "Monthly sync"


async def test_create_event_missing_title() -> None:
    connector = FakeGCalendarConnector()
    result = await CreateGoogleEvent(connector).run(
        _call("create_google_event", {"start_time": "2025-06-15T14:00"})
    )
    assert result.is_error is True


async def test_create_event_missing_start_time() -> None:
    connector = FakeGCalendarConnector()
    result = await CreateGoogleEvent(connector).run(
        _call("create_google_event", {"title": "Meeting"})
    )
    assert result.is_error is True


async def test_delete_event_success() -> None:
    connector = FakeGCalendarConnector()
    event = connector.create_event(title="To Delete", start="2025-06-10T09:00")
    result = await DeleteGoogleEvent(connector).run(
        _call("delete_google_event", {"id": event["id"]})
    )
    assert result.is_error is False
    assert len(connector._events) == 0


async def test_delete_event_not_found() -> None:
    connector = FakeGCalendarConnector()
    result = await DeleteGoogleEvent(connector).run(
        _call("delete_google_event", {"id": "nonexistent"})
    )
    assert result.is_error is True
    assert "not found" in result.content


async def test_delete_event_missing_id() -> None:
    connector = FakeGCalendarConnector()
    result = await DeleteGoogleEvent(connector).run(_call("delete_google_event", {}))
    assert result.is_error is True
