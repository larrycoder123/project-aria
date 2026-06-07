"""Google Calendar connector — thin wrapper around the Calendar REST API."""

from typing import Any

from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError

from aria.connectors.google_auth import GoogleAuthManager


class GCalendarError(Exception):
    """Raised when a Google Calendar API call fails."""


class GCalendarConnector:
    """Wraps Google Calendar API v3 with simple, typed methods."""

    def __init__(self, auth: GoogleAuthManager) -> None:
        self._auth = auth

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
                # RFC3339 requires a time component — append T00:00:00Z if only a date
                kwargs["timeMin"] = from_date if "T" in from_date else f"{from_date}T00:00:00Z"
            if to_date:
                kwargs["timeMax"] = to_date if "T" in to_date else f"{to_date}T23:59:59Z"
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
            # Accept both date-only (YYYY-MM-DD) and full datetime (YYYY-MM-DDTHH:MM)
            if "T" in start:
                start_field = {"dateTime": start, "timeZone": "UTC"}
                end_field = {"dateTime": end or start, "timeZone": "UTC"}
            else:
                start_field = {"date": start}
                end_field = {"date": end or start}
            body: dict[str, Any] = {
                "summary": title,
                "start": start_field,
                "end": end_field,
            }
            if description:
                body["description"] = description
            if location:
                body["location"] = location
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
