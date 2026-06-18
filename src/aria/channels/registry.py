"""Channel registry."""

import logging
import os
import secrets
import sys
from collections.abc import Callable, Mapping

from aria.channels.protocol import Channel
from aria.channels.telegram import TelegramChannel
from aria.channels.terminal import TerminalChannel
from aria.config import ChannelName, Config

_logger = logging.getLogger(__name__)

type ChannelFactory = Callable[[Config], Channel]


def _build_web(_config: Config) -> Channel:
    """Build the web channel.

    Its bearer token comes from ARIA_WEB_TOKEN. If that is unset we mint a random
    token for this run and print it to the terminal, so `uv run aria` works out of
    the box; set ARIA_WEB_TOKEN to keep the token stable across restarts (a freshly
    generated one forces re-pairing in the browser).
    """
    from aria.channels.web import WebChannel

    token = os.environ.get("ARIA_WEB_TOKEN", "")
    if not token:
        token = secrets.token_urlsafe(32)
        # Show the secret only on the controlling terminal, never through the
        # logging subsystem: a file or remote log handler could otherwise persist
        # the bearer token. The advisory logged below carries no secret.
        print(
            f"\nARIA web token (generated for this run): {token}\n"
            "Paste it into the web UI. Set ARIA_WEB_TOKEN to keep it stable "
            "across restarts.\n",
            file=sys.stderr,
        )
        _logger.warning(
            "ARIA_WEB_TOKEN not set; generated a temporary web token (printed to "
            "the console). Set ARIA_WEB_TOKEN to keep it stable across restarts."
        )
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
