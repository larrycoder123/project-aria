"""Tests for BaseChannel's default event rendering (used by the terminal channel)."""

from aria.channels.base import BaseChannel
from aria.events import (
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
)
from aria.models import ToolCall, ToolResult


class _CaptureChannel(BaseChannel):
    """Records (text, style) pairs instead of writing to a real terminal."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str | None]] = []

    async def send_text(self, text: str, *, end: str = "\n", style: str | None = None) -> None:
        self.sent.append((text, style))


async def test_render_event_tool_line_omits_raw_args() -> None:
    channel = _CaptureChannel()
    call = ToolCall(id="c1", name="create_task", arguments='{"title": "demo"}')

    await channel.render_event(ToolCallRequested(tool_call=call))
    await channel.render_event(ToolCallStarted(tool_call=call))

    # One clean dim line naming the tool, with no JSON args in the transcript.
    assert channel.sent == [("\n→ create_task", "dim")]


async def test_render_event_shows_tool_result() -> None:
    channel = _CaptureChannel()
    result = ToolResult(tool_call_id="c1", content="Task created", is_error=False)

    await channel.render_event(ToolCallCompleted(result=result))

    assert len(channel.sent) == 1
    text, style = channel.sent[0]
    assert "Task created" in text
    assert style == "dim"


async def test_render_event_marks_tool_error_red() -> None:
    channel = _CaptureChannel()
    result = ToolResult(tool_call_id="c1", content="boom", is_error=True)

    await channel.render_event(ToolCallCompleted(result=result))

    _text, style = channel.sent[0]
    assert style == "red"
