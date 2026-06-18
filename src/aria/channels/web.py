"""Web channel: a FastAPI app that streams the agent over Server-Sent Events.

Phase 1 (MVP): a streaming chat endpoint plus the static chat UI, behind a single
bearer token. Settings management, richer formatting, and interactive
tool-permission prompts are later phases.
"""

import asyncio
import contextlib
import hmac
import json
import logging
import tomllib
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, assert_never
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, field_validator

from aria.agent.loop import Agent
from aria.channels.web_ui import ICON_SVG, INDEX_HTML, MANIFEST, SERVICE_WORKER_JS
from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommands
from aria.config import PermissionMode, ProviderName
from aria.events import (
    AgentEvent,
    TextDelta,
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
    TurnComplete,
)
from aria.models import PermissionDecision, ToolCall
from aria.secrets import key_status, save_provider_key
from aria.skills import SkillCatalog

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 8765

_logger = logging.getLogger(__name__)


class _MessageIn(BaseModel):
    """Request body for POST /api/message."""

    text: str


class _PermissionIn(BaseModel):
    """Request body for POST /api/permission: a decision for a pending tool call."""

    id: str
    decision: PermissionDecision


class _SettingsIn(BaseModel):
    """Request body for POST /api/settings: any subset of the editable settings.

    Unknown providers / permission modes and out-of-range temperatures fail
    validation here, so FastAPI returns 422 before any persistence happens.
    """

    provider: ProviderName | None = None
    model: str | None = Field(default=None, min_length=1)
    # Same 0.0-2.0 bound the /temperature command enforces.
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    permission_mode: PermissionMode | None = None
    scheduler_daily_briefing: str | None = None
    scheduler_weekly_review: str | None = None
    timezone: str | None = None

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown timezone {value!r}; use an IANA name") from exc
        return value


class _KeyIn(BaseModel):
    """Request body for POST /api/settings/keys: a provider key to store."""

    provider: ProviderName
    key: str = Field(min_length=1)


_KEY_PROVIDERS: tuple[ProviderName, ...] = ("openai", "anthropic")


def _provider_key_status(secrets_path: Path | None) -> dict[str, str]:
    # Source of each provider key (env / file / unset) — never the value itself.
    return {name: key_status(name, secrets_path=secrets_path) for name in _KEY_PROVIDERS}


def _settings_payload(context: CommandContext, secrets_path: Path | None) -> dict[str, Any]:
    """Effective settings for GET /api/settings — never includes raw key values."""
    config = context.config
    return {
        "provider": config.provider,
        "model": config.model,
        "temperature": config.temperature,
        "permission_mode": config.permission_mode,
        "timezone": config.timezone,
        "max_iterations": config.max_iterations,
        "scheduler_daily_briefing": config.scheduler_daily_briefing,
        "scheduler_weekly_review": config.scheduler_weekly_review,
        "keys": _provider_key_status(secrets_path),
    }


def _apply_settings(context: CommandContext, body: _SettingsIn) -> bool:
    """Apply a settings update; return whether a restart is required.

    model/temperature apply to the live agent immediately; provider, permission_mode
    and the scheduler only take effect at startup, so they persist and ask for a
    restart. Only fields explicitly present in the request are touched.
    """
    provided = body.model_fields_set
    if "model" in provided and body.model is not None:
        context.set_model(body.model)
    if "temperature" in provided and body.temperature is not None:
        context.set_temperature(body.temperature)

    restart_required = False
    if "provider" in provided and body.provider is not None:
        context.set_provider_persist(body.provider)
        restart_required = True
    if "permission_mode" in provided and body.permission_mode is not None:
        context.set_permission_mode(body.permission_mode)
        restart_required = True
    if "timezone" in provided and body.timezone is not None:
        context.set_timezone(body.timezone)
        restart_required = True
    if "scheduler_daily_briefing" in provided and body.scheduler_daily_briefing is not None:
        context.set_scheduler_daily_briefing(body.scheduler_daily_briefing)
        restart_required = True
    if "scheduler_weekly_review" in provided and body.scheduler_weekly_review is not None:
        context.set_scheduler_weekly_review(body.scheduler_weekly_review)
        restart_required = True
    return restart_required


class WebChannel:
    """Serves ARIA over HTTP: a chat UI plus an SSE streaming endpoint."""

    def __init__(
        self,
        *,
        token: str,
        host: str = _DEFAULT_HOST,
        port: int = _DEFAULT_PORT,
        secrets_path: Path | None = None,
    ) -> None:
        self._token = token
        self._host = host
        self._port = port
        # Where provider keys are read/written (None -> aria.secrets default path).
        self._secrets_path = secrets_path
        self._turn_lock = asyncio.Lock()
        # Set while a turn streams, so confirm_tool can push a permission prompt
        # onto the live SSE stream. Pending decisions are keyed by tool-call id.
        self._event_queue: asyncio.Queue[str | None] | None = None
        self._pending: dict[str, asyncio.Future[PermissionDecision]] = {}

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision:
        # Ask the browser to approve/deny: block on a Future until POST
        # /api/permission resolves it. In normal flow a turn is always open
        # (confirm_tool only runs inside _stream_turn), so the prompt streams to
        # the client; the queue-None guard below is purely defensive.
        decision: asyncio.Future[PermissionDecision] = asyncio.get_running_loop().create_future()
        self._pending[call.id] = decision
        queue = self._event_queue
        if queue is not None:
            await queue.put(
                _sse(
                    "permission_request",
                    json.dumps({"id": call.id, "name": call.name, "arguments": call.arguments}),
                )
            )
        try:
            return await decision
        finally:
            self._pending.pop(call.id, None)

    def resolve_permission(self, call_id: str, decision: PermissionDecision) -> None:
        """Resolve a pending confirm_tool prompt (called by POST /api/permission).

        No-op (logged) if the id is unknown or already decided, so a stale or
        duplicate decision is visible in logs rather than silently dropped.
        """
        pending = self._pending.get(call_id)
        if pending is None:
            _logger.warning("permission decision for unknown tool-call id %r", call_id)
            return
        if pending.done():
            _logger.info("permission decision for %r ignored: already resolved", call_id)
            return
        pending.set_result(decision)

    async def render_event(self, event: AgentEvent) -> None:
        # Part of the Channel contract — the scheduler calls it to push proactive
        # output (e.g. a daily briefing). The web channel streams events per
        # request and has no standing sink for unsolicited output in Phase 1, so
        # scheduled output is not surfaced here yet; pushing it to connected SSE
        # clients is a later-phase open question.
        return None

    async def run(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None = None,
        *,
        command_context: CommandContext | None = None,
    ) -> None:
        app = self.build_app(agent, slash_commands, skills, command_context=command_context)
        server = uvicorn.Server(
            uvicorn.Config(app, host=self._host, port=self._port, log_level="info")
        )
        await server.serve()

    def build_app(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None = None,
        *,
        command_context: CommandContext | None = None,
    ) -> FastAPI:
        """Build the FastAPI app without starting a server (driven directly in tests).

        `slash_commands` / `skills` are part of the Channel contract; routing them
        through the web UI is a later phase. When `command_context` is provided the
        `/api/settings` read/update endpoints are mounted (the live app always passes
        it through `run`; tests omit it to exercise the chat endpoints alone).
        """
        app = FastAPI()

        async def require_token(authorization: str | None = Header(default=None)) -> None:
            expected = f"Bearer {self._token}"
            if not hmac.compare_digest(authorization or "", expected):
                raise HTTPException(status_code=401, detail="invalid or missing bearer token")

        @app.get("/", response_class=HTMLResponse)
        async def index() -> str:
            return INDEX_HTML

        # Public app-shell assets (no auth): the PWA manifest, service worker and
        # icon. The sensitive endpoints stay behind the bearer token.
        @app.get("/manifest.json")
        async def manifest() -> JSONResponse:
            return JSONResponse(MANIFEST, media_type="application/manifest+json")

        @app.get("/sw.js")
        async def service_worker() -> Response:
            return Response(content=SERVICE_WORKER_JS, media_type="text/javascript")

        @app.get("/icon.svg")
        async def icon() -> Response:
            return Response(content=ICON_SVG, media_type="image/svg+xml")

        @app.post("/api/message", dependencies=[Depends(require_token)])
        async def post_message(message: _MessageIn) -> StreamingResponse:
            return StreamingResponse(
                self._stream_turn(agent, message.text),
                media_type="text/event-stream",
            )

        @app.post("/api/permission", dependencies=[Depends(require_token)])
        async def post_permission(decision: _PermissionIn) -> dict[str, str]:
            self.resolve_permission(decision.id, decision.decision)
            return {"status": "ok"}

        # Storing a provider key needs only the secrets path (on self), not the
        # command context, so this endpoint is always mounted.
        @app.post("/api/settings/keys", dependencies=[Depends(require_token)])
        async def post_key(body: _KeyIn) -> dict[str, str]:
            try:
                save_provider_key(body.provider, body.key, secrets_path=self._secrets_path)
            except OSError as exc:
                _logger.exception("failed to write %s key to the secrets file", body.provider)
                raise HTTPException(
                    status_code=500,
                    detail=f"could not save key: {exc.strerror or exc} (data dir writable?)",
                ) from exc
            return {"status": "ok", "provider": body.provider, "source": "file"}

        if command_context is not None:
            settings_ctx = command_context

            @app.get("/api/settings", dependencies=[Depends(require_token)])
            async def get_settings() -> dict[str, Any]:
                return _settings_payload(settings_ctx, self._secrets_path)

            @app.post("/api/settings", dependencies=[Depends(require_token)])
            async def post_settings(body: _SettingsIn) -> dict[str, Any]:
                try:
                    restart_required = _apply_settings(settings_ctx, body)
                except (OSError, tomllib.TOMLDecodeError) as exc:
                    _logger.exception("failed to persist settings update")
                    raise HTTPException(
                        status_code=500,
                        detail=f"could not save settings: {exc} (.aria.toml valid + writable?)",
                    ) from exc
                return {
                    **_settings_payload(settings_ctx, self._secrets_path),
                    "restart_required": restart_required,
                }

        return app

    async def _stream_turn(self, agent: Agent, text: str) -> AsyncIterator[str]:
        # One shared conversation: serialize turns so concurrent requests can't
        # interleave on the Agent's single State.
        async with self._turn_lock:
            # Run the agent as a task feeding a queue so confirm_tool can inject a
            # `permission_request` frame mid-turn while it blocks on the browser's
            # decision — a bare `async for` can't yield while suspended in a tool.
            queue: asyncio.Queue[str | None] = asyncio.Queue()
            self._event_queue = queue
            self._pending = {}

            async def pump() -> None:
                try:
                    async for event in agent.run_turn(text):
                        await queue.put(_event_to_sse(event))
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    # Headers/200 are already sent, so a failed turn can only be
                    # reported in-band as an SSE error frame.
                    _logger.exception("web turn failed")
                    await queue.put(_sse("error", f"turn failed: {exc}"))
                finally:
                    await queue.put(None)  # sentinel: the turn is done

            task = asyncio.create_task(pump())
            try:
                while True:
                    frame = await queue.get()
                    if frame is None:
                        break
                    yield frame
            finally:
                # Turn finished or client disconnected: cancelling the agent task
                # unwinds any tool suspended in confirm_tool (asyncio cancels the
                # Future it awaits), so an abandoned prompt never runs the tool and
                # the partial turn is truncated. Nothing is left dangling.
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task
                self._event_queue = None
                self._pending = {}


def _event_to_sse(event: AgentEvent) -> str:
    # Tool frames are JSON so the client can render structured cards (name, args,
    # result) and style errors distinctly. Text stays raw so multi-line markdown
    # flows across several `data:` lines per the SSE spec.
    match event:
        case TextDelta():
            return _sse("text", event.text)
        case ToolCallRequested():
            return _sse(
                "tool_call",
                json.dumps(
                    {
                        "id": event.tool_call.id,
                        "name": event.tool_call.name,
                        "arguments": event.tool_call.arguments,
                    }
                ),
            )
        case ToolCallStarted():
            return _sse(
                "tool_started",
                json.dumps({"id": event.tool_call.id, "name": event.tool_call.name}),
            )
        case ToolCallCompleted():
            return _sse(
                "tool_result",
                json.dumps(
                    {
                        "tool_call_id": event.result.tool_call_id,
                        "content": event.result.content,
                        "is_error": event.result.is_error,
                    }
                ),
            )
        case TurnComplete():
            return _sse("turn_complete", "")
    assert_never(event)


def _sse(event_name: str, data: str) -> str:
    """Format one Server-Sent Event frame."""
    body = "".join(f"data: {line}\n" for line in data.split("\n"))
    return f"event: {event_name}\n{body}\n"
