"""Agent loop."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import assert_never

from aria.agent.compaction import build_summary_prompt, select_compaction_cut
from aria.agent.prompt import DEFAULT_SYSTEM_PROMPT
from aria.agent.state import State
from aria.errors import AriaError
from aria.events import (
    AgentEvent,
    TextDelta,
    ToolCallCompleted,
    ToolCallRequested,
    ToolCallStarted,
    TurnComplete,
)
from aria.models import Message, PermissionCheck, ToolCall, ToolResult
from aria.providers.protocol import Provider
from aria.tools.registry import Registry

type ProviderEvent = TextDelta | ToolCallRequested

_logger = logging.getLogger(__name__)

_SUMMARY_HEADER = "Summary of earlier conversation (older turns were condensed to save context):"
_MEMORY_HEADER = (
    "Durable memory about the user (persists across sessions; keep it current with set_memory):"
)


@dataclass(slots=True)
class Agent:
    """Per-conversation orchestrator: provider + tools + permission policy + state."""

    provider: Provider
    registry: Registry
    check_permission: PermissionCheck
    state: State = field(default_factory=State)
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    max_iterations: int = 25
    """Cap on provider rounds per turn."""
    history_token_budget: int = 8000
    """Estimated-token ceiling above which older turns are summarized."""
    keep_last_turns: int = 4
    """Most recent turns always kept verbatim during compaction."""
    memory_loader: Callable[[], Awaitable[str]] | None = None
    """Optional async source of durable memory text injected into the system prompt each turn."""
    summary_loader: Callable[[], Awaitable[str]] | None = None
    """Optional async source of a persisted summary, loaded once at the first turn."""
    summary_saver: Callable[[str], Awaitable[None]] | None = None
    """Optional async sink that persists the rolling summary whenever compaction updates it."""
    _memory_text: str = ""
    _summary_loaded: bool = False

    async def run_turn(self, user_input: str) -> AsyncIterator[AgentEvent]:
        await self._maybe_load_summary()
        if self.memory_loader is not None:
            try:
                self._memory_text = await self.memory_loader()
            except Exception:
                # Memory is a best-effort prompt enrichment, never essential to a
                # turn. Keep the last value and continue (mirrors _maybe_compact),
                # so a transient storage error can't crash the conversation.
                _logger.warning("Memory load failed; continuing with prior memory", exc_info=True)
        await self._maybe_compact()
        checkpoint = len(self.state)
        try:
            self.state.append(Message(role="user", content=user_input))
            for _ in range(self.max_iterations):
                assistant_text_parts: list[str] = []
                tool_calls: list[ToolCall] = []
                async for provider_event in self._provider_events():
                    match provider_event:
                        case TextDelta():
                            assistant_text_parts.append(provider_event.text)
                        case ToolCallRequested():
                            tool_calls.append(provider_event.tool_call)
                        case _:
                            assert_never(provider_event)
                    yield provider_event

                self.state.append(
                    Message(
                        role="assistant",
                        content="".join(assistant_text_parts),
                        tool_calls=tuple(tool_calls),
                    )
                )

                if not tool_calls:
                    yield TurnComplete()
                    return

                async for tool_event in self._dispatch_all(tool_calls):
                    yield tool_event

            raise AriaError(
                f"agent exceeded max_iterations={self.max_iterations} without completing the turn"
            )
        except BaseException:
            # Drop partial turn state after cancellation or failure.
            self.state.truncate(checkpoint)
            raise

    async def _maybe_load_summary(self) -> None:
        """Restore the persisted conversation summary once, at the first turn.

        This is the episodic-memory tier: a summary saved at the end of a past
        session is loaded back so ARIA continues with the gist of earlier
        conversations. Best-effort and one-shot; a storage error just starts
        without it, and we never overwrite a summary already built this session.
        """
        if self.summary_loader is None or self._summary_loaded:
            return
        self._summary_loaded = True
        try:
            persisted = await self.summary_loader()
        except Exception:
            _logger.warning(
                "Summary load failed; starting without persisted summary", exc_info=True
            )
            return
        if persisted and not self.state.summary:
            self.state.summary = persisted

    async def _persist_summary(self, summary: str) -> None:
        """Save the rolling summary so the episodic tier survives a restart."""
        if self.summary_saver is None:
            return
        try:
            await self.summary_saver(summary)
        except Exception:
            # Persistence is best-effort: a storage error must not break the turn.
            _logger.warning("Summary save failed; continuing", exc_info=True)

    async def _maybe_compact(self) -> None:
        """Summarize the oldest turns when the history exceeds the token budget."""
        cut = select_compaction_cut(
            self.state.messages,
            system_prompt=self.system_prompt,
            summary=self.state.summary,
            token_budget=self.history_token_budget,
            keep_last_turns=self.keep_last_turns,
        )
        if cut <= 0:
            return
        older = self.state.messages[:cut]
        try:
            new_summary = await self._summarize(self.state.summary, older)
        except Exception as exc:
            # Compaction is best-effort: a summarizer failure must never break the
            # turn, so we catch broadly on purpose. select_compaction_cut runs
            # outside this block, so cut-selection bugs still surface.
            _logger.warning(
                "History compaction failed (%s); continuing uncompacted",
                type(exc).__name__,
                exc_info=True,
            )
            return
        if not new_summary:
            _logger.warning("History compaction produced an empty summary; continuing uncompacted")
            return
        self.state.replace_prefix_with_summary(cut, new_summary)
        await self._persist_summary(new_summary)

    async def _summarize(self, prior_summary: str, older_messages: Sequence[Message]) -> str:
        """Call the provider with no tools to fold older messages into the summary."""
        prompt = build_summary_prompt(prior_summary, older_messages)
        parts: list[str] = []
        async for event in self.provider.stream([Message(role="user", content=prompt)], ()):
            if isinstance(event, TextDelta):
                parts.append(event.text)
        return "".join(parts).strip()

    async def _provider_events(self) -> AsyncIterator[ProviderEvent]:
        async for event in self.provider.stream(
            self._messages_for_provider(), self.registry.schemas()
        ):
            match event:
                case TextDelta() | ToolCallRequested():
                    yield event
                case ToolCallStarted() | ToolCallCompleted() | TurnComplete():
                    # These events are emitted by the loop, not providers.
                    raise AriaError(f"provider emitted unexpected event: {event!r}")
                case _:
                    assert_never(event)

    async def _dispatch_all(
        self, calls: list[ToolCall]
    ) -> AsyncIterator[ToolCallStarted | ToolCallCompleted]:
        for call in calls:
            async for event in self._dispatch(call):
                if isinstance(event, ToolCallCompleted):
                    self.state.append(
                        Message(
                            role="tool",
                            content=event.result.content,
                            tool_call_id=event.result.tool_call_id,
                            is_error=event.result.is_error,
                        )
                    )
                yield event

    async def _dispatch(self, call: ToolCall) -> AsyncIterator[ToolCallStarted | ToolCallCompleted]:
        decision = await self.check_permission(call)
        if decision == "deny":
            yield ToolCallCompleted(
                result=ToolResult(
                    tool_call_id=call.id,
                    content="Permission to run this tool was denied.",
                    is_error=True,
                )
            )
            return
        tool = self.registry.get(call.name)
        if tool is None:
            yield ToolCallCompleted(
                result=ToolResult(
                    tool_call_id=call.id,
                    content=f"unknown tool: {call.name}",
                    is_error=True,
                )
            )
            return
        yield ToolCallStarted(tool_call=call)
        yield ToolCallCompleted(result=await tool.run(call))

    def _messages_for_provider(self) -> list[Message]:
        system_content = self.system_prompt
        if self._memory_text:
            system_content = f"{system_content}\n\n{_MEMORY_HEADER}\n{self._memory_text}"
        if self.state.summary:
            system_content = f"{system_content}\n\n{_SUMMARY_HEADER}\n{self.state.summary}"
        return [Message(role="system", content=system_content), *self.state.messages]
