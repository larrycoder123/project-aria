"""Tests for the PWA app shell (Phase 5 — manifest + service worker).

STUB MODE / RED: the `/manifest.json` and `/sw.js` routes do not exist yet
(they return 404), and the index HTML does not yet reference the manifest or
register the service worker. Those failures are the intended RED state,
encoding the contract the implementation must satisfy.

Interface contract encoded here (honor these when implementing the PWA shell):
  * `GET /manifest.json` -> 200; content-type `application/manifest+json` or
    `application/json`; JSON body has `name`, `short_name`, `start_url`,
    `display == "standalone"`, and a non-empty `icons` list. No auth required
    (public app shell).
  * `GET /sw.js` -> 200; content-type starts with `text/javascript` or
    `application/javascript`; body contains both an install and a fetch handler
    (substrings "install" and "fetch"). No auth required.
  * `GET /` body references the manifest (`rel="manifest"`) AND registers the
    service worker (`serviceWorker` / `register`).

`TestClient` runs its own event loop, so the HTTP tests are plain `def`
(NOT `async def`) — an async test body would deadlock the synchronous client.
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from aria.agent.loop import Agent
from aria.channels.web import WebChannel
from aria.commands.registry import SlashCommands
from aria.events import AgentEvent, TextDelta
from aria.tools.registry import Registry
from tests.fakes.fake_permission import FakePermission
from tests.fakes.fake_provider import FakeProvider

_TOKEN = "test-secret-token"


def _agent(scripts: list[list[AgentEvent]]) -> Agent:
    """Build an `Agent` driven by a scripted `FakeProvider` (no network)."""
    return Agent(
        provider=FakeProvider(scripts=scripts),
        registry=Registry(),
        check_permission=FakePermission(),
    )


def _client(agent: Agent) -> TestClient:
    """Build the FastAPI app for `agent` and wrap it in a `TestClient`."""
    channel = WebChannel(token=_TOKEN)
    app = channel.build_app(agent, SlashCommands.from_iterable([]), None)
    assert isinstance(app, FastAPI)
    return TestClient(app)


# 1. manifest.json is served publicly with the required PWA fields.
def test_manifest_is_served_with_required_fields() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.get("/manifest.json")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        ("application/manifest+json", "application/json")
    )
    body = response.json()
    assert body["name"]
    assert body["short_name"]
    assert body["start_url"]
    assert body["display"] == "standalone"
    assert isinstance(body["icons"], list)
    assert len(body["icons"]) > 0


# 2. The service worker is served publicly with install + fetch handlers.
def test_service_worker_is_served_with_handlers() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.get("/sw.js")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        ("text/javascript", "application/javascript")
    )
    body = response.text
    assert "install" in body
    assert "fetch" in body


# 3. The index HTML links the manifest and registers the service worker.
def test_index_references_manifest_and_registers_sw() -> None:
    agent = _agent([[TextDelta(text="unused")]])

    with _client(agent) as client:
        response = client.get("/")

    assert response.status_code == 200
    body = response.text
    assert 'rel="manifest"' in body
    assert "serviceWorker" in body
    assert "register" in body
