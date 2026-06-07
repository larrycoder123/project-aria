"""Tests for the web channel (Phase 1 — streaming chat MVP).

STUB MODE / RED: `aria.channels.web` does not exist yet, so importing it fails
and every test below errors in collection. That failing import is the intended
RED state — it encodes the contract the implementation must satisfy.

Interface contract encoded here (honor these when implementing `web.py`):
  * `WebChannel(token: str)` — bearer token passed at construction
    (`build_channel` will later populate it from env `ARIA_WEB_TOKEN`).
  * `WebChannel.build_app(agent, slash_commands, skills=None) -> fastapi.FastAPI`
    returns the app WITHOUT starting a server, so tests drive it with
    `fastapi.testclient.TestClient`. `run()` (uvicorn) is never exercised here.
  * `GET /`              -> 200, `text/html` chat UI.
  * `POST /api/message`  -> body `{"text": "..."}`, header
    `Authorization: Bearer <token>`; responds `text/event-stream` (SSE),
    streaming one chunk per `AgentEvent` from `agent.run_turn(text)`:
    `TextDelta` text, tool-call events, ending with a completion marker.
  * Any `/api/*` request without a valid bearer token -> HTTP 401.

`TestClient` runs its own event loop, so the HTTP tests are plain `def`
(NOT `async def`) even though pytest-asyncio is in `auto` mode — an async test
body would deadlock the synchronous client.
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from aria.agent.loop import Agent
from aria.channels.registry import build_channel
from aria.channels.web import WebChannel
from aria.commands.registry import SlashCommands
from aria.config import Config
from aria.events import AgentEvent, TextDelta, ToolCallRequested
from aria.models import ToolCall, ToolResult, ToolSchema
from aria.tools.protocol import ToolPermission
from aria.tools.registry import Registry
from tests.fakes.fake_permission import FakePermission
from tests.fakes.fake_provider import FakeProvider

_TOKEN = "test-secret-token"


class _EchoTool:
    """Minimal in-line `Tool` for the tool-call round-trip test."""

    schema: ToolSchema = ToolSchema(
        name="echo",
        description="Echo the call back.",
        parameters={"type": "object", "properties": {}},
    )
    permission: ToolPermission = "always"

    async def run(self, call: ToolCall) -> ToolResult:
        return ToolResult(tool_call_id=call.id, content="echoed")


def _agent(scripts: list[list[AgentEvent]], *, registry: Registry | None = None) -> Agent:
    """Build an `Agent` driven by a scripted `FakeProvider` (no network)."""
    return Agent(
        provider=FakeProvider(scripts=scripts),
        registry=registry if registry is not None else Registry(),
        check_permission=FakePermission(),
    )


def _client(agent: Agent) -> TestClient:
    """Build the FastAPI app for `agent` and wrap it in a `TestClient`."""
    channel = WebChannel(token=_TOKEN)
    app = channel.build_app(agent, SlashCommands.from_iterable([]), None)
    assert isinstance(app, FastAPI)
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {_TOKEN}"}


# 1. Streaming chat: the SSE body carries every TextDelta the agent emits.
def test_message_streams_text_deltas() -> None:
    agent = _agent(
        [
            [
                TextDelta(text="Hello "),
                TextDelta(text="world"),
            ]
        ]
    )

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "hi"}, headers=_auth())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    body = response.text
    assert "Hello " in body
    assert "world" in body


# 2a. Auth: no Authorization header on an /api/* route is rejected.
def test_message_without_token_is_unauthorized() -> None:
    agent = _agent([[TextDelta(text="should not run")]])

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "hi"})

    assert response.status_code == 401


# 2b. Auth: a wrong bearer token is rejected.
def test_message_with_wrong_token_is_unauthorized() -> None:
    agent = _agent([[TextDelta(text="should not run")]])

    with _client(agent) as client:
        response = client.post(
            "/api/message",
            json={"text": "hi"},
            headers={"Authorization": "Bearer wrong-token"},
        )

    assert response.status_code == 401


# 2c. Auth: the correct bearer token is accepted.
def test_message_with_correct_token_is_authorized() -> None:
    agent = _agent([[TextDelta(text="ok")]])

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "hi"}, headers=_auth())

    assert response.status_code == 200


# 3. Tool-call round-trip: the SSE stream surfaces the tool call AND final text.
def test_message_stream_surfaces_tool_call_and_final_text() -> None:
    call = ToolCall(id="c1", name="echo", arguments=json.dumps({}))
    agent = _agent(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="done")],
        ],
        registry=Registry([_EchoTool()]),
    )

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "use echo"}, headers=_auth())

    assert response.status_code == 200
    body = response.text
    # The tool name appears (tool-call event surfaced) and the final text arrives.
    assert "echo" in body
    assert "done" in body


# 4. UI served: GET / returns the chat HTML.
def test_root_serves_html_ui() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


# 5a. Registry wiring: build_channel(channel="web") returns a WebChannel.
def test_build_channel_returns_web_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ARIA_WEB_TOKEN", _TOKEN)

    channel = build_channel(Config(channel="web"))

    assert isinstance(channel, WebChannel)


# 5b. Config wiring: channel="web" passes config validation.
def test_config_accepts_web_channel() -> None:
    config = Config(channel="web")

    assert config.channel == "web"


# 6. A turn that fails mid-stream surfaces an SSE error frame, not a silent cut.
def test_message_stream_surfaces_turn_error() -> None:
    agent = _agent([])  # FakeProvider with no scripts raises on the first stream() call.

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "hi"}, headers=_auth())

    assert response.status_code == 200
    body = response.text
    assert "event: error" in body
    assert "turn failed" in body
