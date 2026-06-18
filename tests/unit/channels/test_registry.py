"""Tests for the channel registry."""

import pytest

from aria.channels.registry import build_channel, channel_names
from aria.channels.telegram import TelegramChannel
from aria.channels.terminal import TerminalChannel
from aria.channels.web import WebChannel
from aria.config import Config


def test_builds_terminal_channel_from_config() -> None:
    channel = build_channel(Config(channel="terminal"))

    assert isinstance(channel, TerminalChannel)


def test_builds_telegram_channel_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")

    channel = build_channel(Config(channel="telegram", telegram_chat_id=42))

    assert isinstance(channel, TelegramChannel)
    assert channel._allowed_chat_id == 42


def test_web_channel_uses_env_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARIA_WEB_TOKEN", "explicit-token")

    channel = build_channel(Config(channel="web"))

    assert isinstance(channel, WebChannel)
    assert channel._token == "explicit-token"


def test_web_channel_generates_token_when_env_unset(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("ARIA_WEB_TOKEN", raising=False)

    with caplog.at_level("WARNING", logger="aria.channels.registry"):
        channel = build_channel(Config(channel="web"))

    # No hard error: a usable token is minted so `uv run aria` works out of the box.
    assert isinstance(channel, WebChannel)
    assert len(channel._token) > 20
    # The generated bearer token is printed to the terminal only, never routed
    # through the logging subsystem, so a file/remote log handler cannot persist it.
    assert channel._token not in caplog.text


def test_channel_names_returns_registered_channels() -> None:
    assert channel_names() == ("terminal", "telegram", "web")
