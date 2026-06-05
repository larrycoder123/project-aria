"""Channel registry."""

from collections.abc import Callable, Mapping

from aria.channels.protocol import Channel
from aria.channels.telegram import TelegramChannel
from aria.channels.terminal import TerminalChannel
from aria.config import ChannelName, Config

type ChannelFactory = Callable[[Config], Channel]


_factories: Mapping[ChannelName, ChannelFactory] = {
    "terminal": lambda _config: TerminalChannel(),
    "telegram": lambda config: TelegramChannel(allowed_chat_id=config.telegram_chat_id),
}


def build_channel(config: Config) -> Channel:
    return _factories[config.channel](config)


def channel_names() -> tuple[ChannelName, ...]:
    return tuple(_factories)
