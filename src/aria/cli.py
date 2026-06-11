"""Console-script entry point: load config, wire deps, run the selected channel."""

import asyncio
import contextlib
import logging
import os
from pathlib import Path

from aria.app import AppContext, build
from aria.channels.protocol import Channel
from aria.channels.registry import build_channel
from aria.config import load_config
from aria.scheduler import Scheduler


async def _run(ctx: AppContext, channel: Channel) -> None:
    scheduler = Scheduler(ctx.config, ctx.scheduler_agent, channel)
    scheduler.start()
    try:
        await channel.run(
            ctx.agent,
            ctx.slash_commands,
            ctx.skills,
            command_context=ctx.command_context,
        )
    finally:
        scheduler.stop()


def _load_dotenv(path: Path) -> None:
    """Load KEY=VALUE lines from a .env file into the process environment.

    A real environment variable always wins (we never overwrite one already
    set), so env stays the top-precedence override and .env is just a convenient
    default source for local runs. A missing file is a no-op. Minimal on
    purpose: KEY=VALUE lines, '#' comments, optional surrounding quotes; no
    `export` keyword and no variable interpolation.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key:
            os.environ.setdefault(key, value.strip().strip('"').strip("'"))


def main() -> None:
    # Surface warnings to stderr (failed history compaction, scheduler job
    # failures); without this the app's library loggers go to nobody.
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Our own namespace at INFO gives a live activity feed (incoming messages,
    # tool calls, replies) without third-party INFO spam such as the Telegram
    # poll loop's HTTP requests.
    logging.getLogger("aria").setLevel(logging.INFO)
    cwd = Path.cwd()
    _load_dotenv(cwd / ".env")
    config = load_config(cwd=cwd)
    channel = build_channel(config)
    ctx = build(config, channel.confirm_tool, cwd=cwd)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run(ctx, channel))


if __name__ == "__main__":
    main()
