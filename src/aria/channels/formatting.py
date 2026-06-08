"""Plain-text helpers shared by the terminal and Telegram channels.

A tool's arguments and result are truncated so a large file read or email list
can't flood the channel, and a failed tool is labelled distinctly from a
successful one.
"""

from aria.models import ToolResult

_MAX_DISPLAY_CHARS = 500


def truncate(text: str) -> str:
    """Trim text to a display-friendly length, noting how much was hidden."""
    text = text.strip()
    if len(text) <= _MAX_DISPLAY_CHARS:
        return text
    return f"{text[:_MAX_DISPLAY_CHARS]}… (+{len(text) - _MAX_DISPLAY_CHARS} more chars)"


def format_tool_result(result: ToolResult) -> str:
    """Render a tool result on one line, marked clearly when it failed."""
    label = "tool error" if result.is_error else "tool result"
    return f"{label}: {truncate(result.content)}"
