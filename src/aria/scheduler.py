"""Background job scheduler — daily briefing and weekly review."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from aria.agent.loop import Agent
from aria.channels.protocol import Channel
from aria.config import Config
from aria.events import ToolCallCompleted

_logger = logging.getLogger(__name__)

_DAILY_BRIEFING_PROMPT = (
    "Generate a concise daily briefing. "
    "List all open tasks (status todo or in_progress). "
    "Then list today's calendar events — use list_google_events if Google is authenticated, "
    "otherwise use list_events. Keep it short and actionable."
)

_WEEKLY_REVIEW_PROMPT = (
    "Generate a weekly review. "
    "List tasks completed this week, tasks still in progress, and any overdue tasks. "
    "Keep it brief."
)


class Scheduler:
    """Runs APScheduler cron jobs that trigger agent turns and send output to a channel."""

    def __init__(self, config: Config, agent: Agent, channel: Channel) -> None:
        self._config = config
        self._agent = agent
        self._channel = channel
        # Fire jobs in the user's configured timezone, so a scheduled "06:00"
        # means 06:00 local (config.timezone), consistent with how dates are
        # reasoned everywhere else. This stays host-independent: the zone is
        # explicit config, not the host's local timezone (APScheduler's default).
        self._scheduler = AsyncIOScheduler(timezone=config.timezone)

    def start(self) -> None:
        """Register configured jobs and start the background scheduler."""
        if self._config.scheduler_daily_briefing:
            trigger = _parse_time(self._config.scheduler_daily_briefing)
            self._scheduler.add_job(self._run_daily_briefing, trigger, id="daily_briefing")

        if self._config.scheduler_weekly_review:
            trigger = _parse_weekly(self._config.scheduler_weekly_review)
            self._scheduler.add_job(self._run_weekly_review, trigger, id="weekly_review")

        if self._scheduler.get_jobs():
            self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    async def _run_daily_briefing(self) -> None:
        await self._run_turn(_DAILY_BRIEFING_PROMPT)

    async def _run_weekly_review(self) -> None:
        await self._run_turn(_WEEKLY_REVIEW_PROMPT)

    async def _run_turn(self, message: str) -> None:
        try:
            async for event in self._agent.run_turn(message):
                if isinstance(event, ToolCallCompleted) and event.result.is_error:
                    # Unattended jobs have no operator watching the channel, so a
                    # denied or failed tool call is logged to leave an audit trail.
                    _logger.warning("Scheduled job tool call failed: %s", event.result.content)
                await self._channel.render_event(event)
        except Exception:
            _logger.exception("Scheduled job failed (prompt=%r)", message[:80])


def _parse_time(value: str) -> CronTrigger:
    """Parse 'HH:MM' into a daily CronTrigger."""
    hour, minute = value.strip().split(":")
    return CronTrigger(hour=int(hour), minute=int(minute))


def _parse_weekly(value: str) -> CronTrigger:
    """Parse 'Weekday HH:MM' (e.g. 'Monday 09:00') into a weekly CronTrigger."""
    day_str, time_str = value.strip().split(" ", 1)
    hour, minute = time_str.split(":")
    return CronTrigger(day_of_week=day_str[:3].lower(), hour=int(hour), minute=int(minute))
