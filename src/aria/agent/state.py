"""Conversation log."""

from dataclasses import dataclass, field

from aria.models import Message


@dataclass(slots=True)
class State:
    """Messages exchanged so far, plus a running summary of any compacted-away history."""

    _messages: list[Message] = field(default_factory=list)
    summary: str = ""
    """Condensed summary of older turns dropped from `_messages` to save context."""

    @property
    def messages(self) -> tuple[Message, ...]:
        return tuple(self._messages)

    def __len__(self) -> int:
        return len(self._messages)

    def append(self, message: Message) -> None:
        self._messages.append(message)

    def truncate(self, length: int) -> None:
        """Drop messages appended after a known-good checkpoint."""
        del self._messages[length:]

    def replace_prefix_with_summary(self, cut: int, summary: str) -> None:
        """Drop the first `cut` messages and store their condensed summary."""
        del self._messages[:cut]
        self.summary = summary
