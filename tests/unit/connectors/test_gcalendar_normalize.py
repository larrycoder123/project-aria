"""Tests for RFC3339 normalization of model-supplied calendar datetimes."""

from aria.connectors.gcalendar import _rfc3339, _rfc3339_bound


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
