"""Unit tests for the agent loop.

Drives `Agent.run_turn` against a `FakeProvider` and a `FakeTool` so we can
script multi-round conversations deterministically without any real I/O.
The mid-stream gating test uses an `asyncio.Event` to prove the loop actually
awaits the permission callable before dispatching a tool.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence

import pytest

from aria.agent.loop import Agent
from aria.agent.prompt import DEFAULT_SYSTEM_PROMPT
from aria.errors import AriaError
from aria.events import (
    AgentEvent,
    TextDelta,
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
    TurnComplete,
)
from aria.models import Message, PermissionDecision, ToolCall, ToolResult, ToolSchema
from aria.tools.protocol import ToolPermission
from aria.tools.registry import Registry
from tests.fakes.fake_permission import FakePermission
from tests.fakes.fake_provider import FakeProvider
from tests.fakes.fake_tool import FakeTool


async def test_text_only_turn_yields_deltas_then_turn_complete() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hel"), TextDelta(text="lo")]])
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
    )

    events = [e async for e in agent.run_turn("hi")]

    assert events == [TextDelta(text="hel"), TextDelta(text="lo"), TurnComplete()]
    assert agent.state.messages == (
        Message(role="user", content="hi"),
        Message(role="assistant", content="hello"),
    )


async def test_runs_tool_then_continues_with_result_in_next_round() -> None:
    tool = FakeTool(
        name="read",
        scripted_results=[ToolResult(tool_call_id="", content="FILE_BODY")],
    )
    call = ToolCall(id="c1", name="read", arguments='{"path": "x"}')
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="done")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(),
    )

    events = [e async for e in agent.run_turn("read x")]

    assert events == [
        ToolCallRequested(tool_call=call),
        ToolCallStarted(tool_call=call),
        ToolCallCompleted(result=ToolResult(tool_call_id="c1", content="FILE_BODY")),
        TextDelta(text="done"),
        TurnComplete(),
    ]
    assert tool.received == [call]
    assert agent.state.messages == (
        Message(role="user", content="read x"),
        Message(role="assistant", content="", tool_calls=(call,)),
        Message(role="tool", content="FILE_BODY", tool_call_id="c1"),
        Message(role="assistant", content="done"),
    )


async def test_second_provider_call_includes_tool_result_message() -> None:
    tool = FakeTool(name="read", scripted_results=[ToolResult(tool_call_id="", content="BODY")])
    call = ToolCall(id="c1", name="read", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="ok")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(),
    )

    [_ async for _ in agent.run_turn("go")]

    system_message = Message(role="system", content=DEFAULT_SYSTEM_PROMPT)
    # First call: system + user. Second call also includes assistant(tool_call) + tool result.
    first_messages, _ = provider.received_calls[0]
    second_messages, _ = provider.received_calls[1]
    assert first_messages == (system_message, Message(role="user", content="go"))
    assert second_messages == (
        system_message,
        Message(role="user", content="go"),
        Message(role="assistant", content="", tool_calls=(call,)),
        Message(role="tool", content="BODY", tool_call_id="c1"),
    )


async def test_denied_tool_call_returns_error_result_without_invoking_tool() -> None:
    tool = FakeTool(name="bash")
    call = ToolCall(id="c1", name="bash", arguments='{"cmd": "rm -rf /"}')
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="ok, skipping")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(default="deny"),
    )

    events = [e async for e in agent.run_turn("be dangerous")]

    completed = [e for e in events if isinstance(e, ToolCallCompleted)]
    started = [e for e in events if isinstance(e, ToolCallStarted)]
    assert len(completed) == 1
    assert started == []
    assert completed[0].result.is_error is True
    assert "denied" in completed[0].result.content.lower()
    assert tool.received == []  # tool was never invoked


async def test_error_result_is_persisted_to_history_with_flag() -> None:
    """A denied tool call records a tool message flagged is_error, so the provider
    can forward the structured error signal to the model on the next round."""
    tool = FakeTool(name="bash")
    call = ToolCall(id="c1", name="bash", arguments='{"cmd": "rm -rf /"}')
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="ok")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(default="deny"),
    )

    [_ async for _ in agent.run_turn("be dangerous")]

    tool_messages = [m for m in agent.state.messages if m.role == "tool"]
    assert len(tool_messages) == 1
    assert tool_messages[0].is_error is True


async def test_unknown_tool_returns_error_result() -> None:
    call = ToolCall(id="c1", name="missing", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="that tool doesn't exist")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
    )

    events = [e async for e in agent.run_turn("call missing")]

    completed = [e for e in events if isinstance(e, ToolCallCompleted)]
    started = [e for e in events if isinstance(e, ToolCallStarted)]
    assert started == []
    assert completed[0].result.is_error is True
    assert "missing" in completed[0].result.content


async def test_multiple_tool_calls_in_one_round_run_in_order() -> None:
    read_tool = FakeTool(name="read", scripted_results=[ToolResult(tool_call_id="", content="R")])
    bash_tool = FakeTool(name="bash", scripted_results=[ToolResult(tool_call_id="", content="B")])
    call_a = ToolCall(id="a", name="read", arguments="{}")
    call_b = ToolCall(id="b", name="bash", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call_a), ToolCallRequested(tool_call=call_b)],
            [TextDelta(text="all done")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([read_tool, bash_tool]),
        check_permission=FakePermission(),
    )

    events = [e async for e in agent.run_turn("do two things")]
    started_calls = [e.tool_call.id for e in events if isinstance(e, ToolCallStarted)]
    completed_results = [e.result for e in events if isinstance(e, ToolCallCompleted)]

    assert started_calls == ["a", "b"]
    assert [r.tool_call_id for r in completed_results] == ["a", "b"]
    assert [r.content for r in completed_results] == ["R", "B"]


async def test_system_prompt_is_prepended_to_provider_messages() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="be terse",
    )

    [_ async for _ in agent.run_turn("hello")]

    sent_messages, _ = provider.received_calls[0]
    assert sent_messages[0] == Message(role="system", content="be terse")
    assert sent_messages[1] == Message(role="user", content="hello")
    # System prompt is composition-level config, not part of `State`.
    assert all(m.role != "system" for m in agent.state.messages)


async def test_memory_loader_injects_durable_memory_into_system_prompt() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])

    async def load_memory() -> str:
        return "[profile] Michi prefers Python"

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="base",
        memory_loader=load_memory,
    )

    [_ async for _ in agent.run_turn("hello")]

    system = provider.received_calls[0][0][0]
    assert system.role == "system"
    assert "base" in system.content
    assert "[profile] Michi prefers Python" in system.content


async def test_no_memory_loader_leaves_system_prompt_unchanged() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="base",
    )

    [_ async for _ in agent.run_turn("hello")]

    assert provider.received_calls[0][0][0] == Message(role="system", content="base")


async def test_empty_memory_is_not_injected() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])

    async def empty_loader() -> str:
        return ""

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="base",
        memory_loader=empty_loader,
    )

    [_ async for _ in agent.run_turn("hello")]

    assert provider.received_calls[0][0][0] == Message(role="system", content="base")


async def test_memory_load_failure_does_not_abort_turn() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])

    async def failing_loader() -> str:
        raise RuntimeError("db locked")

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="base",
        memory_loader=failing_loader,
    )

    events = [e async for e in agent.run_turn("hello")]

    assert TurnComplete() in events


async def test_loop_blocks_on_permission_callable_before_dispatching_tool() -> None:
    """Mid-stream gating: tool call is yielded, then the loop awaits permission
    before the tool runs and before `ToolCallCompleted` is yielded."""
    gate = asyncio.Event()
    permission_entered = asyncio.Event()
    tool_ran = asyncio.Event()

    async def gated_permission(_: ToolCall) -> PermissionDecision:
        permission_entered.set()
        await gate.wait()
        return "allow"

    class GatedTool:
        schema = FakeTool(name="slow").schema
        permission: ToolPermission = "write"

        async def run(self, call: ToolCall) -> ToolResult:
            tool_ran.set()
            return ToolResult(tool_call_id=call.id, content="ran")

    call = ToolCall(id="c1", name="slow", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="finished")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([GatedTool()]),
        check_permission=gated_permission,
    )

    gen = agent.run_turn("go")
    first_event = await gen.__anext__()
    assert first_event == ToolCallRequested(tool_call=call)

    # The next event requires the permission gate. Wait until the loop has
    # actually entered the permission callable (proves it's blocked *on the gate*,
    # not somewhere else), and confirm the tool has not yet been invoked.
    pending = asyncio.ensure_future(gen.__anext__())
    await asyncio.wait_for(permission_entered.wait(), timeout=1.0)
    assert not pending.done()
    assert not tool_ran.is_set()

    gate.set()
    started = await pending
    assert started == ToolCallStarted(tool_call=call)
    assert not tool_ran.is_set()

    next_event = await gen.__anext__()
    assert isinstance(next_event, ToolCallCompleted)
    assert tool_ran.is_set()

    remaining = [e async for e in gen]
    assert remaining == [TextDelta(text="finished"), TurnComplete()]


async def test_cancelled_turn_rolls_back_partial_state() -> None:
    gate = asyncio.Event()
    permission_entered = asyncio.Event()

    async def gated_permission(_: ToolCall) -> PermissionDecision:
        permission_entered.set()
        await gate.wait()
        return "allow"

    call = ToolCall(id="c1", name="read", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [TextDelta(text="finished")],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([FakeTool(name="read")]),
        check_permission=gated_permission,
    )

    gen = agent.run_turn("go")
    first_event = await gen.__anext__()
    assert first_event == ToolCallRequested(tool_call=call)

    pending: asyncio.Future[AgentEvent] = asyncio.ensure_future(gen.__anext__())
    await asyncio.wait_for(permission_entered.wait(), timeout=1.0)
    assert agent.state.messages == (
        Message(role="user", content="go"),
        Message(role="assistant", content="", tool_calls=(call,)),
    )

    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    assert len(agent.state.messages) == 0


async def test_raises_when_max_iterations_exceeded() -> None:
    """A model that keeps requesting tool calls without ever finishing hits the cap."""
    tool = FakeTool(name="loop")
    call = ToolCall(id="c", name="loop", arguments="{}")
    # Two scripts of tool calls; with max_iterations=2 the third round would raise.
    provider = FakeProvider(
        scripts=[
            [ToolCallRequested(tool_call=call)],
            [ToolCallRequested(tool_call=call)],
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(),
        max_iterations=2,
    )

    with pytest.raises(AriaError, match="max_iterations=2"):
        async for _ in agent.run_turn("loop forever"):
            pass


async def test_provider_error_mid_stream_rolls_back_partial_state() -> None:
    """A provider that raises mid-turn must not leave a dangling user message."""

    class ExplodingProvider:
        model = "boom"
        temperature = 0.7

        async def stream(
            self,
            messages: Sequence[Message],
            tools: Sequence[ToolSchema],
        ) -> AsyncIterator[AgentEvent]:
            yield TextDelta(text="partial ")
            raise RuntimeError("network died")

    agent = Agent(
        provider=ExplodingProvider(),
        registry=Registry(),
        check_permission=FakePermission(),
    )

    with pytest.raises(RuntimeError, match="network died"):
        async for _ in agent.run_turn("ask something"):
            pass

    assert agent.state.messages == ()


def _conversation() -> list[Message]:
    return [
        Message(role="user", content="turn1"),
        Message(role="assistant", content="resp1"),
        Message(role="user", content="turn2"),
        Message(role="assistant", content="resp2"),
        Message(role="user", content="turn3"),
        Message(role="assistant", content="resp3"),
    ]


async def test_compaction_summarizes_old_turns_when_over_budget() -> None:
    provider = FakeProvider(
        scripts=[
            [TextDelta(text="condensed history")],  # the summarization call
            [TextDelta(text="ok")],  # the actual turn
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,  # force over budget so compaction always triggers
        keep_last_turns=2,
    )
    for message in _conversation():
        agent.state.append(message)

    events = [e async for e in agent.run_turn("turn4")]

    # turn1 was folded into the summary; the last two turns stay verbatim.
    assert agent.state.summary == "condensed history"
    contents = [m.content for m in agent.state.messages]
    assert "turn1" not in contents
    assert "turn2" in contents
    # First provider call was the summarization (no tools), carrying the dropped turn.
    summary_messages, summary_tools = provider.received_calls[0]
    assert summary_tools == ()
    assert "turn1" in summary_messages[0].content
    # The turn call's system message now carries the summary.
    turn_messages, _ = provider.received_calls[1]
    assert "condensed history" in turn_messages[0].content
    assert TurnComplete() in events


async def test_no_compaction_when_under_budget() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="ok")]])
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
    )
    agent.state.append(Message(role="user", content="earlier"))
    agent.state.append(Message(role="assistant", content="reply"))

    [_ async for _ in agent.run_turn("now")]

    assert agent.state.summary == ""
    # Exactly one provider call (the turn); no summarization happened.
    assert len(provider.received_calls) == 1


async def test_compaction_failure_is_graceful(caplog: pytest.LogCaptureFixture) -> None:
    """If the summarizer call fails, the turn proceeds uncompacted and nothing is lost."""

    class _SummaryFailsProvider:
        model = "boom"
        temperature = 0.7

        def __init__(self) -> None:
            self.calls = 0

        async def stream(
            self,
            messages: Sequence[Message],
            tools: Sequence[ToolSchema],
        ) -> AsyncIterator[AgentEvent]:
            self.calls += 1
            if self.calls == 1:  # the summarization call
                raise RuntimeError("summarizer down")
            yield TextDelta(text="ok")

    agent = Agent(
        provider=_SummaryFailsProvider(),
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,
        keep_last_turns=2,
    )
    for message in _conversation():
        agent.state.append(message)

    with caplog.at_level(logging.WARNING):
        events = [e async for e in agent.run_turn("turn4")]

    assert agent.state.summary == ""  # compaction was skipped
    assert "turn1" in [m.content for m in agent.state.messages]  # nothing dropped
    assert any("compaction failed" in r.getMessage().lower() for r in caplog.records)
    assert TurnComplete() in events


async def test_compaction_skipped_when_summary_is_empty(caplog: pytest.LogCaptureFixture) -> None:
    """An empty summary must not drop messages, and the no-op must be logged."""
    provider = FakeProvider(
        scripts=[
            [],  # summarization call yields nothing -> empty summary
            [TextDelta(text="ok")],  # the turn
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,
        keep_last_turns=2,
    )
    for message in _conversation():
        agent.state.append(message)

    with caplog.at_level(logging.WARNING):
        [_ async for _ in agent.run_turn("turn4")]

    assert agent.state.summary == ""  # nothing stored
    assert "turn1" in [m.content for m in agent.state.messages]  # nothing dropped
    assert any("empty summary" in r.getMessage().lower() for r in caplog.records)


async def test_rolling_resummarization_folds_in_prior_summary() -> None:
    provider = FakeProvider(
        scripts=[
            [TextDelta(text="summary v2")],  # 2nd compaction sees the prior summary
            [TextDelta(text="ok")],  # the turn
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,
        keep_last_turns=2,
    )
    agent.state.summary = "summary v1"  # a prior running summary already exists
    for message in _conversation():
        agent.state.append(message)

    [_ async for _ in agent.run_turn("turn4")]

    # The summarization prompt carried the prior summary, and it was replaced.
    summary_messages, _ = provider.received_calls[0]
    assert "summary v1" in summary_messages[0].content
    assert agent.state.summary == "summary v2"


async def test_compaction_then_tool_turn_carries_summary() -> None:
    tool = FakeTool(name="read", scripted_results=[ToolResult(tool_call_id="", content="BODY")])
    call = ToolCall(id="c1", name="read", arguments="{}")
    provider = FakeProvider(
        scripts=[
            [TextDelta(text="summary")],  # compaction
            [ToolCallRequested(tool_call=call)],  # turn round 1: a tool call
            [TextDelta(text="done")],  # turn round 2: final answer
        ]
    )
    agent = Agent(
        provider=provider,
        registry=Registry([tool]),
        check_permission=FakePermission(),
        history_token_budget=0,
        keep_last_turns=2,
    )
    for message in _conversation():
        agent.state.append(message)

    events = [e async for e in agent.run_turn("turn4")]

    assert agent.state.summary == "summary"
    assert tool.received == [call]
    # The tool round's provider call carries the summary in its system message.
    tool_round_messages, _ = provider.received_calls[1]
    assert "summary" in tool_round_messages[0].content
    assert TurnComplete() in events


async def test_compaction_survives_turn_rollback() -> None:
    """Compaction commits before the checkpoint, so a failed turn rolls back only
    the new turn, not the summarized-away history."""

    class _SummaryThenExplode:
        model = "boom"
        temperature = 0.7

        def __init__(self) -> None:
            self.calls = 0

        async def stream(
            self,
            messages: Sequence[Message],
            tools: Sequence[ToolSchema],
        ) -> AsyncIterator[AgentEvent]:
            self.calls += 1
            if self.calls == 1:  # the summarization call
                yield TextDelta(text="summary")
                return
            yield TextDelta(text="partial")
            raise RuntimeError("network died")

    agent = Agent(
        provider=_SummaryThenExplode(),
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,
        keep_last_turns=2,
    )
    for message in _conversation():
        agent.state.append(message)

    with pytest.raises(RuntimeError, match="network died"):
        async for _ in agent.run_turn("turn4"):
            pass

    contents = [m.content for m in agent.state.messages]
    assert agent.state.summary == "summary"  # compaction survived
    assert "turn1" not in contents  # summarized away, not restored
    assert "turn4" not in contents  # the failed turn was rolled back


async def test_summary_loader_restores_persisted_summary() -> None:
    """The episodic tier: a persisted summary is loaded and injected at turn start."""
    provider = FakeProvider(scripts=[[TextDelta(text="ok")]])

    async def load_summary() -> str:
        return "remembered from last session"

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        system_prompt="base",
        summary_loader=load_summary,
    )

    [_ async for _ in agent.run_turn("hello")]

    assert agent.state.summary == "remembered from last session"
    system = provider.received_calls[0][0][0]
    assert "remembered from last session" in system.content


async def test_summary_saver_persists_new_summary_after_compaction() -> None:
    provider = FakeProvider(
        scripts=[
            [TextDelta(text="condensed history")],  # the summarization call
            [TextDelta(text="ok")],  # the actual turn
        ]
    )
    saved: list[str] = []

    async def save_summary(summary: str) -> None:
        saved.append(summary)

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        history_token_budget=0,  # force compaction
        keep_last_turns=2,
        summary_saver=save_summary,
    )
    for message in _conversation():
        agent.state.append(message)

    [_ async for _ in agent.run_turn("turn4")]

    assert saved == ["condensed history"]


async def test_summary_load_failure_does_not_abort_turn() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="hi")]])

    async def failing_loader() -> str:
        raise RuntimeError("db locked")

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        summary_loader=failing_loader,
    )

    events = [e async for e in agent.run_turn("hello")]

    assert TurnComplete() in events
    assert agent.state.summary == ""


async def test_summary_loaded_only_once_across_turns() -> None:
    provider = FakeProvider(scripts=[[TextDelta(text="a")], [TextDelta(text="b")]])
    loads = 0

    async def load_summary() -> str:
        nonlocal loads
        loads += 1
        return "once"

    agent = Agent(
        provider=provider,
        registry=Registry(),
        check_permission=FakePermission(),
        summary_loader=load_summary,
    )

    [_ async for _ in agent.run_turn("first")]
    [_ async for _ in agent.run_turn("second")]

    assert loads == 1
