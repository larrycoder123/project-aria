"""Tests for the Scheduler — FakeAgent + FakeChannel, no real APScheduler firing."""

import logging

import pytest

from aria.agent.loop import Agent
from aria.channels.base import BaseChannel
from aria.config import Config
from aria.events import TextDelta, ToolCallRequested, TurnComplete
from aria.models import PermissionDecision, ToolCall
from aria.scheduler import Scheduler, _parse_time, _parse_weekly
from aria.tools.registry import Registry
from tests.fakes.fake_provider import FakeProvider
from tests.fakes.fake_tool import FakeTool


class FakeChannel(BaseChannel):
    """Captures send_text calls for assertions."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_text(self, text: str, *, end: str = "\n", style: str | None = None) -> None:
        self.sent.append(text)

    async def confirm_tool(self, call: ToolCall) -> PermissionDecision:
        return "allow"

    async def run(self, *args: object, **kwargs: object) -> None:
        pass


async def _allow(_: ToolCall) -> PermissionDecision:
    return "allow"


async def _deny(_: ToolCall) -> PermissionDecision:
    return "deny"


def _make_agent(text: str) -> Agent:
    provider = FakeProvider(scripts=[[TextDelta(text=text), TurnComplete()]])
    return Agent(
        provider=provider,
        registry=Registry([]),
        check_permission=_allow,
        system_prompt="test",
        max_iterations=5,
    )


async def test_run_turn_sends_text_to_channel() -> None:
    channel = FakeChannel()
    agent = _make_agent("Good morning!")
    scheduler = Scheduler(Config(), agent, channel)
    await scheduler._run_turn("briefing prompt")
    assert any("Good morning!" in s for s in channel.sent)


async def test_run_turn_swallows_exception() -> None:
    channel = FakeChannel()
    provider = FakeProvider(scripts=[])  # empty — will raise on stream()
    agent = Agent(
        provider=provider,
        registry=Registry([]),
        check_permission=_allow,
        system_prompt="test",
        max_iterations=5,
    )
    scheduler = Scheduler(Config(), agent, channel)
    # Should not raise — exceptions are logged and swallowed
    await scheduler._run_turn("this will fail")


async def test_run_turn_logs_when_scheduled_tool_is_denied(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unattended job whose tool call is denied must leave a log record, since
    no operator is watching the channel output."""
    call = ToolCall(id="c1", name="bash", arguments="{}")
    provider = FakeProvider(
        scripts=[[ToolCallRequested(tool_call=call)], [TextDelta(text="ok"), TurnComplete()]]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([FakeTool(name="bash")]),
        check_permission=_deny,
        system_prompt="test",
        max_iterations=5,
    )
    scheduler = Scheduler(Config(), agent, FakeChannel())

    with caplog.at_level(logging.WARNING):
        await scheduler._run_turn("try a write")

    assert any("denied" in record.getMessage().lower() for record in caplog.records)


async def test_start_does_not_start_scheduler_when_no_jobs_configured() -> None:
    channel = FakeChannel()
    agent = _make_agent("x")
    scheduler = Scheduler(Config(), agent, channel)
    scheduler.start()
    assert not scheduler._scheduler.running


async def test_start_registers_daily_briefing_job() -> None:
    channel = FakeChannel()
    agent = _make_agent("x")
    config = Config(scheduler_daily_briefing="08:00")
    scheduler = Scheduler(config, agent, channel)
    scheduler.start()
    assert scheduler._scheduler.running
    assert scheduler._scheduler.get_job("daily_briefing") is not None
    scheduler.stop()


async def test_start_registers_weekly_review_job() -> None:
    channel = FakeChannel()
    agent = _make_agent("x")
    config = Config(scheduler_weekly_review="Monday 09:00")
    scheduler = Scheduler(config, agent, channel)
    scheduler.start()
    assert scheduler._scheduler.running
    assert scheduler._scheduler.get_job("weekly_review") is not None
    scheduler.stop()


async def test_start_registers_both_jobs() -> None:
    channel = FakeChannel()
    agent = _make_agent("x")
    config = Config(scheduler_daily_briefing="07:30", scheduler_weekly_review="Friday 18:00")
    scheduler = Scheduler(config, agent, channel)
    scheduler.start()
    assert scheduler._scheduler.get_job("daily_briefing") is not None
    assert scheduler._scheduler.get_job("weekly_review") is not None
    scheduler.stop()


async def test_stop_is_safe_when_never_started() -> None:
    channel = FakeChannel()
    agent = _make_agent("x")
    scheduler = Scheduler(Config(), agent, channel)
    scheduler.stop()  # must not raise


def test_scheduler_uses_configured_timezone() -> None:
    scheduler = Scheduler(Config(timezone="Europe/Vienna"), _make_agent("x"), FakeChannel())
    assert str(scheduler._scheduler.timezone) == "Europe/Vienna"


def test_scheduler_defaults_to_utc_timezone() -> None:
    scheduler = Scheduler(Config(), _make_agent("x"), FakeChannel())
    assert str(scheduler._scheduler.timezone) == "UTC"


def test_parse_time_midnight() -> None:
    trigger = _parse_time("00:00")
    fields = {f.name: f for f in trigger.fields}
    assert str(fields["hour"]) == "0"
    assert str(fields["minute"]) == "0"


def test_parse_time_morning() -> None:
    trigger = _parse_time("08:30")
    fields = {f.name: f for f in trigger.fields}
    assert str(fields["hour"]) == "8"
    assert str(fields["minute"]) == "30"


def test_parse_weekly_monday() -> None:
    trigger = _parse_weekly("Monday 09:00")
    fields = {f.name: f for f in trigger.fields}
    assert str(fields["day_of_week"]) == "mon"
    assert str(fields["hour"]) == "9"
    assert str(fields["minute"]) == "0"


def test_parse_weekly_friday() -> None:
    trigger = _parse_weekly("Friday 18:30")
    fields = {f.name: f for f in trigger.fields}
    assert str(fields["day_of_week"]) == "fri"
    assert str(fields["hour"]) == "18"
    assert str(fields["minute"]) == "30"
