"""Tests for the web channel (Phase 2 — structured SSE + interactive permissions).

STUB MODE / RED: these encode the Phase 2 contract that `aria.channels.web` does
NOT yet satisfy. They must FAIL now. Phase 1 (`test_web.py`) stays green and is
the template for the fakes / helpers reused here (`_TOKEN`, `_EchoTool`,
`_agent`, `_client`, `_auth`).

Interface contract encoded here (honor these when implementing Phase 2 of `web.py`):

  * SSE tool frames become JSON instead of bare strings:
      - `tool_call`   -> `data:` is JSON `{"name": ..., "arguments": ...}`.
      - `tool_result` -> `data:` is JSON `{"content": ..., "is_error": <bool>}`
        (the `is_error` flag from `ToolResult` is currently DROPPED).
  * `WebChannel.confirm_tool(call)` no longer hard-denies. It blocks until a
    decision for `call.id` is supplied, then returns it. The decision is
    delivered out-of-band via a NEW synchronous method:
      - `WebChannel.resolve_permission(call_id: str, decision: PermissionDecision) -> None`
  * `POST /api/permission` — NEW token-protected route. Body
    `{"id": "<call_id>", "decision": "allow" | "deny"}`. Missing/invalid bearer
    token -> HTTP 401. With a valid token the route exists (status is not 404/405).
  * Under `ask_each`, a tool call surfaces a `permission_request` frame to the
    streaming client, and the decision posted back is honored. The HTTP
    round-trip needs an async client (httpx + ASGITransport) running the stream
    concurrently with the permission POST, because `TestClient`'s synchronous
    loop would deadlock against the blocking `confirm_tool`.

`TestClient` runs its own event loop, so the plain HTTP tests are sync `def`
(NOT `async def`) — an async body would deadlock the synchronous client. The
channel-level mechanism tests and the integration round-trip are `async def`
(pytest-asyncio is in `auto` mode, matching `test_telegram.py`).
"""

import asyncio
import json
from collections.abc import AsyncGenerator
from typing import Protocol, cast

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from aria.agent.loop import Agent
from aria.channels.web import WebChannel
from aria.commands.registry import SlashCommands
from aria.events import AgentEvent, TextDelta, ToolCallRequested
from aria.models import PermissionCheck, PermissionDecision, ToolCall, ToolResult, ToolSchema
from aria.permissions import ask_each
from aria.tools.protocol import ToolPermission
from aria.tools.registry import Registry
from tests.fakes.fake_permission import FakePermission
from tests.fakes.fake_provider import FakeProvider

_TOKEN = "test-secret-token"


class _Phase2Channel(Protocol):
    """The Phase 2 permission surface `WebChannel` must grow.

    `confirm_tool` already exists (it currently hard-denies); `resolve_permission`
    is NEW. Viewing the channel through this Protocol keeps these tests mypy-clean
    against the intended API while the call still fails at RUNTIME with
    `AttributeError`, because the real `WebChannel` has no `resolve_permission` yet.
    """

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision: ...

    def resolve_permission(self, call_id: str, decision: PermissionDecision) -> None: ...


def _phase2(channel: WebChannel) -> _Phase2Channel:
    """View a `WebChannel` through the Phase 2 permission Protocol (see above)."""
    return cast(_Phase2Channel, channel)


class _EchoTool:
    """Minimal in-line `Tool` for the tool-call round-trip tests."""

    schema: ToolSchema = ToolSchema(
        name="echo",
        description="Echo the call back.",
        parameters={"type": "object", "properties": {}},
    )
    permission: ToolPermission = "always"

    async def run(self, call: ToolCall) -> ToolResult:
        return ToolResult(tool_call_id=call.id, content="echoed")


def _agent(
    scripts: list[list[AgentEvent]],
    *,
    registry: Registry | None = None,
    check_permission: PermissionCheck | None = None,
) -> Agent:
    """Build an `Agent` driven by a scripted `FakeProvider` (no network)."""
    return Agent(
        provider=FakeProvider(scripts=scripts),
        registry=registry if registry is not None else Registry(),
        check_permission=check_permission if check_permission is not None else FakePermission(),
    )


def _client(agent: Agent) -> TestClient:
    """Build the FastAPI app for `agent` and wrap it in a `TestClient`."""
    channel = WebChannel(token=_TOKEN)
    app = channel.build_app(agent, SlashCommands.from_iterable([]), None)
    assert isinstance(app, FastAPI)
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {_TOKEN}"}


def _frames(body: str) -> list[tuple[str, str]]:
    """Parse an SSE body into `(event_name, data)` pairs.

    Each frame is a block of lines separated by a blank line: one `event:` line
    and one or more `data:` lines (joined back with newlines, mirroring how
    `_sse` splits multi-line payloads).
    """
    frames: list[tuple[str, str]] = []
    for block in body.split("\n\n"):
        block = block.strip("\n")
        if not block:
            continue
        event_name = ""
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].lstrip())
        frames.append((event_name, "\n".join(data_lines)))
    return frames


def _data_for(body: str, event_name: str) -> str:
    """Return the `data` payload of the first frame named `event_name`."""
    for name, data in _frames(body):
        if name == event_name:
            return data
    raise AssertionError(f"no {event_name!r} frame in SSE body:\n{body}")


# 1. SSE tool_result frame carries the is_error flag as structured JSON.
#    A denied tool makes the loop emit ToolCallCompleted(is_error=True); the web
#    layer must convey that flag. RED: current code sends bare `content`, no flag.
def test_tool_result_frame_carries_is_error() -> None:
    call = ToolCall(id="c1", name="echo", arguments=json.dumps({}))
    agent = _agent(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="done")],
        ],
        registry=Registry([_EchoTool()]),
        check_permission=FakePermission(decisions=["deny"]),
    )

    with _client(agent) as client:
        response = client.post("/api/message", json={"text": "use echo"}, headers=_auth())

    assert response.status_code == 200
    payload = json.loads(_data_for(response.text, "tool_result"))
    assert payload["is_error"] is True


# 2. SSE tool_call frame carries name AND arguments as structured JSON.
#    RED: current code sends a bare `"<name> <arguments>"` string, not JSON.
def test_tool_call_frame_carries_name_and_arguments_json() -> None:
    arguments = json.dumps({"q": "hello"})
    call = ToolCall(id="c1", name="echo", arguments=arguments)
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
    payload = json.loads(_data_for(response.text, "tool_call"))
    assert payload["name"] == "echo"
    assert payload["arguments"] == arguments


# 3a. confirm_tool blocks until an external "allow" decision is resolved.
#     RED: confirm_tool returns "deny" immediately and resolve_permission is absent.
async def test_confirm_tool_awaits_resolved_allow() -> None:
    channel = WebChannel(token=_TOKEN)
    call = ToolCall(id="call-1", name="echo", arguments="{}")

    task: asyncio.Task[PermissionDecision] = asyncio.create_task(channel.confirm_tool(call))
    await asyncio.sleep(0)
    assert not task.done(), "confirm_tool returned before a decision was resolved"

    _phase2(channel).resolve_permission(call.id, "allow")

    assert await task == "allow"


# 3b. confirm_tool returns the resolved "deny" decision (not a hard-coded one).
async def test_confirm_tool_awaits_resolved_deny() -> None:
    channel = WebChannel(token=_TOKEN)
    call = ToolCall(id="call-2", name="echo", arguments="{}")

    task: asyncio.Task[PermissionDecision] = asyncio.create_task(channel.confirm_tool(call))
    await asyncio.sleep(0)

    _phase2(channel).resolve_permission(call.id, "deny")

    assert await task == "deny"


# 4a. POST /api/permission without a bearer token is rejected.
#     RED: no such route -> 404/405, never 401.
def test_permission_without_token_is_unauthorized() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.post("/api/permission", json={"id": "c1", "decision": "allow"})

    assert response.status_code == 401


# 4b. POST /api/permission with the correct token reaches a real route.
#     RED: no such route -> 404/405 even with a valid token.
def test_permission_with_token_route_exists() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.post(
            "/api/permission",
            json={"id": "c1", "decision": "allow"},
            headers=_auth(),
        )

    assert response.status_code not in (404, 405)


# 5. Mechanism (channel-level, non-flaky): under ask_each a streamed turn surfaces
#    a `permission_request` frame to the client AND honors the posted decision.
#    The stream blocks inside confirm_tool, so we resolve the decision from a
#    concurrent task. RED now: confirm_tool denies instantly (no request frame,
#    no resolve_permission), so the echo tool never runs and no permission_request
#    frame is emitted.
async def test_stream_emits_permission_request_and_honors_decision() -> None:
    arguments = json.dumps({})
    call = ToolCall(id="c1", name="echo", arguments=arguments)
    channel = WebChannel(token=_TOKEN)
    agent = Agent(
        provider=FakeProvider(
            scripts=[
                [ToolCallRequested(tool_call=call)],
                [TextDelta(text="done")],
            ]
        ),
        registry=Registry([_EchoTool()]),
        check_permission=ask_each(channel.confirm_tool),
    )

    frames: list[str] = []

    async def drain() -> None:
        async for chunk in channel._stream_turn(agent, "use echo"):
            frames.append(chunk)

    drainer = asyncio.create_task(drain())
    # Let the turn run until it blocks awaiting the permission decision.
    for _ in range(10):
        await asyncio.sleep(0)
        if any("event: permission_request" in chunk for chunk in frames):
            break

    body_so_far = "".join(frames)
    assert "event: permission_request" in body_so_far, (
        "no permission_request frame was streamed before the turn blocked"
    )

    _phase2(channel).resolve_permission(call.id, "allow")
    await drainer

    body = "".join(frames)
    # Allowing the tool lets it run, so its result ("echoed") and the final text
    # both reach the client.
    assert "echoed" in body
    assert "done" in body


# 5b. Full HTTP round-trip over httpx + ASGITransport: the streaming POST and the
#     concurrent permission POST exercise the real endpoints together (stronger
#     than the channel-level mechanism test above).
async def test_http_round_trip_permission_request_and_decision() -> None:
    arguments = json.dumps({})
    call = ToolCall(id="c1", name="echo", arguments=arguments)
    channel = WebChannel(token=_TOKEN)
    agent = Agent(
        provider=FakeProvider(
            scripts=[
                [ToolCallRequested(tool_call=call)],
                [TextDelta(text="done")],
            ]
        ),
        registry=Registry([_EchoTool()]),
        check_permission=ask_each(channel.confirm_tool),
    )
    app = channel.build_app(agent, SlashCommands.from_iterable([]), None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        chunks: list[str] = []

        async def stream_turn() -> None:
            async with client.stream(
                "POST", "/api/message", json={"text": "use echo"}, headers=_auth()
            ) as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    chunks.append(line)

        streamer = asyncio.create_task(stream_turn())
        for _ in range(50):
            await asyncio.sleep(0)
            if any("permission_request" in line for line in chunks):
                break

        decision: httpx.Response = await client.post(
            "/api/permission",
            json={"id": call.id, "decision": "allow"},
            headers=_auth(),
        )
        assert decision.status_code == 200

        await streamer

    body = "\n".join(chunks)
    assert "echoed" in body
    assert "done" in body


# 6. Deny twin of the round-trip: a posted "deny" surfaces an is_error tool_result
#    and the tool never runs, yet the turn still completes.
async def test_http_round_trip_permission_deny() -> None:
    call = ToolCall(id="c1", name="echo", arguments=json.dumps({}))
    channel = WebChannel(token=_TOKEN)
    agent = Agent(
        provider=FakeProvider(
            scripts=[
                [ToolCallRequested(tool_call=call)],
                [TextDelta(text="done")],
            ]
        ),
        registry=Registry([_EchoTool()]),
        check_permission=ask_each(channel.confirm_tool),
    )
    app = channel.build_app(agent, SlashCommands.from_iterable([]), None)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        chunks: list[str] = []

        async def stream_turn() -> None:
            async with client.stream(
                "POST", "/api/message", json={"text": "use echo"}, headers=_auth()
            ) as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    chunks.append(line)

        streamer = asyncio.create_task(stream_turn())
        for _ in range(50):
            await asyncio.sleep(0)
            if any("permission_request" in line for line in chunks):
                break

        decision: httpx.Response = await client.post(
            "/api/permission",
            json={"id": call.id, "decision": "deny"},
            headers=_auth(),
        )
        assert decision.status_code == 200

        await streamer

    body = "\n".join(chunks)
    assert '"is_error": true' in body  # denial surfaced as an errored tool result
    assert "echoed" not in body  # the tool never ran
    assert "done" in body  # the turn still completed


# 7. Disconnect path: if the stream tears down with a tool still awaiting a
#    decision, the abandoned prompt is settled to "deny" (no dangling Future).
async def test_stream_denies_pending_tool_on_disconnect() -> None:
    call = ToolCall(id="c1", name="echo", arguments=json.dumps({}))
    channel = WebChannel(token=_TOKEN)
    agent = Agent(
        provider=FakeProvider(
            scripts=[
                [ToolCallRequested(tool_call=call)],
                [TextDelta(text="done")],
            ]
        ),
        registry=Registry([_EchoTool()]),
        check_permission=ask_each(channel.confirm_tool),
    )

    # cast: _stream_turn is annotated AsyncIterator (the streaming-endpoint
    # convention) but is really an async generator, so it supports aclose().
    gen = cast(AsyncGenerator[str], channel._stream_turn(agent, "use echo"))
    async for frame in gen:
        if "event: permission_request" in frame:
            break

    pending = channel._pending[call.id]
    assert not pending.done()

    await gen.aclose()  # client disconnects mid-prompt

    # The suspended tool is unwound, not left dangling: cancelling the agent task
    # cancels the Future confirm_tool awaits (the tool never runs).
    assert pending.done()
    assert pending.cancelled()


# 8. resolve_permission for an unknown id is a logged no-op, not a crash.
async def test_resolve_permission_unknown_id_is_noop() -> None:
    channel = WebChannel(token=_TOKEN)
    channel.resolve_permission("does-not-exist", "allow")


# 9. A second decision for an already-resolved id is ignored, not an error.
async def test_resolve_permission_double_is_ignored() -> None:
    channel = WebChannel(token=_TOKEN)
    call = ToolCall(id="c1", name="echo", arguments="{}")

    task: asyncio.Task[PermissionDecision] = asyncio.create_task(channel.confirm_tool(call))
    await asyncio.sleep(0)
    channel.resolve_permission(call.id, "allow")
    assert await task == "allow"

    # confirm_tool has popped the id; the late decision must be a quiet no-op.
    channel.resolve_permission(call.id, "deny")
