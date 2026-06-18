"""Telegram channel."""

import asyncio
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from telegram import Update, Voice
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from aria.agent.loop import Agent
from aria.channels import transcribe
from aria.channels.base import BaseChannel
from aria.channels.formatting import truncate
from aria.channels.telegram_html import to_telegram_html
from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommands
from aria.config import ConfigError
from aria.errors import AriaError
from aria.events import (
    AgentEvent,
    TextDelta,
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
    TurnComplete,
)
from aria.models import PermissionDecision, ToolCall
from aria.skills import SkillCatalog

_MAX_MESSAGE_LENGTH = 4096

_VOICE_DISABLED_HINT = "Voice input isn't enabled. Install it with: uv sync --extra voice"

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _IncomingMessage:
    chat_id: int
    text: str


@dataclass(slots=True)
class _PendingPermission:
    chat_id: int
    future: asyncio.Future[PermissionDecision]


class TelegramChannel(BaseChannel):
    """Telegram Bot API channel backed by python-telegram-bot polling."""

    def __init__(self, *, token: str | None = None, allowed_chat_id: int | None = None) -> None:
        bot_token = token or os.environ.get("TELEGRAM_BOT_TOKEN")
        if not bot_token:
            raise ConfigError("TELEGRAM_BOT_TOKEN must be set when channel is telegram")

        self._application: Application[Any, Any, Any, Any, Any, Any] = (
            Application.builder().token(bot_token).build()
        )
        self._incoming: asyncio.Queue[_IncomingMessage] = asyncio.Queue()
        self._allowed_chat_id = allowed_chat_id
        self._chat_id: int | None = allowed_chat_id
        self._active_chat_id: int | None = None
        self._pending_permission: _PendingPermission | None = None
        self._assistant_text_parts: list[str] = []

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision:
        """Prompt the connected Telegram chat for a tool-call permission decision."""
        chat_id = self._active_chat_id
        if chat_id is None:
            return "deny"

        await self._send_to_chat(
            chat_id,
            f"tool permission requested: {call.name} {call.arguments}\n"
            "Reply yes to allow or no to deny.",
        )
        future: asyncio.Future[PermissionDecision] = asyncio.get_running_loop().create_future()
        self._pending_permission = _PendingPermission(chat_id=chat_id, future=future)
        try:
            return await future
        finally:
            if self._pending_permission is not None and self._pending_permission.future is future:
                self._pending_permission = None

    async def run(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None = None,
        *,
        command_context: CommandContext | None = None,
    ) -> None:
        """Run the Telegram polling loop until cancelled."""
        self._application.add_handler(MessageHandler(filters.TEXT, self._receive_text))
        self._application.add_handler(MessageHandler(filters.VOICE, self._receive_voice))
        updater = self._application.updater
        if updater is None:
            raise AriaError("telegram polling requires an application updater")

        async with self._application:
            await self._application.start()
            await updater.start_polling(allowed_updates=[Update.MESSAGE])
            try:
                await self._process_messages(agent, slash_commands, skills)
            finally:
                await updater.stop()
                await self._application.stop()

    async def send_text(self, text: str, *, end: str = "\n", style: str | None = None) -> None:
        """Send text to the connected Telegram chat (`style` is ignored)."""
        chat_id = self._active_chat_id if self._active_chat_id is not None else self._chat_id
        if chat_id is None:
            return
        payload = f"{text}{end}"
        if not payload.strip():
            return
        await self._send_to_chat(chat_id, payload)

    async def render_event(self, event: AgentEvent) -> None:
        """Render agent events without sending one Telegram message per streamed token."""
        match event:
            case TextDelta():
                self._assistant_text_parts.append(event.text)
            case ToolCallRequested():
                # The started/permission message that always follows carries the
                # details; a separate "requested" line would just be noise.
                await self._flush_assistant_text()
            case ToolCallStarted():
                # Keep the full args in the server-side log, but show the user only
                # the tool name. A raw JSON dict in the chat looked sketchy, and the
                # result line plus the natural-language reply already explain it.
                args = truncate(event.tool_call.arguments)
                suffix = "" if args in ("", "{}") else f" {args}"
                _logger.info("tool: %s%s", event.tool_call.name, suffix)
                await self.send_text(f"⚙️ {event.tool_call.name}")
            case ToolCallCompleted():
                icon = "⚠️" if event.result.is_error else "✅"
                _logger.info("%s %s", icon, truncate(event.result.content))
                await self.send_text(f"{icon} {truncate(event.result.content)}")
            case TurnComplete():
                await self._flush_assistant_text()

    async def _process_messages(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None,
    ) -> None:
        while True:
            incoming = await self._incoming.get()
            _logger.info("user(%s): %s", incoming.chat_id, truncate(incoming.text))
            self._active_chat_id = incoming.chat_id
            self._assistant_text_parts = []
            try:
                await self.handle_user_input(agent, slash_commands, incoming.text, skills)
            except Exception as exc:
                self._assistant_text_parts = []
                await self.send_text(f"error: {exc}")
            finally:
                self._active_chat_id = None

    async def _receive_text(
        self,
        update: Update,
        _context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        message = update.effective_message
        chat = update.effective_chat
        if message is None or chat is None or message.text is None:
            return

        text = message.text
        if not await self._accept_chat(chat.id):
            return
        if text.strip() == "/start":
            await message.reply_text(f"ARIA ready\nchat id: {chat.id}")
            return

        if await self._resolve_permission(chat.id, text):
            return
        await self._incoming.put(_IncomingMessage(chat_id=chat.id, text=text))

    async def _receive_voice(
        self,
        update: Update,
        _context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        """Transcribe a voice note on-device, then route the text like any message."""
        message = update.effective_message
        chat = update.effective_chat
        if message is None or chat is None or message.voice is None:
            return
        if not await self._accept_chat(chat.id):
            return
        if not transcribe.is_available():
            await self._send_to_chat(chat.id, _VOICE_DISABLED_HINT)
            return
        try:
            text = await self._transcribe_voice(message.voice)
        except Exception as exc:
            # Transcription is best-effort: a decode or model error should reply,
            # never crash the polling loop. We catch broadly on purpose.
            _logger.warning("voice transcription failed", exc_info=True)
            await self._send_to_chat(
                chat.id, f"Sorry, I couldn't transcribe that voice message ({exc})."
            )
            return
        if not text:
            await self._send_to_chat(
                chat.id, "I couldn't make out any words in that voice message."
            )
            return
        await self._send_to_chat(chat.id, f"🎙️ heard: {text}")
        await self._incoming.put(_IncomingMessage(chat_id=chat.id, text=text))

    async def _transcribe_voice(self, voice: Voice) -> str:
        """Download the Telegram voice file and transcribe it locally."""
        telegram_file = await voice.get_file()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "voice.ogg"
            await telegram_file.download_to_drive(str(path))
            return await transcribe.transcribe_audio(path)

    async def _accept_chat(self, chat_id: int) -> bool:
        if self._allowed_chat_id is None:
            # No allowlist set: stay locked and never bind to a chat. Reveal the
            # chat id so the owner can pair, but process nothing. Without this the
            # first stranger to message the bot would drive an agent with tools.
            await self._send_to_chat(
                chat_id,
                "ARIA is locked. To pair this chat, set "
                f"telegram_chat_id = {chat_id} in .aria.toml and restart.",
            )
            return False
        if self._allowed_chat_id != chat_id:
            await self._send_to_chat(chat_id, "ARIA is not configured for this chat.")
            return False
        return True

    async def _resolve_permission(self, chat_id: int, text: str) -> bool:
        pending = self._pending_permission
        if pending is None or pending.chat_id != chat_id:
            return False
        if pending.future.done():
            return True

        normalized = text.strip().lower()
        if normalized in {"y", "yes", "allow", "approve"}:
            pending.future.set_result("allow")
            return True
        if normalized in {"n", "no", "deny"}:
            pending.future.set_result("deny")
            return True

        await self._send_to_chat(chat_id, "Reply yes to allow or no to deny.")
        return True

    async def _flush_assistant_text(self) -> None:
        text = "".join(self._assistant_text_parts)
        self._assistant_text_parts = []
        if text.strip():
            _logger.info("aria: %s", truncate(text))
            await self.send_text(text, end="")

    async def _send_to_chat(self, chat_id: int, text: str) -> None:
        html_text = to_telegram_html(text)
        if len(html_text) <= _MAX_MESSAGE_LENGTH:
            try:
                await self._application.bot.send_message(
                    chat_id=chat_id,
                    text=html_text,
                    parse_mode=ParseMode.HTML,
                )
                return
            except BadRequest:
                # Telegram rejects malformed markup; deliver unformatted
                # instead of dropping the message.
                _logger.warning("telegram rejected HTML message, resending as plain text")
        # Oversized messages are chunked as plain text so a split can never
        # land inside an HTML tag.
        for start in range(0, len(text), _MAX_MESSAGE_LENGTH):
            await self._application.bot.send_message(
                chat_id=chat_id,
                text=text[start : start + _MAX_MESSAGE_LENGTH],
            )
