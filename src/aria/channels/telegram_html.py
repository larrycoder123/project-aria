"""Markdown-to-Telegram-HTML conversion for outgoing bot messages.

LLM replies arrive as standard Markdown, but Telegram renders only its own
HTML subset and would show literal `**` asterisks otherwise. This converts
the common constructs (bold, italic, inline code, fenced code blocks, links,
headers) and HTML-escapes everything else, so arbitrary tool output can
never break the message markup.
"""

import html
import re

_FENCED_CODE = re.compile(r"```[a-zA-Z0-9]*\n?(.*?)```", re.DOTALL)
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
# Conservative on purpose: requires non-space content directly inside the
# asterisks and no word character outside, so "2 * 3" and "* bullet" survive.
_ITALIC = re.compile(r"(?<![\w*])\*([^\s*](?:[^*\n]*[^\s*])?)\*(?![\w*])")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_HEADER = re.compile(r"^#{1,6}\s+(.+?)\s*$", re.MULTILINE)


def to_telegram_html(text: str) -> str:
    """Convert Markdown text to Telegram-safe HTML."""
    parts: list[str] = []
    for index, segment in enumerate(_FENCED_CODE.split(text)):
        if index % 2:  # odd indices are the captured code-block bodies
            parts.append(f"<pre>{html.escape(segment.strip('\n'))}</pre>")
        else:
            parts.append(_convert_inline(segment))
    return "".join(parts)


def _convert_inline(segment: str) -> str:
    parts: list[str] = []
    for index, piece in enumerate(_INLINE_CODE.split(segment)):
        if index % 2:  # odd indices are the captured inline-code bodies
            parts.append(f"<code>{html.escape(piece)}</code>")
        else:
            escaped = html.escape(piece)
            escaped = _LINK.sub(r'<a href="\2">\1</a>', escaped)
            escaped = _BOLD.sub(r"<b>\1</b>", escaped)
            escaped = _ITALIC.sub(r"<i>\1</i>", escaped)
            escaped = _HEADER.sub(r"<b>\1</b>", escaped)
            parts.append(escaped)
    return "".join(parts)
