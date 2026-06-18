"""Mutable command context for commands that change live app settings."""

from dataclasses import dataclass, replace
from pathlib import Path

from aria.agent.loop import Agent
from aria.config import Config, PermissionMode, ProviderName, save_setting
from aria.providers.registry import build_provider


@dataclass(slots=True)
class CommandContext:
    """State shared by slash commands during a channel session."""

    agent: Agent
    config: Config
    save_path: Path

    def set_model(self, model: str) -> None:
        self.config = replace(self.config, model=model)
        self.agent.provider.model = model
        save_setting("model", model, path=self.save_path)

    def set_provider(self, provider: ProviderName) -> None:
        self.config = replace(self.config, provider=provider)
        self.agent.provider = build_provider(self.config)
        save_setting("provider", provider, path=self.save_path)

    def set_temperature(self, temperature: float) -> None:
        self.config = replace(self.config, temperature=temperature)
        self.agent.provider.temperature = temperature
        save_setting("temperature", temperature, path=self.save_path)

    # These take effect only at startup (provider needs a new client/key; permission_mode
    # wires the permission check; the scheduler wires APScheduler jobs), so they persist
    # without touching the running agent — the caller surfaces a restart notice. They
    # persist BEFORE updating self.config so a failed write leaves memory and disk in
    # agreement (there is no live effect to roll back). Unlike set_provider (terminal
    # /provider), set_provider_persist never rebuilds self.agent.
    def set_provider_persist(self, provider: ProviderName) -> None:
        save_setting("provider", provider, path=self.save_path)
        self.config = replace(self.config, provider=provider)

    def set_permission_mode(self, mode: PermissionMode) -> None:
        save_setting("permission_mode", mode, path=self.save_path)
        self.config = replace(self.config, permission_mode=mode)

    def set_timezone(self, timezone: str) -> None:
        save_setting("timezone", timezone, path=self.save_path)
        self.config = replace(self.config, timezone=timezone)

    def set_scheduler_daily_briefing(self, value: str) -> None:
        save_setting("scheduler_daily_briefing", value, path=self.save_path)
        self.config = replace(self.config, scheduler_daily_briefing=value)

    def set_scheduler_weekly_review(self, value: str) -> None:
        save_setting("scheduler_weekly_review", value, path=self.save_path)
        self.config = replace(self.config, scheduler_weekly_review=value)
