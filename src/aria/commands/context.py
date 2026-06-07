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

    def set_provider_persist(self, provider: ProviderName) -> None:
        # Switching providers needs a new client (and its API key) built at startup,
        # so persist the choice without rebuilding the live agent. Unlike set_provider
        # (used by the terminal /provider command), this never touches self.agent.
        self.config = replace(self.config, provider=provider)
        save_setting("provider", provider, path=self.save_path)

    # permission_mode and the scheduler only take effect at startup (they wire the
    # agent's permission check and the APScheduler jobs), so these persist the new
    # value without touching the running agent — the caller surfaces a restart notice.
    def set_permission_mode(self, mode: PermissionMode) -> None:
        self.config = replace(self.config, permission_mode=mode)
        save_setting("permission_mode", mode, path=self.save_path)

    def set_scheduler_daily_briefing(self, value: str) -> None:
        self.config = replace(self.config, scheduler_daily_briefing=value)
        save_setting("scheduler_daily_briefing", value, path=self.save_path)

    def set_scheduler_weekly_review(self, value: str) -> None:
        self.config = replace(self.config, scheduler_weekly_review=value)
        save_setting("scheduler_weekly_review", value, path=self.save_path)
