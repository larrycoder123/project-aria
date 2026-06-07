"""Channel registry."""

import os
from collections.abc import Callable, Mapping

from aria.channels.protocol import Channel
from aria.channels.telegram import TelegramChannel
from aria.channels.terminal import TerminalChannel
from aria.config import ChannelName, Config, ConfigError

type ChannelFactory = Callable[[Config], Channel]


def _build_web(_config: Config) -> Channel:
    """Build the web channel; its bearer token comes from the ARIA_WEB_TOKEN env var."""
    from aria.channels.web import WebChannel

    token = os.environ.get("ARIA_WEB_TOKEN", "")
    if not token:
        raise ConfigError("ARIA_WEB_TOKEN must be set to use the web channel")
    return WebChannel(token=token)


_factories: Mapping[ChannelName, ChannelFactory] = {
    "terminal": lambda _config: TerminalChannel(),
    "telegram": lambda config: TelegramChannel(allowed_chat_id=config.telegram_chat_id),
    "web": _build_web,
}


def build_channel(config: Config) -> Channel:
    return _factories[config.channel](config)


def channel_names() -> tuple[ChannelName, ...]:
    return tuple(_factories)
