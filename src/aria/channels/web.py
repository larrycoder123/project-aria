"""Web channel: a FastAPI app that streams the agent over Server-Sent Events.

Phase 1 (MVP): a streaming chat endpoint plus the static chat UI, behind a single
bearer token. Settings management, richer formatting, and interactive
tool-permission prompts are later phases.
"""

import asyncio
import hmac
import logging
from collections.abc import AsyncIterator
from typing import assert_never

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from aria.agent.loop import Agent
from aria.channels.web_ui import INDEX_HTML
from aria.commands.registry import SlashCommands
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

_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 8765

_logger = logging.getLogger(__name__)


class _MessageIn(BaseModel):
    """Request body for POST /api/message."""

    text: str


class WebChannel:
    """Serves ARIA over HTTP: a chat UI plus an SSE streaming endpoint."""

    def __init__(self, *, token: str, host: str = _DEFAULT_HOST, port: int = _DEFAULT_PORT) -> None:
        self._token = token
        self._host = host
        self._port = port
        self._turn_lock = asyncio.Lock()

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision:
        # No browser approve/deny UI yet, so tools that aren't auto-allowed are
        # denied. Interactive approval over the web arrives in Phase 2.
        return "deny"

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
    ) -> None:
        app = self.build_app(agent, slash_commands, skills)
        server = uvicorn.Server(
            uvicorn.Config(app, host=self._host, port=self._port, log_level="info")
        )
        await server.serve()

    def build_app(
        self,
        agent: Agent,
        slash_commands: SlashCommands,
        skills: SkillCatalog | None = None,
    ) -> FastAPI:
        """Build the FastAPI app without starting a server (driven directly in tests).

        `slash_commands` / `skills` are part of the Channel contract; routing them
        through the web UI is a later phase.
        """
        app = FastAPI()

        async def require_token(authorization: str | None = Header(default=None)) -> None:
            expected = f"Bearer {self._token}"
            if not hmac.compare_digest(authorization or "", expected):
                raise HTTPException(status_code=401, detail="invalid or missing bearer token")

        @app.get("/", response_class=HTMLResponse)
        async def index() -> str:
            return INDEX_HTML

        @app.post("/api/message", dependencies=[Depends(require_token)])
        async def post_message(message: _MessageIn) -> StreamingResponse:
            return StreamingResponse(
                self._stream_turn(agent, message.text),
                media_type="text/event-stream",
            )

        return app

    async def _stream_turn(self, agent: Agent, text: str) -> AsyncIterator[str]:
        # One shared conversation: serialize turns so concurrent requests can't
        # interleave on the Agent's single State.
        async with self._turn_lock:
            try:
                async for event in agent.run_turn(text):
                    yield _event_to_sse(event)
            except Exception as exc:
                # HTTP 200 and headers are already sent, so the only way to tell
                # the browser a turn failed is an in-band SSE error frame. Let
                # CancelledError (client disconnect) propagate so the turn unwinds.
                _logger.exception("web turn failed")
                yield _sse("error", f"turn failed: {exc}")


def _event_to_sse(event: AgentEvent) -> str:
    match event:
        case TextDelta():
            return _sse("text", event.text)
        case ToolCallRequested():
            return _sse("tool_call", f"{event.tool_call.name} {event.tool_call.arguments}")
        case ToolCallStarted():
            return _sse("tool_started", event.tool_call.name)
        case ToolCallCompleted():
            return _sse("tool_result", event.result.content)
        case TurnComplete():
            return _sse("turn_complete", "")
    assert_never(event)


def _sse(event_name: str, data: str) -> str:
    """Format one Server-Sent Event frame."""
    body = "".join(f"data: {line}\n" for line in data.split("\n"))
    return f"event: {event_name}\n{body}\n"
