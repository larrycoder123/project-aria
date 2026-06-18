"""Tests for RFC3339 normalization of model-supplied calendar datetimes."""

from aria.connectors.gcalendar import _event_body, _rfc3339, _rfc3339_bound


def test_rfc3339_appends_missing_seconds() -> None:
    assert _rfc3339("2026-06-12T09:00") == "2026-06-12T09:00:00"


def test_rfc3339_leaves_complete_values_alone() -> None:
    assert _rfc3339("2026-06-12T09:00:00") == "2026-06-12T09:00:00"
    assert _rfc3339("2026-06-12T09:00:00Z") == "2026-06-12T09:00:00Z"
    assert _rfc3339("2026-06-12") == "2026-06-12"


def test_bound_expands_date_only_values() -> None:
    assert _rfc3339_bound("2026-06-12", end_of_day=False) == "2026-06-12T00:00:00Z"
    assert _rfc3339_bound("2026-06-12", end_of_day=True) == "2026-06-12T23:59:59Z"


def test_bound_fills_seconds_and_utc_offset() -> None:
    assert _rfc3339_bound("2026-06-12T09:00", end_of_day=False) == "2026-06-12T09:00:00Z"


def test_bound_keeps_existing_offset() -> None:
    assert _rfc3339_bound("2026-06-12T09:00:00+02:00", end_of_day=False) == (
        "2026-06-12T09:00:00+02:00"
    )
    assert _rfc3339_bound("2026-06-12T09:00:00Z", end_of_day=True) == "2026-06-12T09:00:00Z"


def test_event_body_tags_naive_datetime_with_configured_zone() -> None:
    # The bug: a naive "13:00" was tagged UTC, landing the event hours off. It
    # must instead be interpreted in the user's configured zone.
    body = _event_body(
        title="Lunch",
        start="2026-06-19T13:00",
        end=None,
        description="",
        location=None,
        timezone="Europe/Vienna",
    )
    assert body["start"] == {"dateTime": "2026-06-19T13:00:00", "timeZone": "Europe/Vienna"}
    assert body["end"] == {"dateTime": "2026-06-19T13:00:00", "timeZone": "Europe/Vienna"}
    assert body["summary"] == "Lunch"
    assert "description" not in body and "location" not in body


def test_event_body_keeps_date_only_all_day() -> None:
    body = _event_body(
        title="Holiday",
        start="2026-06-19",
        end=None,
        description="",
        location=None,
        timezone="Europe/Vienna",
    )
    # All-day events carry no timeZone.
    assert body["start"] == {"date": "2026-06-19"}
    assert body["end"] == {"date": "2026-06-19"}


def test_event_body_includes_optional_fields_and_end() -> None:
    body = _event_body(
        title="Sync",
        start="2026-06-19T13:00",
        end="2026-06-19T14:00",
        description="agenda",
        location="Room 1",
        timezone="UTC",
    )
    assert body["end"] == {"dateTime": "2026-06-19T14:00:00", "timeZone": "UTC"}
    assert body["description"] == "agenda"
    assert body["location"] == "Room 1"
