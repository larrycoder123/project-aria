"""Console-script entry point: load config, wire deps, run the selected channel."""

import asyncio
import contextlib
import logging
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


def main() -> None:
    # Surface warnings to stderr (failed history compaction, scheduler job
    # failures); without this the app's library loggers go to nobody.
    logging.basicConfig(level=logging.WARNING)
    cwd = Path.cwd()
    config = load_config(cwd=cwd)
    channel = build_channel(config)
    ctx = build(config, channel.confirm_tool, cwd=cwd)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run(ctx, channel))


if __name__ == "__main__":
    main()
