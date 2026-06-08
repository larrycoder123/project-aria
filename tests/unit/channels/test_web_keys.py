"""Tests for the web provider-keys endpoint (Phase 4 — /api/settings/keys).

Interface contract (`/api/settings/keys`, behind the bearer token):
  * NEW: `WebChannel(token=..., secrets_path: Path | None = None)` — where the
    channel reads/writes provider keys.
  * `POST /api/settings/keys` (auth) JSON `{"provider": "openai",
    "key": "sk-secret-xyz"}` -> 200; the key is written to the channel's
    `secrets_path` (so it resolves from that file afterwards).
    Invalid provider (`{"provider": "bogus", "key": "x"}`) -> 422.
  * LEAK CHECK: after saving a key, `GET /api/settings` (needs a
    `command_context`) -> the response text must NOT contain the raw key, and
    `response.json()["keys"]["openai"] == "file"` (env cleared in the test).
  * `POST /api/settings/keys` with no token -> 401.

The channel uses its `secrets_path` for BOTH the keys endpoint and the `keys`
status in `GET /api/settings`.

`TestClient` runs its own event loop, so the HTTP tests are plain `def`
(NOT `async def`) — an async test body would deadlock the synchronous client.
"""

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from aria.agent.loop import Agent
from aria.channels.web import WebChannel
from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommands
from aria.config import Config
from aria.events import AgentEvent
from aria.secrets import resolve_provider_key
from aria.tools.registry import Registry
from tests.fakes.fake_permission import FakePermission
from tests.fakes.fake_provider import FakeProvider

_TOKEN = "test-secret-token"


def _agent(scripts: list[list[AgentEvent]] | None = None) -> Agent:
    """Build an `Agent` driven by a scripted `FakeProvider` (no network)."""
    return Agent(
        provider=FakeProvider(scripts=scripts if scripts is not None else []),
        registry=Registry(),
        check_permission=FakePermission(),
    )


def _context(agent: Agent, tmp_path: Path) -> CommandContext:
    """Build a CommandContext that persists to a tmp `.aria.toml`."""
    return CommandContext(agent=agent, config=Config(), save_path=tmp_path / ".aria.toml")


def _client(
    agent: Agent,
    secrets_path: Path,
    command_context: CommandContext | None = None,
) -> TestClient:
    """Build a keys-enabled FastAPI app (channel knows its `secrets_path`)."""
    channel = WebChannel(token=_TOKEN, secrets_path=secrets_path)
    app = channel.build_app(
        agent,
        SlashCommands.from_iterable([]),
        None,
        command_context=command_context,
    )
    assert isinstance(app, FastAPI)
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {_TOKEN}"}


# 1. POST a key writes it to the channel's secrets_path (resolvable afterwards).
def test_post_key_writes_to_secrets_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"
    agent = _agent()

    with _client(agent, secrets_path) as client:
        response = client.post(
            "/api/settings/keys",
            json={"provider": "openai", "key": "sk-secret-xyz"},
            headers=_auth(),
        )

    assert response.status_code == 200
    assert resolve_provider_key("openai", secrets_path=secrets_path) == "sk-secret-xyz"


# 2. An invalid provider is rejected with 422.
def test_post_key_invalid_provider_is_rejected(tmp_path: Path) -> None:
    secrets_path = tmp_path / "secrets.json"
    agent = _agent()

    with _client(agent, secrets_path) as client:
        response = client.post(
            "/api/settings/keys",
            json={"provider": "bogus", "key": "x"},
            headers=_auth(),
        )

    assert response.status_code == 422


# 3. LEAK CHECK: GET /api/settings hides the raw key and reports status "file".
def test_get_settings_after_save_hides_key_and_reports_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    secrets_path = tmp_path / "secrets.json"
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, secrets_path, context) as client:
        save = client.post(
            "/api/settings/keys",
            json={"provider": "openai", "key": "sk-secret-xyz"},
            headers=_auth(),
        )
        assert save.status_code == 200

        response = client.get("/api/settings", headers=_auth())

    assert response.status_code == 200
    assert "sk-secret-xyz" not in response.text
    assert response.json()["keys"]["openai"] == "file"


# 4. POST /api/settings/keys without a token is unauthorized.
def test_post_key_without_token_is_unauthorized(tmp_path: Path) -> None:
    secrets_path = tmp_path / "secrets.json"
    agent = _agent()

    with _client(agent, secrets_path) as client:
        response = client.post(
            "/api/settings/keys",
            json={"provider": "openai", "key": "sk-secret-xyz"},
        )

    assert response.status_code == 401


# 5. An empty key is rejected (min_length guard), not written.
def test_post_empty_key_is_rejected(tmp_path: Path) -> None:
    secrets_path = tmp_path / "secrets.json"
    agent = _agent()

    with _client(agent, secrets_path) as client:
        response = client.post(
            "/api/settings/keys",
            json={"provider": "openai", "key": ""},
            headers=_auth(),
        )

    assert response.status_code == 422
