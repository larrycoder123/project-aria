"""Tests for the web settings page (Phase 3 — /api/settings).

Interface contract (`/api/settings`, behind the bearer token):
  * NEW signature:
      `WebChannel.build_app(agent, slash_commands, skills=None, *,
                            command_context: CommandContext | None = None) -> FastAPI`
    The `command_context` is keyword-only and enables `/api/settings`. It is
    built as
      `CommandContext(agent=<agent>, config=Config(),
                      save_path=tmp_path / ".aria.toml")`.
  * `GET /api/settings` (auth) -> 200 JSON with keys: `provider`, `model`,
    `temperature`, `permission_mode`, `timezone`, `max_iterations`,
    `scheduler_daily_briefing`, `scheduler_weekly_review`, and `keys`
    (a dict mapping `"openai"`/`"anthropic"` -> `"env"|"file"|"unset"`).
    The response NEVER contains a raw API key value.
  * `POST /api/settings` (auth) accepts any subset of
    `{provider, model, temperature, permission_mode, timezone,
      scheduler_daily_briefing, scheduler_weekly_review}`:
      - model/provider/temperature are LIVE-APPLIED to `agent.provider`.
      - ALL changes persist to `command_context.save_path` (the tmp `.aria.toml`).
      - permission_mode/scheduler changes set `restart_required: true` in the
        JSON response; a model-only change sets `restart_required: false`.
      - invalid values are rejected with 422 and a message naming the
        field/value.
  * `GET`/`POST /api/settings` with no token (or a wrong token) -> 401.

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


def _client(agent: Agent, command_context: CommandContext) -> TestClient:
    """Build the settings-enabled FastAPI app and wrap it in a `TestClient`."""
    channel = WebChannel(token=_TOKEN)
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


# 1. GET returns the full settings shape, including a `keys` status map.
def test_get_settings_returns_full_shape(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.get("/api/settings", headers=_auth())

    assert response.status_code == 200
    body = response.json()
    for key in (
        "provider",
        "model",
        "temperature",
        "permission_mode",
        "timezone",
        "max_iterations",
        "scheduler_daily_briefing",
        "scheduler_weekly_review",
        "keys",
    ):
        assert key in body, f"missing settings field: {key}"
    assert set(body["keys"]) == {"openai", "anthropic"}
    for status in body["keys"].values():
        assert status in {"env", "file", "unset"}


# 2. GET never leaks a raw API key value in the response body.
def test_get_settings_never_leaks_raw_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-value")
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.get("/api/settings", headers=_auth())

    assert response.status_code == 200
    assert "sk-super-secret-value" not in response.text


# 3. POST {"model": ...} live-applies to the provider AND persists to the file.
def test_post_model_live_applies_and_persists(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"model": "new-model"}, headers=_auth())

    assert response.status_code == 200
    assert agent.provider.model == "new-model"
    assert 'model = "new-model"' in context.save_path.read_text(encoding="utf-8")


# 4. POST {"temperature": ...} live-applies to the provider AND persists.
def test_post_temperature_live_applies_and_persists(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"temperature": 0.2}, headers=_auth())

    assert response.status_code == 200
    assert agent.provider.temperature == 0.2
    assert "temperature = 0.2" in context.save_path.read_text(encoding="utf-8")


# 5. POST {"provider": ...} persists the provider choice to the file.
def test_post_provider_persists(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"provider": "anthropic"}, headers=_auth())

    assert response.status_code == 200
    assert 'provider = "anthropic"' in context.save_path.read_text(encoding="utf-8")


# 6. A model-only change does not require a restart.
def test_post_model_does_not_require_restart(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"model": "another-model"}, headers=_auth())

    assert response.status_code == 200
    assert response.json()["restart_required"] is False


# 7. A permission_mode change persists AND signals that a restart is required.
def test_post_permission_mode_requires_restart(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post(
            "/api/settings", json={"permission_mode": "allow_all"}, headers=_auth()
        )

    assert response.status_code == 200
    assert response.json()["restart_required"] is True
    assert 'permission_mode = "allow_all"' in context.save_path.read_text(encoding="utf-8")


# 8. A scheduler change persists AND signals that a restart is required.
def test_post_scheduler_requires_restart(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post(
            "/api/settings", json={"scheduler_daily_briefing": "06:00"}, headers=_auth()
        )

    assert response.status_code == 200
    assert response.json()["restart_required"] is True
    assert 'scheduler_daily_briefing = "06:00"' in context.save_path.read_text(encoding="utf-8")


# 9. An invalid temperature is rejected with 422 and a message naming the field.
def test_post_invalid_temperature_is_rejected(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"temperature": "hot"}, headers=_auth())

    assert response.status_code == 422
    assert "temperature" in response.text


# 10. An invalid provider is rejected with 422, naming the field or value.
def test_post_invalid_provider_is_rejected(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"provider": "bogus"}, headers=_auth())

    assert response.status_code == 422
    assert "provider" in response.text or "bogus" in response.text


# 11. GET /api/settings without a token is unauthorized.
def test_get_settings_without_token_is_unauthorized(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.get("/api/settings")

    assert response.status_code == 401


# 12. POST /api/settings with a wrong token is unauthorized.
def test_post_settings_with_wrong_token_is_unauthorized(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post(
            "/api/settings",
            json={"model": "x"},
            headers={"Authorization": "Bearer wrong-token"},
        )

    assert response.status_code == 401


# 13. An empty POST body is a no-op: 200, no restart, nothing persisted.
def test_post_empty_body_is_noop(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={}, headers=_auth())

    assert response.status_code == 200
    assert response.json()["restart_required"] is False
    assert not context.save_path.exists()


# 14. A weekly-review change persists AND requires a restart (symmetry with daily).
def test_post_scheduler_weekly_review_requires_restart(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post(
            "/api/settings",
            json={"scheduler_weekly_review": "Monday 07:00"},
            headers=_auth(),
        )

    assert response.status_code == 200
    assert response.json()["restart_required"] is True
    persisted = context.save_path.read_text(encoding="utf-8")
    assert 'scheduler_weekly_review = "Monday 07:00"' in persisted


# 15. A provider switch persists but does NOT rebuild the live agent's provider.
def test_post_provider_does_not_rebuild_agent(tmp_path: Path) -> None:
    agent = _agent()
    original_provider = agent.provider
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"provider": "anthropic"}, headers=_auth())

    assert response.status_code == 200
    # set_provider_persist must not swap the live provider (new client needs a key at startup).
    assert agent.provider is original_provider


# 16. An empty model string is rejected (min_length guard), not persisted.
def test_post_empty_model_is_rejected(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"model": ""}, headers=_auth())

    assert response.status_code == 422


# 17. A timezone change persists AND requires a restart (the prompt is built at startup).
def test_post_timezone_persists_and_requires_restart(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"timezone": "Europe/Vienna"}, headers=_auth())

    assert response.status_code == 200
    assert response.json()["restart_required"] is True
    assert 'timezone = "Europe/Vienna"' in context.save_path.read_text(encoding="utf-8")


# 18. An invalid timezone is rejected with 422 and names the field.
def test_post_invalid_timezone_is_rejected(tmp_path: Path) -> None:
    agent = _agent()
    context = _context(agent, tmp_path)

    with _client(agent, context) as client:
        response = client.post("/api/settings", json={"timezone": "Mars/Olympus"}, headers=_auth())

    assert response.status_code == 422
    assert "timezone" in response.text
