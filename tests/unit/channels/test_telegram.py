"""Tests for the Telegram channel."""

import asyncio
from pathlib import Path
from typing import Any, cast

import pytest
from telegram import Update

from aria.channels.telegram import _VOICE_DISABLED_HINT, TelegramChannel, _PendingPermission
from aria.config import ConfigError
from aria.events import (
    TextDelta,
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
    TurnComplete,
)
from aria.models import PermissionDecision, ToolCall, ToolResult


async def test_confirm_tool_allows_from_connected_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    channel._active_chat_id = 42

    task = asyncio.create_task(
        channel.confirm_tool(ToolCall(id="call-1", name="bash", arguments='{"cmd":"pwd"}'))
    )
    await asyncio.sleep(0)

    assert await channel._resolve_permission(42, "yes") is True
    assert await task == "allow"
    assert sent == [
        (
            42,
            'tool permission requested: bash {"cmd":"pwd"}\nReply yes to allow or no to deny.',
        )
    ]


async def test_confirm_tool_denies_without_active_chat() -> None:
    channel = TelegramChannel(token="123:ABC")

    decision = await channel.confirm_tool(ToolCall(id="call-1", name="bash", arguments="{}"))

    assert decision == "deny"


async def test_permission_answer_from_other_chat_is_not_consumed() -> None:
    channel = TelegramChannel(token="123:ABC")
    future: asyncio.Future[PermissionDecision] = asyncio.get_running_loop().create_future()
    channel._pending_permission = _PendingPermission(chat_id=42, future=future)

    consumed = await channel._resolve_permission(7, "yes")

    assert consumed is False
    assert not future.done()


async def test_configured_chat_accepts_only_matching_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC", allowed_chat_id=42)
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)

    assert await channel._accept_chat(7) is False
    assert await channel._accept_chat(42) is True
    assert channel._chat_id == 42
    assert sent == [(7, "ARIA is not configured for this chat.")]


async def test_unconfigured_channel_stays_locked_and_reveals_chat_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With no allowed_chat_id the bot never binds to a chat (no first-chat-wins);
    it only tells each sender how to pair, so a stranger cannot drive the agent."""
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)

    assert await channel._accept_chat(42) is False
    assert await channel._accept_chat(7) is False
    assert channel._chat_id is None
    assert all("ARIA is locked" in text for _, text in sent)
    assert any(cid == 42 and "telegram_chat_id = 42" in text for cid, text in sent)
    assert any(cid == 7 and "telegram_chat_id = 7" in text for cid, text in sent)


async def test_render_event_batches_text_until_turn_complete(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    channel._active_chat_id = 42

    await channel.render_event(TextDelta(text="hello"))
    await channel.render_event(TextDelta(text=" world"))
    await channel.render_event(TurnComplete())

    assert sent == [(42, "hello world")]


async def test_render_event_marks_tool_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    channel._active_chat_id = 42

    await channel.render_event(
        ToolCallCompleted(result=ToolResult(tool_call_id="1", content="boom", is_error=True))
    )

    assert sent == [(42, "⚠️ boom\n")]


async def test_render_event_sends_one_compact_tool_line(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    channel._active_chat_id = 42
    call = ToolCall(id="call-1", name="list_tasks", arguments="{}")

    await channel.render_event(ToolCallRequested(tool_call=call))
    await channel.render_event(ToolCallStarted(tool_call=call))

    assert sent == [(42, "⚙️ list_tasks\n")]


async def test_render_event_omits_tool_args_from_message_but_logs_them(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    channel = TelegramChannel(token="123:ABC")
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    channel._active_chat_id = 42
    call = ToolCall(id="call-1", name="create_task", arguments='{"title":"demo"}')

    with caplog.at_level("INFO", logger="aria.channels.telegram"):
        await channel.render_event(ToolCallStarted(tool_call=call))

    # The chat shows just the tool name (no raw JSON dict)...
    assert sent == [(42, "⚙️ create_task\n")]
    # ...but the full args stay in the server-side log for the operator.
    assert '{"title":"demo"}' in caplog.text


def test_requires_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)

    with pytest.raises(ConfigError, match="TELEGRAM_BOT_TOKEN"):
        TelegramChannel()


class _FakeFile:
    async def download_to_drive(self, custom_path: str) -> None:
        Path(custom_path).write_bytes(b"fake-ogg-bytes")


class _FakeVoice:
    async def get_file(self) -> _FakeFile:
        return _FakeFile()


class _FakeChat:
    def __init__(self, chat_id: int) -> None:
        self.id = chat_id


class _FakeMessage:
    def __init__(self, voice: object) -> None:
        self.voice = voice


class _FakeUpdate:
    def __init__(self, message: object, chat: object) -> None:
        self.effective_message = message
        self.effective_chat = chat


def _voice_update(chat_id: int) -> Update:
    return cast(Update, _FakeUpdate(_FakeMessage(_FakeVoice()), _FakeChat(chat_id)))


async def test_voice_without_dependency_replies_with_install_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC", allowed_chat_id=42)
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    monkeypatch.setattr("aria.channels.transcribe.is_available", lambda: False)

    await channel._receive_voice(_voice_update(42), cast(Any, None))

    assert channel._incoming.empty()
    assert sent == [(42, _VOICE_DISABLED_HINT)]


async def test_voice_transcribes_and_enqueues_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC", allowed_chat_id=42)
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    async def fake_transcribe(_path: Path) -> str:
        return "create a task to buy milk"

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    monkeypatch.setattr("aria.channels.transcribe.is_available", lambda: True)
    monkeypatch.setattr("aria.channels.transcribe.transcribe_audio", fake_transcribe)

    await channel._receive_voice(_voice_update(42), cast(Any, None))

    queued = channel._incoming.get_nowait()
    assert queued.text == "create a task to buy milk"
    assert (42, "🎙️ heard: create a task to buy milk") in sent


async def test_voice_with_no_speech_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    channel = TelegramChannel(token="123:ABC", allowed_chat_id=42)
    sent: list[tuple[int, str]] = []

    async def send_to_chat(chat_id: int, text: str) -> None:
        sent.append((chat_id, text))

    async def empty_transcribe(_path: Path) -> str:
        return ""

    monkeypatch.setattr(channel, "_send_to_chat", send_to_chat)
    monkeypatch.setattr("aria.channels.transcribe.is_available", lambda: True)
    monkeypatch.setattr("aria.channels.transcribe.transcribe_audio", empty_transcribe)

    await channel._receive_voice(_voice_update(42), cast(Any, None))

    assert channel._incoming.empty()
    assert sent == [(42, "I couldn't make out any words in that voice message.")]
