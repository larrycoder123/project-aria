"""Config loading from TOML and environment defaults.

Precedence: per-project `.aria.toml` (cwd) > user-level config.toml >
built-in defaults. Secrets (API keys, base URL) live in env vars, never here.
Unknown keys are ignored; type mismatches raise `ConfigError`.
"""

import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import platformdirs

from aria.errors import AriaError

type TomlScalar = str | int | float | bool

type PermissionMode = Literal["ask_each", "allow_readonly", "allow_all"]
type ProviderName = Literal["openai", "anthropic"]
type ChannelName = Literal["terminal", "telegram", "web"]

_PERMISSION_MODES: frozenset[PermissionMode] = frozenset(
    ("ask_each", "allow_readonly", "allow_all")
)
_PROVIDER_NAMES: frozenset[ProviderName] = frozenset(("openai", "anthropic"))
_CHANNEL_NAMES: frozenset[ChannelName] = frozenset(("terminal", "telegram", "web"))


class ConfigError(AriaError):
    """Raised when a config file has a value of the wrong type or shape."""


@dataclass(frozen=True, slots=True)
class Config:
    provider: ProviderName = "openai"
    model: str = "gpt-4o-mini"
    temperature: float = 0.7
    timezone: str = "UTC"
    max_tokens: int | None = None
    system_prompt: str | None = None
    permission_mode: PermissionMode = "ask_each"
    max_iterations: int = 25
    history_token_budget: int = 8000
    keep_last_turns: int = 4
    channel: ChannelName = "terminal"
    telegram_chat_id: int | None = None
    scheduler_daily_briefing: str | None = None
    scheduler_weekly_review: str | None = None
    # One optional MCP server: when mcp_server_command is set, its tools are
    # discovered at startup and exposed as `mcp_<tool>` (terminal channel only).
    mcp_server_command: str | None = None
    mcp_server_args: tuple[str, ...] = ()


def load_config(
    *,
    cwd: Path | None = None,
    user_config_path: Path | None = None,
) -> Config:
    """Merge user and project TOML files over the defaults."""
    user_path = user_config_path or default_user_config_path()
    project_path = (cwd or Path.cwd()) / ".aria.toml"

    merged: dict[str, Any] = {}
    for path in (user_path, project_path):
        if path.is_file():
            with path.open("rb") as f:
                merged.update(tomllib.load(f))
    return _from_dict(merged)


def default_user_config_path() -> Path:
    return Path(platformdirs.user_config_dir("aria")) / "config.toml"


def save_setting(key: str, value: TomlScalar, *, path: Path) -> None:
    """Write one top-level TOML key, preserving other keys."""
    raw: dict[str, Any] = {}
    if path.is_file():
        with path.open("rb") as f:
            raw = tomllib.load(f)
    raw[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_serialize_toml(raw), encoding="utf-8")


def _from_dict(raw: Mapping[str, Any]) -> Config:
    defaults = Config()
    max_tokens_raw = raw.get("max_tokens", defaults.max_tokens)
    system_prompt_raw = raw.get("system_prompt", defaults.system_prompt)
    telegram_chat_id_raw = raw.get("telegram_chat_id", defaults.telegram_chat_id)
    scheduler_daily_briefing_raw = raw.get(
        "scheduler_daily_briefing", defaults.scheduler_daily_briefing
    )
    scheduler_weekly_review_raw = raw.get(
        "scheduler_weekly_review", defaults.scheduler_weekly_review
    )
    mcp_server_command_raw = raw.get("mcp_server_command", defaults.mcp_server_command)
    return Config(
        provider=_as_provider(raw.get("provider", defaults.provider)),
        model=_as_str(raw.get("model", defaults.model), "model"),
        temperature=_as_float(raw.get("temperature", defaults.temperature), "temperature"),
        timezone=_as_timezone(raw.get("timezone", defaults.timezone)),
        max_tokens=None if max_tokens_raw is None else _as_int(max_tokens_raw, "max_tokens"),
        system_prompt=(
            None if system_prompt_raw is None else _as_str(system_prompt_raw, "system_prompt")
        ),
        permission_mode=_as_permission_mode(raw.get("permission_mode", defaults.permission_mode)),
        max_iterations=_as_int(
            raw.get("max_iterations", defaults.max_iterations), "max_iterations"
        ),
        history_token_budget=_as_positive_int(
            raw.get("history_token_budget", defaults.history_token_budget),
            "history_token_budget",
        ),
        keep_last_turns=_as_positive_int(
            raw.get("keep_last_turns", defaults.keep_last_turns), "keep_last_turns"
        ),
        channel=_as_channel(raw.get("channel", defaults.channel)),
        telegram_chat_id=(
            None
            if telegram_chat_id_raw is None
            else _as_int(telegram_chat_id_raw, "telegram_chat_id")
        ),
        scheduler_daily_briefing=(
            None
            if scheduler_daily_briefing_raw is None
            else _as_str(scheduler_daily_briefing_raw, "scheduler_daily_briefing")
        ),
        scheduler_weekly_review=(
            None
            if scheduler_weekly_review_raw is None
            else _as_str(scheduler_weekly_review_raw, "scheduler_weekly_review")
        ),
        mcp_server_command=(
            None
            if mcp_server_command_raw is None
            else _as_str(mcp_server_command_raw, "mcp_server_command")
        ),
        mcp_server_args=_as_str_tuple(
            raw.get("mcp_server_args", list(defaults.mcp_server_args)), "mcp_server_args"
        ),
    )


def _as_str(value: object, field: str) -> str:
    if isinstance(value, str):
        return value
    raise ConfigError(f"{field} must be a string, got {type(value).__name__}")


def _as_float(value: object, field: str) -> float:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    raise ConfigError(f"{field} must be a number, got {type(value).__name__}")


def _as_int(value: object, field: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ConfigError(f"{field} must be an integer, got {type(value).__name__}")


def _as_positive_int(value: object, field: str) -> int:
    number = _as_int(value, field)
    if number < 1:
        raise ConfigError(f"{field} must be at least 1, got {number}")
    return number


def _as_str_tuple(value: object, field: str) -> tuple[str, ...]:
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return tuple(value)
    raise ConfigError(f"{field} must be a list of strings")


def _as_permission_mode(value: object) -> PermissionMode:
    if value in _PERMISSION_MODES:
        return value
    raise ConfigError(f"unknown permission_mode: {value!r}")


def _as_provider(value: object) -> ProviderName:
    if value in _PROVIDER_NAMES:
        return value
    raise ConfigError(f"unknown provider: {value!r}")


def _as_channel(value: object) -> ChannelName:
    if value in _CHANNEL_NAMES:
        return value
    raise ConfigError(f"unknown channel: {value!r}")


def _as_timezone(value: object) -> str:
    name = _as_str(value, "timezone")
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ConfigError(
            f"unknown timezone {name!r}; use an IANA name like 'Europe/Vienna' or 'UTC'"
        ) from exc
    return name


def _serialize_toml(data: Mapping[str, Any]) -> str:
    return "".join(f"{key} = {_format_value(value, key)}\n" for key, value in data.items())


def _format_value(value: object, field: str) -> str:
    # bool is a subclass of int; check it first.
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        # JSON strings are valid TOML basic strings.
        return json.dumps(value)
    if isinstance(value, int | float):
        return repr(value)
    raise ConfigError(f"cannot serialize {field}: unsupported type {type(value).__name__}")
