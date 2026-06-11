"""Tests for Markdown-to-Telegram-HTML conversion."""

from aria.channels.telegram_html import to_telegram_html


def test_bold_converts() -> None:
    assert to_telegram_html("a **bold** word") == "a <b>bold</b> word"


def test_italic_converts() -> None:
    assert to_telegram_html("an *italic* word") == "an <i>italic</i> word"


def test_multiplication_and_bullets_stay_plain() -> None:
    assert to_telegram_html("2 * 3 * 4") == "2 * 3 * 4"
    assert to_telegram_html("* first\n* second") == "* first\n* second"


def test_inline_code_is_escaped() -> None:
    assert to_telegram_html("run `a < b`") == "run <code>a &lt; b</code>"


def test_fenced_code_block_is_pre_and_not_formatted() -> None:
    assert to_telegram_html("```python\nx = **1**\n```") == "<pre>x = **1**</pre>"


def test_link_converts() -> None:
    assert (
        to_telegram_html("see [docs](https://example.com/a?b=1)")
        == 'see <a href="https://example.com/a?b=1">docs</a>'
    )


def test_header_becomes_bold() -> None:
    assert to_telegram_html("## Tasks\ndone") == "<b>Tasks</b>\ndone"


def test_html_characters_are_escaped() -> None:
    assert to_telegram_html("a <tag> & more") == "a &lt;tag&gt; &amp; more"


def test_numbered_list_with_bold_titles() -> None:
    text = "1. **Buy milk** (done)\n2. **Go to gathering** (todo)"
    assert to_telegram_html(text) == ("1. <b>Buy milk</b> (done)\n2. <b>Go to gathering</b> (todo)")
