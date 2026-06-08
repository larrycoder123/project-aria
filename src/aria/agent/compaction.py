"""History compaction helpers.

Pure, deterministic functions for deciding when and where to condense conversation
history, and for building the summarization prompt. The async summarization call
itself lives in the agent loop; everything here is side-effect free and unit-testable.
"""

from collections.abc import Sequence

from aria.models import Message

# Rough heuristic: ~4 characters per token. Provider-agnostic and dependency-free.
# Good enough to drive a budget; compaction does not need exact token accounting.
_CHARS_PER_TOKEN = 4
# Each message costs a few extra tokens for the role tag and delimiters the
# provider wraps it in, which the character count alone does not capture.
_PER_MESSAGE_OVERHEAD_TOKENS = 4

_SUMMARY_INSTRUCTION = (
    "You are condensing an assistant's conversation history to save context. "
    "Write a compact summary that preserves durable facts, user preferences, "
    "decisions made, and open tasks needed to continue the conversation. "
    "Drop pleasantries and resolved details. Use terse bullet points."
)


def estimate_tokens(text: str) -> int:
    """Estimate the token count of a string with a character heuristic."""
    return len(text) // _CHARS_PER_TOKEN


def estimate_message_tokens(message: Message) -> int:
    """Estimate the token cost of one message, including any tool-call arguments."""
    total = estimate_tokens(message.content) + _PER_MESSAGE_OVERHEAD_TOKENS
    for call in message.tool_calls:
        total += estimate_tokens(call.name) + estimate_tokens(call.arguments)
    return total


def estimate_history_tokens(
    messages: Sequence[Message], *, system_prompt: str, summary: str
) -> int:
    """Estimate total context tokens for the system prompt, summary, and messages."""
    total = estimate_tokens(system_prompt) + estimate_tokens(summary)
    for message in messages:
        total += estimate_message_tokens(message)
    return total


def find_turn_starts(messages: Sequence[Message]) -> list[int]:
    """Return the indices of user messages, each of which begins a turn."""
    return [i for i, message in enumerate(messages) if message.role == "user"]


def select_compaction_cut(
    messages: Sequence[Message],
    *,
    system_prompt: str,
    summary: str,
    token_budget: int,
    keep_last_turns: int,
) -> int:
    """Return the index up to which messages should be summarized, or 0 for none.

    Compaction triggers only when estimated context exceeds token_budget. The cut
    lands on a turn boundary (a user message) so an assistant tool call is never
    split from its tool result, and the most recent keep_last_turns turns are
    always kept verbatim. Those recent turns are never summarized, so a single
    oversized turn can still exceed token_budget: the budget is a soft floor.
    """
    if keep_last_turns < 1:
        raise ValueError("keep_last_turns must be at least 1")
    within_budget = (
        estimate_history_tokens(messages, system_prompt=system_prompt, summary=summary)
        <= token_budget
    )
    if within_budget:
        return 0
    turn_starts = find_turn_starts(messages)
    if len(turn_starts) <= keep_last_turns:
        return 0  # too few turns to compact without dropping recent context
    return turn_starts[-keep_last_turns]


def render_for_summary(messages: Sequence[Message]) -> str:
    """Render messages as plain text for the summarization prompt."""
    lines: list[str] = []
    for message in messages:
        text = message.content.strip()
        if message.tool_calls:
            names = ", ".join(call.name for call in message.tool_calls)
            text = f"{text} [called tools: {names}]".strip()
        if text:
            lines.append(f"{message.role}: {text}")
    return "\n".join(lines)


def build_summary_prompt(prior_summary: str, older_messages: Sequence[Message]) -> str:
    """Build the prompt that folds older messages into the running summary."""
    conversation = render_for_summary(older_messages)
    if prior_summary:
        return (
            f"{_SUMMARY_INSTRUCTION}\n\n"
            f"Summary so far:\n{prior_summary}\n\n"
            f"New messages to fold in:\n{conversation}\n\n"
            "Return the updated summary."
        )
    return f"{_SUMMARY_INSTRUCTION}\n\nConversation:\n{conversation}\n\nReturn the summary."
