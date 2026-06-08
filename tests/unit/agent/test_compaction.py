"""Unit tests for the pure history-compaction helpers."""

import pytest

from aria.agent.compaction import (
    build_summary_prompt,
    estimate_history_tokens,
    estimate_message_tokens,
    estimate_tokens,
    find_turn_starts,
    render_for_summary,
    select_compaction_cut,
)
from aria.models import Message, Role, ToolCall


def _msg(role: Role, content: str = "hello there friend") -> Message:
    return Message(role=role, content=content)


def test_estimate_tokens_uses_char_heuristic() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("a" * 40) == 10


def test_estimate_message_tokens_counts_tool_calls() -> None:
    plain = Message(role="assistant", content="")
    with_call = Message(
        role="assistant",
        content="",
        tool_calls=(ToolCall(id="c", name="read", arguments='{"path": "/a/long/path"}'),),
    )

    assert estimate_message_tokens(with_call) > estimate_message_tokens(plain)


def test_find_turn_starts_returns_user_indices() -> None:
    messages = [_msg("user"), _msg("assistant"), _msg("tool"), _msg("user")]

    assert find_turn_starts(messages) == [0, 3]


def test_select_compaction_cut_returns_zero_within_budget() -> None:
    messages = [_msg("user"), _msg("assistant")]

    cut = select_compaction_cut(
        messages, system_prompt="sys", summary="", token_budget=10_000, keep_last_turns=2
    )

    assert cut == 0


def test_select_compaction_cut_returns_zero_when_too_few_turns() -> None:
    # Over budget (budget 0) but only two turns, and we keep the last two.
    messages = [_msg("user"), _msg("assistant"), _msg("user")]

    cut = select_compaction_cut(
        messages, system_prompt="sys", summary="", token_budget=0, keep_last_turns=2
    )

    assert cut == 0


def test_select_compaction_cut_summarizes_old_turns_when_over_budget() -> None:
    messages = [
        _msg("user"),  # 0  turn start
        _msg("assistant"),  # 1
        _msg("tool"),  # 2
        _msg("user"),  # 3  turn start
        _msg("user"),  # 4  turn start
        _msg("assistant"),  # 5
        _msg("user"),  # 6  turn start
        _msg("assistant"),  # 7
    ]

    cut = select_compaction_cut(
        messages, system_prompt="sys", summary="", token_budget=0, keep_last_turns=2
    )

    # Turn starts are [0, 3, 4, 6]; keeping the last two turns cuts at index 4.
    assert cut == 4
    assert messages[cut].role == "user"  # cut lands on a turn boundary


def test_select_compaction_cut_rejects_keep_last_turns_below_one() -> None:
    with pytest.raises(ValueError, match="keep_last_turns"):
        select_compaction_cut(
            [_msg("user")], system_prompt="sys", summary="", token_budget=0, keep_last_turns=0
        )


def test_build_summary_prompt_without_prior_summary() -> None:
    prompt = build_summary_prompt("", [_msg("user", content="remember my name is Michi")])

    assert "Conversation:" in prompt
    assert "Michi" in prompt
    assert "Summary so far" not in prompt


def test_build_summary_prompt_folds_in_prior_summary() -> None:
    prompt = build_summary_prompt("- user is Michi", [_msg("assistant", content="noted")])

    assert "Summary so far:" in prompt
    assert "- user is Michi" in prompt
    assert "noted" in prompt


def test_render_for_summary_includes_roles_and_tool_calls() -> None:
    messages = [
        _msg("user", content="hi"),
        Message(
            role="assistant",
            content="ok",
            tool_calls=(ToolCall(id="c", name="list_tasks", arguments="{}"),),
        ),
    ]

    rendered = render_for_summary(messages)

    assert "user: hi" in rendered
    assert "assistant: ok [called tools: list_tasks]" in rendered


def test_render_for_summary_skips_blank_messages() -> None:
    messages = [Message(role="assistant", content="   "), _msg("user", content="real")]

    rendered = render_for_summary(messages)

    assert rendered == "user: real"  # the whitespace-only, tool-less message is omitted


def test_estimate_message_tokens_accumulates_multiple_tool_calls() -> None:
    one_call = Message(
        role="assistant",
        content="",
        tool_calls=(ToolCall(id="a", name="read", arguments="{}"),),
    )
    two_calls = Message(
        role="assistant",
        content="",
        tool_calls=(
            ToolCall(id="a", name="read", arguments="{}"),
            ToolCall(id="b", name="write", arguments='{"x": 1}'),
        ),
    )

    assert estimate_message_tokens(two_calls) > estimate_message_tokens(one_call)


def test_estimate_history_tokens_includes_system_and_summary() -> None:
    messages = [_msg("user", content="hi")]
    base = estimate_history_tokens(messages, system_prompt="", summary="")
    with_summary = estimate_history_tokens(messages, system_prompt="", summary="x" * 40)

    assert with_summary == base + 10  # 40 chars / 4 chars-per-token
