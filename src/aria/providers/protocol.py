"""Provider protocol."""

from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from aria.events import AgentEvent
from aria.models import Message, ToolSchema


class Provider(Protocol):
    model: str
    """Model identifier."""

    temperature: float
    """Sampling temperature."""

    def stream(
        self,
        messages: Sequence[Message],
        tools: Sequence[ToolSchema],
    ) -> AsyncIterator[AgentEvent]: ...
