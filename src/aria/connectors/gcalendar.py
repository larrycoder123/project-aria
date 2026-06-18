"""Google Calendar connector — thin wrapper around the Calendar REST API."""

from typing import Any

from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from aria.connectors.google_auth import GoogleAuthManager


class GCalendarError(Exception):
    """Raised when a Google Calendar API call fails."""


def _rfc3339(value: str) -> str:
    """Append missing seconds to a 'YYYY-MM-DDTHH:MM' datetime.

    LLMs routinely emit datetimes without seconds, which the Calendar API
    rejects with a bare 400 Bad Request. Anything already complete (or
    date-only) passes through unchanged.
    """
    if "T" in value and len(value) == len("2026-06-12T09:00"):
        return f"{value}:00"
    return value


def _rfc3339_bound(value: str, *, end_of_day: bool) -> str:
    """Normalize a date or datetime into the RFC3339 timestamp timeMin/timeMax require.

    Date-only values expand to the start or end of that day; datetimes get
    missing seconds and a missing UTC offset filled in.
    """
    if "T" not in value:
        return f"{value}T23:59:59Z" if end_of_day else f"{value}T00:00:00Z"
    value = _rfc3339(value)
    time_part = value.split("T", 1)[1]
    if not (time_part.endswith("Z") or "+" in time_part or "-" in time_part):
        return f"{value}Z"
    return value


def _event_body(
    *,
    title: str,
    start: str,
    end: str | None,
    description: str,
    location: str | None,
    timezone: str,
) -> dict[str, Any]:
    """Build the Calendar API event body from model-supplied fields.

    A datetime without an explicit offset is interpreted in `timezone` (the
    user's configured zone), so "13:00" means 13:00 local, not 13:00 UTC. This
    is the fix for events landing hours off: previously naive times were tagged
    UTC. Date-only values stay all-day (no timeZone). An offset already present
    in the datetime still wins, so unambiguous inputs are untouched.
    """
    if "T" in start:
        start_field: dict[str, str] = {"dateTime": _rfc3339(start), "timeZone": timezone}
        end_field: dict[str, str] = {"dateTime": _rfc3339(end or start), "timeZone": timezone}
    else:
        start_field = {"date": start}
        end_field = {"date": end or start}
    body: dict[str, Any] = {"summary": title, "start": start_field, "end": end_field}
    if description:
        body["description"] = description
    if location:
        body["location"] = location
    return body


class GCalendarConnector:
    """Wraps Google Calendar API v3 with simple, typed methods."""

    def __init__(self, auth: GoogleAuthManager, *, timezone: str = "UTC") -> None:
        self._auth = auth
        # IANA zone used to interpret naive datetimes the model emits (e.g.
        # "Europe/Vienna"); defaults to UTC when the user has not set one.
        self._timezone = timezone

    def _service(self) -> Resource:
        return build("calendar", "v3", credentials=self._auth.get_credentials())

    def list_events(
        self, *, from_date: str | None = None, to_date: str | None = None, max_results: int = 20
    ) -> list[dict[str, Any]]:
        """Return list of events: {id, summary, start, end, location, description}."""
        try:
            svc = self._service()
            kwargs: dict[str, Any] = {
                "calendarId": "primary",
                "maxResults": max_results,
                "singleEvents": True,
                "orderBy": "startTime",
            }
            if from_date:
                kwargs["timeMin"] = _rfc3339_bound(from_date, end_of_day=False)
            if to_date:
                kwargs["timeMax"] = _rfc3339_bound(to_date, end_of_day=True)
            resp = svc.events().list(**kwargs).execute()
            events = []
            for item in resp.get("items", []):
                start = item.get("start", {})
                end = item.get("end", {})
                events.append(
                    {
                        "id": item["id"],
                        "summary": item.get("summary", "(no title)"),
                        "start": start.get("dateTime") or start.get("date", ""),
                        "end": end.get("dateTime") or end.get("date", ""),
                        "location": item.get("location", ""),
                        "description": item.get("description", ""),
                    }
                )
            return events
        except HttpError as exc:
            raise GCalendarError(str(exc)) from exc

    def create_event(
        self,
        *,
        title: str,
        start: str,
        end: str | None = None,
        description: str = "",
        location: str | None = None,
    ) -> dict[str, Any]:
        """Create an event on the primary calendar, return the created event dict."""
        try:
            svc = self._service()
            body = _event_body(
                title=title,
                start=start,
                end=end,
                description=description,
                location=location,
                timezone=self._timezone,
            )
            created = svc.events().insert(calendarId="primary", body=body).execute()
            return {
                "id": created["id"],
                "summary": created.get("summary", ""),
                "start": created.get("start", {}).get("dateTime")
                or created.get("start", {}).get("date", ""),
                "end": created.get("end", {}).get("dateTime")
                or created.get("end", {}).get("date", ""),
                "htmlLink": created.get("htmlLink", ""),
            }
        except HttpError as exc:
            raise GCalendarError(str(exc)) from exc

    def delete_event(self, event_id: str) -> bool:
        """Delete an event by ID. Returns True on success."""
        try:
            svc = self._service()
            svc.events().delete(calendarId="primary", eventId=event_id).execute()
            return True
        except HttpError as exc:
            if exc.resp.status == 404:
                return False
            raise GCalendarError(str(exc)) from exc
