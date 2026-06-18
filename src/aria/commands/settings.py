"""`/settings` command: print the current effective config (read-only).

Complements the write commands (`/model`, `/provider`, `/temperature`) and the
web Settings page with a quick way to see what is actually in effect, including
whether the active provider's API key is detected (its source, never its value).
"""

from collections.abc import Sequence

from aria.commands.context import CommandContext
from aria.commands.registry import SlashCommand
from aria.secrets import key_status


def settings_command(context: CommandContext) -> SlashCommand:
    async def handle(_args: Sequence[str]) -> str:
        return _render(context)

    return SlashCommand(name="settings", handler=handle)


def _render(context: CommandContext) -> str:
    config = context.config
    lines = [
        "ARIA settings (effective):",
        f"- provider: {config.provider} (key: {key_status(config.provider)})",
        f"- model: {config.model}",
        f"- temperature: {config.temperature}",
        f"- permission_mode: {config.permission_mode}",
        f"- timezone: {config.timezone}",
        f"- channel: {config.channel}",
        f"- max_iterations: {config.max_iterations}",
        f"- daily_briefing ({config.timezone}): {config.scheduler_daily_briefing or 'off'}",
        f"- weekly_review ({config.timezone}): {config.scheduler_weekly_review or 'off'}",
        f"- system_prompt: {'custom' if config.system_prompt else 'default'}",
        "",
        "Change live with /model, /provider, /temperature or the web Settings page.",
        f"Persisted to: {context.save_path}",
    ]
    return "\n".join(lines)
