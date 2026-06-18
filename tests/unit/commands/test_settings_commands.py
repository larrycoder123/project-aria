"""Unit tests for the settings slash commands (read + write)."""

from pathlib import Path

import pytest

from aria.agent.loop import Agent
from aria.commands.context import CommandContext
from aria.commands.model import model_command
from aria.commands.provider import provider_command
from aria.commands.registry import SlashCommandError
from aria.commands.settings import settings_command
from aria.commands.temperature import temperature_command
from aria.config import Config, load_config
from aria.models import PermissionDecision, ToolCall
from aria.tools.registry import Registry
from tests.fakes.fake_provider import FakeProvider


def _context(tmp_path: Path) -> CommandContext:
    provider = FakeProvider(scripts=[], model="initial", temperature=0.7)
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=_allow,
    )
    return CommandContext(agent=agent, config=Config(), save_path=tmp_path / "config.toml")


async def _allow(_call: ToolCall) -> PermissionDecision:
    return "allow"


async def test_model_command_mutates_provider_and_persists(tmp_path: Path) -> None:
    context = _context(tmp_path)

    result = await model_command(context).handler(["replaced"])

    assert context.agent.provider.model == "replaced"
    assert context.config.model == "replaced"
    assert "replaced" in result
    reloaded = load_config(cwd=tmp_path / "elsewhere", user_config_path=context.save_path)
    assert reloaded.model == "replaced"


async def test_model_command_rejects_zero_or_multiple_args(tmp_path: Path) -> None:
    context = _context(tmp_path)
    handler = model_command(context).handler

    with pytest.raises(SlashCommandError, match="usage"):
        await handler([])
    with pytest.raises(SlashCommandError, match="usage"):
        await handler(["one", "two"])

    assert context.agent.provider.model == "initial"
    assert not context.save_path.exists()


async def test_temperature_command_mutates_provider_and_persists(tmp_path: Path) -> None:
    context = _context(tmp_path)

    result = await temperature_command(context).handler(["0.2"])

    assert context.agent.provider.temperature == pytest.approx(0.2)
    assert context.config.temperature == pytest.approx(0.2)
    assert "0.2" in result
    reloaded = load_config(cwd=tmp_path / "elsewhere", user_config_path=context.save_path)
    assert reloaded.temperature == pytest.approx(0.2)


async def test_temperature_command_rejects_invalid_values(tmp_path: Path) -> None:
    context = _context(tmp_path)
    handler = temperature_command(context).handler

    with pytest.raises(SlashCommandError, match="number"):
        await handler(["hot"])
    with pytest.raises(SlashCommandError, match="between"):
        await handler(["3"])

    assert context.agent.provider.temperature == pytest.approx(0.7)
    assert not context.save_path.exists()


async def test_provider_command_rebuilds_provider_and_persists(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = _context(tmp_path)
    built_configs: list[Config] = []

    def build_fake(config: Config) -> FakeProvider:
        built_configs.append(config)
        return FakeProvider(
            scripts=[],
            model=config.model,
            temperature=config.temperature,
        )

    monkeypatch.setattr("aria.commands.context.build_provider", build_fake)

    result = await provider_command(context).handler(["anthropic"])

    assert context.config.provider == "anthropic"
    assert context.agent.provider is not None
    assert built_configs[-1].provider == "anthropic"
    assert "anthropic" in result
    reloaded = load_config(cwd=tmp_path / "elsewhere", user_config_path=context.save_path)
    assert reloaded.provider == "anthropic"


async def test_provider_command_rejects_unknown_provider(tmp_path: Path) -> None:
    context = _context(tmp_path)

    with pytest.raises(SlashCommandError, match="unknown provider"):
        await provider_command(context).handler(["cohere"])

    assert context.config.provider == "openai"
    assert not context.save_path.exists()


async def test_settings_command_renders_effective_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-present")
    agent = Agent(
        provider=FakeProvider(scripts=[], model="m", temperature=0.7),
        registry=Registry(),
        check_permission=_allow,
    )
    config = Config(
        provider="openai",
        model="gpt-4o-mini",
        temperature=0.3,
        timezone="Europe/Vienna",
        permission_mode="allow_all",
        channel="web",
        max_iterations=12,
    )
    context = CommandContext(agent=agent, config=config, save_path=tmp_path / "config.toml")

    result = await settings_command(context).handler([])

    assert "provider: openai (key: env)" in result
    assert "model: gpt-4o-mini" in result
    assert "temperature: 0.3" in result
    assert "permission_mode: allow_all" in result
    assert "timezone: Europe/Vienna" in result
    assert "channel: web" in result
    assert "max_iterations: 12" in result
    # Read-only command: it must never persist anything.
    assert not context.save_path.exists()


async def test_settings_command_marks_scheduler_off_and_default_prompt(tmp_path: Path) -> None:
    context = _context(tmp_path)  # Config() defaults: schedulers unset, no custom prompt

    result = await settings_command(context).handler([])

    assert "daily_briefing (UTC): off" in result
    assert "weekly_review (UTC): off" in result
    assert "system_prompt: default" in result
