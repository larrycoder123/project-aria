"""Tests for shared channel formatting helpers."""

from aria.channels.formatting import format_tool_result, truncate
from aria.models import ToolResult


def test_truncate_keeps_short_text() -> None:
    assert truncate("hello") == "hello"


def test_truncate_trims_long_text_and_notes_remainder() -> None:
    out = truncate("x" * 600)
    assert out.startswith("x" * 500)
    assert "(+100 more chars)" in out


def test_format_tool_result_labels_success() -> None:
    result = ToolResult(tool_call_id="1", content="3 tasks", is_error=False)
    assert format_tool_result(result) == "tool result: 3 tasks"


def test_format_tool_result_labels_error() -> None:
    result = ToolResult(tool_call_id="1", content="not found", is_error=True)
    assert format_tool_result(result) == "tool error: not found"
